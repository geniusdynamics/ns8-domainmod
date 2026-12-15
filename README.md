# ns8-domainmod

[DomainMOD](https://domainmod.org/) is a self-hosted application to manage your
domains and other internet assets in a central location. This module runs it on
[NethServer 8](https://github.com/NethServer/ns8-core), with MariaDB, behind
Traefik.

The upstream application image and its entrypoint are used as they are: the
module writes `config.inc.php` from environment variables on every start. All of
DomainMOD's data lives in the MariaDB database.

## Install

Instantiate the module with:

    add-module ghcr.io/geniusdynamics/domainmod:latest 1

The output of the command returns the instance name. Example:

    {"module_id": "domainmod1", "image_name": "domainmod", "image_url": "ghcr.io/geniusdynamics/domainmod:latest"}

## Configure

Let's assume the instance is named `domainmod1`.

The first configuration also runs DomainMOD's own web installer, so the
installer is never left open to the network. Set the administrator account
(used only once, to create the first user) together with the public hostname:

    api-cli run configure-module --agent module/domainmod1 --data - <<EOF
    {
      "host": "domainmod.example.org",
      "http2https": true,
      "lets_encrypt": false,
      "admin_username": "admin",
      "admin_email": "admin@example.org",
      "admin_password": "choose-a-long-password"
    }
    EOF

The above command:

- starts and configures the DomainMOD instance
- configures a Traefik virtual host for it
- creates the first DomainMOD administrator

Without the administrator fields (or if they are refused) the web installer at
`https://<host>/install/` stays available. Run it before anything else: until it
is finished, anyone who can reach the address could set up DomainMOD.

## Single sign-on (optional)

DomainMOD can sign users in through an NS8 identity provider over OpenID
Connect. On the **Settings** page, turn on **Single sign-on**, choose the
provider and the user domain, and save. Any IdP module that advertises the
`oidc` service works: `ns8-idp`, Keycloak and LemonLDAP::NG are the ones known
to this module.

The module takes care of everything on both sides:

- it registers this instance as an OIDC client on the IdP, using the standard
  `register-client` action (the client ID is the module ID, the callback is
  `https://<host>/sso/callback.php`);
- it binds the selected user domain to this module, if it is not already;
- it writes the provider into DomainMOD through DomainMOD's own classes, so
  the client secret is sealed with the installation's MFA key (the one in
  `state/passwords.env`). The secret is never returned to the UI.

HTTP to HTTPS redirection must be on: DomainMOD only signs in through SSO on
an `https://` address.

DomainMOD itself never gives the SSO account of an administrator the
administrator role automatically. After the first setup, sign in with the
administrator password, open your profile and link single sign-on there, or
create the other users in DomainMOD (linking by email is enabled by the
module). Keep at least one administrator who can sign in with a password.

The same settings can be given from the CLI:

    api-cli run configure-module --agent module/domainmod1 --data - <<EOF
    {
      "host": "domainmod.example.org",
      "http2https": true,
      "lets_encrypt": false,
      "sso": {"enabled": true, "provider": "<module_uuid>", "domain": "dp.example.org"}
    }
    EOF

`get-configuration` lists them under `sso`, with the available providers in
`sso_providers`.

## CMDB export (ns8-cmdb-sync)

The module implements the NS8 CMDB Source Contract v1.0 so that
[`ns8-cmdb-sync`](https://github.com/geniusdynamics/ns8-cmdb-sync) can
synchronize active domains and SSL certificates into GLPI (or another CMDB
supported by the hub):

- `imageroot/actions/export-cmdb/` returns a canonical JSON payload with one
  `Domain` asset per active domain (registrar as supplier, expiry date,
  notes, auto-renew/privacy attributes) and one `Certificate` asset per
  active SSL certificate (provider as supplier, expiry date, notes and type).
- The action is exposed to the `cmdbreader` role only; the hub declares
  `domainmod@any:cmdbreader` in its image label, so NS8 grants the role
  through the normal authorization mechanism. The MariaDB password never
  leaves the module.
- `imageroot/actions/create-module/20cmdb_source` (and the update hook
  `update-module.d/10cmdb_source` for existing installations) creates the
  role and publishes the service record
  `module/<instance>/srv/api/cmdb-source` (`provider=domainmod`,
  `schema_version=1.0`).
- The hub discovers the module automatically; no DomainMOD UI setting or
  restart is needed after configuring the hub.

Test the export on a configured instance:

```bash
api-cli run module/domainmod1/export-cmdb --data '{}'
```

The contract is documented in `ns8-cmdb-sync`'s
`CMDB-SOURCE-CONTRACT.md`.

## Get the configuration

You can retrieve the configuration with:

    api-cli run get-configuration --agent module/domainmod1

`installed` tells whether DomainMOD's installer has been completed.

## Uninstall

To uninstall the instance:

    remove-module --no-preserve domainmod1

## Update

To update the instance:

    api-cli run update-module --data '{"module_url":"ghcr.io/geniusdynamics/domainmod:latest","instances":["domainmod1"],"force":true}'

## Backup and restore

Backed up: the database dump (`state/domainmod.sql`) and the generated secrets
(`state/passwords.env`, including the key that encrypts MFA secrets and saved
credentials). DomainMOD's application files are copied from the image at every
start, so they are not saved.

`DOMAINMOD_SECRET_KEY` is **not** in DomainMOD's database backups: if it is
lost, saved credentials must be entered again and users with MFA need a
recovery code or an administrator's reset. Keep a copy of `passwords.env`
somewhere safe.

## Debug

Some CLI are needed to debug.

- The module runs under an agent that initiates a lot of environment variables
  (in `/home/domainmod1/.config/state`); verify them on the root terminal:

      runagent -m domainmod1 env

- Become runagent for testing scripts and initiate all environment variables:

      runagent -m domainmod1

- Inspect the containers:

      podman ps
      podman exec domainmod-app env
      podman exec -ti domainmod-app sh

## Testing

Test the module using the `test-module.sh` script:

    ./test-module.sh <NODE_ADDR> ghcr.io/geniusdynamics/domainmod:latest

The tests are made using [Robot Framework](https://robotframework.org/).

## UI translation

Translated with [Weblate](https://hosted.weblate.org/projects/ns8/).

To setup the translation process:

- add [GitHub Weblate app](https://docs.weblate.org/en/latest/admin/continuous.html#github-setup) to your repository
- add your repository to [hosted.weblate.org](https://hosted.weblate.org) or ask a NethServer developer to add it to the ns8 Weblate project
