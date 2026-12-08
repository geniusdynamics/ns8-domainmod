#
# Copyright (C) 2026 Nethesis S.r.l.
# SPDX-License-Identifier: GPL-3.0-or-later
#

"""Single sign-on for DomainMOD through an NS8 identity provider.

An IdP module (ns8-idp, ns8-keycloak, ns8-lemonldapng, ...) advertises an
"oidc" service. This module registers an OIDC client with it (the standard
register-client action) and writes the provider into DomainMOD's
sso_providers table using DomainMOD's own PHP classes: the client secret
must be sealed with the MFA key, which only DomainMOD can do.

The saved settings are kept in state/environment (no secret): the client
secret lives in DomainMOD's database, sealed with the key in
state/passwords.env, so the database dump restores it.
"""

import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from urllib.parse import urlsplit

import agent

CALLBACK = "/sso/callback.php"
IDP_MODULES = re.compile(r"(?:idp|keycloak|lemonldapng)[0-9]+")


def installed():
    """Whether DomainMOD's installer has run: /install/ redirects to / once it has."""
    if os.environ.get("DOMAINMOD_INSTALLED") == "1":
        return True
    host = os.environ.get("TRAEFIK_HOST", "")
    if not host:
        return False
    try:
        req = urllib.request.Request(
            "http://127.0.0.1:" + os.environ["TCP_PORT"] + "/install/",
            headers={"Host": host})
        with urllib.request.urlopen(req, timeout=5) as resp:
            return not urllib.parse.urlparse(resp.geturl()).path.startswith("/install/")
    except Exception:
        return False  # services down, or not installed yet


def load():
    """The saved settings, written by store()."""
    return {
        "enabled": os.environ.get("SSO_ENABLED") == "true",
        "provider": os.environ.get("SSO_PROVIDER", ""),
        "domain": os.environ.get("SSO_DOMAIN", ""),
        "issuer": os.environ.get("SSO_ISSUER", ""),
        "client_id": os.environ.get("SSO_CLIENT_ID", ""),
        "name": os.environ.get("SSO_NAME", ""),
        "host": os.environ.get("SSO_HOST", ""),
    }


def store(config):
    agent.set_env("SSO_ENABLED", "true" if config.get("enabled") else "false")
    agent.set_env("SSO_PROVIDER", config.get("provider", ""))
    agent.set_env("SSO_DOMAIN", config.get("domain", ""))
    agent.set_env("SSO_ISSUER", config.get("issuer", ""))
    agent.set_env("SSO_CLIENT_ID", config.get("client_id", ""))
    agent.set_env("SSO_NAME", config.get("name", ""))
    agent.set_env("SSO_HOST", config.get("host", ""))


def invalid(field, error):
    agent.set_status("validation-failed")
    json.dump([{"field": field, "parameter": field, "error": error}], sys.stdout)
    sys.exit(3)


def providers():
    """The NS8 identity providers that serve a user domain, as the IdP
    modules advertise them on the oidc service."""
    from agent.ldapproxy import Ldapproxy

    rdb = agent.redis_connect(use_replica=True)
    records = agent.list_service_providers(rdb, "oidc", "http", sortby="module_seq_asc")
    if not records:
        return []
    domains = sorted(Ldapproxy().get_domains_list())
    result = []
    for record in records:
        module = record.get("module_id", "")
        uuid = record.get("module_uuid")
        prefix = record.get("issuer_url_prefix", "")
        host = record.get("host", "")
        if not uuid or not IDP_MODULES.fullmatch(module):
            continue
        try:
            if not host or urlsplit(prefix).netloc != host or not prefix.startswith(f"https://{host}/") or not prefix.endswith("/"):
                continue
        except ValueError:
            continue
        served_domains = [domain for domain in domains if not record.get("domain") or domain == record["domain"]]
        if served_domains:
            result.append({"id": uuid, "module": module, "label": record.get("ui_name") or module,
                           "prefix": prefix, "domains": served_domains})
    return result


def resolve(request, apply=False):
    """The SSO settings for a configure-module request: validate, register the
    client with the IdP (when apply) and return the new configuration."""
    previous = load()
    if "enabled" not in request:
        # An older API client, or a restore/clone call: keep the saved choice
        request = {"enabled": previous["enabled"], "provider": previous["provider"], "domain": previous["domain"]}
    if not request.get("enabled"):
        return {**previous, "enabled": False}

    host = os.environ.get("TRAEFIK_HOST", "")
    client_id = os.environ["MODULE_ID"]
    endpoint = next((p for p in providers() if p["id"] == request.get("provider")), None)
    domain = request.get("domain", "")
    issuer = endpoint["prefix"] + domain if endpoint else ""
    # Unchanged settings are kept as they are: a restore works while the IdP
    # is offline, and a save does not re-register the client for nothing.
    if (previous["enabled"] and previous["provider"] == request.get("provider")
            and previous["domain"] == domain and previous["client_id"] == client_id
            and issuer in ("", previous["issuer"]) and previous["host"] in ("", host)):
        return previous

    if os.environ.get("TRAEFIK_HTTP2HTTPS", "True") != "True":
        # DomainMOD signs in through SSO only over https, with HTTPS forced
        invalid("sso", "sso_https_required")
    if not endpoint:
        invalid("sso_provider", "sso_provider_unavailable")
    if domain not in endpoint["domains"]:
        invalid("sso_domain", "sso_domain_unavailable")
    result = {"enabled": True, "provider": endpoint["id"], "domain": domain,
              "issuer": issuer, "client_id": client_id, "host": host,
              "name": endpoint["label"][:100]}
    if not apply:
        return result

    rdb = agent.redis_connect()
    bound = agent.get_bound_domain_list(rdb)
    added = domain not in bound
    if added and not agent.bind_user_domains([*bound, domain]):
        invalid("sso_domain", "sso_registration_failed")
    try:
        response = agent.tasks.run(
            f"module/{endpoint['module']}", "register-client",
            data={"domain": domain, "redirect_uris": [f"https://{host}{CALLBACK}"],
                  "post_logout_redirect_uris": []},
            extra={"isNotificationHidden": True},
        )
    except Exception as ex:
        print(agent.SD_ERR + f"register-client failed: {ex}", file=sys.stderr)
        response = {}
    output = response.get("output") or {}
    if (response.get("exit_code") != 0 or output.get("client_id") != client_id
            or output.get("issuer") != issuer or output.get("realm") != domain
            or not isinstance(output.get("client_secret"), str) or not output["client_secret"]):
        if added:
            agent.bind_user_domains(bound)
        invalid("sso_provider", "sso_registration_failed")
    result["client_secret"] = output["client_secret"]
    return result


def public():
    """The settings the UI reads: never the client secret."""
    config = load()
    return {key: config[key] for key in ("enabled", "provider", "domain", "issuer", "client_id", "name")}


# Writes the provider row with DomainMOD's own classes, so the secret is
# sealed exactly as the application's Single Sign-On page seals it.
# The values are embedded (not passed as arguments) so the secret never
# appears in a process list.
PHP_APPLY = r"""<?php
chdir('/var/www/html');
require_once '/var/www/html/_includes/init.inc.php';
require_once DIR_INC . '/config.inc.php';
require_once DIR_INC . '/software.inc.php';
require_once DIR_ROOT . '/vendor/autoload.php';

$pdo = DomainMOD\Database::getInstance()->cnxx;
DomainMOD\Sso::seedProvider($pdo);

$active = %(active)d;
$issuer = %(issuer)s;
$client_id = %(client_id)s;
$client_secret = %(client_secret)s;
$name = %(name)s;
$allowed_domains = %(allowed_domains)s;

$unit = null;
if ($active === 1) {
    $unit = DomainMOD\Sso::fetchUnit($issuer, 'basic');
    if (!$unit['ok']) {
        fwrite(STDERR, 'Cannot read the provider configuration: ' . $unit['problem'] . "\n");
        exit(2);
    }
}

$pdo->beginTransaction();
try {
    $writer = DomainMOD\KeyState::writer($pdo);
    $stamp = (new DomainMOD\Time())->stamp();
    $sets = "active = :active, name = :name, issuer = :issuer, client_id = :client_id,
        client_auth = 'basic', scopes = '', link_by_email = :link_by_email, create_users = 0,
        allowed_domains = :allowed_domains, group_roles = 0, groups_claim = '', admin_group = '',
        readwrite_group = '', readonly_group = '', require_mfa = 0, provider_logout = 0,
        session_hours = 12, revision = revision + 1, registration = registration + 1, update_time = :stamp";
    if ($active === 1) {
        $sealed = $writer->store('sso_providers', 'client_secret', DomainMOD\Sso::PROVIDER_ID, $client_secret);
        $sets .= ", client_secret = :client_secret, discovery = :discovery, jwks = :jwks,
            cache_time = :cache_time, cache_attempt_time = :cache_attempt_time, cache_version = cache_version + 1";
    }
    $stmt = $pdo->prepare("UPDATE sso_providers SET " . $sets . " WHERE id = :id");
    $stmt->bindValue('active', $active, PDO::PARAM_INT);    $stmt->bindValue('link_by_email', $active, PDO::PARAM_INT);
    $stmt->bindValue('id', DomainMOD\Sso::PROVIDER_ID, PDO::PARAM_INT);
    foreach (array('name' => $name, 'issuer' => $issuer, 'client_id' => $client_id,
        'allowed_domains' => $allowed_domains, 'stamp' => $stamp) as $key => $value) {
        $stmt->bindValue($key, $value, PDO::PARAM_STR);
    }
    if ($active === 1) {
        $stmt->bindValue('client_secret', $sealed, PDO::PARAM_STR);
        $stmt->bindValue('discovery', $unit['discovery'], PDO::PARAM_STR);
        $stmt->bindValue('jwks', $unit['jwks'], PDO::PARAM_STR);
        $stmt->bindValue('cache_time', $stamp, PDO::PARAM_STR);
        $stmt->bindValue('cache_attempt_time', $stamp, PDO::PARAM_STR);
    }
    $stmt->execute();
    // The public address DomainMOD builds its links and SSO redirects from
    $full = $pdo->prepare("UPDATE settings SET full_url = :full_url");
    $full->bindValue('full_url', %(full_url)s, PDO::PARAM_STR);
    $full->execute();
    $pdo->commit();
} catch (Throwable $e) {
    if ($pdo->inTransaction()) $pdo->rollBack();
    fwrite(STDERR, get_class($e) . ': ' . $e->getMessage() . "\n");
    exit(1);
}
DomainMOD\Sso::forgetAvailability();
echo "Single sign-on settings applied\n";
"""


def php_quote(value):
    return "'" + str(value).replace("\\", "\\\\").replace("'", "\\'") + "'"


def apply_to_app(config):
    """Write (or, with enabled false, turn off) the provider in DomainMOD."""
    script = PHP_APPLY % {
        "active": 1 if config.get("enabled") else 0,
        "issuer": php_quote(config.get("issuer", "")),
        "client_id": php_quote(config.get("client_id", "")),
        "client_secret": php_quote(config.get("client_secret", "")),
        "name": php_quote(config.get("name", "")),
        "allowed_domains": php_quote(config.get("domain", "")),
        "full_url": php_quote("https://" + config.get("host", "")),
    }
    proc = subprocess.run(["podman", "exec", "-i", "domainmod-app", "php"],
                          input=script, text=True, capture_output=True)
    if proc.returncode != 0:
        print(agent.SD_ERR + "DomainMOD SSO configuration failed: " + proc.stderr.strip(), file=sys.stderr)
        raise RuntimeError("cannot apply the single sign-on settings to DomainMOD")
    print(proc.stdout.strip(), file=sys.stderr)
