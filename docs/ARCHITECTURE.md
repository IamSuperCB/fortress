# Architecture

Generated from commit cf1bd80 on 2026-12-27.

This repository holds two local applications that share one Python library, a web interface for
them, a browser extension skeleton, a VS Code extension that runs them during development, and the
tooling that releases all of it. Everything runs on one Linux machine (Ubuntu or Debian, WSL2
included). Nothing is hosted.

Contents: [1 Component map](#1-component-map) · [2 The two apps](#2-the-two-apps) ·
[3 Data folder](#3-data-folder) · [4 Settings documents](#4-settings-documents) ·
[5 Other files](#5-other-files-the-code-writes) · [6 Security model](#6-security-model) ·
[7 Library core](#7-library-core) · [8 Web server and API](#8-web-server-and-api) ·
[9 Notes](#9-notes) · [10 DICOM](#10-dicom) · [11 Web app](#11-web-app) ·
[12 Browser extension](#12-browser-extension) · [13 Workbench](#13-workbench) ·
[14 Repository tooling](#14-repository-tooling) · [15 Deployment](#15-deployment) ·
[16 Key flows](#16-key-flows) · [17 Command trees](#17-command-trees) · [18 Tests](#18-tests) ·
[19 Known gaps](#19-known-gaps)

## 1. Component map

```mermaid
flowchart LR
    browser["Browser<br/>(react web app)"]
    ext["Chromium extension<br/>(popup only)"]
    wb["VS Code Workbench"]
    shell["Shell"]
    dicom["Other DICOM systems"]
    entra["Microsoft Entra ID<br/>(optional)"]

    subgraph py["python/ (one uv project)"]
        cli["solitude and multitude<br/>command lines"]
        web["FastAPI web server"]
        scp["DICOM listener (SCP)"]
        lib["iamsupercb library"]
    end

    data[("Data folder<br/>iamsupercb/APP")]

    shell --> cli
    wb -->|"runs commands, asks ports"| cli
    browser -->|"HTTP: UI and /api"| web
    cli --> lib
    cli -->|"serve"| web
    web --> lib
    web -->|"starts, stops, follows settings"| scp
    cli -->|"dicom scp serve"| scp
    dicom -->|"C-ECHO, C-STORE, C-FIND, C-GET, C-MOVE"| scp
    cli -->|"dicom scu"| dicom
    web -.->|"sign-in"| entra
    lib --> data
    scp --> data
```

The extension talks to nothing yet.

| Unit | Folder | Language and tools | What it is |
| --- | --- | --- | --- |
| `iamsupercb` | `python/src/iamsupercb/` | Python 3.12+, uv, Typer, FastAPI, pydantic | The library: settings, profiles, notes, DICOM, web server, shared commands |
| `solitude` | `python/src/solitude/` | Python | The app for one user |
| `multitude` | `python/src/multitude/` | Python | The app for several users |
| web app | `react/` | React 19, TypeScript, Vite, Milkdown | The interface both apps serve |
| extension | `chromium/` | React 19, Manifest V3 | A popup that shows the name |
| Workbench | `workbench/` | TypeScript, VS Code extension API | A sidebar that runs the apps and checks |
| tooling | `.claude/`, `.dotfiles/` | Claude Code skills, bash | Commit, release, review, install |
| `docker/` | `docker/` | none | A README only; `secrets/` and `certs/` are git-ignored |

The project is GPL-3.0-only. Every copy of the version (section 14) must agree.

## 2. The two apps

`solitude/cli.py` and `multitude/cli.py` each create a Typer app and call
`register(app, "<name>")` from `iamsupercb.commands`. All behavior that differs follows from that
name.

| | `solitude` | `multitude` |
| --- | --- | --- |
| Data folder | `.../iamsupercb/solitude/` | `.../iamsupercb/multitude/` |
| Web port (default) | 8000 | 8001 |
| DICOM listener port (default) | 11112 | 11113 |
| Default called AE title | `SOLITUDE` | `MULTITUDE` |
| Default calling AE title | `SOLITUDE_SCU` | `MULTITUDE_SCU` |
| Notes | one set per location | private per user, or shared |
| Settings, paths, config, DICOM, registered folders over the web | anyone signed in | only the owner |

The **owner** of `multitude` is the account the server runs as, signed in **with its password**
(`acts_as_owner` in `fastapi/auth/dependencies.py`). A key sign-in or a Microsoft sign-in is someone
else, even if the same person holds it. `paths.MULTI_USER_APPS` is `{"multitude"}`.

The two apps share no data, no tokens and no keys. A token's issuer is `<issuer>:<app>`.

## 3. Data folder

The base is `$XDG_DATA_HOME` when it is set to an absolute path, else `~/.local/share`
(`paths.base_dir`).

```text
<base>/iamsupercb/<app>/
  core/                            what the app has once
    config/
      fastapi.json  fastapi_auth.json  fastapi_keys.json  notes.json  dicom_scp.json
      .fastapi_keys.lock
    ephemeral/
      spent_tokens.json  spent_tokens.lock
      profiles.lock  dicom_scp.lock
      notes/  notes_private/<user>/  notes_owners.json  notes_locks/
  profiles/<name>/                 one folder per profile
    config/
      dicom_scu.json
    ephemeral/
      notes/  notes_private/<user>/  notes_owners.json  notes_locks/
      dicom/archive/
```

- Folders are made when something is first written in them. `--help` makes nothing.
- Files are `0600`, folders `0700`. `restrict_to_owner` reads the mode back: on a filesystem that
  ignores it (a Windows drive under WSL), a warning is logged and a settings or private-key file is
  **not** written.
- A file is replaced whole: a temporary `.*.tmp` beside it, restricted before any byte is written,
  `fsync`, then rename (`permissions.staged`).
- A profile name is `[A-Za-z0-9_-]+`, found without regard to case. `default` always resolves,
  folder or not.
- A write never brings a deleted profile back (`make_private_dirs(path, within)`).

Changes that must not interleave take an exclusive `flock` (`locks.locked`):

| Lock file | Held while |
| --- | --- |
| `core/ephemeral/profiles.lock` | a profile is made |
| `core/ephemeral/dicom_scp.lock` | `dicom_scp` changes, or a profile is deleted |
| `<location's notes_locks>/.lock` | notes, check-outs or the `notes` document change |
| `core/config/.fastapi_keys.lock` | the key document changes |
| `core/ephemeral/spent_tokens.lock` | a refresh token is spent or a sign-in ended |
| `<archive>/.lock` | an archive's layout is recorded, or an instance stored or removed |

## 4. Settings documents

A document is a JSON object in `config/<name>.json`, written with two-space indent and a final
newline. Names are `[A-Za-z0-9_-]+`, kept in lower case. Nesting is limited to 100 levels.

For `fastapi`, `fastapi_auth`, `notes`, `dicom_scp` and `dicom_scu`, a pydantic model checks the
value: **unknown fields are refused**, a **missing field takes its default**, and an **explicit
`null` is refused** unless the text says it counts as unset. `fastapi_keys` has no model. Any other
name can hold any JSON object.

`fastapi`, `fastapi_auth`, `dicom_scp` and `dicom_scu` are **seeded** the first time they are
needed: defaults, overridden by environment variables (section 4.7). From then on only the file is
read. `notes` and `fastapi_keys` are not seeded; while missing, the defaults or an empty object
apply.

### 4.1 `fastapi` (core)

| Field | Type | Default | Notes |
| --- | --- | --- | --- |
| `host` | string | `"127.0.0.1"` | at least 1 character |
| `port` | integer 1–65535 | 8000 or 8001 by app | |
| `log_level` | `critical`, `error`, `warning`, `info`, `debug`, `trace` | `"info"` | |
| `tls_certfile` | string | `""` | empty means plain HTTP |
| `tls_keyfile` | string | `""` | set both TLS fields or neither |
| `spa_dist_dir` | string | `""` | empty means the repository's `react/dist`, only when the package runs from source |

### 4.2 `fastapi_auth` (core, reserved)

| Field | Type | Default | Notes |
| --- | --- | --- | --- |
| `jwt_secret_key` | secret, 32 characters or more | required | seeding generates 64 random bytes, URL-safe, and never reads it from the environment |
| `jwt_algorithm` | `HS256`, `HS384`, `HS512` | `"HS256"` | |
| `issuer` | non-empty string | `"iamsupercb"` | the app's name is appended |
| `access_expire_minutes` | integer over 0 | 30 | |
| `refresh_expire_minutes` | integer over 0 | 10080 (7 days) | |
| `session_expire_minutes` | integer over 0 | 43200 (30 days) | the longest a sign-in can be renewed |
| `challenge_ttl_seconds` | integer over 0 | 60 | key sign-in |
| `login_max_attempts` | integer over 0 | 5 | |
| `login_lockout_seconds` | integer, 0 or more | 60 | |
| `os_user_enabled` | boolean | `true` | password sign-in |
| `ed25519_enabled` | boolean | `true` | key sign-in |
| `msal_enabled` | boolean | `false` | needs client id, tenant id and secret |
| `msal_client_id` | string | `""` | |
| `msal_tenant_id` | string, `[A-Za-z0-9.-]*` | `""` | must be the directory's ID, not its domain name |
| `msal_client_secret` | secret | `""` | |
| `msal_redirect_uri` | string | `""` | empty means built from the server settings |
| `msal_scopes` | list of strings | `[]` | |
| `msal_allowed_users` | list of strings | `[]` | matched, ignoring case, against `preferred_username`, `upn` or `oid`, never `email` |

### 4.3 `fastapi_keys` (core, reserved)

```json
{ "<key_id>": { "public_key": "<base64 of the 32 raw bytes>", "label": "<text>" } }
```

`key_id` is 16 hex characters for keys added here; sign-in accepts `[A-Za-z0-9_-]{1,64}`. A missing
`label` shows the id. An entry whose `public_key` can't be read can't sign in. The document is read
on every sign-in, so a change takes effect at once.

"Reserved" means `core config set` refuses the name. `list` and `show` still work, with secrets
hidden.

### 4.4 `notes` (core)

| Field | Type | Default | Notes |
| --- | --- | --- | --- |
| `checkout_hours` | number over 0, at most 720 | 8 | |
| `external` | object: name → folder | `{}` | names are `[A-Za-z0-9_-]+`, unique ignoring case |
| `external.<name>.path` | string | required | stored resolved |
| `external.<name>.writeable` | boolean | `false` | |

### 4.5 `dicom_scp` (core)

| Field | Type | Default | `null` |
| --- | --- | --- | --- |
| `enabled` | boolean | `false` | refused |
| `host` | string up to 253, `[A-Za-z0-9._:%-]+` | `"127.0.0.1"` | refused |
| `port` | integer 1–65535 | 11112 or 11113 by app | refused |
| `timeout` | integer, seconds, 1 or more | 30 | refused |
| `max_pdu_length` | integer, 0 or more (0: unlimited) | 16382 | refused |
| `maximum_associations` | integer, 1 or more | 10 | refused |
| `transfer_syntaxes` | list of UIDs | `[]` (every one) | unset |
| `repo_type` | `hierarchical`, `filesystem` | `"hierarchical"` | unset |
| `tls_certfile` | string | `""` (no TLS) | unset |
| `tls_keyfile` | string | `""` | unset; needs a certificate |
| `tls_cafile` | string | `""` | unset; needs a certificate; asks clients for theirs |
| `tls_require_client_cert` | boolean | `true` | refused; only matters with `tls_cafile` |
| `min_free_mb` | integer, 0 or more (0: no limit) | 1024 | refused |
| `ae_titles` | object: AE title → entry | one, named after the app, for profile `default` | refused |

An AE title is 1 to 16 printable ASCII characters, without `\` or `/`, no space at either end, not
`.` or `..`.

**An `ae_titles` entry:**

| Field | Type | Default | Notes |
| --- | --- | --- | --- |
| `profile` | string | required | whose archive it serves |
| `allowed_callers` | list of `{ae_title, host}` | `[]` | `host` is an IP address or subnet; `""` or `null` means any |
| `allow_any_caller` | boolean | `false` | can't be set together with `allowed_callers` |
| `move_destinations` | list of destinations | `[]` | each AE title once |
| `transfer_syntaxes` | list of UIDs | `[]` | empty or `null`: the listener's |
| `repo_type` | layout or `null` | `null` | `null`: the listener's |

**A destination:** `ae_title` (required), `host` (required, up to 253 characters), `port` (required,
1–65535), `tls` (boolean, `false`), `transfer_syntaxes` (list, `[]`; `null` means unset).

With no caller listed and `allow_any_caller` false, the AE title refuses everyone.

### 4.6 `dicom_scu` (profile)

| Field | Type | Default | `null` |
| --- | --- | --- | --- |
| `ae_title` | AE title | `<APP>_SCU` (app name cut to 12) | refused |
| `default_remote_host` | non-empty string | `"localhost"` | refused |
| `default_remote_port` | integer 1–65535 | 104 | refused |
| `default_remote_ae` | AE title | `"REMOTE_SCP"` | refused |
| `timeout` | integer, seconds, 1 or more | 30 | refused |
| `max_pdu_length` | integer, 0 or more | 16382 | refused |
| `transfer_syntaxes` | list of UIDs | `[]` (every one) | unset |
| `tls` | boolean | `false` | refused |
| `tls_verify` | boolean | `true` | refused |
| `tls_cafile`, `tls_certfile`, `tls_keyfile`, `tls_server_hostname` | string | `""` | unset |

`tls_keyfile` needs `tls_certfile`. An empty `tls_server_hostname` means the remote's host.

Transfer syntaxes may be given by UID, name or keyword and are stored as UIDs, once each.

### 4.7 Environment variables

| Variable | Effect |
| --- | --- |
| `XDG_DATA_HOME` | Where the data folder is, when absolute |
| `IAMSUPERCB_PROFILE` | The profile, unless `--profile` is given |
| `IAMSUPERCB_FASTAPI_<FIELD>` | Seeds `fastapi` |
| `IAMSUPERCB_FASTAPI_AUTH_<FIELD>` | Seeds `fastapi_auth`, except `jwt_secret_key` |
| `IAMSUPERCB_DICOM_SCP_<FIELD>` | Seeds `dicom_scp`, except `ae_titles` |
| `IAMSUPERCB_DICOM_SCU_<FIELD>` | Seeds a profile's `dicom_scu` |
| `VISUAL`, `EDITOR` | The editor `notes edit` opens |

A list field takes a JSON list or comma-separated text. An invalid value is an error that names the
variables and never the value.

### 4.8 Showing a document

`config show`, `fastapi settings` and the web routes never show a document as stored. For a modelled
document they show **only the fields the file holds**, after validation. Then
`config.redact_sensitive_values` replaces with `<redacted>`:

- secret fields of a model;
- values under names holding `apikey`, `authorization`, `credential`, `passfile`, `passphrase`,
  `passwd`, `password`, `private`, `secret` or `token`, or having `pass` or `pwd` as a whole word;
- passwords and tokens inside URLs, `bearer` credentials, and query parameters named `auth`, `code`,
  `key`, `pwd`, `sig` or `signature`.

Names the user chose (AE titles, note locations) are not tested; only the fields inside them.

## 5. Other files the code writes

| File | Shape | Missing or unreadable |
| --- | --- | --- |
| `spent_tokens.json` | `{"<token id>": <expiry, epoch s>, "ended:<sign-in id>": <end, epoch s>}`; lapsed entries are dropped on the next write | missing: none. Unreadable: sign-in refresh fails until the file is deleted |
| `notes_locks/<sha256 of the note's real path>.json` | `{"subject": str, "name": str, "expires": float}` | missing, unreadable or expired: not checked out |
| `notes_owners.json` (multitude) | `{"<note path>": "<creator's subject>"}` | missing: no records. Unreadable: the change is refused. A shared note with no record may be deleted or made private by anyone |
| `<archive>/.iamsupercb-repo.json` | `{"type": "hierarchical" \| "filesystem"}` | missing: taken from the files there, else the requested layout, else `hierarchical`. Unreadable: the archive is not used |
| `<archive>/.iamsupercb-index.sqlite` | tables `folders(path, mtime)` and `files(folder, name, mtime, size, inode, readable, PatientID, PatientName, StudyInstanceUID, SeriesInstanceUID, SOPInstanceUID, Modality, StudyDate)`; `user_version` 1; `mtime` -1 means look again | rebuilt. Corrupt: deleted and rebuilt. Unusable: every file is read |
| `<archive>/[<study>/<series>/]<instance>.dcm` | a DICOM file: preamble, `DICM`, file meta, data set byte for byte as received | |
| `notes/<path>` | UTF-8 text, `.md` or `.txt`, at most 1 MiB | |
| `notes/<path>.assets/<picture>` | `.png`, `.jpg`, `.jpeg`, `.gif` or `.webp`, at most 10 MiB | |
| private key (`fastapi auth keys generate --out`) | PKCS8 PEM, not encrypted, mode `0600`; an existing file is never replaced | |
| `notes export` | `<stem>-<number>.svg` or `.png` | |
| `dicom render` | a PNG | |

`<user>` under `notes_private/` is the subject in lower case with runs of other characters turned
into `-`, cut to 40 characters, then `-` and 12 hex characters of the subject's SHA-256.

**In the browser:**

| Storage | Key | Value |
| --- | --- | --- |
| `sessionStorage` | `iamsupercb.session` | `{"access_token": str, "refresh_token": str}` |
| `sessionStorage` | `iamsupercb.draft:["<user>","<location>","<visibility or empty>","<path>"]` | `{"content": str, "revision": str}` |
| `localStorage` | `iamsupercb.profile` | the last profile chosen |
| `localStorage` | `iamsupercb.theme` | `dark` (default), `light` or `system` |
| `localStorage` | `iamsupercb.editor` | `plain` (default) or `rich` |

## 6. Security model

**Who is trusted.** The data folder's owner can read everything in it. The design protects against
other accounts on the machine, other sites in the browser, note content written by someone else,
and, once a listener is opened up, other machines. It assumes the person who runs the command line
is the owner: command-line actions need no sign-in.

**Listening.** Both servers bind `127.0.0.1` by default. Binding elsewhere without TLS is allowed
and logs a warning. On a loopback address the web server accepts only the `Host` names `localhost`,
`127.0.0.1`, `[::1]` and the configured host, and serves `/docs` and `/redoc`; elsewhere it does not
serve them. `/openapi.json` is served either way.

**Signing in.** Three methods, each switched by settings. A route of a disabled method answers 404.

| Method | Subject | How |
| --- | --- | --- |
| `os_user` | `os:<account>` | The server account's password, checked by PAM (service `login`). Linux only. Locked after `login_max_attempts` |
| `ed25519` | `ed25519:<key_id>` | The client signs `iamsupercb-ed25519-challenge\n<issuer>\n<key_id>\n<nonce>`. A challenge is given for any key id, lasts `challenge_ttl_seconds`, and is used up by one try |
| `msal` | `msal:<oid>` | Authorization-code flow. The directory must be `msal_tenant_id` and the user on `msal_allowed_users`. Microsoft's tokens are discarded |

**Tokens** (`fastapi/auth/tokens.py`). Signed JWTs with `iss`, `sub`, `amr`, `display`, `via`,
`type` (`access` or `refresh`), `jti`, `sid` (the sign-in), `auth_time`, `iat`, `exp`. `exp` never
passes `auth_time + session_expire_minutes`. A refresh token works once; refreshing checks that its
holder would still be let in. A used one that comes back ends the whole sign-in. Signing out ends
it too. An access token already given keeps working until it expires. Changing the account's
password ends nothing.

**Cookies** exist only around Microsoft sign-in: `iamsupercb_msal_<app>` (HttpOnly, `SameSite=Lax`,
10 minutes) ties the callback to the browser that started, and `iamsupercb_code_<app>` (HttpOnly,
`SameSite=Strict`, 60 seconds) ties the one-time code to it. The API itself uses only the
`Authorization: Bearer` header.

**Responses.** The sign-in routes and those that need a sign-in answer with
`Cache-Control: no-store`. The UI's HTML pages carry
`Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline';
img-src 'self' blob: data:; font-src 'self' data:; object-src 'none'; base-uri 'none'; form-action
'self'; frame-ancestors 'none'`, and every UI file carries `X-Content-Type-Options: nosniff` and
`Referrer-Policy: no-referrer`.

**Logs.** The access log drops query strings. Validation errors never echo input. DICOM logging
names AE titles, addresses, profiles and instance UIDs, never patient values; `pydicom` and
`pynetdicom` logging is switched off.

**Untrusted content.** Note HTML is not turned into elements, pictures from elsewhere are not
fetched, diagrams are drawn with Mermaid's `strict` level and shown as pictures. A note path can't
leave its location (section 9). An instance UID names a file only if it is digits separated by
single dots, at most 64 characters.

**Workbench and extension.** The Workbench's page runs only its own nonce'd style and script, takes
only a closed set of messages, and is off in an untrusted workspace. The browser extension asks for
no permissions.

**Development tooling.** `scan-secrets.sh` lists key files and added lines that look like
credentials before a commit or a release.

## 7. Library core

| Module | Holds |
| --- | --- |
| `errors.py` | `CoreError` and `ConfigNotFoundError`, `ConfigInvalidError`, `ProfileError`, `StorageError`, `PortUnavailableError`, and `NoteError` with its kinds |
| `log.py` | `configure_logging(level)` for the `iamsupercb` logger only; `trace` is `debug`. Format `%(asctime)s %(levelname)s %(name)s: %(message)s` |
| `osinfo.py` | `OSInfo(family, version, distro, is_wsl2, username)`; the username comes from the process's user id, not the environment |
| `paths.py` | The app's name, the active profile, and every folder |
| `permissions.py` | `restrict_to_owner`, `make_private_dirs`, `create_private_file`, `staged` |
| `locks.py` | `locked(path)`, an exclusive `flock` |
| `config.py` | Reading, seeding, writing and redacting documents |
| `documents.py` | Which model checks which document; environment seeding; `shown_document` |
| `profiles.py` | List, create, clone, delete, reset |
| `overview.py` | What an app holds and where, for the Workbench |
| `lifecycle.py` | Port check, the "Stop the server?" question, `run_until_stopped` |
| `clikit.py` | `fail` (one line on stderr, exit 1), `echo_json`, `cli_errors` |
| `commands.py` | The command line both apps share |

A library error reaches the command line as one line, not a traceback.

**Profiles.** `clone` copies the config documents only, and removes the new folder if that fails.
`delete` refuses `default`, the profile in use, a linked folder, and a profile an AE title serves.
`reset` empties a profile and keeps it, with the same refusals except for `default` and AE titles.

**Stopping.** `serve` and `dicom scp serve` ask `Stop <label>? [Y/n]` on Ctrl+C; anything but `n` or
`no` is yes, and so is a second Ctrl+C. For the web server, one more while it is stopping forces it.
`SIGTERM` stops without asking. Requests and associations are still served while the question is
open.

## 8. Web server and API

`fastapi/app.py` `create_app(settings)` builds one app named after the chosen application:

- request bodies are limited to 11 MiB (`MAX_BODY_BYTES`: a 10 MiB picture and room around it);
- `TrustedHostMiddleware` on a loopback address;
- all telemetry is off;
- `app.state` holds `settings`, `idp` (the identity provider) and `scp` (the DICOM service);
- the lifespan starts the DICOM listener and looks at its document every 3 seconds;
- the UI is mounted last: unknown paths without a file suffix, outside `api`, `docs` and `redoc`,
  answer `index.html`. Files under `assets/` are cached for a year, HTML is `no-cache`. With no
  `index.html`, only the API is served.

`serve` checks the TLS files and the port first, and exits 3 if the server does not start.

**Errors** are `{"detail": "<sentence>"}`, with these exceptions and mappings:

| Cause | Status |
| --- | --- |
| Request that does not fit its model | 422 `{"detail": [{"loc", "msg", "type"}]}` |
| `CoreError` | 500 `"The server can't use its data."` |
| `NoteForbiddenError`, `NoteNotFoundError` | 403, 404 |
| `NoteExistsError`, `NoteConflictError` | 409 |
| `NoteTooLargeError`, `NoteTypeError`, `NoteLockedError` | 413, 415, 423 |
| any other `NoteError` | 422 |
| no or bad access token | 401 `"Sign in required."` with `WWW-Authenticate: Bearer` |
| not the owner, on an owner-only route | 403 `"Only the server's own account can see this."` |

### 8.1 Routes

"Signed in" means a valid access token; "owner" adds, in `multitude`, the server account's password
sign-in. All are under `/api`.

| Method and path | Who | Request | Response |
| --- | --- | --- | --- |
| `GET /core/health` | anyone | | `{"status": "ok", "version", "app"}` |
| `GET /core/auth/methods` | anyone | | list of `MethodInfo` |
| `POST /core/auth/methods/os_user/token` | anyone | `{"password"}` (≤1024) | `TokenPair`; 401, 429, 503 |
| `POST /core/auth/methods/ed25519/challenge` | anyone | `{"key_id"}` | `Challenge` |
| `POST /core/auth/methods/ed25519/token` | anyone | `{"challenge_id", "signature"}` (≤200 each) | `TokenPair`; 401 |
| `GET /core/auth/methods/msal/login` | anyone | | 303 to Microsoft |
| `GET /core/auth/methods/msal/callback` | anyone | Microsoft's query | 303 to `/?code=…` or `/?auth_error=forbidden\|failed` |
| `POST /core/auth/tokens/exchange` | anyone | `{"code"}` (≤200) and the code cookie | `TokenPair`; 401 |
| `POST /core/auth/tokens/refresh` | anyone | `{"refresh_token"}` (≤4096) | `TokenPair`; 401 |
| `POST /core/auth/tokens/logout` | anyone | `{"refresh_token"}` | 204 |
| `GET /core/auth/principal` | signed in | | `{"subject", "method", "display"}` |
| `GET /core/osinfo` | signed in | | `OSInfo` |
| `GET /core/settings` | owner | | `{"fastapi", "fastapi_auth"}`, secrets hidden |
| `GET /core/paths` | owner | | `{"app_root", "config_dir", "ephemeral_dir"}` |
| `GET /core/config` | owner | | `{"names": [...]}` |
| `GET /core/config/{name}` | owner | | the document; 404, 422 |
| `GET /core/notes` | signed in | | `{"locations": [{"id", "writeable", "has_visibility"}]}` |
| `/core/notes/{location}/…` | signed in; `external:NAME` needs the owner | section 8.2 | |
| `GET /profiles` | signed in | | `{"names": [...]}` |
| `GET /profiles/{profile}/paths` | owner | | `{"config_dir", "ephemeral_dir"}` |
| `GET /profiles/{profile}/config[/{name}]` | owner | | names, or the document |
| `/profiles/{profile}/notes/…` | signed in | section 8.2 | |
| `/core/dicom/…` | owner | section 8.3 | |

A profile in an address answers 422 `"Invalid profile name."` or 404 `"No such profile."`.

Response shapes:

- `TokenPair`: `{"access_token", "refresh_token", "expires_in": int seconds, "token_type": "bearer"}`
- `Challenge`: `{"challenge_id", "nonce", "issuer"}`
- `MethodInfo`: `{"id", "enabled", "available", "username": str|null, "reason": str|null}`
- `OSInfo`: `{"family": "windows"|"macos"|"linux"|"other", "version", "distro": str|null, "is_wsl2": bool, "username"}`

### 8.2 Note routes

The same for every location.

| Method and path | Query or body | Response |
| --- | --- | --- |
| `GET files` | | `Listing` |
| `GET note` | `path`, `visibility?` | `Note` |
| `POST note` | `{"path", "content": "", "visibility": null}` | 201 `Note` |
| `PUT note` | `path`, `visibility?`; `{"content", "revision"}` | `Note` |
| `DELETE note` | `path`, `visibility?` | 204 |
| `POST visibility` | `{"path", "visibility"}` | `Note` |
| `POST checkout` | `{"path", "visibility": null}` | `Note` |
| `POST checkin` | `{"path", "visibility": null}` | `Note`; never takes another's check-out |
| `GET image` | `path` (from the location's top), `visibility?` | the bytes, `nosniff`, `private, no-store` |
| `POST image` | `path`, `name`, `visibility?`; the picture as the body | 201 `{"link", "path"}` |

Request bodies refuse unknown fields.

- `Listing`: `{"notes": [NoteInfo], "truncated": bool, "writeable": bool, "has_visibility": bool}`
- `NoteInfo`: `{"path", "visibility": str|null, "size": int, "modified": float, "lock": Lock|null}`
- `Note`: `{"path", "visibility": str|null, "content", "revision", "modified": float, "lock": Lock|null}`
- `Lock`: `{"user": str, "expires": float, "mine": bool}`

`visibility` is `null` where notes have none. Times are seconds since 1970.

### 8.3 DICOM routes

Under `/core/dicom`. Every change is the same function the command line calls, is logged with who
made it, and makes the running listener look at once.

| Method and path | Query or body | Response |
| --- | --- | --- |
| `GET scp` | | `ScpStatus` |
| `GET scp/settings` | | `ScpSettingsView` |
| `PATCH scp/settings` | any of `enabled`, `host`, `port`, `timeout`, `max_pdu_length`, `maximum_associations`, `transfer_syntaxes`, `repo_type`, `tls_require_client_cert`, `min_free_mb` | `{"settings": ScpSettingsView, "restarts_listener": bool}`; 422 `"Nothing to change."` |
| `GET scp/ae-titles` | | `{"ae_titles": [AeTitleView]}` |
| `POST scp/ae-titles` | an entry plus `ae_title` | 201 `AeTitleView`; 409 |
| `GET`, `PUT`, `DELETE scp/ae-titles/{ae_title}` | `PUT`: `{"profile"}` | `AeTitleView`, or 204 |
| `POST …/callers` | `{"ae_title", "host"}` | `AeTitleView` |
| `DELETE …/callers` | `caller` (repeatable), `host?` | `AeTitleView` |
| `PUT …/allow-any-caller` | `{"allow": bool}` | `AeTitleView` |
| `POST …/destinations` | a destination | `AeTitleView` |
| `DELETE …/destinations` | `destination` (repeatable) | `AeTitleView` |

A refused change answers 404, 409 or 422.

- `ScpSettingsView`: the fields of `dicom_scp` without `ae_titles` and the three TLS files, plus
  `tls_certfile_set`, `tls_keyfile_set`, `tls_cafile_set` (booleans). No answer holds a server path,
  and TLS files can be set only from the command line.
- `AeTitleView`: `ae_title` plus the fields of its entry.
- `ScpStatus`: `{"state": "disabled"|"running"|"failed"|"no_ae_titles", "enabled", "detail": str|null,
  "host": str|null, "port": int|null, "tls": bool, "started_at": str|null, "active_associations": int,
  "outdated_associations": int, "ae_titles": [{"ae_title", "profile", "problem": str|null,
  "received": int, "last_activity": str|null}]}`. Times are ISO 8601. The counts start again with
  the server.

## 9. Notes

**Locations** (`notes/locations.py`): `core` (the default), `profile:NAME`, and `external:NAME`, a
folder of the owner's that is registered. `--profile` does not choose a location. A registered
folder is checked on every use and may not hold, or be inside, the data folder. Files in it keep
their own permissions; files in the data folder are private.

**Paths** (`notes/safepath.py`): relative, `/`-separated, at most 1024 characters, each part at most
255 bytes, not starting with a dot, not ending with a dot or space, without `< > : " \ | ? *` or
control characters, and not a device name such as `con`. A folder ending in `.assets` holds
pictures, not notes. A link must resolve to a file of the same kind inside the location, and the
opened file is checked again.

**Store** (`notes/store.py`, `Notes(location, user)`):

- A note's `revision` is the SHA-256 of its bytes. `save` raises `NoteConflictError` when it differs.
- Changing, deleting, sharing or adding a picture needs a check-out held by that user. A check-out
  lasts `checkout_hours` and is renewed by checking out again. Only the command line can force
  another's check-in.
- The list holds at most 2000 notes and says when it was cut.
- A new note is private where there is a choice. Lookups without a `visibility` find the private
  note first. Shared notes are readable and changeable by everyone signed in; only the creator may
  delete one or make it private. A link can't change visibility.
- A picture's bytes must begin as its type does. A taken name gets `-2`, `-3`, … . The answer is
  the Markdown link `![stem](<note>.assets/<name>)`.
- Deleting a note removes its pictures, and leaves anything else found in that folder.
- The command line's user is `os:<account>`, the same subject as that account's password sign-in.

**Export** (`notes/export.py`) draws each fenced `mermaid` block with `mmdc` (mermaid-cli, not
installed by the installer), 180 seconds each, and writes files only if all could be drawn.

## 10. DICOM

`pydicom` and `pynetdicom` are imported only by the functions that need them. Errors are
`DicomError` kinds whose messages hold no patient data or path.

### 10.1 Archive (`dicom/repo/`)

One per profile, at `profiles/<name>/ephemeral/dicom/archive/`, made by the first store. Layouts:

- `hierarchical` (default): `<StudyInstanceUID>/<SeriesInstanceUID>/<SOPInstanceUID>.dcm`
- `filesystem`: `<SOPInstanceUID>.dcm`

The layout is recorded once and wins over what is asked later. The `DicomRepo` protocol is
`store(dataset, data=None)`, `retrieve(uid)`, `find(query)`, `exists(uid)`, `version(uid)` and
`delete(uid, unchanged_since=None)`.

Storing an instance again replaces it, and moves it if its study or series changed. A linked study
or series folder is neither read by queries nor written to. An unreadable file is skipped with a
warning; an unreadable folder is an error.

**Matching** (`matching.py`) is one rule set for archive and index: whole values, `*` and `?`
wildcards, `\` between alternatives, case counts. Empty values, sequences and the query level are
not matched. There are no date ranges. A missing value matches only `*`.

The SQLite index only narrows which files are read; every candidate is read again, so the answer is
the same without it.

**Copy and move between profiles** (`transfer.py`): all matches are found first; a move removes only
what the destination just stored, and keeps what was stored again in the source meanwhile. Moving an
archive onto itself is refused.

### 10.2 Asking other systems (`dicom/scu/`)

`c_echo`, `c_store`, `c_find`, `c_get`, `c_move`, each over one association using the profile's
`dicom_scu` settings. `get` and `move` must name what they want exactly: a study, series or instance
UID, or a patient ID, without wildcards. `get` stores into the profile's archive and asks for the
library's standard storage classes. A file that can't be sent never stops the others; a dropped
association does.

### 10.3 Listener (`dicom/scp/`)

One port serves every AE title. Admission, in order: the called AE title exists (else code `0x07`),
the calling AE title and address are allowed (`0x03`), its profile exists (`0x01`), and fewer than
`maximum_associations` are open (`0x02`, transient). An AE title and an address are **not
authentication**; use TLS with client certificates for that.

- Connections that have not yet made an association are limited to 32 per address and 128 in all
  (more when `maximum_associations` is larger). Past either, the one waiting longest is closed,
  logged at most once a minute.
- The TLS handshake runs on the connection's own thread. A port check that sends nothing is not
  logged.
- A caller that stalls inside a message is dropped after `timeout`.
- C-STORE keeps the data set byte for byte, refuses a SOP class other than the negotiated one and a
  store that would leave less than `min_free_mb` free (`0xA700`); other failures answer `0xC210`.
  Retired storage classes are not offered.
- C-FIND answers once per thing at the level asked.
- C-GET and C-MOVE require an exact request. C-MOVE sends only to a listed destination, calling as
  the AE title that was called, and always with TLS if the destination says so.

**Following the document** (`service.py`): changes to AE titles apply to the next association;
a change of host, port, timeout, TLS files or client-certificate rule opens a new socket and leaves
open associations; turning it off, or a document that can't be read, ends them. A TLS connection
that is still shaking hands has no association yet and is not ended (finding M17). A failed start
is retried only when those settings or the TLS files change. The web server runs the listener;
`dicom scp serve` runs one without it.

### 10.4 Conversion and drawing

Any transfer syntax can be stored and sent as it is. Conversion (`transcode.py`) only happens when a
peer does not accept an instance's syntax, and only to implicit or explicit little endian or RLE,
and, with the `imaging` extra, JPEG-LS Lossless or JPEG 2000 Lossless. Never lossy, big endian or
deflated. Pixel values and SOP Instance UID are kept. The JPEG codecs are refused when bits beside
the stored ones hold data, and their output is decoded and compared. Colors are not converted.

`render.py` draws one frame as a PNG (needs `imaging`): modality LUT, then the given window, the
VOI LUT, the file's window, or the value range.

## 11. Web app

`react/` builds to `react/dist`, which either app serves. `npm run dev` proxies `/api` and
`/openapi.json` to port 8000, `dev:multitude` to 8001. The build writes
`THIRD-PARTY-LICENSES.md`.

| Area | Files |
| --- | --- |
| Endpoints | `contract.json` (every endpoint the UI calls, checked against the server by `python/tests/api/test_contract.py`), `contract.ts` |
| Session | `auth.ts` (store), `api.ts` (calls; renews the token once on 401, one renewal at a time) |
| Behind the server | `sync.ts`, `createSyncStore.ts`: every 60 seconds while visible, compares the contract with `/openapi.json` and the loaded asset names with `/` |
| Navigation | `route.ts`: `#/<core\|profile>/<page>?…`, so a reload returns to the page |
| Pages | Core: Health, Settings, OS, Paths, Config, Notes, DICOM. Profile: Paths, Config, Notes |
| DICOM | `dicom/`: listener status (refreshed every 5 seconds), settings, AE titles |
| Notes | `notes/`: list, view, editors, preview |

`App.tsx` asks before the tab closes while any unsaved note text is in it, also after the session
has ended. Signing out with unsaved text asks, then discards it.

**Notes editing.**

- A note is edited after checking it out. Ctrl+S saves. A save is refused when the note changed
  since the typing started; the user chooses which text to keep.
- Typed text is kept in the tab until saved, so it survives a reload. If the tab has no room, the
  view says so.
- **Plain** editor: a text box with a preview; the note's line endings are kept.
- **Rich** editor (`.md` only, remembered): Milkdown's `CrepeBuilder` with `preserveSource`, so
  unedited text is not rewritten. It reports changes 200 ms after typing stops (1 s above 20,000
  characters), and at once on blur, page leave and save.
- **Pictures** can be added by button, paste or drop. A paste is taken as a picture only when it
  holds no HTML or text of its own, or its HTML is one lone picture (`clipboard.ts`); otherwise the
  text is pasted. A picture lands where it was asked for, without replacing anything, or at the end.
  An upload that finishes after its view or editor is gone still reaches the note
  (`arrivals.ts`). Share and Make private wait while a picture is on its way. Dragging a picture
  inside the Rich editor moves it.
- **Preview** turns no note HTML into elements; links within the location open there; pictures are
  fetched with the token; `mermaid` blocks are drawn and shown as pictures.

## 12. Browser extension

`chromium/` builds a Manifest V3 extension to `chromium/dist`: a React popup that shows the name, no
permissions, no background script. Load `chromium/dist` unpacked.

## 13. Workbench

`workbench/` is a VS Code extension, activated by a folder that holds `fortress.code-workspace`, and
disabled in untrusted workspaces. It runs where the workspace is (`extensionKind: workspace`).

| Tab | Does |
| --- | --- |
| Solitude, Multitude | Start, stop, restart and read the log of the web server; open the UI and `/docs`; show whether the DICOM port answers; open config documents and folders |
| Dev | Run one check or all; open terminals; start dev servers and watch builds; Setup (check, install, package) |
| Settings | Copy the workspace's color theme to user settings, after showing the changes |

- `src/core/` is plain TypeScript with tests; `src/vscode/` is the layer on VS Code;
  `src/testing/` stands in for `vscode` in tests.
- It learns about an app from `uv run --no-sync <app> overview`, and from its ports. It never signs
  in; it reads only `/api/core/health`, and checks the certificate against the one the server's
  settings name.
- It stops only what it started, also when the window closes (2 seconds, then killed). A crash of
  VS Code leaves servers running.
- It installs nothing except through Setup, after a dialog.
- It works on the real data folder.

**The `overview` answer:**

```json
{
  "app": "solitude",
  "server": {"host": "…", "port": 8000, "tls_certfile": "", "error": null},
  "dicom_scp": {"enabled": false, "host": "…", "port": 11112, "tls": false,
                "ae_titles": [{"ae_title": "…", "profile": "…"}], "error": null},
  "core": {"config_dir": "…", "ephemeral_dir": "…", "documents": [{"name": "…", "file": "…"}]},
  "profiles": [{"name": "…", "config_dir": "…", "ephemeral_dir": "…", "documents": []}]
}
```

`server` and `dicom_scp` are each `{"error": "<reason>"}` when their settings can't be read.
Reserved documents are not listed. The command writes no document.

## 14. Repository tooling

**Branches.** `funday` takes one commit per piece of work, each bumping the patch. `evolution` takes
one squash commit per minor release, tagged `v<x.y.0>`. `main` takes one commit per closed
generation. Nothing is pushed by any skill.

**Version copies** (`bump-version.sh --files`): `python/pyproject.toml`, `python/uv.lock`, the three
`__version__` values, `package.json` and `package-lock.json` of `react/`, `chromium/` and
`workbench/`, `chromium/public/manifest.json`, and the Workbench's sidebar title.
`python/tests/test_versions.py` checks they agree.

| Script | Does |
| --- | --- |
| `bump-version.sh <patch\|minor\|major\|x.y.z> [--dry-run]` | Writes every copy and prints the version |
| `docs-stale.sh <base> <tip>` | Exit 1 when a doc's stamped commit is older than a change outside `docs/`, the project's version aside |
| `release.sh squash\|backup\|reset` | The steps of a release that must stop at the first failure |
| `reset-check.sh` | Lists what deleting `.git` would destroy |
| `scan-secrets.sh --cached \| <from> <to>` | Exit 1 on likely secrets; 2 when the scan did not run |

| Skill | Does |
| --- | --- |
| `commit-funday-session` | Checks and commits the staged changes, bumping the patch |
| `squash-funday-to-evolution` | Releases `funday` to `evolution` and resets `funday` to it |
| `squash-evolution-to-main` | Closes a generation |
| `plan-generation` | Plans a new generation from `docs/` |
| `reverse-engineer-repo` | Writes this document and `IMPLEMENTATION_PROMPTS.md` |
| `review-repo` | Maintains `docs/REPO_REVIEW.md` |
| `save-session-memories`, `hard-reset-git-repo` | As named |

## 15. Deployment

One machine. There is no container image, service unit or CI.

```mermaid
flowchart TB
    subgraph machine["One Ubuntu or Debian machine"]
        s["solitude serve<br/>127.0.0.1:8000<br/>(listener 11112 when on)"]
        m["multitude serve<br/>127.0.0.1:8001<br/>(listener 11113 when on)"]
        d[("~/.local/share/iamsupercb")]
        s --> d
        m --> d
    end
```

`.dotfiles/install-ubuntu.sh` installs what is missing: git, curl, uv, Python 3.12+, Node 22.18+,
then `uv sync --locked` and `npm ci` in `react/`, `chromium/` and `workbench/`. `--check` changes
nothing and exits 1 when something is missing; `--no-project` skips the dependencies. uv and Node
come from the vendors' install scripts.

To run the web app: `npm run build` in `react/`, then `uv run solitude serve` in `python/`.

## 16. Key flows

### 16.1 Password sign-in and renewal

```mermaid
sequenceDiagram
    participant U as Browser
    participant S as Web server
    participant P as PAM
    participant F as spent_tokens.json
    U->>S: POST os_user/token {password}
    S->>S: lockout check
    S->>P: authenticate the server account
    P-->>S: yes
    S-->>U: TokenPair
    U->>S: GET … with the access token
    S-->>U: 401 once it has expired
    U->>S: POST tokens/refresh {refresh_token}
    S->>S: signature, type, expiry, still admitted?
    S->>F: spend the token id
    alt first use
        S-->>U: new TokenPair
        U->>S: repeat the request
    else used before
        F-->>S: end the whole sign-in
        S-->>U: 401, sign in again
    end
```

### 16.2 Microsoft sign-in

```mermaid
sequenceDiagram
    participant U as Browser
    participant S as Web server
    participant M as Microsoft
    U->>S: GET msal/login
    S-->>U: 303 to Microsoft, msal cookie
    U->>M: sign in
    M-->>U: redirect to msal/callback
    U->>S: GET msal/callback with the cookie
    S->>M: trade the code (10 s limit)
    M-->>S: identity claims
    S->>S: directory and allowed list
    S-->>U: 303 to /?code=…, code cookie
    U->>S: POST tokens/exchange {code} with the cookie
    S-->>U: TokenPair
```

### 16.3 Changing a note in the web app

```mermaid
sequenceDiagram
    participant U as Browser
    participant S as Web server
    participant D as Notes folder
    U->>S: GET note
    S-->>U: content, revision
    U->>S: POST checkout
    S->>D: write the check-out record
    S-->>U: Note with a lock of mine
    U->>U: type; keep a draft in the tab
    U->>S: POST image (bytes)
    S->>D: write into note.assets
    S-->>U: Markdown link
    U->>U: put the link into the text
    U->>S: PUT note {content, revision}
    alt revision still matches
        S->>D: replace the file
        S-->>U: Note with the new revision
    else changed meanwhile
        S-->>U: 409, the user chooses
    end
    U->>S: POST checkin
```

### 16.4 Receiving DICOM instances

```mermaid
sequenceDiagram
    participant C as Caller
    participant L as Listener
    participant A as Archive
    C->>L: connect (TLS handshake if on)
    C->>L: A-ASSOCIATE (calling, called)
    L->>L: AE title, caller, profile, room
    alt refused
        L-->>C: A-ASSOCIATE-RJ
    else accepted
        L-->>C: A-ASSOCIATE-AC
        loop each instance
            C->>L: C-STORE
            L->>L: UID, SOP class, free space
            L->>A: store, under the archive lock
            L-->>C: status
        end
        C->>L: release
    end
```

### 16.5 Releasing

```mermaid
sequenceDiagram
    participant O as Owner
    participant K as squash-funday-to-evolution
    participant G as git
    O->>K: run on funday, clean tree
    K->>G: docs fresh? versions agree? tag free?
    K->>G: funday-backup = funday
    K->>K: tests, lint, build, secret scan
    K->>G: release.sh squash: one commit on evolution, minor bump, tag
    K->>G: release.sh reset: funday = evolution
    K-->>O: push commands to run
```

## 17. Command trees

Both apps have the same tree. `--profile` / `-p` comes before the command.

```text
<app> [-p PROFILE]
  status
  paths
  overview
  serve
  fastapi
    settings
    auth
      settings
      keys
        generate --out FILE [--label TEXT]
        add FILE [--label TEXT]
        list
        remove KEY_ID
  core
    config
      list
      show NAME
      set NAME (--json TEXT | --json-file FILE)
  config                                  the profile's documents
    list
    show NAME
    set NAME (--json TEXT | --json-file FILE)
  profile
    list
    current
    create NAME
    clone SOURCE NEW_NAME
    delete NAME [--yes]
    reset NAME [--yes]
  notes                                   -l core | profile:NAME | external:NAME
    list
    show PATH [--visibility]
    write PATH (--text TEXT | --file FILE) [--visibility]
    edit PATH [--visibility]
    checkout PATH [--visibility]
    checkin PATH [--visibility] [--force]
    delete PATH [--visibility] [--yes]
    image PATH FILE [--visibility]
    export PATH [--visibility] [--format svg|png] [--out FOLDER]
    visibility PATH private|shared
    locations
      list
      add NAME FOLDER [--writeable]
      remove NAME
  dicom
    syntaxes
    render FILE [--out PNG] [--frame N] [--center C --width W]
    archive
      copy SOURCE DESTINATION [filters] [--dry-run] [--overwrite]
      move SOURCE DESTINATION [filters] [--dry-run] [--overwrite] [--yes]
    scu                                   uses the profile's settings
      echo [remote]
      store PATHS... [remote] [--transfer-syntax UID]...
      find [filters] [remote] [--query-model] [--query-retrieve-level]
      get [filters] [remote] [--query-model] [--query-retrieve-level] [--transfer-syntax]...
      move --destination AE [filters] [remote] [--query-model] [--query-retrieve-level]
    scp                                   the listener, a core setting
      serve
      enable
      disable
      settings
        set [--host] [--port] [--timeout] [--max-pdu-length] [--maximum-associations]
            [--transfer-syntax]... [--repo-type] [--tls-certfile] [--tls-keyfile] [--tls-cafile]
            [--tls-require-client-cert | --no-tls-require-client-cert] [--min-free-mb]
      ae
        list
        add AE_TITLE [PROFILE] [--transfer-syntax]... [--repo-type]
        remove AE_TITLE
        callers
          list AE_TITLE
          add AE_TITLE [CALLER...] [--host ADDRESS] [--allow-any]
          remove AE_TITLE [CALLER...] [--host ADDRESS] [--allow-any]
        destinations
          list AE_TITLE
          add AE_TITLE DESTINATION HOST PORT [--tls] [--transfer-syntax]...
          remove AE_TITLE DESTINATIONS...
```

- *filters*: `--patient-id`, `--patient-name`, `--study-instance-uid`, `--series-instance-uid`,
  `--sop-instance-uid`, `--modality`, `--study-date`. An empty filter is refused.
- *remote*: `--host`, `--port`, `--remote-ae-title`, `--local-ae-title`.

The Python scripts are `solitude = solitude.cli:app` and `multitude = multitude.cli:app`; both also
run as `python -m`.

## 18. Tests

| Where | Runner | Command |
| --- | --- | --- |
| `python/tests/` (library, `api/`, `dicom/`, release scripts, versions, licenses) | pytest with branch coverage | `uv run --no-sync pytest -q`, `ruff check .`, `ruff format --check .`, `uv lock --check` |
| `react/src/**/*.test.ts` | `node --test`, jsdom | `npm test`, `npm run build` |
| `chromium/src/` | `node --test` | `npm test`, `npm run typecheck`, `npm run build` |
| `workbench/src/**/*.test.ts` | `node --test` | `npm test`, `npm run typecheck`, `npm run build` |

A Python test fails when a server or listener thread dies with an exception. jsdom does not behave
like a browser for focus, the order of listeners, key commands in the Rich editor or drag and drop;
changes there also need a real browser.

## 19. Known gaps

`docs/REPO_REVIEW.md` is the list of open review findings. Beyond it, by design or not yet built:

- AE titles and addresses are the only DICOM identity without TLS client certificates.
- DICOM queries have no date ranges, no `ModalitiesInStudy`, and no worklist, commitment or
  print services.
- In the hierarchical layout, finding one instance looks in every series folder.
- Sign-in state other than used refresh tokens is in memory: one server process per app.
- Password sign-in needs Linux and PAM. Microsoft sign-in has only been tested against a stand-in.
- Installing and running are supported on Ubuntu and Debian only.
- The browser extension does nothing but show its name.
- No container, service unit or CI.
- Python dependencies are not audited.
