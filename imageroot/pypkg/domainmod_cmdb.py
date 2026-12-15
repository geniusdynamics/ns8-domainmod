#
# Copyright (C) 2026 Genius Dynamics
# SPDX-License-Identifier: GPL-3.0-or-later
#
"""CMDB Source Contract v1.0 exporter for ns8-domainmod.

Publishes the export-cmdb action under the cmdbreader role and advertises
the module on the NS8 service record module/<id>/srv/api/cmdb-source.
The exporter reads active domains and SSL certificates from the module's
MariaDB container; it never opens a network port or exposes the database.
"""

import json
import os
import subprocess
from pathlib import Path

CMDB_ROLE = "cmdbreader"
CMDB_ACTION = "export-cmdb"
CMDB_SERVICE = "cmdb-source"
SCHEMA_VERSION = "1.0"
PROVIDER = "domainmod"


def register_source():
    import agent

    agent_id = os.environ["AGENT_ID"]
    rdb = agent.redis_connect(privileged=True)
    trx = rdb.pipeline()
    trx.sadd(f"{agent_id}/roles/{CMDB_ROLE}", CMDB_ACTION)
    trx.hset(f"{agent_id}/srv/api/{CMDB_SERVICE}", mapping={
        "api": "actions",
        "provider": PROVIDER,
        "schema_version": SCHEMA_VERSION,
    })
    trx.execute()


def _load_db_settings():
    state = Path(os.environ.get("AGENT_STATE_DIR") or ".")
    values = {}
    for name in ("database.env", "passwords.env"):
        path = state / name
        try:
            with open(path, encoding="utf-8") as fp:
                for line in fp:
                    line = line.rstrip("\n")
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    key, value = line.split("=", 1)
                    values[key] = value
        except OSError:
            continue
    return {
        "user": values.get("MARIADB_USER") or os.environ.get("MARIADB_USER") or "domainmod",
        "password": values.get("MARIADB_PASSWORD") or os.environ.get("MARIADB_PASSWORD") or "",
        "database": values.get("MARIADB_DATABASE") or os.environ.get("MARIADB_DATABASE") or "domainmod",
    }


def _query_json(sql):
    settings = _load_db_settings()
    env = os.environ.copy()
    env["MYSQL_PWD"] = settings["password"]
    cmd = [
        "podman", "exec", "-i", "--env=MYSQL_PWD", "mariadb-app",
        # --no-defaults: ignore /root/.my.cnf written by mariadb-app.service
        # for root; podman exec runs as root and that file holds the root
        # password, which is not valid for the domainmod user.
        "mariadb", "--no-defaults",
        "--batch", "--raw", "--skip-column-names",
        "--default-character-set=utf8mb4",
        f"--user={settings['user']}",
        settings["database"],
    ]
    proc = subprocess.run(
        cmd,
        input=sql,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(f"DomainMOD database query failed: {detail[:400]}")
    rows = []
    for line in proc.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        value = json.loads(line)
        if isinstance(value, dict):
            rows.append(value)
    return rows


def _valid_date(value):
    if value is None:
        return None
    text = str(value).strip()
    if not text or text in ("0000-00-00", "1970-01-01"):
        return None
    return text[:10]


def _flag(value):
    if isinstance(value, bool):
        return value
    try:
        return int(value) != 0
    except (TypeError, ValueError):
        return bool(value)


def export_payload():
    domains = _query_json("""
        SELECT JSON_OBJECT(
            'id', d.id,
            'domain', d.domain,
            'expiry_date', DATE_FORMAT(d.expiry_date, '%Y-%m-%d'),
            'notes', IFNULL(d.notes, ''),
            'registrar', IFNULL(r.name, ''),
            'autorenew', IFNULL(d.autorenew, 0),
            'privacy', IFNULL(d.privacy, 0)
        )
        FROM domains d
        LEFT JOIN registrars r ON r.id = d.registrar_id
        WHERE d.active = 1
        ORDER BY d.id;
    """)
    certs = _query_json("""
        SELECT JSON_OBJECT(
            'id', s.id,
            'name', s.name,
            'expiry_date', DATE_FORMAT(s.expiry_date, '%Y-%m-%d'),
            'notes', IFNULL(s.notes, ''),
            'provider', IFNULL(p.name, ''),
            'cert_type', IFNULL(t.type, '')
        )
        FROM ssl_certs s
        LEFT JOIN ssl_providers p ON p.id = s.ssl_provider_id
        LEFT JOIN ssl_cert_types t ON t.id = s.type_id
        WHERE s.active = 1
        ORDER BY s.id;
    """)

    suppliers = set()
    assets = []
    for row in domains:
        name = str(row.get("domain") or "").strip()
        if not name:
            continue
        supplier = str(row.get("registrar") or "").strip()
        if supplier:
            suppliers.add(supplier)
        asset = {
            "external_id": f"domain:{row['id']}",
            "itemtype": "Domain",
            "name": name,
            "date_expiration": _valid_date(row.get("expiry_date")),
            "comment": str(row.get("notes") or ""),
            "alert_on_expiry": True,
            "attributes": {
                "auto_renew": _flag(row.get("autorenew")),
                "privacy": _flag(row.get("privacy")),
            },
        }
        if supplier:
            asset["supplier"] = supplier
        assets.append(asset)

    for row in certs:
        name = str(row.get("name") or "").strip()
        if not name:
            continue
        supplier = str(row.get("provider") or "").strip()
        if supplier:
            suppliers.add(supplier)
        cert_type = str(row.get("cert_type") or "").strip()
        notes = str(row.get("notes") or "").strip()
        comment_parts = []
        if cert_type:
            comment_parts.append(f"Type: {cert_type}")
        if notes:
            comment_parts.append(notes)
        asset = {
            "external_id": f"certificate:{row['id']}",
            "itemtype": "Certificate",
            "name": name,
            "date_expiration": _valid_date(row.get("expiry_date")),
            "comment": " | ".join(comment_parts),
            "alert_on_expiry": True,
            "attributes": {"certificate_type": cert_type} if cert_type else {},
        }
        if supplier:
            asset["supplier"] = supplier
        assets.append(asset)

    return {
        "schema_version": SCHEMA_VERSION,
        "source": {
            "agent_id": os.environ.get("AGENT_ID", ""),
            "module_id": os.environ.get("MODULE_ID", ""),
            "provider": PROVIDER,
        },
        "suppliers": [{"name": name} for name in sorted(suppliers)],
        "assets": assets,
    }
