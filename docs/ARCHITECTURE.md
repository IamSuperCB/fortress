# Architecture

Generated from commit bab023d on 2027-01-01.

This document describes the repository as its source is today, by subsystem. Each project's
README says how to use it; this is how the pieces fit, what they keep and what they answer.

1. Overview
2. Component map
3. Repository layout
4. Security model
5. Library foundations
6. Configuration and persistence
7. Web server
8. HTTP API
9. Notes
10. DICOM
11. Informatics
12. Vendors
13. Home Automation
14. Web UI
15. Workbench
16. Browser extension
17. Tooling, versions and releases
18. Deployment
19. Key flows
20. Command line
21. Testing
22. Known gaps

## 1. Overview

Two command-line apps, `solitude` and `multitude`, share one Python library, `iamsupercb`. Each
can run a web server (FastAPI) that serves a JSON API and a React single-page app, and that hosts a
DICOM listener. Around them: notes in Markdown, a DICOM archive for each profile, an archive query
and retrieve client, worklists and teaching files, connections to three vendors' systems, and
control of the lights, fans and shades of a home.

| | `solitude` | `multitude` |
| --- | --- | --- |
| For | one person | several people of one machine or network |
| Web port | 8000 | 8001 |
| DICOM listener port | 11112 | 11113 |
| Who is the owner | whoever signs in | only the account the server runs as, signed in with its password |
| Notes have | one place | shared notes, and private ones for each user |

The difference is one set in `paths.py`: `MULTI_USER_APPS = frozenset({"multitude"})`. Everything
else is the same code.

Python 3.12 or newer, run with `uv`. The web UI is React 19 with Vite. The other two TypeScript
projects are a VS Code extension (Workbench) and a browser extension that is still a skeleton.

## 2. Component map

```mermaid
flowchart LR
    subgraph clients [Clients]
        browser[Browser: React app]
        shell[Terminal]
        vscode[VS Code: Workbench]
        modality[DICOM systems]
    end

    subgraph app [solitude or multitude]
        cli[CLI, typer]
        web[FastAPI server]
        scp[DICOM listener]
    end

    subgraph lib [iamsupercb library]
        foundations[paths, config, profiles, permissions, locks]
        notes[notes]
        dicom[dicom]
        informatics[informatics]
        vendors[vendors]
        home[home]
    end

    data[(data folder)]

    browser -->|HTTP JSON| web
    shell --> cli
    vscode -->|overview, serve| cli
    modality <-->|DIMSE| scp
    web --> scp
    cli --> lib
    web --> lib
    scp --> dicom
    lib --> data
```

```mermaid
flowchart LR
    informatics[informatics] -->|C-FIND, C-MOVE| archive[(PACS or VNA)]
    archive -->|C-STORE| listener[this server's listener]
    sectra[vendors: sectra] -->|C-ECHO| ids[Sectra DICOM service]
    sectra -->|sealed URL| viewer[Sectra viewer in a browser]
    hue[vendors: philips hue] -->|HTTPS, pinned certificate| bridge[Hue Bridge]
    caseta[vendors: lutron caseta] -->|LEAP over TLS| hub[Caséta Smart Hub]
    msal[fastapi auth: msal] -->|OAuth code flow| entra[Microsoft Entra ID]
    home[home] --> hue
    home --> caseta
```

Dependencies go one way. The foundations know nothing of the web; `notes`, `dicom`,
`informatics`, `vendors` and `home` use the foundations; `fastapi` and the CLI groups sit on top.
`informatics` and the vendors that are DICOM systems share `dicom.connection` (a host, a port, two
AE titles and a C-ECHO). `home` knows vendors only through `home.hubs`.

## 3. Repository layout

| Path | What it is |
| --- | --- |
| `python/src/iamsupercb/` | the library, including the web server (`fastapi/`) and each CLI group |
| `python/src/solitude/`, `python/src/multitude/` | the two entry points: one `register(app, name)` call each |
| `python/tests/` | the library's and apps' tests, and tests that guard files outside `python/` |
| `react/` | the web UI; `react/src/contract.json` lists the endpoints it calls |
| `workbench/` | the VS Code extension |
| `chromium/` | the Manifest V3 browser extension skeleton |
| `docker/` | a README only |
| `.dotfiles/` | `install-ubuntu.sh` |
| `.claude/` | project instructions, skills and release scripts |
| `docs/` | requirements, decisions, the repository review, and the two generated documents |
| `fortress.code-workspace` | the VS Code workspace; the Workbench shows only where it is |

Library packages and modules:

| Module | Contents |
| --- | --- |
| `paths`, `permissions`, `locks`, `turns` | where data is, private files and folders, file locks, taking turns at a hub |
| `config`, `documents`, `profile_settings` | JSON documents, their models, settings seeded from the environment |
| `profiles`, `overview`, `osinfo`, `log`, `errors`, `values` | profiles, what an app holds, the system, logging, error types, the launch value rule |
| `commands`, `clikit`, `lifecycle` | the shared command line, its helpers, ports and stopping |
| `notes`, `dicom`, `informatics`, `vendors`, `home`, `fastapi` | the subsystems of sections 7 to 13 |

## 4. Security model

### What is protected from whom

The data folder holds secrets (signing key, client secrets, hub keys, launch secret), patient data
(DICOM files, worklists, teaching files) and notes. Its folders are made `0700` and its files
`0600`. A write that must be private is refused where the filesystem ignores `chmod`, as a Windows
drive under WSL does.

The web server binds `127.0.0.1` unless told otherwise. While it is on a loopback address it:

- accepts only the host names `localhost`, `127.0.0.1`, `[::1]` and its own (`TrustedHostMiddleware`),
  which refuses a page that reaches it by rebinding a name in DNS
- serves `/docs` and `/redoc`, which need no sign-in and load scripts from a CDN

`openapi.json` is served on any address.

### Ways of signing in

All three end in the same pair of tokens.

| Method | Proof | Subject | Who it admits |
| --- | --- | --- | --- |
| `os_user` | the password of the account the server runs as, checked by PAM (`service="login"`) | `os:<name>` | that one account; Linux only |
| `ed25519` | a signature of a one-time challenge | `ed25519:<key id>` | holders of a registered key |
| `msal` | Microsoft Entra ID, authorization-code flow | `msal:<object id>` | those in `msal_allowed_users`, by `upn` or `oid`, from the directory `msal_tenant_id` |

Password attempts are limited: `login_max_attempts` from one address in any
`login_lockout_seconds`, and ten times that from all addresses. The attempt is counted before it is
tried. Challenges, one-time codes and Microsoft flows are kept in memory, at most 1000 per address
and ten times that in all.

The text that an Ed25519 key signs is
`"iamsupercb-ed25519-challenge\n<issuer>\n<key_id>\n<nonce>"`. A challenge is used up by its first
answer, right or wrong, and one is issued for any well-formed key id, so the answer does not say
which keys exist.

A Microsoft sign-in keeps none of Microsoft's tokens. It ends by redirecting to `/?code=<code>`,
and the page trades the code at `/api/core/auth/tokens/exchange`. The code lasts 60 seconds, works
once, and only in the browser that holds the cookie that came with it.

| Cookie | Path | Attributes | For |
| --- | --- | --- | --- |
| `iamsupercb_msal_<app>` | `/api/core/auth/methods/msal` | `HttpOnly`, `SameSite=Lax`, 600 s | tying the callback to the browser that began |
| `iamsupercb_code_<app>` | `/api/core/auth/tokens` | `HttpOnly`, `SameSite=Strict`, 60 s | tying the code to it |

Both are `Secure` when the redirect address is `https`.

### Tokens

JWTs signed with `jwt_secret_key` (`HS256`, `HS384` or `HS512`). The issuer is `<issuer>:<app>`, so
one app's tokens mean nothing to the other. Claims: `iss`, `sub`, `amr` (the method), `display`,
`via` (the allowed-list entry that let a Microsoft user in), `type` (`access` or `refresh`), `jti`,
`sid` (which sign-in), `auth_time`, `iat`, `exp`.

- An access token lasts `access_expire_minutes` (30), a refresh token `refresh_expire_minutes`
  (10080), and neither outlives the sign-in, which ends `session_expire_minutes` (43200) after it
  began.
- A refresh token works once. One that comes back ends its whole sign-in.
- A refresh asks again whether the holder would still be let in: the method on, the key still
  registered, the user still on the list.
- Logout ends the sign-in on the server. Access tokens already given stay good until they expire.
- Used token ids and ended sign-ins are in `spent_tokens.json` (section 6). If it can't be read,
  refreshing is refused rather than forgotten.

### The owner, and everyone else

`require_auth` answers `401` with `WWW-Authenticate: Bearer` without a valid access token.
`require_owner` then answers `403` (`Only the server's own account can see this.`) in a multi-user
app to anyone but the server's account signed in by password. In `solitude` everyone signed in is
the owner.

| For the owner only | For everyone signed in | Without signing in |
| --- | --- | --- |
| settings, paths and documents (core and profile) | system information | `/api/core/health` |
| the DICOM listener | notes (their own private ones, and shared ones) | the sign-in routes |
| a profile's DICOM archive | worklists and teaching files | the web UI's files, and `openapi.json` |
| registered external notes folders | Home Automation: see and switch | Sectra `unseal` |
| searching and retrieving from the archive | vendors: settings without secrets, status, launch and validate | |

A launch URL names a PACS user. The owner may name anyone. Anyone else may only be themselves, as
the server's owner or Microsoft vouches for it (section 12).

### What is kept out of logs and answers

- The access log cuts off every query string. The `trace` log level is passed to uvicorn as
  `debug`.
- The framework's telemetry is switched off.
- A `422` for a request that does not validate lists at most 20 problems with `loc`, `msg` and
  `type`, never the input.
- A failure of the server's own data is logged in full and answered
  `500 The server can't use its data.`
- Documents are shown with secrets replaced by `<redacted>`: by type (`SecretStr`), by key name
  (`apikey`, `authorization`, `credential`, `passfile`, `passphrase`, `passwd`, `password`,
  `private`, `secret`, `token`, and the words `pass` and `pwd`), and inside text, in URL passwords,
  bearer tokens and query parameters such as `sig` or `key`.
- Searches of an archive are posted, so a patient's name is never in an address.
- `/api` answers to signed-in callers carry `Cache-Control: no-store`.

## 5. Library foundations

### Paths and profiles

`paths.use_app(name)` chooses whose data a process uses. Nothing is made until a folder is asked
for. The base is `$XDG_DATA_HOME` when it is an absolute path, else `~/.local/share`.

```
<base>/iamsupercb/<app>/
    core/config/        core documents
    core/ephemeral/     core working data
    profiles/<name>/config/
    profiles/<name>/ephemeral/
```

The first use makes `core` and `profiles/default`. Inside `with paths.looking():` nothing is made,
which is how `overview` reports without changing anything.

Names of apps, profiles and documents match `[A-Za-z0-9_-]+`. A profile is found whatever the case
of its name and keeps the spelling of its folder. `default` always exists and can't be deleted.

| Operation | Rule |
| --- | --- |
| `create_profile(name)` | under `profiles.lock`, so no two differ only in case |
| `clone_profile(source, new_name)` | copies the documents, not the working data |
| `delete_profile(name)` | not `default`, not the profile in use, not a link, not one an AE title serves |
| `reset_profile(name)` | empties the folder; the same rules except that `default` may be reset and a served one too |

### Writing files

- `permissions.staged(path, content, *, must_be_private=True)` writes a private temporary file
  beside `path`, which the caller moves into place.
- `permissions.create_private_file(path, data)` makes a new private file and never replaces one.
- `permissions.make_private_dirs(path, within=None)` makes folders `0700`, and with `within` makes
  nothing above it.
- `locks.locked(path)` and `locks.held(folder)` are `flock` locks, across processes and threads.

### Errors

Every failure of the library is a subclass of `CoreError`. `clikit.cli_errors()` prints one line
to stderr and exits 1; the web app maps them to statuses (section 7).

### Taking turns at another system

`turns.turn((host, port), seconds, busy)` lets one request at a time reach a system, with at most 8
waiting and none for longer than `seconds`. Each waiting request holds a server thread, so a system
that stops answering would otherwise gather them all. The C-ECHO of a connection and both hub
clients use it.

### Long-running commands

`lifecycle.ensure_port_available(host, port)` fails early when a port is taken. A first Ctrl+C
asks `Stop <label>? [Y/n]` while the work goes on; a second, or any answer but no, stops it.
`SIGTERM` stops at once. A process in the background, or with no terminal to answer through, stops
without asking.

## 6. Configuration and persistence

### Documents

A setting lives in a JSON object in `<scope>/config/<name>.json`, written indented with two spaces
and a final newline. Reading refuses what is not a JSON object, not UTF-8, or nested more than 100
deep. A write replaces the file whole.

A document that has a model is checked against it when set and when read. Models forbid unknown
fields. A missing field takes its default. `null` is an error, except where a row below says
"`null` is unset", which reads as the default.

Documents with a model:

| Scope | Document | Created |
| --- | --- | --- |
| core | `fastapi` | by `serve` or `fastapi settings`, from the environment |
| core | `fastapi_auth` | by `serve` or `fastapi auth settings`, from the environment and a new secret |
| core | `notes` | by `notes locations add` or `remove`, or `core config set`; defaults while absent |
| core | `dicom_scp` | on first use of the listener or its settings, from the environment |
| profile | `dicom_scu` | on first use of the SCU, from the environment |
| profile | `informatics` | on first use, from the environment |
| profile | `vendors` | by `config set vendors`, the command the web UI shows; nothing is enabled while absent |
| profile | `vendor_lutron_caseta`, `vendor_philips_hue`, `vendor_sectra` | on first use, from the environment |

The environment fills a document when it is made and is not read again. While there is no document,
the commands that only look (`overview`, Sectra `unseal`) take the environment's values without
writing them. A list is given as JSON or comma-separated. Two processes that create a document at
once agree on the first (`os.link`, or a folder lock where there are no hard links).

Names `fastapi_auth` and `fastapi_keys` are reserved: `config set` refuses them.

### `fastapi` (env `IAMSUPERCB_FASTAPI_`)

| Field | Type | Default | Rule |
| --- | --- | --- | --- |
| `host` | string | `127.0.0.1` | not empty |
| `port` | integer | 8000 (`solitude`), 8001 (`multitude`) | 1 to 65535 |
| `log_level` | string | `info` | `critical`, `error`, `warning`, `info`, `debug`, `trace` |
| `tls_certfile` | string | `""` | empty: plain HTTP. Set with `tls_keyfile` or neither |
| `tls_keyfile` | string | `""` | |
| `spa_dist_dir` | string | `""` | empty: the repository's `react/dist` |

### `fastapi_auth` (env `IAMSUPERCB_FASTAPI_AUTH_`, never the secret key)

| Field | Type | Default | Rule |
| --- | --- | --- | --- |
| `jwt_secret_key` | secret | none: generated with `token_urlsafe(64)` | at least 32 characters; required |
| `jwt_algorithm` | string | `HS256` | `HS256`, `HS384`, `HS512` |
| `issuer` | string | `iamsupercb` | not empty |
| `access_expire_minutes` | integer | 30 | above 0 |
| `refresh_expire_minutes` | integer | 10080 | above 0 |
| `session_expire_minutes` | integer | 43200 | above 0 |
| `challenge_ttl_seconds` | integer | 60 | above 0 |
| `login_max_attempts` | integer | 5 | above 0 |
| `login_lockout_seconds` | integer | 60 | 0 or more |
| `os_user_enabled` | boolean | `true` | |
| `ed25519_enabled` | boolean | `true` | |
| `msal_enabled` | boolean | `false` | needs the next client id, tenant id and secret |
| `msal_client_id` | string | `""` | |
| `msal_tenant_id` | string | `""` | letters, digits, `.` and `-`; the directory's ID |
| `msal_client_secret` | secret | `""` | |
| `msal_redirect_uri` | string | `""` | empty: built from the server's host and port |
| `msal_scopes` | list of string | `[]` | |
| `msal_allowed_users` | list of string | `[]` | user principal names or object IDs |

### `notes`

| Field | Type | Default | Rule |
| --- | --- | --- | --- |
| `checkout_hours` | number | 8 | above 0, at most 720 |
| `external` | object of name to `{path, writeable}` | `{}` | `path` required and not empty; `writeable` default `false` |

### `dicom_scp` (env `IAMSUPERCB_DICOM_SCP_`, except `ae_titles`)

| Field | Type | Default | Rule |
| --- | --- | --- | --- |
| `enabled` | boolean | `false` | `null` is unset |
| `host` | string | `127.0.0.1` | letters, digits, `. _ : % -`; at most 253 |
| `port` | integer | 11112 / 11113 | 1 to 65535 |
| `timeout` | integer | 30 | at least 1, seconds |
| `max_pdu_length` | integer | 16382 | 0 or more |
| `maximum_associations` | integer | 10 | at least 1 |
| `transfer_syntaxes` | list of UID | `[]` | empty: every supported one. `null` is unset |
| `repo_type` | string | `hierarchical` | `hierarchical` or `filesystem`. `null` is unset |
| `tls_certfile` | string | `""` | empty: no TLS. `null` is unset |
| `tls_keyfile` | string | `""` | needs `tls_certfile`. `null` is unset |
| `tls_cafile` | string | `""` | needs `tls_certfile`. `null` is unset |
| `tls_require_client_cert` | boolean | `true` | |
| `min_free_mb` | integer | 1024 | 0 sets no limit. `null` is unset |
| `ae_titles` | object of AE title to entry | one, the app's name in capitals, serving `default` | |

An AE title entry:

| Field | Type | Default | Rule |
| --- | --- | --- | --- |
| `profile` | string | required | a profile name |
| `allowed_callers` | list of `{ae_title, host}` | `[]` | `host` default `""` (any address). `null` is unset for the list and for `host` |
| `allow_any_caller` | boolean | `false` | not together with `allowed_callers`. `null` is unset |
| `move_destinations` | list of destination | `[]` | AE titles unique. `null` is unset |
| `transfer_syntaxes` | list of UID | `[]` | empty: the listener's. `null` is unset |
| `repo_type` | string or `null` | `null` | `null`: the listener's |

A destination is `{ae_title, host, port, tls, transfer_syntaxes}`: `host` and `port` required,
`tls` default `false`, `transfer_syntaxes` default `[]` (`null` is unset for both).

With no callers listed and `allow_any_caller` false, nobody is admitted.

### `dicom_scu` (env `IAMSUPERCB_DICOM_SCU_`)

| Field | Type | Default |
| --- | --- | --- |
| `ae_title` | AE title | `<APP>_SCU`, the app's name cut to 12 |
| `default_remote_host` | string, not empty | `localhost` |
| `default_remote_port` | integer 1 to 65535 | 104 |
| `default_remote_ae` | AE title | `REMOTE_SCP` |
| `timeout` | integer, at least 1 | 30 |
| `max_pdu_length` | integer, 0 or more | 16382 |
| `transfer_syntaxes` | list of UID | `[]` (`null` is unset) |
| `tls` | boolean | `false` |
| `tls_verify` | boolean | `true` |
| `tls_cafile`, `tls_certfile`, `tls_keyfile`, `tls_server_hostname` | string | `""` (`null` is unset); a key needs its certificate |

### `informatics` (env `IAMSUPERCB_INFORMATICS_`)

| Field | Type | Default | Rule |
| --- | --- | --- | --- |
| `host` | string | `localhost` | not empty |
| `port` | integer | 104 | 1 to 65535 |
| `ae_title` | AE title | `<APP>_INFO`, the app's name cut to 11 | |
| `remote_ae` | AE title | `ARCHIVE` | |
| `timeout` | integer | 30 | at least 1 |
| `move_destination` | AE title or `""` | `""` | empty: the only AE title that serves the profile |
| `issuer_of_patient_id` | string | `""` | at most 64, printable ASCII without `* ? \`; trimmed |

### `vendors`

`{"enabled": [...]}`: any of `sectra`, `philips`, `lutron`, each once; default `[]`.

### `vendor_sectra` (env `IAMSUPERCB_VENDORS_SECTRA_`)

| Field | Type | Default | Rule |
| --- | --- | --- | --- |
| `host` | string | `localhost` | not empty |
| `port` | integer | 104 | 1 to 65535 |
| `ae_title` | AE title | `<APP>_SECTRA`, the app's name cut to 9 | |
| `remote_ae` | AE title | `SECTRA` | |
| `timeout` | integer | 30 | at least 1 |
| `launch_shared_secret` | secret | `""` | base64 of 32 bytes; empty: launching is not set up |
| `launch_url` | string | `""` | absolute `http` or `https` without `?`, spaces or controls |
| `mrn_integration_id` | string | `""` | a value a launch can hold |
| `acc_no_integration_id` | string | `""` | the same |
| `max_age_seconds` | integer | 300 | 0 to 2147483647 |
| `max_skew_seconds` | integer | 60 | 0 to 2147483647 |

`move_destination` and `issuer_of_patient_id` were fields here up to 0.3.2. An empty one is
ignored; a set one is refused, naming the `informatics` document.

### `vendor_philips_hue` (env `IAMSUPERCB_VENDORS_PHILIPS_HUE_`)

| Field | Type | Default | Rule |
| --- | --- | --- | --- |
| `host` | string | `""` | letters, digits, `. _ : % -`; at most 253. Empty: not set up |
| `port` | integer | 443 | 1 to 65535 |
| `timeout` | integer | 10 | 1 to 300 |
| `application_key` | secret | `""` | given by pairing |
| `bridge_id` | string | `""` | at most 64 |
| `certificate_sha256` | string | `""` | 64 lower-case hex digits, or empty |

### `vendor_lutron_caseta` (env `IAMSUPERCB_VENDORS_LUTRON_CASETA_`)

| Field | Type | Default | Rule |
| --- | --- | --- | --- |
| `host` | string | `""` | as for Hue |
| `port` | integer | 8081 | 1 to 65535 |
| `timeout` | integer | 10 | 1 to 300 |
| `private_key` | secret | `""` | PEM, at most 8192 |
| `certificate` | string | `""` | PEM, at most 8192 |
| `hub_ca` | string | `""` | PEM, at most 8192 |

### `fastapi_keys`

Core, written by `fastapi auth keys`, under `.fastapi_keys.lock`:
`{"<key id: 16 hex>": {"public_key": "<base64 of 32 raw bytes>", "label": "<text>"}}`. Absent means
no keys. An entry whose key does not decode is ignored. A missing label shows as the key id.

### Working data

All under a scope's `ephemeral/` folder. "Ephemeral" separates it from settings; it is not
temporary.

| File | Scope | Section |
| --- | --- | --- |
| `spent_tokens.json`, `spent_tokens.lock` | core | below |
| `dicom_scp.lock`, `profiles.lock` | core | |
| `dicom/archive/` | profile | 10 |
| `notes/`, `notes_private/`, `notes_owners.json`, `notes_locks/` | core and profile | 9 |
| `informatics/worklists/`, `informatics/teaching/` | profile | 11 |

`spent_tokens.json` is one object, `{"<token id>": <until>, "ended:<sign-in id>": <until>}`, times
in seconds since the epoch. Entries past their time are dropped. Absent means none.

## 7. Web server

`serve` loads `fastapi` settings, checks the port and runs uvicorn with the app from
`create_app(settings, auth)`.

`create_app` sets:

- the title to the app's name and the version to the library's
- `max_body_size` of 512 KiB, raised only on the routes that take a note (6 MiB and 64 KiB) or a
  picture (11 MiB)
- the host check and API pages on loopback (section 4)
- the routers under `/api`, then the web UI at `/`
- a lifespan that hosts the DICOM listener beside the web app (section 10)

A request body is a `RequestBody`: unknown fields are refused, and a body with more keys than 16 or
twice the model's fields, whichever is more, is refused as one problem. Note routes check the
sign-in before they read the body.

| Failure | Status |
| --- | --- |
| no or bad access token | 401 |
| not the owner | 403 |
| body, query or path that does not validate | 422 |
| a `CoreError` no route handles | 500, without detail |
| `NoteForbiddenError`, `NoteNotFoundError` | 403, 404 |
| `NoteExistsError`, `NoteConflictError` | 409 |
| `NoteTooLargeError`, `NoteTypeError`, `NoteLockedError` | 413, 415, 423 |
| any other `NoteError` | 422 |

### Serving the web UI

The build is `spa_dist_dir`, or `react/dist` of the repository when the package runs from its
source. Without an `index.html` there, only the API is served. An unknown address without a file
suffix, outside `api`, `docs` and `redoc`, answers `index.html`.

| Header | Value |
| --- | --- |
| `Content-Security-Policy` (pages) | `default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; font-src 'self' data:; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'` |
| `X-Content-Type-Options` | `nosniff` |
| `Referrer-Policy` | `no-referrer` |
| `Cache-Control` | `no-cache` for pages; `public, max-age=31536000, immutable` under `assets/` |

## 8. HTTP API

`{p}` is a profile name: an invalid one is `422`, an unknown one `404`. Bodies and answers are
JSON unless said otherwise. A field written `x?` may be left out or be `null`. In a table, `/` is
the heading's prefix itself, without a trailing slash.

### Health, sign-in and the app (`/api/core`)

| Route | Body or query | Answer |
| --- | --- | --- |
| `GET /health` | | `{status: "ok", version, app}` |
| `GET /auth/methods` | | list of `{id, enabled, available, username?, reason?}` |
| `POST /auth/methods/os_user/token` | `{password}` (at most 1024) | TokenPair; `401` wrong, `429` too many, `503` not available here |
| `POST /auth/methods/ed25519/challenge` | `{key_id}` | `{challenge_id, nonce, issuer}` |
| `POST /auth/methods/ed25519/token` | `{challenge_id, signature}` | TokenPair; `401` |
| `GET /auth/methods/msal/login` | | `303` to Microsoft, or to `/?auth_error=failed` |
| `GET /auth/methods/msal/callback` | Microsoft's query | `303` to `/?code=`, `/?auth_error=forbidden` or `/?auth_error=failed` |
| `POST /auth/tokens/exchange` | `{code}` | TokenPair; `401` |
| `POST /auth/tokens/refresh` | `{refresh_token}` (at most 4096) | TokenPair; `401` |
| `POST /auth/tokens/logout` | `{refresh_token}` | `204`, also for a token it can't read |
| `GET /auth/principal` | | `{subject, method, display}` |
| `GET /osinfo` | | `{family, version, distro?, is_wsl2, username}`; `family` is `windows`, `macos`, `linux` or `other` |
| `GET /settings` | | `{fastapi, fastapi_auth}`, secrets redacted |
| `GET /paths` | | `{app_root, config_dir, ephemeral_dir}` |
| `GET /config`, `GET /config/{name}` | | `{names}`, or the document redacted; `404`, `422` |

TokenPair is `{access_token, refresh_token, expires_in, token_type: "bearer"}`, with `expires_in`
in seconds. A method that is switched off answers `404` on its routes.

### The DICOM listener (`/api/core/dicom/scp`, owner)

| Route | Body or query | Answer |
| --- | --- | --- |
| `GET /` | | ScpStatus |
| `GET /settings` | | `{settings, restarts_listener}` |
| `PATCH /settings` | any of `enabled`, `host`, `port`, `timeout`, `max_pdu_length`, `maximum_associations`, `transfer_syntaxes`, `repo_type`, `tls_require_client_cert`, `min_free_mb`; `null` is refused, an empty body too | as `GET /settings` |
| `GET /ae-titles` | | `{ae_titles: [...]}` |
| `POST /ae-titles` | an entry and `ae_title` | `201`, the entry |
| `GET /ae-titles/{ae_title}` | | the entry |
| `PUT /ae-titles/{ae_title}` | `{profile}` | the entry |
| `DELETE /ae-titles/{ae_title}` | | `204` |
| `POST`, `DELETE /ae-titles/{ae_title}/callers` | `{ae_title, host}`; query `caller` (repeated), `host` | the entry |
| `PUT /ae-titles/{ae_title}/allow-any-caller` | `{allow}` | the entry |
| `POST`, `DELETE /ae-titles/{ae_title}/destinations` | a destination; query `destination` (repeated) | the entry |

ScpStatus is `{state, enabled, detail?, host?, port?, tls, started_at?, active_associations,
outdated_associations, ae_titles: [{ae_title, profile, problem?, received, last_activity?}]}`, with
`state` one of `disabled`, `running`, `failed`, `no_ae_titles`. The settings answer never holds the
TLS paths, only `tls_certfile_set`, `tls_keyfile_set` and `tls_cafile_set`; the command line sets
them. A missing AE title is `404`, a clash `409` and a value that is refused `422`, here and in the
archive routes.

### Notes

The same routes under `/api/core/notes/{location}` (the location `core` or `external:<name>`) and
`/api/profiles/{p}/notes`. `GET /api/core/notes` lists
`{locations: [{id, writeable, has_visibility}]}`.

| Route | Body or query | Answer |
| --- | --- | --- |
| `GET /files` | | `{notes: [NoteInfo], truncated, writeable, has_visibility}` |
| `GET /note` | `path`, `visibility?` | Note |
| `POST /note` | `{path, content = "", visibility?}` | `201`, Note |
| `PUT /note` | `path`, `visibility?`; `{content, revision}` | Note |
| `DELETE /note` | `path`, `visibility?` | `204` |
| `POST /visibility` | `{path, visibility}` | Note |
| `POST /checkout`, `POST /checkin` | `{path, visibility?}` | Note |
| `GET /image` | `path`, `visibility?` | the picture, `private, no-store` |
| `POST /image` | `path`, `name`, `visibility?`; the picture as the body | `201`, `{link, path}` |

Note is `{path, visibility?, content, revision, modified, lock?}`; NoteInfo replaces `content` and
`revision` with `size`. `lock` is `{user, expires, mine}`. Times are seconds since the epoch.

### Profiles (`/api/profiles`)

| Route | Who | Answer |
| --- | --- | --- |
| `GET /` | signed in | `{names}` |
| `GET /{p}/paths` | owner | `{config_dir, ephemeral_dir}` |
| `GET /{p}/config`, `/{p}/config/{name}` | owner | as for the core |

### Informatics (`/api/profiles/{p}/informatics`)

| Route | Who | Body | Answer |
| --- | --- | --- | --- |
| `GET /settings` | signed in | | `{host, port, ae_title, remote_ae, timeout, move_destination, issuer_of_patient_id}` |
| `GET /status` | signed in | | `{reachable, status_code?, detail}` |
| `POST /studies/search` | owner | `{patient_id, patient_name, accession_number, study_date, modality}`, each default `""` | `{studies, more, unreadable}` |
| `POST /studies/retrieve` | owner | `{study_uid}` | `{destination, sent, failed, warning, problem}`; `409`, `502` |
| `GET`, `POST /worklists` | signed in | `{name}` | list of Worklist; `201` |
| `DELETE /worklists/{worklist_id}` | signed in | | `204` |
| `POST /worklists/{worklist_id}/studies` | signed in | `{patient_id?, mrn_integration_id?, accession_number?, acc_no_integration_id?, user_id?}` | `201`, the entry; `403`, `404`, `409`, `422` |
| `DELETE /worklists/{worklist_id}/studies/{study_id}` | signed in | | `204` |
| `GET /teaching` | signed in | | `{files, unreadable}` |
| `GET /teaching/options` | signed in | | `{modality, body_region, subspecialty, difficulty, confirmed_by}` |
| `POST /teaching` | signed in | `{name}` | `201`, a file |
| `DELETE /teaching/{file_id}` | author or server account | | `204`, `403` |
| `POST`, `PUT`, `DELETE /teaching/{file_id}/cases[/{case_id}]` | author | a case | `201`, `200`, `204` |

Worklist and teaching routes answer `403`, `404`, `409` or `422` for what they refuse, and `500`
when a file of theirs can't be used. A study found is `{study_uid, patient_id, issuer_of_patient_id, patient_name, accession_number,
study_date, study_time, description, modalities, instances?}`.

### Home Automation (`/api/profiles/{p}/home`, signed in)

| Route | Body | Answer |
| --- | --- | --- |
| `GET /` | | `{hubs: [HubView]}` |
| `GET /{vendor}` | | HubView |
| `PUT /{vendor}/rooms/{room_id}`, `PUT /{vendor}/lights/{light_id}` | `{on?, brightness?}` (1 to 100), at least one | `204` |
| `POST /{vendor}/scenes/{scene_id}/recall` | | `204` |
| `PUT /{vendor}/fans/{fan_id}` | `{speed}`: `off`, `low`, `medium`, `medium-high`, `high` | `204` |
| `PUT /{vendor}/shades/{shade_id}` | `{position}` 0 (closed) to 100 | `204` |
| `POST /{vendor}/shades/{shade_id}/stop` | | `204` |

HubView is `{vendor, name, problem?, rooms, other_lights, scenes, other_fans, other_shades}`. A
room is `{id, name, on, brightness?, lights, scenes, fans, shades}`; a light
`{id, name, on, brightness?}`; a fan `{id, name, speed?}`; a shade `{id, name, position?}`; a
scene `{id, name}`. A `null` brightness, speed or position means the hub did not say or the device
has none. Errors: `404` unknown hub or thing, `409` not set up, `422` a change the thing can't
make, `502` the hub would not or could not.

### Vendors (`/api/profiles/{p}/vendors`)

| Route | Who | Answer |
| --- | --- | --- |
| `GET /` | signed in | `{enabled, owner}` |
| `GET /{vendor path}/settings` | signed in | the connection, without secrets |
| `GET /{vendor path}/status` | signed in | `{vendor, reachable, status_code?, detail}` |
| `POST /sectra/launch` | signed in | `{url}`; `403`, `422` |
| `POST /sectra/validate` | signed in | `{valid, checks, parameters?, sealed_at?, utc_kind?}` |
| `GET /sectra/unseal` | anyone | `{parameters, sealed_at, utc_kind}` |

The vendor paths are `sectra`, `philips/hue` and `lutron/caseta`. A vendor a profile has not
switched on is `404`. Connections: Sectra `{vendor, host, port, ae_title, remote_ae, timeout}`, Hue
`{vendor, host, port, timeout, bridge_id, paired}`, Caséta
`{vendor, host, port, timeout, paired}`.

### A profile's DICOM archive (`/api/profiles/{p}/dicom/archive`, owner)

| Route | Body or query | Answer |
| --- | --- | --- |
| `POST /studies/search` | `{sort = "study_date", descending = true, page = 1, size = 25, patient_name, patient_id, accession_number, modality, date}` | `{studies, total, page, all, left_out}` |
| `GET /studies/{study_uid}` | `sort` (`number`, `modality`, `description`, `instances`), `descending`, `page`, `size` | `{study, series, total, page}` |
| `GET /studies/{study_uid}/series/{series_uid}` | `sort` (`number`, `instance_uid`), the same | `{study, series, instances, total, page}` |
| `DELETE` a study, series or `/instances/{instance_uid}` | | `{removed, failed}` |
| `GET .../zip` of a study or series | | a zip, streamed |
| `GET /instances/{instance_uid}` | | `{frames}` |
| `GET /instances/{instance_uid}/tags` | `sort` (`tag`, `name`, `vr`, `value`), `descending`, `page`, `size` | `{lines, total, page}` |
| `GET /instances/{instance_uid}/image` | `frame = 0` | a PNG |
| `GET /instances/{instance_uid}/file` | | the file, streamed |
| `POST /transfer` | `{destination, study_uid, series_uid?, move = false, overwrite = false}` | `{copied, skipped, failed, removed}`; `404` if nothing matches |

`size` is at most 200 and `sort` also takes `patient_name`, `patient_id`, `accession_number`,
`study_date`, `description`, `modalities`, `series` and `instances` for studies. A study row is
`{study_uid, patient_name, patient_id, accession_number, study_date, description, modalities,
series, instances}`, a series row `{series_uid, number, modality, description, instances}`, an
instance row `{instance_uid, number}` and a tag line `{depth, tag, name, vr, value}`.

## 9. Notes

Notes are `.md` and `.txt` files. The files are the notes: nothing is indexed or wrapped, so any
editor can read them.

### Locations

| Id | Folder | Private and shared |
| --- | --- | --- |
| `core` | `core/ephemeral/notes` | in `multitude` |
| `profile:<name>` | `profiles/<name>/ephemeral/notes` | in `multitude` |
| `external:<name>` | a folder registered in the `notes` document | no |

An external folder must exist and may neither hold nor be inside the `iamsupercb` data folder. It is
read-only unless registered as writeable, its files keep their permissions, and in a shared app only
the owner may open it.

In `multitude` a user's private notes are in `notes_private/<user key>/`, where the key is the
subject, reduced to letters and digits and cut to 40, then `-` and 12 hex digits of its SHA-256.

### Rules

- A path is relative, `/`-separated, at most 1024 characters, each part at most 255 bytes, not
  starting with a dot, not ending with a dot or a space, without `< > : " \ | ? *` or control
  characters, and not a device name. A link may not lead out of the location.
- A note is at most 1 MiB of UTF-8. A list holds at most 2000 and says when it stopped.
- A note is changed, deleted, moved between private and shared or given a picture only by whoever
  has it checked out, for `checkout_hours`.
- Saving names the `revision` (SHA-256 of the content) it started from; another one is a conflict.
- In a shared app only a shared note's creator may delete it or take it back to private. One with
  no record is anyone's.
- A note's pictures are in `<file name>.assets/` beside it: `.png`, `.jpg`, `.jpeg`, `.gif`,
  `.webp`, at most 10 MiB, and beginning as that kind of picture does. A second `a.png` becomes
  `a-2.png`.
- The command line acts as `os:<its account>`, the same person as signing in with the password, and
  can force a check-in with `--force`.

### Files

| File | Content |
| --- | --- |
| `notes_owners.json` (shared apps) | `{"<path of the real file under the shared folder>": "<creator's subject>"}`. Absent: no records. Unreadable: refused |
| `notes_locks/<sha256 of the real path>.json` | `{"subject", "name", "expires"}`. Absent, unreadable or past `expires`: not checked out |
| `notes_locks/.lock` | taking turns |

External folders' check-outs are kept in the core's `notes_locks`.

### Export

`notes export` draws each fenced `mermaid` block of a note with the installed `mmdc`, as `svg` or
`png`, giving each 180 seconds.

## 10. DICOM

`iamsupercb.dicom` is the listener (SCP), the client (SCU), the archive, conversion between
transfer syntaxes and drawing. pydicom and pynetdicom are loaded when first used. The drawing and
conversion libraries are the optional `imaging` extra.

### Listener

One listener serves all of an app's AE titles. A called AE title chooses a profile's archive, who
may call, where `C-MOVE` may send, and optionally other transfer syntaxes and a layout.

| Request | Answered by |
| --- | --- |
| `C-ECHO` | success |
| `C-STORE` | writes into the profile's archive |
| `C-FIND`, `C-GET`, `C-MOVE` | Patient Root and Study Root, from the archive |

Admission, checked when an association is asked for, with the code it is refused with:

| Case | Diagnostic |
| --- | --- |
| unknown called AE title | `0x07`, called AE title unknown |
| caller not listed (AE title, and address where given) | `0x03`, calling AE title unknown |
| the entry's profile is gone, or the check fails | `0x01`, no reason |
| `maximum_associations` are open | transient, `0x02`, local limit exceeded |

Connections that have not asked for an association are limited to 32 from one address and 128 in
all, each raised to `maximum_associations` if that is more; one past either closes the one that has
waited longest. Deflated transfer syntaxes are never accepted, because inflating them is unbounded.

`C-STORE` statuses: `0x0000` stored; `0xA700` too little free disk space (`min_free_mb`);
`0xC210` not stored. A stored file is the bytes that were received, under a header built for it;
its SOP Class must be the negotiated one.

`C-FIND` statuses: `0xFF00` for each match, `0xFE00` cancelled, `0xA900` a query it can't use,
`0xC000` anything else. A `C-GET` or `C-MOVE` must name what it wants exactly: the unique key of its
level, without wildcards. `C-MOVE` to a destination the entry does not list ends `0xA801`. A move
is made under the called AE title, over TLS if the destination says so, and never without it then.

`ScpService` runs the listener beside the web app and reads `dicom_scp` again every 3 seconds.
Changes to `host`, `port`, `timeout`, `tls_require_client_cert` or a TLS file (its path, time, size
or inode) restart it; other changes apply to new associations, and `outdated_associations` counts
those still served the old way. `dicom scp serve` runs one without the web app.

### Client

`dicom scu echo`, `store`, `find`, `get` and `move` use the profile's `dicom_scu`, overridden by
`--host`, `--port`, `--remote-ae-title` and `--local-ae-title`. TLS is 1.2 or newer and encrypted
keys are refused without prompting. A store answered with a warning (`0xBxxx`) counts as stored.
`C-FIND` declares `ISO_IR 100` or `192`.

### Archive

`<profile>/ephemeral/dicom/archive/`, one for each profile.

| File | Content |
| --- | --- |
| `<study>/<series>/<instance>.dcm` | the `hierarchical` layout. There is no patient level |
| `<instance>.dcm` | the `filesystem` layout |
| `.iamsupercb-repo.json` | `{"type": "hierarchical"}` or `"filesystem"`. Written when the archive is first opened, and then wins over settings. Absent: told from the contents, else what is asked for |
| `.iamsupercb-index.sqlite` | what the browser lists: version 3, tables `folders(path, mtime)` and `files(folder, name, mtime, size, inode, readable, ...)` with PatientID, PatientName, StudyInstanceUID, SeriesInstanceUID, SOPInstanceUID, Modality, StudyDate, AccessionNumber, StudyDescription, SeriesDescription, SeriesNumber and InstanceNumber. A cache: rebuilt from the files |
| `.lock` | taking turns |

A UID is digits separated by single dots, at most 64 characters. Study and series folders that are
links are not entered or written to. A folder changed less than 2 seconds ago is read again.
Deleting, copying and moving many instances look through the archive once. Copy and move between
profiles answer `copied`, `skipped` (already there, without `overwrite`), `failed` and `removed`;
a move removes only what has not changed since it was copied.

### Conversion and drawing

`transcode` converts without loss, from any syntax this install can decode to Explicit or Implicit
VR Little Endian, RLE, JPEG-LS Lossless or JPEG 2000 Lossless, and checks that what it encoded
decodes to the same pixels. An instance is sent in its own syntax when the peer accepts that. Drawing a frame
to PNG reads the header and that frame only when the file's layout allows, and refuses more than
40,000,000 values.

## 11. Informatics

A profile's work about studies. Nothing of it belongs to a vendor.

### Archive search and retrieval

The archive is the one in `informatics`. A search is a Study Root `C-FIND` with at least one of
patient ID (64), patient name (64), accession number (16), modality (16) and study date
(`YYYYMMDD` or a range), in plain ASCII. It keeps the newest 1000 matches (`more` says there were
others) and leaves out what it can't read (`unreadable`).

A retrieval is a `C-MOVE` to this server. The destination is `move_destination`, or the only AE
title that serves the profile; none, several with none named, or one that admits no caller is a
conflict (`409`). The web route also answers `409` unless the listener is running. An archive that
fails is `502`, and one that sends only part is answered with `problem`.

### Worklists

Each user has their own, in `informatics/worklists/<sha256 of the subject>.json`:

```json
{"owner": "os:name", "worklists": [{"id": "<32 hex>", "name": "...", "studies": [
  {"id": "<32 hex>", "patient_id": null, "mrn_integration_id": null,
   "accession_number": "...", "acc_no_integration_id": null, "user_id": null}]}]}
```

`name` is 1 to 100 characters and unique for its owner whatever the case. A study needs a
`patient_id` or an `accession_number`; every value must be one a launch can hold. A `null`
integration id or `user_id` is filled at launch, from the settings and the sign-in. At most 100
worklists of 1000 studies each. No file means no worklists.

### Teaching files

One file each, `informatics/teaching/<32 hex>.json`, shared by the profile's users:

| Field | Type |
| --- | --- |
| `id`, `name` | string |
| `owner` | the author's subject |
| `author` | the name to show |
| `created` | date and time |
| `cases` | list, default `[]` |

A case:

| Field | Type, default `null` unless said | Limit or values |
| --- | --- | --- |
| `id`, `created`, `updated` | set by the server | |
| `title` | string, required | 200 |
| `diagnosis` | string | 200 |
| `modality` | string | CT, MR, US, XR, MG, NM, PT, RF, XA, Other |
| `body_region` | string | Head, Neck, Spine, Chest, Heart, Breast, Abdomen, Pelvis, Upper limb, Lower limb, Whole body, Other |
| `subspecialty` | string | Neuro, Head and neck, Thoracic, Cardiac, Breast, Abdominal, Genitourinary, Musculoskeletal, Paediatric, Nuclear medicine, Interventional, Emergency, Other |
| `difficulty` | string | Basic, Intermediate, Advanced |
| `tags` | list, default `[]` | 20 of 50, no commas |
| `clinical_history`, `findings`, `differential`, `teaching_points`, `references` | string | 4000 |
| `confirmed_by` | string | Pathology, Surgery, Follow-up, Imaging only, Unconfirmed |
| `patient_id`, `mrn_integration_id`, `accession_number`, `acc_no_integration_id` | string | as a launch holds |

At most 100 files of 500 cases. Only the author changes a file; the server's account may also
delete one. A file that can't be read is counted in `unreadable` and left alone. The web app exports
Markdown, PDF and JSON, in the browser.

Files that versions up to 0.3.2 kept under `ephemeral/sectra/` are moved to
`ephemeral/informatics/` when first used. `.mutex` files are for taking turns.

## 12. Vendors

A vendor is a company whose systems a profile connects to. `vendors.enabled` switches it on for a
profile; a vendor that is not on has no routes (`404`). `vendors/registry.py` maps `sectra`,
`philips` and `lutron` to their settings models.

### Sectra

Two things: a `C-ECHO` to its DICOM service, and Uniview URL launches.

A launch URL is `<launch_url>?sharedSecretEncryptedUrlQuery=<value>`. The web's `fallback_url`
is used only when `launch_url` is blank.

The sealed text is `name=value` pairs joined by `&`, in this order, UTF-8 and not escaped:
`pat_id` and `mrn_integration_id` (when there is a patient), `acc_no` and `acc_no_integration_id`
(when there is an accession), `user_id`, and `time` in whole Unix seconds. A launch needs `user_id`
and a patient or an accession. A blank integration id is filled from the settings; an identifier
still without one is refused. A value is trimmed, at most 200 characters, without `& = # %`,
whitespace, control characters or half a surrogate pair.

Sealing encrypts and then signs. With `K` the 32 bytes of the shared secret and `N` 12 random
bytes:

| Step | Value |
| --- | --- |
| cipher key | HKDF-SHA256 of `K`, no salt, info `sectra/encryptedonetimesignature/cipherkey` then `N`, 32 bytes |
| signature key | the same with info `sectra/encryptedonetimesignature/signaturekey` then `N` |
| `encrypted` | the byte `0x02`, a second random 12-byte nonce, the 16-byte tag, the ciphertext (AES-256-GCM, no additional data) |
| `packed` | 8 bytes of .NET ticks, little endian, with the UTC kind bit `0x4000000000000000`; 32 random bytes; `encrypted` |
| `signed` | HMAC-SHA256 of `packed` under the signature key, then `packed` |
| value | standard base64 of `N` then `signed`, form URL-encoded |

Ticks are `621355968000000000` plus ten thousand for each millisecond since the Unix epoch.

Opening a value (`unseal`) stops at the first failing stage: `input`, `encoding`, `length`,
`signature`, `expired`, `version`, `decrypt`, `text`. It is refused when older than
`max_age_seconds` or further ahead than `max_skew_seconds`; these do not change what Sectra accepts.
The signature is checked first, then the age, and only then is anything decrypted. The value is
found by its parameter name, since a launch address keeps its query inside the `#` fragment.
Validating runs the checks `input`, `encoding`, `length`, `signature`, `age`, `version`,
`decrypt`, `text`, `format`, `user_id`, `time` and `identifiers`, each `pass`, `fail` or
`skipped`.

`GET .../unseal` needs no sign-in, since only a holder of the secret could have made the value. A
`+` that arrived as a space is put back. A bad profile name, a missing profile and Sectra switched
off are all the same `404`.

The PACS user of a launch:

| Signed in by | Their own PACS user |
| --- | --- |
| password | the account name |
| key | the key's label, if it has one |
| Microsoft | the allowed-list entry, if it is a user principal name |

The owner may name any user (`422` if none is named and they have none). Anyone else may only be
their own (`403`).

### Philips Hue

A Hue Bridge on the local network, over its CLIP v2 API at `/clip/v2/resource`, with the header
`hue-application-key`. Pairing posts `{"devicetype": "<app>#iamsupercb"}` to `/api` every 2 seconds
for up to 30 while the button is not pressed (error type 101), and saves the key, the bridge's id
and the SHA-256 of its certificate.

The bridge's certificate is not checked against an authority: its fingerprint is compared with the
saved one before anything is sent. A reply is at most 4 MiB. A busy bridge (`429`, `503`) is asked
up to 4 times, 0.25 seconds apart.

### Lutron Caséta

A Caséta Smart Hub over LEAP: lines of JSON with a `ClientTag`, over TLS with a client certificate,
the hub checked against its own authority (`hub_ca`) and not by name. Pairing uses
`pylutron-caseta` and gives the key, the certificate and the authority. It reads `/area`, `/device`
and `/virtualbutton` and zone statuses, and commands with `GoToLevel`, `GoToFanSpeed`, `Stop` and
`PressAndRelease`. A reply is at most 4 MiB. A dimmer, switch, outlet, fan or shade is told from the device type.

A look at a hub is shared for 2 seconds and dropped by any command. A request makes at most three
timeouts' worth of waiting.

## 13. Home Automation

`home` gives every hub one shape (`home/model.py`): rooms of lights, fans, shades and scenes, and
what belongs to no room. `home/hubs.py` is the only place that knows the vendors: `philips` and
`lutron` are the home vendors, and a profile's hubs are those it has switched on.

| | Hue | Caséta |
| --- | --- | --- |
| rooms, lights, scenes | yes | yes (scenes are virtual buttons) |
| brightness | yes | dimmers |
| fans, shades | no | yes |

Each hub is asked in turns (section 5). A hub that can't be asked says why in its `problem`, and
the others are still answered. Nothing of a hub is stored.

A change of a room or a light needs `on` or `brightness`; a brightness switches on, and off with a
brightness is refused.

Errors map to statuses: `UnknownTargetError` 404, `NotSetUpError` 409, `UnusableChangeError` and a
bad settings document 422, any other `HomeError` 502. The log names who changed which id, never a
room's or light's name.

## 14. Web UI

Vite, React 19 and TypeScript, built into `react/dist`. It is one app for both servers.

### Pages and addresses

The page is named after `#`, as `#/<section>/<page>/<sub>?<params>`. Anything unknown is
`#/core/health`.

| Section | Pages (sub-pages) |
| --- | --- |
| `core` | `health`, `settings`, `os`, `paths`, `config`, `notes`, `dicom` (`scp`, `archives`), `informatics` (`worklists`, `teaching`, `studies`), `home` (`hue`, `caseta`) |
| `profile` | `paths`, `config`, `notes` |
| `vendors` (while one is on) | `lutron`, `philips`, `sectra` (`launch`, `validate`) |

Someone who is not the owner is not offered `studies` or the owner's pages, and the server refuses
them anyway.

### How it talks to the server

- Every endpoint it calls is listed in `src/contract.json`; a Python test checks that the server
  has each.
- `api.ts` sends the bearer token. On `401` it renews once, shared by the calls that are waiting,
  and repeats the call.
- A sync check compares the contract with `/openapi.json`, and the page's assets with the server's,
  every 60 seconds while the tab is visible, and says when the tab has fallen behind.
- A sign-in that comes back with `?code=` is exchanged; `?auth_error=forbidden` or `failed` is
  shown.

### What the browser keeps

| Key | Store | Content |
| --- | --- | --- |
| `iamsupercb.session` | `sessionStorage` | the tokens |
| `iamsupercb.draft:...` | `sessionStorage` | note text typed and not saved |
| `iamsupercb.profile` | `localStorage` | the chosen profile |
| `iamsupercb.theme` | `localStorage` | `light`, `dark` or `system`; dark by default |
| `iamsupercb.editor` | `localStorage` | `rich` or `plain` |

A teaching case being written holds identifiers and is kept in memory only. Leaving with drafts
asks first, as does signing out, which discards them. A Sectra viewer is opened in the window named
`iamsupercb-sectra-viewer`, so that it is reused.

### Parts

- **Notes:** a plain editor with preview, and a Rich editor (Milkdown Crepe) that keeps the exact
  text of what is not changed. Mermaid diagrams are drawn with `securityLevel: 'strict'` and
  without HTML labels. Pictures from other sites are not fetched.
- **DICOM:** the listener's settings and AE titles; the archive, drilled down from studies to
  series to instances, sorted and paged by the server (25, 50 or 100 rows).
- **Informatics:** worklists, teaching files with exports to Markdown, PDF (`pdfmake`, loaded on
  demand, with URL access denied) and JSON, all without identifiers, and Find studies with Echo.
- **Home Automation:** an overview and a page for each system. Changes for one hub are sent in
  turn, the latest winning over one still waiting, and shown before the answer; the hubs are read
  again every 5 seconds.
- **Vendors:** what each is set to and whether it answers; Sectra also launches and validates.

The development server proxies `/api` and `/openapi.json` to port 8000, or 8001 with
`npm run dev:multitude`. The build writes `THIRD-PARTY-LICENSES.md` and includes
`THIRD-PARTY-FONTS.txt` and `LICENSE.txt` from `public/`.

## 15. Workbench

A VS Code extension (`publisher` `iamsupercb`, `vscode` `^1.146.0`). It activates where the
workspace holds `fortress.code-workspace`, does not run in an untrusted window, and shows one
webview view.

```
src/core/     no vscode import: overview, server probe, actions, processes, messages, render, theme
src/vscode/   the editor: panel, workbench, processes, tasks, open, theme, visibility
```

| Tab | Content |
| --- | --- |
| Solitude, Multitude | web server start, stop, restart, open, API docs, log; listener state and AE titles; config folders and documents |
| Dev | each project's checks, dev servers and watch builds, terminals, Setup |
| Settings | copy the workspace's colour theme to the user's settings |

- It learns what an app holds from `uv run --no-sync <app> overview`, and never signs in.
- It tells what is on a port by asking `GET /api/core/health`, comparing the certificate when the
  server uses TLS. It asks every 5 seconds while the view is visible, and reads the overview again
  every sixth time. The listener's port is only connected to and closed.
- It runs `uv run --no-sync <app> serve` in a process group of its own, and stops only what it
  started: `SIGTERM`, then `SIGKILL` after 5 seconds, or after 2 as the window closes.
- The webview's policy is `default-src 'none'` with a nonce for its one style and one script. Every
  message from it is checked against a fixed list; no command text comes from the page.
- Nothing is installed except by Setup, after a dialog. Checks run only through `uv run --no-sync`,
  `uv lock --check`, `npm test` and `npm run`.

The `overview` JSON it reads:

```
{app, server: {host, port, tls_certfile, error: null} | {error},
 dicom_scp: {enabled, host, port, tls, ae_titles: [{ae_title, profile}], error: null} | {error},
 core: {config_dir, ephemeral_dir, documents: [{name, file}]},
 profiles: [{name, config_dir, ephemeral_dir, documents}]}
```

## 16. Browser extension

`chromium/` is a Manifest V3 extension with one popup that shows `iamsupercb`. It asks for no
permissions, has no background script and does not talk to the apps.

## 17. Tooling, versions and releases

| Project | Tooling |
| --- | --- |
| `python/` | `uv`, hatchling, `pytest` with branch coverage, `ruff` (lines of 100) |
| `react/`, `chromium/`, `workbench/` | Node 22.18 or newer, Vite, `node --test` on the `.ts` files, `tsc` |

`.dotfiles/install-ubuntu.sh` installs git, curl, uv, Python and Node where missing, then each
project's dependencies; `--check` changes nothing and `--no-project` stops after the tools.

One version number is written in twelve files, listed in `.claude/scripts/bump-version.sh`.
`python/tests/test_versions.py` fails when they differ.

Three branches: `funday` for work (each commit bumps the patch), `evolution` for releases (one
commit for each minor version, tagged `v<x.y.0>`), `main` for closed generations (one commit each).
The skills in `.claude/skills/` drive the steps and never push. Their scripts: `release.sh`
(squash, backup, reset, check of the remote), `docs-stale.sh` (the generated documents' stamp),
`scan-secrets.sh` and `reset-check.sh`.

The two generated documents carry `Generated from commit <hash> on <date>.`; after that commit only
`docs/**` and the project's version in the version files may change before a release.

## 18. Deployment

There is one shape: a process on a Linux machine, run from the repository by `uv`.

```mermaid
flowchart TB
    subgraph host [One Linux machine or WSL]
        subgraph proc [solitude serve, one process]
            api[API on 127.0.0.1 port 8000]
            ui[react/dist at /]
            listener[DICOM listener on 127.0.0.1 port 11112, off until enabled]
        end
        data[(data folder, owner only)]
        api --> data
        listener --> data
    end
    browser[Browser on the same machine] --> api
    remote[Other machines] -.->|only after host is changed, with TLS| api
    pacs[PACS] -.-> listener
```

To serve other machines, set `fastapi.host` and a certificate (`tls_certfile`, `tls_keyfile`), and
`dicom_scp.host` and its TLS files. Listening beyond loopback without TLS is warned about for the
listener. Behind a proxy on the same machine, `X-Forwarded-For` names the client by which password
attempts are counted. Sign-in attempts, challenges and one-time codes are in the process's memory.

`docker/` holds a README only: there are no images, and there is no CI configuration.

## 19. Key flows

### Password sign-in and renewal

```mermaid
sequenceDiagram
    participant B as Browser
    participant S as Server
    participant P as PAM
    participant D as spent_tokens.json
    B->>S: POST /api/core/auth/methods/os_user/token with password
    S->>S: count the attempt, or answer 429
    S->>P: check the server account's password
    P-->>S: accepted
    S-->>B: access token and refresh token
    B->>S: GET /api/... with the access token
    S-->>B: 401 once it has expired
    B->>S: POST /api/core/auth/tokens/refresh
    S->>S: would this holder still be let in?
    S->>D: record the refresh token as used
    S-->>B: a new pair
    B->>S: the first call again
    B->>S: POST /api/core/auth/tokens/logout
    S->>D: record the sign-in as ended
```

### Microsoft sign-in

```mermaid
sequenceDiagram
    participant B as Browser
    participant S as Server
    participant M as Microsoft
    B->>S: GET /api/core/auth/methods/msal/login
    S-->>B: 303 to Microsoft, with the flow cookie
    B->>M: sign in
    M-->>B: redirect to the callback with code and state
    B->>S: GET /api/core/auth/methods/msal/callback
    S->>M: trade the code for the identity
    M-->>S: ID token claims
    S->>S: right directory and on the allowed list?
    S-->>B: 303 to /?code=..., with the code cookie
    B->>S: POST /api/core/auth/tokens/exchange
    S-->>B: access token and refresh token
```

### An association with the listener

```mermaid
sequenceDiagram
    participant C as Calling system
    participant L as Listener
    participant A as Profile archive
    participant D as Move destination
    C->>L: associate, calling a called AE title
    alt not admitted
        L-->>C: rejected, 0x07 or 0x03
    else admitted
        L-->>C: accepted
        C->>L: C-STORE an instance
        L->>A: write the received bytes
        L-->>C: 0x0000, 0xA700 or 0xC210
        C->>L: C-FIND
        L->>A: read headers
        L-->>C: 0xFF00 for each match, then success
        C->>L: C-MOVE naming a destination
        L->>D: associate under the called AE title
        L->>D: C-STORE each instance
        L-->>C: counts of completed and failed
    end
```

### Finding and retrieving a study

```mermaid
sequenceDiagram
    participant U as Web UI
    participant S as Server
    participant P as PACS
    participant L as This listener
    U->>S: POST .../informatics/studies/search
    S->>P: C-FIND at study level
    P-->>S: matches
    S-->>U: studies, newest first
    U->>S: POST .../informatics/studies/retrieve
    S->>S: listener running and an AE title to send to? else 409
    S->>P: C-MOVE to that AE title
    P->>L: C-STORE each instance
    L->>L: write into the profile's archive
    P-->>S: final status and counts
    S-->>U: sent, failed, warning and problem
```

### A Sectra launch

```mermaid
sequenceDiagram
    participant U as Web UI
    participant S as Server
    participant V as Sectra viewer
    participant O as Anyone with the URL
    U->>S: POST .../vendors/sectra/launch
    S->>S: which PACS user may this caller be?
    S->>S: seal the identifiers with the shared secret
    S-->>U: url
    U->>V: open the url in the viewer window
    O->>S: GET .../vendors/sectra/unseal with the sealed value
    S->>S: signature, age and decryption
    S-->>O: parameters, or 422 naming the stage
```

### Switching a Caséta light

```mermaid
sequenceDiagram
    participant U as Web UI
    participant S as Server
    participant H as Smart Hub
    U->>S: PUT .../home/lutron/lights/{id}
    S->>S: wait for the hub's turn
    S->>H: TLS with the client certificate
    S->>H: read the devices, then GoToLevel
    H-->>S: answer with the ClientTag
    S->>S: drop the shared look
    S-->>U: 204
    U->>S: GET .../home/lutron
    S->>H: read areas, devices and zones
    S-->>U: HubView
```

### Changing a note

```mermaid
sequenceDiagram
    participant U as Web UI
    participant S as Server
    participant F as Notes folder
    U->>S: GET note
    S-->>U: content and revision
    U->>S: POST checkout
    S->>F: write the check-out record
    U->>S: PUT note with content and revision
    S->>F: held by this user and revision unchanged? else 423 or 409
    S->>F: replace the file
    S-->>U: the note with its new revision
    U->>S: POST checkin
    S->>F: remove the record
```

## 20. Command line

`solitude` and `multitude` have the same commands. `--profile`/`-p` (or `IAMSUPERCB_PROFILE`) picks
the profile. `status`, `serve`, `overview`, `fastapi`, `core`, `notes` and `dicom` don't need it to
exist; the `dicom` commands that use a profile check for it themselves.

```
<app> [--profile NAME]
  status                                the system and the account
  paths                                 where the data is
  overview                              what the app holds, as JSON
  serve                                 the web server
  fastapi settings                      the server's settings
  fastapi auth settings                 the sign-in settings
  fastapi auth keys generate --out FILE [--label L]
                    keys add FILE [--label L] | list | remove KEY_ID
  core config list | show NAME | set NAME (--json TEXT | --json-file FILE)
  config      list | show NAME | set NAME (--json TEXT | --json-file FILE)
  profile list | current | create NAME | clone SOURCE NEW | delete NAME [--yes] | reset NAME [--yes]
  notes list
        show | edit | write | checkout | checkin | visibility | delete | export | image
        locations list | add NAME FOLDER [--writeable] | remove NAME
  dicom syntaxes
  dicom render FILE [--out] [--frame] [--center] [--width]
  dicom archive copy SOURCE DEST [filters] [--dry-run] [--overwrite]
                move SOURCE DEST [filters] [--dry-run] [--overwrite] [--yes]
  dicom scp serve | enable | disable
            settings [set --host --port --timeout --max-pdu-length --maximum-associations
                          --transfer-syntax --repo-type --tls-certfile --tls-keyfile --tls-cafile
                          --tls-require-client-cert/--no-tls-require-client-cert --min-free-mb]
            ae list | add AE_TITLE [PROFILE] | remove AE_TITLE
            ae callers list | add | remove AE_TITLE [CALLERS...] [--host] [--allow-any]
            ae destinations list AE_TITLE | add AE_TITLE DEST HOST PORT [--tls] | remove AE_TITLE DEST...
  dicom scu echo | store PATHS... | find [filters] | get [filters] | move --destination AE [filters]
  informatics settings | status | find | retrieve --study-instance-uid UID
  home show
       set [--room] [--light] [--on/--off] [--brightness] [--vendor]
       scene NAME | fan NAME SPEED | shade NAME TO          [--room] [--vendor]
  vendors sectra settings | status | unseal QUERY [--max-age] [--any-age]
          sectra launch --user-id U [--patient-id] [--accession] [--mrn-integration-id]
                                    [--acc-no-integration-id]
          philips hue settings | status | pair [--host] [--port] [--wait]
          lutron caseta settings | status | pair [--host] | devices [--raw]
```

The note commands take `--location` (default `core`) and, where notes are private or shared,
`--visibility`. The archive and SCU filters are `--patient-id`, `--patient-name`,
`--study-instance-uid`, `--series-instance-uid`, `--sop-instance-uid`, `--modality` and
`--study-date`. A failure prints one line to stderr and exits 1.

## 21. Testing

| Where | What |
| --- | --- |
| `python/tests/` | the library, the CLI and the API; real loopback DICOM associations; stand-ins for an archive, a Hue Bridge and a Caséta hub; a live server |
| `python/tests/api/test_contract.py` | the server has every endpoint the web UI calls |
| `python/tests/api/test_read_routes.py` | which routes are the owner's |
| `python/tests/test_versions.py`, `test_licenses.py`, `test_release_scripts.py` | versions, licence copies, the release scripts and parts of the skills |
| `react/src/**/*.test.ts` | logic in `.ts` files; some pages against a made-up server (`served.ts`, `dom.ts`) |
| `workbench/src/**/*.test.ts` | the core, and the editor layer against a stand-in for `vscode` |
| `chromium/src/*.test.ts` | the manifest |

A test fails when a thread ends with an unhandled exception. There is no end-to-end test in a real
browser.

## 22. Known gaps

- The browser extension is a skeleton, and `docker/` is empty.
- No CI: checks run from the commit and release skills, or the Workbench.
- The installer is for Ubuntu and Debian only.
- Password sign-in works on Linux only.
- Logout does not take back access tokens already given; they last at most 30 minutes by default.
- DICOM has no users, so in `multitude` the archive, the listener and study search are the owner's
  alone.
- A browser download of a study is held in memory before it is saved.
- No real fan or shade has been tried with the Caséta support.
- The PDF export's licence list names `pdfmake` but not the libraries packed inside its file.
