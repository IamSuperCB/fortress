# Architecture

Generated from commit 8461b69 on 2026-12-30.

Fortress is one repository (GPL-3.0-only) holding a Python library with two applications built on it, the web UI they
serve, a VS Code extension that runs them, a browser-extension skeleton, and the tooling of its release model. It runs
on one Linux machine (WSL included), for its owner and, in one of the two apps, a few others.

**Contents**

1. Overview and component map
2. Repository layout, build and deployment
3. Core library
4. Configuration and persistence
5. Authentication and security
6. Web server and HTTP API
7. Notes
8. DICOM
9. Informatics
10. Vendors: Sectra
11. Web UI
12. Workbench
13. Browser extension
14. Command trees
15. Development, tests and release tooling
16. Known gaps

## 1. Overview and component map

Two applications, **`solitude`** (a single user: whoever signs in is the owner) and **`multitude`** (several users: only
the server's own account is the owner), are the same code with another name. Each has its own data folder, ports and
settings. Everything they do is in the `iamsupercb` library and is reached three ways: the command line, the HTTP API,
and the DICOM listener.

```mermaid
flowchart LR
    subgraph Clients
        CLI["solitude / multitude<br/>command line"]
        UI["Web UI (react/)"]
        WB["Workbench (VS Code)"]
        CR["Browser extension<br/>(skeleton)"]
    end
    subgraph Server["One server process per app"]
        API["FastAPI<br/>/api and the built UI"]
        SCP["DICOM listener"]
    end
    subgraph Library["iamsupercb"]
        CORE["core: paths, config,<br/>profiles, locks"]
        NOTES["notes"]
        DICOM["dicom"]
        INFO["informatics"]
        VEND["vendors/sectra"]
    end
    DATA[("~/.local/share/iamsupercb")]
    PACS[("Other DICOM systems<br/>(modalities, PACS)")]
    VIEWER["Sectra Uniview"]
    MS["Microsoft Entra ID"]

    CLI --> Library
    UI -- "HTTP(S), bearer token" --> API
    WB -- "overview, serve, checks" --> CLI
    WB -- "health probe" --> API
    API --> Library
    API -- hosts --> SCP
    SCP --> DICOM
    CORE --> DATA
    NOTES --> CORE
    DICOM --> CORE
    INFO --> DICOM
    INFO --> VEND
    VEND --> DICOM
    DICOM -- "C-ECHO, STORE, FIND, GET, MOVE" --> PACS
    PACS -- "associations" --> SCP
    UI -- "sealed launch URL" --> VIEWER
    API -- "sign-in (msal)" --> MS
```

Informatics depends on the Sectra launcher for one rule only: an identifier a launch could not carry is not stored.

## 2. Repository layout, build and deployment

| Folder | What |
| --- | --- |
| `python/` | A `uv` project (`iamsupercb`, Python ≥3.12, hatchling) with packages `src/iamsupercb`, `src/solitude`, `src/multitude`, and `tests/` |
| `react/` | The web UI (npm) |
| `workbench/` | The VS Code extension (npm) |
| `chromium/` | The browser extension (npm) |
| `.claude/` | Instructions, skills and release scripts |
| `.dotfiles/` | `install-ubuntu.sh` |
| `docs/` | Documentation |
| `docker/` | Nothing yet (`secrets/` and `certs/` are ignored) |
| `media/`, `fortress.code-workspace` | A picture, and the VS Code workspace |

**Dependencies.** Runtime: `cryptography`, `fastapi`, `msal`, `pydantic` 2, `pydicom`, `pyjwt`, `pynetdicom`,
`python-pam`, `typer`, `uvicorn`. The extra `imaging` (numpy, Pillow, pyjpegls, pylibjpeg with its libjpeg, openjpeg and
rle plugins) is needed to draw and convert images; the `dev` group includes it, with `httpx2`, `pytest`, `pytest-cov`
and `ruff`. Node projects need Node ≥22.18.

**Install.** `.dotfiles/install-ubuntu.sh` (Ubuntu or Debian) checks git, curl, uv, Python ≥3.12 and Node ≥22.18, then
each project's dependencies (`uv sync --locked`, `npm ci`), installing only what is missing. `--check` changes nothing
and exits 1 when something is missing; `--no-project` skips the dependencies.

**Versions.** One version for the whole repository, written by `.claude/scripts/bump-version.sh` into
`python/pyproject.toml`, `python/uv.lock`, the three `__version__`, each npm `package.json` and lock file,
`chromium/public/manifest.json` and the Workbench's view title; `tests/test_versions.py` checks they agree.

**Deployment topology.** There are no containers, services or CI. A person runs the server in a terminal or from the
Workbench:

| Process | Listens on | Started by |
| --- | --- | --- |
| `solitude serve` | `127.0.0.1:8000` (HTTP, or HTTPS with a certificate); DICOM `127.0.0.1:11112` when enabled | terminal or Workbench |
| `multitude serve` | `127.0.0.1:8001`; DICOM `127.0.0.1:11113` when enabled | the same |
| `<app> dicom scp serve` | the DICOM port only | terminal |
| `npm run dev` | Vite's development server, proxying `/api` | terminal or Workbench |

The built UI (`react/dist`) is served by the app when the package runs from this repository, or from `spa_dist_dir`.
Reaching a server from another machine takes a non-loopback `host` and, to keep names and images private, TLS.

## 3. Core library (`python/src/iamsupercb/`)

Importing a module creates nothing and reads nothing. Heavy libraries (`pydicom`, `pynetdicom`, Pydantic models of the
command line) load only inside the functions that need them.

| Module | Holds |
| --- | --- |
| `errors`, `clikit`, `log`, `osinfo` | The error hierarchy, command-line helpers, logging, the system and account |
| `paths`, `permissions`, `locks` | Where data lives, owner-only files and atomic writes, a cross-process lock |
| `config`, `documents`, `profiles` | JSON documents and redaction, the documents with a model, named profiles |
| `commands`, `overview`, `lifecycle` | The command line both apps share, the Workbench's summary, stopping a service |
| `notes`, `dicom`, `informatics`, `vendors`, `fastapi` | The features (§6 to §10) |

`solitude/cli.py` and `multitude/cli.py` are each `app = typer.Typer(no_args_is_help=True)` followed by
`register(app, "<name>")`; `python -m <name>` works through `__main__.py`. `iamsupercb`, `solitude` and `multitude`
each define `__version__`.

### 3.1 Errors (`errors.py` and the subpackages)

Every error that may be shown to a user is a `CoreError`. Messages never carry a document's content, a secret, patient
data or (in DICOM) a path.

| Error | Base | Raised by |
| --- | --- | --- |
| `ConfigNotFoundError`, `ConfigInvalidError`, `ProfileError`, `StorageError` | `CoreError` | core |
| `PortUnavailableError` | `CoreError`, `RuntimeError` | `lifecycle`, the server, the listener |
| `NoteError` → `NoteNotFoundError`, `NoteExistsError`, `NoteConflictError`, `NoteLockedError`, `NoteForbiddenError`, `NoteTooLargeError`, `NoteTypeError` | `CoreError` | notes |
| `DicomError` → `DicomStoreError`, `DicomNotFoundError`, `DicomConflictError`, `DicomServerError`, `InvalidValueError` (also `ValueError`) → `InvalidQueryError` | `CoreError` | DICOM |
| `WorklistError` → `WorklistNotFoundError`, `WorklistExistsError`; `TeachingError` → `TeachingNotFoundError`, `TeachingExistsError`, `TeachingForbiddenError` | `CoreError` | informatics |
| `LauncherError` → `UnsealError` → `ExpiredError` | `CoreError` | Sectra |
| `SignInFailed`, `MethodUnavailable`, `TokenError`, `LockedOut`, `MsalError` → `MsalForbidden` | `CoreError` | sign-in |

`clikit`: `fail(message)` prints one line (whitespace collapsed) to stderr and exits 1; `cli_errors()` turns a
`CoreError` into that; `echo_json(value)` prints `json.dumps(value, indent=2, ensure_ascii=False, default=str)`;
`printable(value)` replaces every non-printable character of text made elsewhere with `?`.

### 3.2 Where data lives (`paths.py`)

```text
<base>/iamsupercb/<app>/            base = $XDG_DATA_HOME if absolute, else ~/.local/share
  core/{config,ephemeral}           once per app
  profiles/<profile>/{config,ephemeral}
```

- Names of apps, profiles and documents match `[A-Za-z0-9_-]+`.
- `use_app(name)` only chooses; the folders (core and `default`) are made on the first use of `app_root()`, so asking
  for help makes none.
- Profile names ignore case: `find_folder` returns the exact spelling if present, else the first that matches in any
  case. `default` (`DEFAULT_PROFILE`) always exists.
- A *scope* is `paths.CORE`, a profile's name, or `None` for the active profile (`use_profile`, `active_profile`).
  `config_dir(scope)` and `ephemeral_dir(scope)` are the two folders of one.
- `MULTI_USER_APPS = {"multitude"}` is what the code tests to decide that one user is not the owner of everything.

### 3.3 Owner-only files (`permissions.py`, `locks.py`)

- `restrict_to_owner(path, is_dir)` sets 0700 or 0600, reads the mode back and returns `False` with a warning if group
  or others still have any bit (a Windows drive under WSL ignores `chmod`).
- `make_private_dirs(path, within=None)` creates missing folders as 0700 and never creates `within` or anything above
  it.
- `create_private_file(path, data)` uses `O_EXCL`, never replaces, refuses when the file can't be made private, and
  removes a half-written file.
- `staged(path, content, must_be_private=True)` yields a temporary file `.*.tmp` beside `path`, restricted before the
  content is written and flushed with `fsync`; the caller renames or links it into place.
- `locks.locked(path)` holds `flock(LOCK_EX)` on a lock file, creating it 0600.

### 3.4 Config documents (`config.py`, `documents.py`)

A document is `<scope>/config/<name>.json` (name lower-cased): a JSON object written with indent 2, `ensure_ascii`
off, `allow_nan` off and a trailing newline, atomically.

- **Reading** refuses anything that is not a UTF-8 JSON object: bad JSON, lone surrogates, numbers too long to read,
  or nesting deeper than `MAX_DEPTH = 100`. A missing file is `ConfigNotFoundError`.
- **Writing** (`save_config`) replaces the whole document and never creates a profile.
- **Seeding** (`load_or_seed_config(name, default_factory, logger, scope)`) is first-write-wins: the temporary file is
  hard-linked into place (on a filesystem without hard links, renamed while the folder is `flock`ed), then the file is
  read back, so two processes end with the same document.
- `RESERVED_NAMES = {"fastapi_auth", "fastapi_keys"}` are core documents that `core config set` refuses and the
  overview leaves out.

**Redaction** (`redact_sensitive_values(value, named=())`) returns a copy fit to show, with `<redacted>` for:

- anything with `get_secret_value` (Pydantic `SecretStr`);
- a key whose lower-case form without `_` and `-` contains `apikey`, `authorization`, `credential`, `passfile`,
  `passphrase`, `passwd`, `password`, `private`, `secret` or `token`, or that has `pass` or `pwd` as a whole word of a
  snake or camel name;
- inside strings: a password or a user-only token in a URL, `Bearer` tokens, and query parameters with a sensitive
  name or named `auth`, `code`, `key`, `pwd`, `sig` or `signature`.

Keys listed in `named` hold maps under names the user chose (AE titles, registered folders), which are not read as
secret names.

**Documents with a model** (`documents.MODELS`, keyed by `(is_core, name)`): core `fastapi`, `fastapi_auth`, `notes`,
`dicom_scp`; profile `dicom_scu`, `informatics`, `vendors`, `vendor_sectra`. `check_document` validates one before it
is written and names the bad fields, never their values. `shown_document` shows what the file holds through the model
(`exclude_unset=True`) so secret types are honoured; a document without a model is redacted as raw JSON.
`changing(name, scope)` is the lock held while replacing `dicom_scp` or `notes`, which their own commands also change.
`from_environment(model, prefix, exclude)` reads `<PREFIX><FIELD>` variables; a list field takes a JSON list or
comma-separated text.

### 3.5 Profiles (`profiles.py`)

| Operation | Rules |
| --- | --- |
| `create_profile(name)` | Under the lock `core/ephemeral/profiles.lock`; refuses a name that exists in any case, and `default` |
| `clone_profile(source, new)` | Copies the config documents only; removes the new profile if a copy fails |
| `delete_profile(name)` | Refused for `default`, the profile in use, a profile folder that is a link, or one an AE title of `dicom_scp` serves (checked again under the listener's lock) |
| `reset_profile(name)` | Refused for the profile in use or a linked folder; removes everything inside |

`profile_names()` is sorted ignoring case.

### 3.6 Shared command wiring (`commands.py`)

The root callback takes `--profile`/`-p` (environment `IAMSUPERCB_PROFILE`, default `default`), configures logging at
`info` and calls `use_app`. Commands in `CORE_COMMANDS = {status, serve, fastapi, core, notes, dicom, overview}` do not
require the profile to exist; `profile` carries on as `default` when it is missing, so it can be created; every other
command fails on a missing profile. `dicom` subgroups that act on a profile select it themselves from `context.obj`.
`core config set` and `config set` require exactly one of `--json` and `--json-file` (read as `utf-8-sig`).

`overview` prints, and writes nothing to produce (it peeks at settings without seeding them):

```json
{"app": "solitude",
 "server": {"host": "127.0.0.1", "port": 8000, "tls_certfile": "", "error": null},
 "dicom_scp": {"enabled": false, "host": "127.0.0.1", "port": 11112, "tls": false,
               "ae_titles": [{"ae_title": "SOLITUDE", "profile": "default"}], "error": null},
 "core": {"config_dir": "...", "ephemeral_dir": "...", "documents": [{"name": "fastapi", "file": "..."}]},
 "profiles": [{"name": "default", "config_dir": "...", "ephemeral_dir": "...", "documents": []}]}
```

`server` or `dicom_scp` is `{"error": "<why>"}` when its document can't be used. `tls_certfile` is made absolute.

### 3.7 Lifecycle, logging and the system

- `ensure_port_available(host, port)` binds every address the host resolves to (with `SO_REUSEADDR`) and raises
  `PortUnavailableError`.
- `run_until_stopped(label, tick, interval)` (main thread) calls `tick` every `interval` seconds. Ctrl+C asks
  `Stop <label>? [Y/n]` while `tick` goes on; anything but `n`/`no` stops, as does a second Ctrl+C, a background
  terminal job, or `SIGTERM` (at once). `ask_to_exit(loop, label, decided)` is the same question on an asyncio loop.
- `configure_logging(level)` logs to stderr as `%(asctime)s %(levelname)s %(name)s: %(message)s`; `level` is
  `critical`, `error`, `warning`, `info`, `debug` or `trace` (as `debug`) and applies to the `iamsupercb` logger;
  other packages log from warnings.
- `osinfo.current()` (cached) is `OSInfo(family: windows|macos|linux|other, version, distro, is_wsl2, username)`;
  `username` comes from the effective uid, not the environment.

## 4. Configuration and persistence

There is no database server. Everything is files under the app's folder, owner-only (§3.3):

```text
<base>/iamsupercb/<app>/
  core/config/        fastapi.json  fastapi_auth.json  fastapi_keys.json  notes.json  dicom_scp.json
  core/ephemeral/     spent_tokens.json  *.lock  notes/  notes_private/  notes_locks/  notes_owners.json
  profiles/<p>/config/       dicom_scu.json  informatics.json  vendors.json  vendor_sectra.json  (any other name)
  profiles/<p>/ephemeral/    dicom/archive/  informatics/{worklists,teaching}/  notes/  notes_private/
                             notes_locks/  notes_owners.json
```

A document that is missing means its defaults. Most are written ("seeded") the first time the value is needed, from
their `IAMSUPERCB_…` variables; after that the variables have no effect. `peek` reads (used by `overview`, the unseal
route and others) create nothing. A document with a model refuses unknown fields.

### 4.1 Settings documents

| Document | Scope | Model | Made | Fields and defaults |
| --- | --- | --- | --- | --- |
| `fastapi` | core | `FastapiSettings` | seeded | §6.1 |
| `fastapi_auth` | core | `AuthSettings` | seeded, with a new secret | below |
| `fastapi_keys` | core | — | by `fastapi auth keys` | §5.1 |
| `notes` | core | `NotesSettings` | by `notes locations add` | §7.1 |
| `dicom_scp` | core | `ScpSettings` | seeded | §8.4 |
| `dicom_scu` | profile | `ScuSettings` | seeded | §8.4 |
| `informatics` | profile | `InformaticsSettings` | seeded | §9.2 |
| `vendors` | profile | `VendorsSettings` | by `config set` | §10.1 |
| `vendor_sectra` | profile | `SectraSettings` | seeded | §10.2 |

A profile or the core may hold further documents under any name: `config set` stores any JSON object, and `show`
redacts it by key names.

**`fastapi_auth`** (`AuthSettings`, extra keys refused):

| Field | Default | Rules |
| --- | --- | --- |
| `jwt_secret_key` | 64 random bytes, URL-safe | required, ≥32 characters |
| `jwt_algorithm` | `"HS256"` | `HS256`, `HS384`, `HS512` |
| `issuer` | `"iamsupercb"` | |
| `access_expire_minutes`, `refresh_expire_minutes`, `session_expire_minutes` | `30`, `10080`, `43200` | > 0 |
| `challenge_ttl_seconds` | `60` | > 0 |
| `login_max_attempts`, `login_lockout_seconds` | `5`, `60` | > 0; ≥ 0 |
| `os_user_enabled`, `ed25519_enabled`, `msal_enabled` | `true`, `true`, `false` | |
| `msal_client_id`, `msal_tenant_id`, `msal_client_secret` | `""` | all three needed when `msal_enabled`; tenant id `[A-Za-z0-9.-]*` |
| `msal_redirect_uri` | `""` | `""` = built from the address |
| `msal_scopes`, `msal_allowed_users` | `[]` | |

### 4.2 Data files

| File | Written by | Shape |
| --- | --- | --- |
| `core/ephemeral/spent_tokens.json` | sign-in | §5.2 |
| `notes*/…`, `notes_owners.json`, `notes_locks/*.json` | notes | §7 |
| `dicom/archive/` with its marker, index and lock | DICOM | §8.1 |
| `informatics/worklists/<sha256>.json` | worklists | §9.1 |
| `informatics/teaching/<id>.json` | teaching | §9.1 |

The browser keeps its own few values (§11.7).

### 4.3 Environment variables

| Variable | Effect |
| --- | --- |
| `XDG_DATA_HOME` | The base folder, if absolute |
| `IAMSUPERCB_PROFILE` | The active profile when `--profile` is not given |
| `IAMSUPERCB_FASTAPI_<FIELD>` | Seeds `fastapi` |
| `IAMSUPERCB_FASTAPI_AUTH_<FIELD>` | Seeds `fastapi_auth` (not `jwt_secret_key`) |
| `IAMSUPERCB_DICOM_SCP_<FIELD>` | Seeds `dicom_scp` (not `ae_titles`) |
| `IAMSUPERCB_DICOM_SCU_<FIELD>` | Seeds `dicom_scu` |
| `IAMSUPERCB_INFORMATICS_<FIELD>` | Seeds `informatics` |
| `IAMSUPERCB_VENDORS_SECTRA_<FIELD>` | Seeds `vendor_sectra` |
| `VISUAL`, `EDITOR` | The editor of `notes edit` |

A list field takes a JSON list or comma-separated text.

## 5. Authentication and security

### 5.1 Ways of signing in

| Method id | Proof | Principal (`subject`, `display`) | Switch |
| --- | --- | --- | --- |
| `os_user` | The password of the account the server runs as, checked by PAM (service `login`, `resetcreds=False`); Linux only | `os:<account>`, account | `os_user_enabled` |
| `ed25519` | A signature over a challenge by a registered key | `ed25519:<key_id>`, the key's label or id | `ed25519_enabled` |
| `msal` | Microsoft Entra ID authorization-code flow | `msal:<oid>`, the `name`, `preferred_username` or matched entry | `msal_enabled` |

A `Principal` is `{subject, method, display, admitted_as = ""}`; `admitted_as` is the allowed-list entry that let a
Microsoft user in. The routes of a method that is off answer `404`. `GET /api/core/auth/methods` lists
`{id, enabled, available, username, reason}` for all three.

**Password.** `LoginLockout` counts attempts before trying them; after `login_max_attempts` (5) further ones are
refused for `login_lockout_seconds` (60); a success resets the count. Errors: `503` unavailable, `429` locked out,
`401 Wrong password.`

**Key.** `POST ed25519/challenge {key_id}` (pattern `^[A-Za-z0-9_-]{1,64}$`) answers `{challenge_id, nonce, issuer}`
for *any* id, so ids can't be probed. The client signs exactly
`iamsupercb-ed25519-challenge\n<issuer>\n<key_id>\n<nonce>` and posts `{challenge_id, signature}` (base64). A
challenge lives `challenge_ttl_seconds` (60) and is used up whatever happens. Keys are the core document
`fastapi_keys`: `{"<16 hex id>": {"public_key": "<base64 of the raw 32 bytes>", "label": str}}`, changed under
`core/config/.fastapi_keys.lock` and read on every use. A public key may be given as PEM, an OpenSSH line or base64.
Generated private keys are unencrypted PKCS8 PEM, written with `create_private_file`.

**Microsoft.** The client is `msal.ConfidentialClientApplication` with a token cache that keeps nothing,
`offline_access` excluded and a 10 s timeout, authority `https://login.microsoftonline.com/<tenant id>`. It is built on
first use. A user is admitted only if the `tid` claim equals `msal_tenant_id` and `oid` or `upn` is on
`msal_allowed_users` (case ignored; never `preferred_username` or `email`; an empty list admits nobody).

```mermaid
sequenceDiagram
    participant B as Browser (web UI)
    participant S as Server
    participant M as Microsoft
    B->>S: GET /api/core/auth/methods/msal/login
    S-->>B: 303 to Microsoft, cookie iamsupercb_msal_APP (state binding, 600 s)
    B->>M: sign in
    M-->>B: redirect to .../msal/callback?code&state
    B->>S: GET callback (with the cookie)
    S->>M: acquire_token_by_auth_code_flow
    S-->>B: 303 /?code=ONE_TIME, cookie iamsupercb_code_APP (Strict, 60 s)
    B->>S: POST /api/core/auth/tokens/exchange {code} (with the cookie)
    S-->>B: TokenPair
```

The redirect URI is `msal_redirect_uri`, else `<http|https>://<host>:<port>/api/core/auth/methods/msal/callback` with
`localhost` for a loopback or wildcard host. `login` on `127.0.0.1` first moves the browser to `localhost`, so the
cookie reaches the callback. Failures redirect to `/?auth_error=failed` or `/?auth_error=forbidden`.

### 5.2 Tokens

JWTs signed with `jwt_secret_key` (`HS256`, `HS384` or `HS512`). Claims: `iss` (`<issuer>:<app>`, so one app's tokens
mean nothing to another), `sub`, `amr` (method), `display`, `via` (admitted_as), `type` (`access` or `refresh`), `jti`,
`sid` (the sign-in), `auth_time`, `iat`, `exp`. Lifetimes: access 30 min, refresh 7 days; no token outlives
`auth_time + session_expire_minutes` (30 days). `TokenPair` is
`{access_token, refresh_token, expires_in, token_type: "bearer"}`.

- **Refresh** works once. The method must still be on and the holder still admitted (same server account, key still
  registered, user still on the list). A used refresh token that comes back ends the whole sign-in.
- **Sign out** (`POST tokens/logout {refresh_token}`, `204` even for a token it can't read) ends the sign-in; an access
  token already issued works until it expires.
- Used token ids and ended sign-ins are kept in `core/ephemeral/spent_tokens.json` as `{"<jti>": expires,
  "ended:<sid>": ends}` (Unix seconds), pruned on write, under `spent_tokens.lock`. A file that can't be read is an
  error, not an empty list.
- Short-lived values (challenges, one-time codes, Microsoft flows) are in memory (`ExpiringStore`, at most 1000,
  taken once), so a restart drops them.

### 5.3 First-run secrets

`fastapi_auth` is seeded once from `IAMSUPERCB_FASTAPI_AUTH_<FIELD>` with a new 64-byte URL-safe `jwt_secret_key`
(the environment never supplies it). `core config set` refuses it and `fastapi_keys`; change it by editing the file and
restarting.

### 5.4 Protections

- `require_auth` reads `Authorization: Bearer`, else `401` with `WWW-Authenticate: Bearer`.
- Everything under `/api/core/auth`, every signed-in route and every profile route answers `Cache-Control: no-store`.
- A `422` lists `{loc, msg, type}` only, never what was sent. A `CoreError` outside notes is logged and answered
  `500 {"detail": "The server can't use its data."}`.
- The access log has no query strings. Telemetry is off. Request bodies are limited to 11 MiB.
- On a loopback host, `TrustedHostMiddleware` allows only `localhost`, `127.0.0.1`, `[::1]` and the configured host
  (against DNS rebinding), and `/docs` and `/redoc` exist; on other hosts they don't.
- The UI's page carries a Content Security Policy that allows only the app's own scripts and forbids framing (§6.3).
- Files are owner-only (§3.3); secrets are redacted wherever settings are shown (§3.4).

### 5.5 Who may see what (the owner rule)

In a multi-user app (`multitude`), the **owner** is only the server's own account signed in with its password
(`os_user`); a key or Microsoft user is someone else. In `solitude` anyone signed in is the owner. `require_owner`
answers `403 Only the server's own account can see this.`

| Owner only | Everyone signed in |
| --- | --- |
| core settings, paths, config; profile paths and config; the DICOM listener and every archive route; searching and retrieving studies; registered note folders | health (no sign-in), osinfo, profile names, core and profile notes, worklists, teaching files, informatics settings and status, vendors |

Within what everyone has, a PACS user name other than one's own needs the owner (§10.4). Notes and worklists are per
user; private notes are private **in the web app only**, as they are files of the server's account.

### 5.6 The one route without sign-in

`GET /api/profiles/{profile}/vendors/sectra/unseal` opens a sealed query for whoever holds it: it can't be made without
the shared secret, so it is its own proof. Anyone who can reach the server with a URL younger than `max_age_seconds`
can therefore read the identifiers in it (§10.6).

### 5.7 Data at rest

Patient data in DICOM archives, index files, worklists and teaching files is **not encrypted**, only owner-readable.
Logs carry AE titles, addresses, profile names, instance UIDs, counts and user subjects, never patient names or IDs,
note content, paths in DICOM errors, or secrets.

## 6. Web server and HTTP API (`fastapi/`)

### 6.1 Settings (`fastapi` core document, `FastapiSettings`, extra keys refused)

| Field | Default | Meaning |
| --- | --- | --- |
| `host` | `127.0.0.1` | Bind address |
| `port` | `8000` `solitude`, `8001` `multitude` | 1 to 65535 |
| `log_level` | `info` | `critical`…`trace`; uvicorn gets `debug` for `trace`, which would log queries |
| `tls_certfile`, `tls_keyfile` | `""` | Both or neither (validated) |
| `spa_dist_dir` | `""` | The UI build; empty means `react/dist` when the package runs from this repository |

Seeded once from `IAMSUPERCB_FASTAPI_<FIELD>`; `peek_fastapi_settings()` reads without seeding.

### 6.2 Building and running

`create_app(settings=None, auth=None)` builds a `FastAPI` titled with the app's name and versioned `__version__`, with
`app.state.settings`, `app.state.scp = ScpService()` and `app.state.idp = IdentityProvider(name, auth)`. Exception
handlers: `RequestValidationError` (§5.4), `CoreError` (500), `NoteError` (§7.5). The API router is included at `/api`
and the UI mounted last. Its lifespan runs `host_scp`: it starts the DICOM listener and calls `ScpService.tend()` every
3 s in a thread; a listener that fails is logged and the server carries on.

`serve` loads the settings, refuses TLS files that don't exist, warns when other machines can reach a server without
TLS or when no sign-in method is usable, checks the port, loads the uvicorn config (failing on a bad certificate) and
runs `Server`. `Server` asks `Stop the <app> server? [Y/n]` on Ctrl+C while still answering requests; a second Ctrl+C
means yes; `SIGTERM` stops at once; a server that never started exits `3`.

### 6.3 Serving the UI (`fastapi/spa`)

`SPAStaticFiles` serves the build at `/`; an address without a file suffix that is not under `api`, `docs` or `redoc`
gets `index.html`. Every file gets `X-Content-Type-Options: nosniff` and `Referrer-Policy: no-referrer`; HTML gets
`Cache-Control: no-cache` and the policy below; `assets/` gets `public, max-age=31536000, immutable`.

```text
default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:;
font-src 'self' data:; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'
```

Without a build (`index.html` missing) only the API is served, and that is logged.

### 6.4 Route map

The files under `fastapi/api/` mirror the addresses. All paths begin `/api`. "Owner" is §5.5.

**Core**

| Route | Access | Answers with |
| --- | --- | --- |
| `GET core/health` | open | `{"status": "ok", "version", "app"}` |
| `GET core/auth/methods` | open | `[{id, enabled, available, username, reason}]` |
| `POST core/auth/methods/os_user/token` `{password}` (≤1024) | open | `TokenPair` |
| `POST core/auth/methods/ed25519/challenge` `{key_id}` | open | `{challenge_id, nonce, issuer}` |
| `POST core/auth/methods/ed25519/token` `{challenge_id, signature}` (≤200 each) | open | `TokenPair`; `401 Sign-in failed.` |
| `GET core/auth/methods/msal/login`, `.../callback` | open | `303` |
| `POST core/auth/tokens/exchange` `{code}` (≤200) | code + cookie | `TokenPair`; `401 That sign-in code is not valid.` |
| `POST core/auth/tokens/refresh` `{refresh_token}` (≤4096) | refresh token | `TokenPair`; `401 Your session has ended.` |
| `POST core/auth/tokens/logout` `{refresh_token}` | refresh token | `204` |
| `GET core/auth/principal` | signed in | `{subject, method, display}` |
| `GET core/osinfo` | signed in | `{family, version, distro, is_wsl2, username}` |
| `GET core/settings` | owner | `{fastapi: {…}, fastapi_auth: {…}}` as loaded at start, redacted |
| `GET core/paths` | owner | `{app_root, config_dir, ephemeral_dir}` |
| `GET core/config`, `core/config/{name}` | owner | `{names: [...]}`; the document, redacted (`404` none, `422` bad name or unreadable) |
| `core/notes...` | signed in | §7.5 |
| `core/dicom/scp...` | owner | §8.9 |

**Profiles** (every one signed in; `{profile}` is checked: `422 Invalid profile name.`, `404 No such profile.`)

| Route | Access | See |
| --- | --- | --- |
| `GET profiles` | signed in | `{names: [...]}` |
| `GET profiles/{p}/paths` | owner | `{config_dir, ephemeral_dir}` |
| `GET profiles/{p}/config`, `.../config/{name}` | owner | as the core's |
| `profiles/{p}/notes...` | signed in | §7.5 |
| `profiles/{p}/dicom/archive...` | owner | §8.10 |
| `profiles/{p}/informatics...` | signed in; `studies/...` owner | §9.5 |
| `profiles/{p}/vendors...` | signed in; `sectra/...` needs Sectra on; `unseal` open | §10.6 |

The UI names every endpoint it calls in `react/src/contract.json`, and `python/tests/api/test_contract.py` checks that
the server has each one.

## 7. Notes (`notes/`)

Markdown (`.md`) and text (`.txt`) files of up to 1 MiB, kept as ordinary files. Modules: `safepath` (what a path may
be), `locations`, `locks` (check-outs), `store` (`Notes(location, user)`), `export` (Mermaid), `cli`.

### 7.1 Locations

| Id | Notes under | Check-outs under |
| --- | --- | --- |
| `core` | `core/ephemeral/notes/` | `core/ephemeral/notes_locks/` |
| `profile:NAME` | `profiles/NAME/ephemeral/notes/` | `profiles/NAME/ephemeral/notes_locks/` |
| `external:NAME` | a registered folder | the core's `notes_locks/` |

In a multi-user app, the core and profile locations also have **visibility**: `notes/` holds the shared notes,
`notes_private/<user key>/` each user's private ones, and `notes_owners.json` records `{"<path>": "<subject>"}` for who
created each shared note. A user key is the subject lower-cased with other characters turned to `-` (40 characters) plus
the first 12 hex digits of its SHA-256. The command line's user is `os:<account>`, the same person as signing in with
that account's password.

The core document `notes` (`NotesSettings`, extra keys refused; defaults while it is missing):

| Field | Default | Meaning |
| --- | --- | --- |
| `checkout_hours` | `8` (above 0, at most 720) | How long a check-out lasts |
| `external` | `{}` | `name → {path (required), writeable (false)}` |

A registered folder must exist, be a folder, have a UTF-8 path, and neither hold nor be inside `<base>/iamsupercb`; it
is checked again on every use. Its files keep their own permissions. `add_external` refuses a name already used in any
case. Changes to the document are made under the lock of `core/ephemeral/notes_locks`.

### 7.2 Path rules

A path is relative and `/`-separated: at most 1024 characters, each part at most 255 bytes, not empty, not starting
with `.`, not ending with a dot or space, holding none of `< > : " \ | ? *` or control characters, and not a device name
(`con`, `prn`, `aux`, `nul`, `com1`…`lpt9`, also with superscript digits). Folders ending in `.assets` hold pictures,
never notes. A path is resolved and must stay inside the location; a link must end at a file of the same kind. After
opening (`O_NOFOLLOW | O_NONBLOCK`), `/proc/self/fd` is checked again and only a regular file is read, up to the limit.

### 7.3 Operations (`Notes`)

| Method | Rules |
| --- | --- |
| `list_notes()` | `(notes, truncated)`; at most `MAX_LISTED = 2000`; hidden and `.assets` folders skipped; sorted by path ignoring case |
| `read(path, visibility=None)` | Without a visibility the user's private note is found before a shared one |
| `create(path, content, visibility=None)` | Private by default where there is visibility; refused if the path exists in either |
| `save(path, content, revision, visibility=None)` | Needs a check-out; `NoteConflictError` if the file's SHA-256 is no longer `revision` |
| `delete(path, visibility=None)` | Needs a check-out, and the creator for a shared note; removes the note's pictures (only picture files, and the folder if then empty) |
| `set_visibility(path, to)` | Needs a check-out; taking a shared note private needs its creator; a link can't be moved; already there is a no-op |
| `check_out(path, visibility=None)` | Takes or extends a check-out; refused while another holds it |
| `check_in(path, visibility=None, force=False)` | `force` takes another's; only the command line passes it |
| `add_image(path, name, data, visibility=None)` | Needs a check-out; `.png .jpg .jpeg .gif .webp`, at most 10 MiB, and the bytes must begin as the type does |
| `read_image(path, visibility=None)` | `(bytes, media type)`; `path` from the top of the location |

A new shared note's creator is recorded before the file is put there, so no shared note is ever briefly anyone's. A
shared note with no record is anyone's. Pictures go to `<note file>.assets/`, a taken name gets `-2`, `-3`, …, and the
returned link is `![<stem>](<note file>.assets/<name>)` with the path URL-quoted.

Records and shapes:

| Thing | Shape |
| --- | --- |
| Check-out file `notes_locks/<sha256 of the note's real path>.json` | `{"subject": str, "name": str, "expires": float}`; expired or unreadable means not checked out |
| `Lock` | `{user: str, expires: float, mine: bool}` or `null` |
| `NoteInfo` | `{path, visibility: "private"|"shared"|null, size: int, modified: float, lock}` |
| `Note` | `{path, visibility, content: str, revision: str, modified: float, lock}` |

`visibility` is `null` where a location has none. Times are Unix seconds.

### 7.4 Command line

`notes` commands take `--location`/`-l` (default `core`); `-p` does not choose the location. `write`, `edit`, `delete`,
`image` and `visibility` check the note out for the command and let it go only if the command took it. `write` needs
exactly one of `--text` and `--file`. `edit` opens `VISUAL` or `EDITOR` on a copy in a new private folder; if the edit
is not saved (editor failure, Ctrl+C, bad UTF-8, a conflict) the copy is kept and its path printed. `export` draws every
fenced `mermaid` block with `mmdc` (not installed by this repository) into `<stem>-<n>.svg|png`, 180 s a diagram,
writing nothing unless all succeed.

### 7.5 HTTP

`note_routes(opened)` gives the same routes under `/api/core/notes/{location}` (`core` or `external:NAME`) and
`/api/profiles/{profile}/notes`, all needing sign-in:

| Route | Body or query | Answer |
| --- | --- | --- |
| `GET /files` | | `{notes: [NoteInfo], truncated, writeable, has_visibility}` |
| `GET /note` | `path`, `visibility?` | `Note` |
| `POST /note` | `{path, content = "", visibility?}` | 201 `Note` |
| `PUT /note` | query `path`, `visibility?`; `{content, revision}` | `Note` |
| `DELETE /note` | `path`, `visibility?` | 204 |
| `POST /visibility` | `{path, visibility}` | `Note` |
| `POST /checkout`, `POST /checkin` | `{path, visibility?}` | `Note` |
| `GET /image` | `path`, `visibility?` | the bytes, `Cache-Control: private, no-store`, `X-Content-Type-Options: nosniff` |
| `POST /image` | query `path`, `name`, `visibility?`; the picture as the raw body | 201 `{link, path}` |

`GET /api/core/notes` answers `{"locations": [{id, writeable, has_visibility}]}`: the core, plus the registered folders
for the owner (§5.5). A folder that is gone or no longer allowed is left out with a warning. Others are refused `403`
before an external name is looked up.

Statuses: `NoteForbiddenError` 403, `NoteNotFoundError` 404, `NoteExistsError` and `NoteConflictError` 409,
`NoteTooLargeError` 413, `NoteTypeError` 415, `NoteLockedError` 423, any other `NoteError` 422. The body is
`{"detail": "<message>"}`.

## 8. DICOM (`dicom/`)

One archive per profile, lossless conversion, drawing, asking other systems (SCU) and being asked (SCP). `pydicom`
and `pynetdicom` load only when something needs them. Error messages of this package never hold patient data or a
path. Importing nothing from the web, it is used by the command line, the web server, informatics and the vendors.

| Module | What it does |
| --- | --- |
| `repo/` (`factory`, `protocol`, `filesystem`, `hierarchical`, `index`, `matching`, `files`, `browse`, `transfer`) | The archive |
| `scu/` (`settings`, `association`, `echo`, `store`, `find`, `get`, `move`, `cli`) | Calling other systems |
| `scp/` (`settings`, `ae_titles`, `server`, `service`, `retrieval`, `echo`, `store`, `find`, `get`, `move`, `cli`, `ae_cli`) | The listener |
| `receive` | Keeping an instance a peer sends (C-STORE received, C-GET fetched) |
| `transcode`, `contexts`, `transfer_syntaxes`, `render`, `tls`, `netlog` | Conversion, presentation contexts, drawing, TLS, silencing |
| `remote`, `connection`, `connection_cli` | Peers' AE titles; a profile's connection to another system |
| `sop_classes`, `status`, `errors`, `filter_options`, `cli`, `archive_cli` | Constants, errors and commands |

Errors (all subclass `DicomError`, itself a `CoreError`): `DicomStoreError`, `DicomNotFoundError`,
`DicomConflictError`, `InvalidValueError` (also a `ValueError`), `InvalidQueryError` (an `InvalidValueError`),
`DicomServerError`.

### 8.1 The archive

Under `profiles/<name>/ephemeral/dicom/archive/`, owner-only:

```text
<study>/<series>/<instance>.dcm   layout `hierarchical`, the default
<instance>.dcm                    layout `filesystem`
.iamsupercb-repo.json             {"type": "hierarchical" | "filesystem"}
.iamsupercb-index.sqlite          a cache for queries and listing
.lock                             flock held for changes
```

- `open_repo(root, requested=None, within=None)` makes the folder and records the layout under the lock. The recorded
  layout always wins over `requested` (a warning is logged). Without a record but with contents, the layout is
  inferred (a folder → hierarchical, a `*.dcm` file → filesystem), so nothing is hidden. `within` is a folder it may
  not make: a deleted profile stays deleted.
- `open_existing_repo(root, within=None)` writes nothing and returns `None` when there is no folder.
  `LazyArchive` (from `archive_of(scope)`) makes the folders only on the first `store`.
- A UID names a file only if it matches `[0-9]+(\.[0-9]+)*` and is at most 64 characters; an instance with any other
  is refused.
- `store(dataset, data=None)` writes to a staged file and replaces atomically; copies of the same instance elsewhere
  in the archive are removed. With `data`, those bytes are kept exactly.
- `delete(uid, unchanged_since=None)` returns `False` when the file was stored again since `version(uid)`.
- The hierarchical layout ignores linked study or series folders and refuses to write into one.
- `find(query)` yields the headers of matching instances. The index proposes candidates, the files' headers decide;
  unreadable files are counted and warned about.

**Index** (SQLite, rebuilt when damaged; if it cannot be used every file is read instead):

| Table | Columns |
| --- | --- |
| `folders` | `path` (primary key), `mtime` |
| `files` | `folder`, `name` (together the primary key), `mtime`, `size`, `inode`, `readable`, then `PatientID`, `PatientName`, `StudyInstanceUID`, `SeriesInstanceUID`, `SOPInstanceUID`, `Modality`, `StudyDate`, `AccessionNumber`, `StudyDescription`, `SeriesDescription`, `SeriesNumber`, `InstanceNumber` |

The schema version is `3`. Folders changed within 2 s of being read are read again next time.

**Matching:** `*` and `?` are wildcards, `\` separates alternatives, matching is case-sensitive. Empty values,
sequences, the query level and the character set are not matched. A missing attribute is matched only by `*`. A filter
whose parts are blank is refused ("the … filter is empty"), so an unset shell variable cannot widen a move or delete
to everything.

**Transfer between profiles** (`transfer_between_profiles(source, destination, query, *, move, overwrite,
dry_run)`): everything is found first; an instance the destination has is skipped unless `overwrite`; a move deletes a
source file only after the destination is seen to hold it. Source and destination must differ (conflict).
The result is `Transferred{copied, skipped, failed, removed=0}`, printed as `copied= skipped= failed= removed=`.

### 8.2 Browsing (`repo/browse`)

`Order(sort, descending=False, page=1, size=25)` and `Search(patient_name, patient_id, accession_number, modality,
date)`. Search fields match as case-insensitive substrings; `date` matches the raw `YYYYMMDD` or `YYYY-MM-DD`. Empty
values sort last. Text is cut at 200 characters.

| Function | Result |
| --- | --- |
| `studies(archive, order, search)` | `{studies: [{study_uid, patient_name, patient_id, accession_number, study_date, description, modalities: [str], series: int, instances: int}], total, page, all, left_out}` — `all` counts studies before the search, `left_out` the files that can't be listed |
| `study(archive, study_uid, order)` | `{study, series: [{series_uid, number, modality, description, instances}], total, page}` |
| `series(archive, study_uid, series_uid, order)` | `{study, series, instances: [{instance_uid, number}], total, page}` |
| `tag_lines(path, order)` | `{lines: [{depth, tag, name, vr, value}], total, page}`; sequence items are lines named `Item n`; at most 8 levels and 20 items |
| `frames_of(path)` | `0` when there are no `Rows`/`Columns` |
| `zipped(rows)` | a streamed zip of `<series>/<instance>.dcm`, deflate level 1 |
| `remove(archive, uids)` | `{removed: int, failed: int}` |

A missing archive lists as empty.

### 8.3 Transfer syntaxes, conversion and drawing

- A syntax may be named by UID, name or keyword (`dicom syntaxes` lists them). An empty list means every one.
- `transcode` converts only to Explicit or Implicit VR Little Endian, RLE Lossless, JPEG-LS Lossless or JPEG 2000
  Lossless. It keeps the pixel values and the SOP Instance UID, does not convert color spaces, writes planar color by
  pixel, and verifies a compressed result by decoding it. JPEG codecs refuse data with bits above *Bits Stored*.
- Sending picks: the instance's own syntax if the peer took it, else uncompressed, else a lossless one.
- `render_png(dataset, frame=0, window=None)` needs the `imaging` extra. `window` is `(center, width)`; otherwise the
  file's window with its `VOILUTFunction` (`LINEAR`, `LINEAR_EXACT`, `SIGMOID`) or VOI LUT is used. Palette and RGB
  images are drawn in color; `MONOCHROME1` is inverted.

### 8.4 AE titles and settings

An AE title is 1–16 printable ASCII characters, without `\` or `/`, no space at either end, not `.` or `..`.

**Listener** — the core document `dicom_scp` (`ScpSettings`, extra keys refused):

| Field | Default | Rules; what `null` means |
| --- | --- | --- |
| `enabled` | `false` | null = default |
| `host` | `"127.0.0.1"` | ≤253, `[A-Za-z0-9._:%-]+` |
| `port` | `11112` (solitude), `11113` (multitude) | 1–65535 |
| `timeout` | `30` | ≥1 (seconds; association, DIMSE, network and connect) |
| `max_pdu_length` | `16382` | ≥0 |
| `maximum_associations` | `10` | ≥1 |
| `transfer_syntaxes` | `[]` (all) | null = default |
| `repo_type` | `"hierarchical"` | or `"filesystem"`; null = default |
| `tls_certfile`, `tls_keyfile`, `tls_cafile` | `""` | a key or CA file needs the certificate; null = default |
| `tls_require_client_cert` | `true` | |
| `min_free_mb` | `1024` | ≥0; `0` sets no limit; null = default |
| `ae_titles` | `{"<APPNAME upper, 16>": {"profile": "default"}}` | name → entry below |

Each AE title entry (`AeTitle`, extra keys refused):

| Field | Default | Rules; what `null` means |
| --- | --- | --- |
| `profile` | required | a profile name |
| `allowed_callers` | `[]` | `{ae_title, host=""}`; host is an IP address or subnet, `""`/null = any host |
| `allow_any_caller` | `false` | not together with listed callers; null = default |
| `move_destinations` | `[]` | `{ae_title, host, port, tls=false, transfer_syntaxes=[]}`, each title once |
| `transfer_syntaxes` | `[]` (the listener's) | null = default |
| `repo_type` | `null` | `null` = the listener's |

A title with no caller and not open to any refuses everyone. The document is seeded once from
`IAMSUPERCB_DICOM_SCP_<FIELD>` (not `ae_titles`). Every change (`scp/ae_titles`) reads, checks and writes it under the
lock `core/ephemeral/dicom_scp.lock`, returns `(before, after)` and writes nothing on failure. `ensure_document()`
(run by `dicom scp serve`) writes every missing field without changing a value.

**Caller side** — the profile document `dicom_scu` (`ScuSettings`, extra keys refused):

| Field | Default |
| --- | --- |
| `ae_title` | `"SOLITUDE_SCU"` / `"MULTITUDE_SCU"` |
| `default_remote_host`, `default_remote_port`, `default_remote_ae` | `"localhost"`, `104`, `"REMOTE_SCP"` |
| `timeout` | `30` |
| `max_pdu_length` | `16382` |
| `transfer_syntaxes` | `[]` (all) |
| `tls` | `false` |
| `tls_verify` | `true` |
| `tls_cafile`, `tls_certfile`, `tls_keyfile`, `tls_server_hostname` | `""` (a key needs a certificate) |

`null` means the default for `transfer_syntaxes` and the four TLS strings. Seeded from `IAMSUPERCB_DICOM_SCU_<FIELD>`.

**A connection to one system** (`connection.ConnectionSettings`, the base of the `informatics` and vendor documents):
`host="localhost"`, `port=104` (1–65535), `ae_title` (this app's), `remote_ae`, `timeout=30` (≥1). `load(scope)` seeds
the document from `<PREFIX><FIELD>` variables; `peek(scope)` creates nothing. `check_connection(settings)` sends a
C-ECHO (never using `dicom_scu`) and returns `Reach{reachable: bool, status_code: int|null, detail: str}`.

### 8.5 The listener (`scp/server`)

One socket; the **called** AE title chooses the profile and its rules. Rejections are permanent: called title unknown
(reason 7), calling title or host not admitted (3), the number of associations reached (result 2, source 3, reason 2).

- Presentation contexts: Verification; the find, move and get SOP classes of the Patient Root and Study Root models
  (`1.2.840.10008.5.1.4.1.2.{1,2}.{1,2,3}`) in uncompressed syntaxes; every storage class, in either role, in the
  allowed syntaxes preferred as explicit, implicit, RLE, JPEG-LS, JPEG 2000.
- `maximum_associations` is counted under a lock. Connections not yet associated are capped at
  `max(32, maximum_associations)` per address and `max(128, maximum_associations)` in all; the oldest is closed, with at
  most one warning a minute. The TLS handshake runs on the connection's own thread; a bare port check is silent.
- **C-STORE** keeps the instance byte for byte (preamble, file meta and data set). The SOP class must match the
  context. Too little free disk answers `0xA700`; other failures `0xC210`.
- **C-FIND** gives one answer for each distinct unique key at the level (`PATIENT`, `STUDY`, `SERIES`, `IMAGE`; keys
  `PatientID`, `StudyInstanceUID`, `SeriesInstanceUID`, `SOPInstanceUID`) with `RetrieveAETitle` set. A level the
  model lacks answers `0xA900`.
- **C-GET** and **C-MOVE** must name the level's unique key exactly, without wildcards. An instance that can't be sent
  in any accepted syntax counts as failed.
- **C-MOVE** to a destination not listed for the called title answers `0xA801`; other refusals `0xC514`. The listener
  calls the destination as the called title; `destination.tls` uses the listener's TLS files.
- TLS is version 1.2 or later. With `tls_certfile` set the listener serves TLS. With a CA file it checks the caller's
  certificate, requiring one when `tls_require_client_cert`. A listener that other machines can reach without TLS logs a
  warning.
- `netlog.quiet()` silences `pydicom` and `pynetdicom` logging, whose messages can name patients. This package writes
  its own messages, without patient data.

### 8.6 Following the document (`scp/service`)

`ScpService.start()`, `tend()`, `stop()`, `status()`. `tend()` is run every 3 s (`REFRESH_SECONDS`) by the web server
and `dicom scp serve`, and at once after a change made through the web. A change applies to new associations. The
socket is opened again only when `host`, `port`, `timeout`, `tls_require_client_cert` or a TLS file (its mtime, size
or inode) changes. A disabled or unreadable document stops it; a failed start is retried only when one of those
changes.

`ScpStatus`:

| Field | Type |
| --- | --- |
| `state` | `"disabled"`, `"running"`, `"failed"`, `"no_ae_titles"` |
| `enabled` | bool |
| `detail` | str or null |
| `host`, `port` | str/int or null |
| `tls` | bool |
| `started_at` | datetime or null |
| `active_associations`, `outdated_associations` | int (outdated = open on terms new ones would not get) |
| `ae_titles` | list of `{ae_title, profile, problem: str or null, received: int, last_activity: datetime or null}` |

`problem` is `its profile <name> is gone` or `no caller is allowed, so it refuses everyone`.

```mermaid
sequenceDiagram
    participant M as Modality (SCU)
    participant L as ScpListener
    participant D as dicom_scp document
    participant A as Profile archive
    M->>L: A-ASSOCIATE (calling, called)
    L->>D: entry of the called AE title
    alt unknown title or caller not admitted
        L-->>M: A-ASSOCIATE-RJ
    else admitted
        L-->>M: A-ASSOCIATE-AC
        M->>L: C-STORE
        L->>L: free space, SOP class matches context
        L->>A: store the bytes as received (atomic)
        L-->>M: 0x0000 (or 0xA700, 0xC210)
    end
    M->>L: C-MOVE (study UID, destination)
    L->>A: find the instances
    L->>M: C-MOVE pending responses
    Note over L: sends C-STOREs to the listed destination
    L-->>M: final status and counts
```

### 8.7 Calling other systems (`scu/`)

`open_association(settings, remote, contexts, calling=None)` uses `Remote(host, port, ae_title)` and `timeout` for
every timer, TLS when `settings.tls` (the server name is `tls_server_hostname` or the host), and explains a refusal
("refused the association: …", "accepts none of what was asked of it", "no association with …").

- `c_echo` → status or `None`.
- `c_store` → `Stored{sent, total, failures: [(path, reason)], error: str|None}`; printed `sent= failed= total=`. A
  file that can't be read or sent never stops the others; a dropped association ends the run with `error`. A warning
  status (`0xBxxx`) counts as sent. At most 128 presentation contexts are asked for: one convertible context per SOP
  class plus one per (class, syntax).
- `c_find` → `(status, matches, unreadable)`; the level's `LEVEL_KEYS` are asked for empty so they come back.
- `c_get` → `Outcome{status, completed, failed, warning}`; it offers every storage class in the SCP role and keeps
  what arrives in the profile's archive.
- `c_move` → `Outcome`; the destination is an AE title the remote knows.

`get` and `move` refuse an identifier that does not name the level's unique key exactly.

### 8.8 How the web answers refusals

`DicomNotFoundError` → 404, `DicomConflictError` → 409, `InvalidValueError` → 422, `ProfileError` → 404
`No such profile.`

### 8.9 Listener over the web (`/api/core/dicom/scp`, owner only, `no-store`)

| Method and path | Request | Response |
| --- | --- | --- |
| `GET /scp` | | `ScpStatus` |
| `GET /scp/settings` | | `ScpSettings` without `ae_titles` and the three TLS paths, plus `tls_certfile_set`, `tls_keyfile_set`, `tls_cafile_set` |
| `PATCH /scp/settings` | any of `enabled, host, port, timeout, max_pdu_length, maximum_associations, transfer_syntaxes, repo_type, tls_require_client_cert, min_free_mb` | `{settings, restarts_listener}`; 422 when empty or a value is `null` |
| `GET /scp/ae-titles` | | `{ae_titles: [{ae_title, …AeTitle}]}` |
| `POST /scp/ae-titles` | `AeTitle` fields plus `ae_title` | 201, the entry; 409 if there is one |
| `GET`/`PUT`/`DELETE /scp/ae-titles/{ae_title}` | `PUT`: `{profile}` | the entry; `DELETE` is 204 and leaves the archive |
| `POST`/`DELETE …/callers` | `{ae_title, host}`; `DELETE` query `caller` (repeatable), `host` | the entry |
| `PUT …/allow-any-caller` | `{allow: bool}` | the entry |
| `POST`/`DELETE …/destinations` | a destination; `DELETE` query `destination` (repeatable) | the entry |

No answer holds a server path, and TLS files can only be set from the command line. Each change is logged with who
made it.

### 8.10 Archive over the web (`/api/profiles/{profile}/dicom/archive`, owner only)

| Method and path | Request | Response |
| --- | --- | --- |
| `POST /studies/search` | `{sort="study_date", descending=true, page=1, size=25 (1–200), patient_name, patient_id, accession_number, modality, date}` (strings ≤200) | the `studies` result. A body, so no name is in an address |
| `GET /studies/{study_uid}` | query `sort` (`number`, `modality`, `description`, `instances`), `descending`, `page`, `size` | the `study` result |
| `GET /studies/{study_uid}/series/{series_uid}` | `sort` (`number`, `instance_uid`) | the `series` result |
| `GET …/zip` (study or series) | | `application/zip`, named `<uid>.zip` |
| `GET /instances/{uid}` | | `{frames}` |
| `GET /instances/{uid}/tags` | `sort` (`tag`, `name`, `vr`, `value`) | the `tag_lines` result |
| `GET /instances/{uid}/image` | `frame=0` | `image/png` |
| `GET /instances/{uid}/file` | | `application/dicom` attachment |
| `DELETE` study, series or instance | | `{removed, failed}` |
| `POST /transfer` | `{destination, study_uid, series_uid=null, move=false, overwrite=false}` | the `Transferred` fields; 404 when nothing matched |

The sort fields of the study list are `patient_name`, `patient_id`, `accession_number`, `study_date`, `description`,
`modalities`, `series`, `instances`. UIDs in addresses must be digits and dots. A file that can't be shown is 422; a
missing one 404. Responses made directly carry `Cache-Control: private, no-store` and
`X-Content-Type-Options: nosniff`.

## 9. Informatics (`informatics/`)

Worklists, teaching files and the study search and retrieval of one archive per profile. Every profile has these;
nothing has to be switched on. Modules: `_store` (where the stores are, value checks, atomic writes), `worklists`,
`teaching`, `settings`, `query`, `cli`. Nothing is imported by the package itself, so building the command line loads
no model library.

### 9.1 The stores

Both live under `profiles/<name>/ephemeral/informatics/`, owner-only. An earlier layout under `ephemeral/sectra/` is
moved here, whole, the first time it is used. Changes are made under `<store>/.mutex` and each file is replaced whole.
Deleting or resetting a profile removes them; cloning does not copy them. A deleted profile's folder is never made
again.

**Identifiers** (in either store) are trimmed, at most 200 characters, and may hold no `&`, `=`, `#`, whitespace or
control character, because a launch is made from them. Blank means `null`.

**Worklists** — one file per user, `worklists/<sha256 of the owner>.json`:

```text
{"owner": str, "worklists": [{"id": hex32, "name": str, "studies": [Study]}]}
Study = {id, patient_id?, mrn_integration_id?, accession_number?, acc_no_integration_id?, user_id?}
```

Missing lists are empty; missing or `null` study fields are unset (integration ids and the PACS user are filled at
launch). A study needs a `patient_id` or an `accession_number`. Names are 1–100 characters, unique per owner ignoring
case. Limits: 100 worklists, 1000 studies each. A damaged file is an error and is never overwritten.

**Teaching files** — one file each, `teaching/<id>.json`, shared by everyone using the profile:

| Field | Type |
| --- | --- |
| `id` | 32 hex digits, equal to the file name |
| `name` | 1–100 characters, unique in the profile ignoring case |
| `owner` | the subject that may change it (never sent to a caller) |
| `author` | the display name of who made it |
| `created` | datetime (UTC) |
| `cases` | list, default `[]` |

A case:

| Field | Type, default | Rules |
| --- | --- | --- |
| `id`, `created`, `updated` | hex32, datetime | set by the store |
| `title` | str, required | ≤200 |
| `diagnosis` | str or null | ≤200 |
| `modality` | str or null | `CT MR US XR MG NM PT RF XA Other` |
| `body_region` | str or null | `Head, Neck, Spine, Chest, Heart, Breast, Abdomen, Pelvis, Upper limb, Lower limb, Whole body, Other` |
| `subspecialty` | str or null | `Neuro, Head and neck, Thoracic, Cardiac, Breast, Abdominal, Genitourinary, Musculoskeletal, Paediatric, Nuclear medicine, Interventional, Emergency, Other` |
| `difficulty` | str or null | `Basic, Intermediate, Advanced` |
| `confirmed_by` | str or null | `Pathology, Surgery, Follow-up, Imaging only, Unconfirmed` |
| `tags` | list, `[]` | at most 20, each ≤50 without a comma, kept once ignoring case |
| `clinical_history`, `findings`, `differential`, `teaching_points`, `references` | str or null | ≤4000; newlines and tabs allowed |
| `patient_id`, `mrn_integration_id`, `accession_number`, `acc_no_integration_id` | str or null | identifier rules; one of `patient_id`, `accession_number` is required |

Limits: 100 teaching files a profile, 500 cases each. A damaged file is left, logged and counted as `unreadable`.
Only the owner adds, changes or removes cases or deletes the file; `update_case` replaces everything but `id`,
`created` and the case's place.

Errors: `WorklistError` and `TeachingError` (422), with `…NotFoundError` (404), `…ExistsError` (409) and
`TeachingForbiddenError` (403).

### 9.2 The archive connection

The profile document `informatics` (`InformaticsSettings`): the connection fields of §8.4 with
`ae_title="SOLITUDE_INFO"` / `"MULTITUDE_INFO"` and `remote_ae="ARCHIVE"`, plus

| Field | Default | Meaning |
| --- | --- | --- |
| `move_destination` | `""` | the AE title of this server the archive is to send to; `""` = the only one serving the profile |
| `issuer_of_patient_id` | `""` | ≤64 printable ASCII without `* ? \`; sent with a search |

Seeded from `IAMSUPERCB_INFORMATICS_<FIELD>`.

### 9.3 Search

`search(settings, *, patient_id, patient_name, accession_number, study_date, modality)` is a Study Root C-FIND at
`STUDY` level, calling as `ae_title`. At least one thing must be given (`*` alone counts as nothing). Values are
printable ASCII without backslash, with limits 64 (patient ID), 64 (name), 16 (accession), 16 (modality). A date is
`YYYYMMDD` or a range open at one end or neither. The result is newest first, at most 1000:

```text
Found  = {studies: [Study], more: bool = false, unreadable: bool = false}
Study  = {study_uid, patient_id, issuer_of_patient_id, patient_name, accession_number, study_date, study_time,
          description, modalities: [str], instances: int | null}
```

Strings the archive leaves out are `""`; a study without a valid UID is dropped and marks `unreadable`.

### 9.4 Retrieval

`retrieve(settings, study_uid, scope)` asks the archive to C-MOVE one study to this app's own listener. The
destination is `move_destination`, which must serve the profile, or the only AE title that does; it must let somebody
call it. Otherwise the request is a conflict that says what to do. The result:
`Retrieved{destination, sent, failed, warning, problem=""}`. A failure that sent nothing raises; a partial one is
told in `problem`.

```mermaid
sequenceDiagram
    participant U as Browser
    participant S as Server
    participant X as Archive (PACS)
    participant L as This server's listener
    U->>S: POST …/informatics/studies/search
    S->>X: C-FIND (Study Root)
    X-->>S: matches
    S-->>U: Found
    U->>S: POST …/studies/retrieve {study_uid}
    S->>L: is it running? (else 409)
    S->>X: C-MOVE, destination = our AE title
    X->>L: C-STORE each instance
    L->>L: keep in the profile's archive
    X-->>S: final status and counts
    S-->>U: Retrieved
```

### 9.5 Informatics over the web (`/api/profiles/{profile}/informatics`)

Every route needs sign-in and an existing profile. A settings document that can't be used is 422.

| Method and path | Who | Request | Response |
| --- | --- | --- | --- |
| `GET /settings` | all | | `{host, port, ae_title, remote_ae, timeout, move_destination, issuer_of_patient_id}` |
| `GET /status` | all | | `Reach{reachable, status_code, detail}` |
| `GET /worklists` | own | | `[Worklist]` |
| `POST /worklists` | own | `{name}` | 201 `Worklist` |
| `DELETE /worklists/{id}` | own | | 204 |
| `POST /worklists/{id}/studies` | own | `{patient_id?, mrn_integration_id?, accession_number?, acc_no_integration_id?, user_id?}` | 201 `Study`; a `user_id` must be one the caller may be (§10.4) |
| `DELETE /worklists/{id}/studies/{study_id}` | own | | 204 |
| `GET /teaching` | all | | `{files: [{id, name, author, mine, created, cases}], unreadable}` |
| `GET /teaching/options` | all | | `{modality, body_region, subspecialty, difficulty, confirmed_by}` (lists) |
| `POST /teaching` | all | `{name}` | 201, the file |
| `DELETE /teaching/{file_id}` | author | | 204 |
| `POST /teaching/{file_id}/cases` | author | case fields | 201 `Case` |
| `PUT` / `DELETE /teaching/{file_id}/cases/{case_id}` | author | case fields / — | `Case` / 204 |
| `POST /studies/search` | owner | `{patient_id, patient_name, accession_number, study_date (≤32), modality}`, each default `""` | `Found` |
| `POST /studies/retrieve` | owner | `{study_uid}` (≤64) | `Retrieved` |

Studies routes answer 409 for a destination problem or a listener that is not running, 422 for an unusable query and
502 when the archive would not or could not do it. Logs name users and ids, never patient values.

## 10. Vendors: Sectra (`vendors/`)

A vendor is a named integration with one DICOM system. `vendors/registry.py` maps names to settings models
(`VENDORS = {"sectra": SectraSettings}`); `vendors/base.py` gives every vendor a connection document
`vendor_<name>` and `check_status(settings)` → `VendorStatus{vendor, reachable, status_code, detail}`.

### 10.1 Switching a vendor on

The profile document `vendors`: `{"enabled": [str]}`, default `[]` (also while the document is missing). Only known
names, each once; other keys are refused. It is set with `config set vendors` or on the profile's Config page. A
vendor's web routes are `404` for a profile without it; the command line does not ask.

### 10.2 Sectra settings (`vendor_sectra`)

The connection fields of §8.4 with `ae_title="SOLITUDE_SECTRA"` / `"MULTITUDE_SECTRA"` and `remote_ae="SECTRA"`, plus

| Field | Default | Meaning |
| --- | --- | --- |
| `launch_shared_secret` | `""` | base64 of a 32-byte AES key; `""` = launching not set up. Shown as `***` |
| `launch_url` | `""` | launch address without `?`, `http://` or `https://` |
| `mrn_integration_id`, `acc_no_integration_id` | `""` | the site's integration group names |
| `max_age_seconds` | `300` | 0 … 2³¹−1: how old a sealed query may be when opened here |
| `max_skew_seconds` | `60` | 0 … 2³¹−1: how far ahead its time may be |

Seeded from `IAMSUPERCB_VENDORS_SECTRA_<FIELD>`. The fields `move_destination` and `issuer_of_patient_id` moved to
`informatics`: an empty one in an old document is ignored, a filled one is refused. Refusal messages never repeat
input values.

### 10.3 The launch format (`sectra/launcher/`)

The wire format of the Sectra .NET reference SDK (shared-secret URL launch).

**Plain text** (`LaunchRequest.plain_text`): `name=value` joined by `&`, never escaped, so values with `& = #`,
whitespace or control characters are refused. In order: `pat_id` and `mrn_integration_id` (only as a pair), `acc_no`
and `acc_no_integration_id` (only as a pair), `user_id`, `time` (Unix seconds). At least one complete pair and a
`user_id` are needed. A blank integration id comes from the settings.

**Sealing:**

```text
query   = "sharedSecretEncryptedUrlQuery=" + urlencode(base64(N ‖ signed))
N       = 12 random bytes
cipherKey    = HKDF-SHA256(secret, info = "sectra/encryptedonetimesignature/cipherkey" ‖ N, 32)
signatureKey = HKDF-SHA256(secret, info = "sectra/encryptedonetimesignature/signaturekey" ‖ N, 32)
encrypted    = 0x02 ‖ iv(12) ‖ tag(16) ‖ ciphertext          (AES-256-GCM, cipherKey)
packed       = ticks(8, little endian) ‖ nonce(32) ‖ encrypted
signed       = HMAC-SHA256(signatureKey, packed) ‖ packed
ticks        = .NET ticks of now, to the millisecond, with the DateTimeKind.Utc bit 0x4000000000000000
```

The launch URL is `launch_url` (or, when it is blank, the request's `fallback_url`: an absolute http(s) address
without a query) + `?` + query.

**Opening** (`unseal`) accepts a whole URL, `name=value` or the bare value, percent-decoded only. It verifies the
signature first (constant time), then the age, then decrypts. Failures name a stage: `input`, `encoding`, `length`,
`signature`, `expired`, `version`, `decrypt`, `text`. A query is not single-use: it can be replayed inside the time
window.

**Validating** (`validate_launch_query`) runs, and reports each as `pass`, `fail` or `skipped`: `input`, `encoding`,
`length`, `signature`, `age`, `version`, `decrypt`, `text`, then on the text `format`, `user_id`, `time`,
`identifiers`. An expired query is still decrypted so the content checks run. The result:
`{valid, checks: [{name, result, detail}], parameters|null, sealed_at|null, utc_kind|null}`; `parameters` only for an
authentic query in time.

### 10.4 Who you may launch as

The PACS user of a sign-in:

| Signed in with | PACS user |
| --- | --- |
| password (`os_user`) | the account name |
| key (`ed25519`) | the key's label; a key without one has none |
| Microsoft (`msal`) | the user principal name that admitted you; one admitted by object ID has none |

The owner (§5.5) may name any PACS user, and without one gets their own (422 if they have none). Anyone else may only
be themselves: 403 for another name or when they have none.

### 10.5 Command line

`vendors sectra settings|status|launch|unseal` (§14). `unseal` takes `--max-age SECONDS` or `--any-age`.

### 10.6 Over the web

`GET /api/profiles/{profile}/vendors` → `{enabled: [str], owner: bool}`.

Under `/api/profiles/{profile}/vendors/sectra` (sign-in; 404 unless enabled):

| Method and path | Request | Response |
| --- | --- | --- |
| `GET /settings` | | `{vendor, host, port, ae_title, remote_ae, timeout}` (nothing of the launch settings) |
| `GET /status` | | `VendorStatus` |
| `POST /launch` | `{user_id?, patient_id?, mrn_integration_id?, accession_number?, acc_no_integration_id?, fallback_url?}` | `{url}`; 403 per §10.4; 422 for bad values or missing settings |
| `POST /validate` | `{query}` (1–8192) | the validation result, `sealed_at` a datetime; 422 without a secret |

**The one route without sign-in:** `GET …/vendors/sectra/unseal?sharedSecretEncryptedUrlQuery=<value>` →
`{parameters: {str: str}, sealed_at: datetime, utc_kind: bool}`. Any problem with the profile or its opt-in is the
same `404`; a query that can't be opened is 422 `[stage] …`; a problem on this side is 422 with a fixed message. It
creates nothing, is `no-store`, and logs the PACS user only.

```mermaid
sequenceDiagram
    participant U as Browser
    participant S as Server
    participant V as Uniview
    U->>S: POST …/sectra/launch {patient_id, user_id?}
    S->>S: may this caller be that PACS user?
    S->>S: build plain text, encrypt, sign
    S-->>U: {url}
    U->>V: open the URL
    V->>V: verify signature and time, decrypt
    V-->>U: the images, signed in as user_id
```

## 11. Web UI (`react/`)

Vite, React 19 and TypeScript, with no router, state or component library. `npm run build` type-checks and writes
`react/dist/`, which the server serves at `/` (§6.3); `npm run dev` proxies `/api` and `/openapi.json` to
`127.0.0.1:8000` (`dev:multitude` to `8001`). The build writes `THIRD-PARTY-LICENSES.md`, and `public/LICENSE.txt` is a
copy of the repository's licence. Dependencies beyond React: `@milkdown/crepe` and `@milkdown/kit` (the Rich editor),
`react-markdown` with `remark-gfm` (preview), `mermaid`, and `pdfmake` (loaded only when a PDF is asked for).

`node --test` runs `.ts` files but not `.tsx`, so logic that is tested lives in `.ts` files.

### 11.1 Code layout (`src/`)

| Part | What |
| --- | --- |
| `contract.json`, `contract.ts` | Every endpoint the UI calls, by name: `{method, path}`. No path is written elsewhere; `python/tests/api/test_contract.py` checks the server has each |
| `auth.ts`, `api.ts` | The session, and calls with its token |
| `sync.ts`, `createSyncStore.ts`, `useSyncStatus.ts`, `Sync*.tsx` | Telling a tab it has fallen behind |
| `route.ts`, `useRoute.ts` | The page, named after `#` in the address |
| `App.tsx` | Sign-in gate, header, sidebar and page switch |
| `useApiResource.ts`, `useAction.ts`, `download.ts` | Reading, changing, saving a file |
| `pages/core`, `pages/profiles`, `pages/vendors` | Pages |
| `notes/`, `dicom/scp/`, `dicom/archives/`, `informatics/`, `vendors/sectra/` | Their parts |
| `theme.ts`, `profile.ts`, `styles.css` | Dark (default), light or system; the chosen profile |
| `dom.ts`, `served.ts`, `fakes.ts` | Stand-ins for tests |

### 11.2 Session and calls

- `Login` offers the server account's password when `os_user` is enabled and available, and **Sign in with Microsoft**
  when `msal` is. The return from Microsoft carries `?code=` (exchanged for tokens) or `?auth_error=forbidden|failed`.
- Tokens are `{access_token, refresh_token}`, in memory and `sessionStorage`. On a 401 the refresh token is traded
  once for however many requests wait on it; a refused renewal ends the session and the sign-in page says so.
- `ApiError(status, message)` carries the server's `detail` (a list of validation problems is joined as
  `field: message`); status `0` means the server could not be reached. A 204 gives no value.
- **Behind the server:** every 60 s while the tab is visible it compares `contract.json` with `/openapi.json`, and the
  `/assets/…` names in `/` with those it was loaded with. A banner says when an endpoint is missing or a new build is
  served.

### 11.3 Routes and sidebar

Addresses are `#/<section>/<page>[/<sub>][?params]`; anything unknown is `core/health`.

| Section | Pages (sub-pages) |
| --- | --- |
| `core` | `health`, `settings`, `os`, `paths`, `config`, `notes`, `dicom` (`scp`, `archives`), `informatics` (`worklists`, `teaching`, `studies`) |
| `profile` | `paths`, `config`, `notes` |
| `vendors` | `sectra` (`launch`, `validate`) |

Pages of one profile (the profile and vendor sections, Informatics, DICOM Archives) take `?profile=`, else the
remembered one, else `default`, else the first. Changing profile drops what belonged to the other. **Vendors** appears
when the profile has one on. `studies` is offered to the owner only; in `multitude` the server also refuses others
Settings, Paths, Config, DICOM, the profile's configuration and external note folders.

### 11.4 Notes

A list of notes per location, and one note: preview, plain text editor, and for `.md` the **Rich editor**
(remembered choice). The plain editor and Rich editor both save with the revision they started from and check the note
out while editing. The Rich editor keeps the exact text of what is not changed (`notes/rich.ts`), has a format bar
(`FormatBar.tsx`, `format.ts`) with block styles, marks, lists, tasks, quote, link, table, code block and divider, a
language box in a code block, block handles (`+` and drag), a `/` menu, and picture paste and drag (`arrivals.ts`).

Safety: HTML in a note stays text; pictures from other sites are not fetched (pictures are read through the API and
shown from blobs); Mermaid runs with `securityLevel: strict` and locked keys, and the result is shown as a `data:` SVG
image, so it can run and load nothing.

Unsaved text is kept per tab until saved or discarded, the browser asks before the tab closes, and signing out asks
before discarding it.

### 11.5 DICOM

- **SCP** (`/api/core/dicom/scp`): status, settings form (only changed values are sent; TLS files are shown as set or
  not), AE titles with callers, destinations and their profile. Removing a caller without a host says how many
  host-bound ones go with it.
- **Archives**: studies → series → instances → one instance (image with frames, tags). Columns sort and page on the
  server (25, 50 or 100 rows); search boxes (patient name, ID, accession, modality, date) stay out of the address.
  Download (zip or file, held in the browser before saving), delete (with a confirmation), copy or move to a profile.

### 11.6 Informatics and Sectra

- **Informatics** page: the profile's archive connection and a C-ECHO, leading to **Worklists**, **Teaching files** and,
  for the owner, **Find studies** (search, retrieve one study at a time, then open it in Archives). The last search
  stays until sign-out or reload.
- **Teaching files** filter and show cases, edit them as their author, and export a case as Markdown, PDF or JSON
  **without its identifiers** (`caseExport.ts` names every field that leaves; nothing checks free text).
  The JSON export is one object, `{teaching_file, author, title, diagnosis, modality, body_region, subspecialty,
  difficulty, confirmed_by, tags, clinical_history, findings, differential, teaching_points, references, created,
  updated}`; an unfilled field is `null`, `tags` a list.
- **Sectra** status, **Launch** (make a URL; copy, open or unseal it; the fallback address is this server's unseal
  route) and **Validate** (every check of a pasted URL). Launch from a worklist or a case opens the viewer in a tab,
  by default one reused tab (window name `iamsupercb-sectra-viewer`, keeping `opener`), else a new tab with the link
  cut. The tab is opened inside the click and closed again if nothing was made.

Identifiers typed in these pages are held in memory only: not in storage, the address or autocomplete.

### 11.7 What the browser keeps

| Where | Key | Value |
| --- | --- | --- |
| `sessionStorage` | `iamsupercb.session` | `{access_token, refresh_token}`; anything else counts as signed out |
| `sessionStorage` | `iamsupercb.draft:["<user>","<scope>","<visibility or empty>","<path>"]` | `{content: str, revision: str}` |
| `localStorage` | `iamsupercb.profile` | a profile name |
| `localStorage` | `iamsupercb.theme` | `light` or `system`; anything else is dark |
| `localStorage` | `iamsupercb.editor` | `rich`; anything else is plain |

## 12. Workbench (`workbench/`)

A VS Code extension (engine `^1.146.0`, Node ≥22.18, `extensionKind: workspace`, untrusted workspaces not supported)
that adds an activity bar view titled `Workbench (<version>)`. It activates on `workspaceContains:fortress.code-workspace`
and shows only when an open folder holds that file. `core/` is plain TypeScript with no `vscode` import; `vscode/` is
the thin layer; `testing/` stands in for the `vscode` module. `npm run package` makes
`iamsupercb-workbench-<version>.vsix`.

| Tab | Content |
| --- | --- |
| Solitude, Multitude | Start, stop, restart the server; open the UI and `/docs`; its log; whether the DICOM port answers; config documents and folders |
| Dev | Each project's checks, one or all; terminals; dev servers and watch builds; Setup |
| Settings | Copy the workspace's colour theme to the user's own settings |

### 12.1 What it reads and runs

- It never signs in. Every 30 s while visible it runs `uv run --no-sync <app> overview` (§3.6) and checks the shape; every
  5 s it asks the ports. Without `python/.venv` it says to use Dev, then Setup.
- A server is identified by `GET /api/core/health` (`{app}`), over TLS only when the certificate shown is the one the
  overview names. States: `stopped`, `up`, `other` (with why). The DICOM port is checked with a bare TCP connect.
- **Server start:** probe first; run `uv run --no-sync <app> serve` in `python/`, wait up to 60 s for health.
- **Processes** are started in their own group with the login shell's `PATH` and `PYTHONUNBUFFERED=1`. It stops only
  what it started: `SIGTERM`, then `SIGKILL` after 5 s (2 s as the window closes). A server started elsewhere is shown
  and left alone.

| Kind | Commands |
| --- | --- |
| Checks | `uv run --no-sync pytest -q`, `… ruff check .`, `… ruff format --check .`, `uv lock --check`; `npm test`, `npm run typecheck`, `npm run build` in `react`, `chromium`, `workbench` |
| Dev | `npm run dev`, `npm run dev:multitude` (react); `npm run build -- --watch` (chromium, workbench) |
| Setup | `bash .dotfiles/install-ubuntu.sh --check`, the same without `--check` (after a dialog), `npm run package` and install the `.vsix` (after a dialog) |

Checks run as VS Code tasks, keeping a pass or fail mark. Nothing is installed except from Setup.

### 12.2 The page

A webview with a nonce-only content security policy (`default-src 'none'`). The extension renders the HTML and posts it;
the page sends back messages, which are accepted only when `parseMessage` recognizes them: `ready`, `refresh`,
`checkAll`, `theme`, `server{app, action: start|stop|restart|log|web|docs}`, `document{app, profile, name}`,
`folder{app, profile, kind: config|ephemeral}`, `check{id}`, `dev{id, action}`, `setup{id}`, `terminal{project}`. Only
documents the overview listed are opened. `http` pages open in VS Code's simple browser, `https` ones outside. The one
thing kept is the chosen tab (webview state).

The **theme copy** changes only these user settings, after a dialog that lists each change: `workbench.colorTheme`,
`workbench.preferredDarkColorTheme`, `workbench.preferredLightColorTheme`,
`workbench.preferredHighContrastColorTheme`, `workbench.preferredHighContrastLightColorTheme`,
`window.autoDetectColorScheme`.

It works on your real data folder: the servers it starts read and write your data.

## 13. Browser extension (`chromium/`)

A Manifest V3 extension built with Vite and React: `manifest.json` (`manifest_version: 3`, `name: iamsupercb`,
`version`, `action.default_popup: popup.html`) and a popup that shows its name. It asks for no permissions. `npm run
build` writes `chromium/dist` (with `THIRD-PARTY-LICENSES.md` and the licence), loaded unpacked in `chrome://extensions`.
It is a skeleton: it does not talk to the server.

## 14. Command trees

`solitude` and `multitude` have the same commands. The root takes `--profile`/`-p` (`IAMSUPERCB_PROFILE`, default
`default`).

```text
<app> [-p PROFILE]
├── status                     show the operating system
├── paths                      show where data is kept
├── overview                   JSON summary (§3.6)
├── serve                      run the web server
├── fastapi
│   ├── settings
│   └── auth
│       ├── settings
│       └── keys  generate --out FILE [--label] | add FILE [--label] | list | remove KEY_ID
├── core
│   └── config  list | show NAME | set NAME (--json TEXT | --json-file FILE)
├── config      list | show NAME | set NAME (--json TEXT | --json-file FILE)
├── profile     list | current | create NAME | clone SOURCE NEW_NAME | delete NAME [--yes] | reset NAME [--yes]
├── notes                      every one takes --location/-l (default core)
│   ├── list
│   ├── show PATH [--visibility]
│   ├── write PATH (--text TEXT | --file FILE) [--visibility]
│   ├── edit PATH [--visibility]
│   ├── checkout PATH [--visibility]
│   ├── checkin PATH [--visibility] [--force]
│   ├── delete PATH [--visibility] [--yes]
│   ├── image PATH FILE [--visibility]
│   ├── export PATH [--visibility] [--format svg|png] [--out DIR]
│   ├── visibility PATH TO
│   └── locations  list | add NAME FOLDER [--writeable] | remove NAME
├── dicom
│   ├── syntaxes
│   ├── render FILE [--out PNG] [--frame N] [--center C --width W]
│   ├── archive
│   │   ├── copy SOURCE DESTINATION [filters] [--dry-run] [--overwrite]
│   │   └── move SOURCE DESTINATION [filters] [--dry-run] [--overwrite] [--yes]
│   ├── scp
│   │   ├── serve | enable | disable
│   │   ├── settings                      shows them
│   │   │   └── set [--host] [--port] [--timeout] [--max-pdu-length] [--maximum-associations]
│   │   │           [--transfer-syntax UID ...] [--repo-type] [--tls-certfile] [--tls-keyfile] [--tls-cafile]
│   │   │           [--tls-require-client-cert | --no-tls-require-client-cert] [--min-free-mb]
│   │   └── ae
│   │       ├── list
│   │       ├── add AE_TITLE [PROFILE] [--transfer-syntax ...] [--repo-type]
│   │       ├── remove AE_TITLE
│   │       ├── callers       list AE_TITLE | add AE_TITLE [CALLER ...] [--host] [--allow-any]
│   │       │                 | remove AE_TITLE [CALLER ...] [--host] [--allow-any]
│   │       └── destinations  list AE_TITLE | add AE_TITLE DESTINATION HOST PORT [--tls] [--transfer-syntax ...]
│   │                         | remove AE_TITLE DESTINATION ...
│   └── scu                    each takes [--host] [--port] [--remote-ae-title] [--local-ae-title]
│       ├── echo
│       ├── store PATH ... [--transfer-syntax ...]
│       ├── find [filters] [--query-model] [--query-retrieve-level]
│       ├── get  [filters] [--query-model] [--query-retrieve-level] [--transfer-syntax ...]
│       └── move --destination AE [filters] [--query-model] [--query-retrieve-level]
├── informatics
│   ├── settings | status
│   ├── find [--patient-id] [--patient-name] [--accession] [--study-date] [--modality]
│   └── retrieve --study-instance-uid UID
└── vendors
    └── sectra
        ├── settings | status
        ├── launch --user-id U [--patient-id] [--accession] [--mrn-integration-id] [--acc-no-integration-id]
        └── unseal QUERY [--max-age SECONDS] [--any-age]
```

`[filters]` are `--patient-id`, `--patient-name`, `--study-instance-uid`, `--series-instance-uid`,
`--sop-instance-uid`, `--modality` and `--study-date`. Worklists and teaching files have no commands.

## 15. Development, tests and release tooling

### 15.1 Checks

| Project | Commands |
| --- | --- |
| `python/` | `uv run --no-sync pytest -q`, `uv run --no-sync ruff check .`, `uv run --no-sync ruff format --check .`, `uv lock --check` |
| `react/` | `npm test`, `npm run typecheck`, `npm run build` |
| `chromium/`, `workbench/` | the same three |

`pytest` measures line and branch coverage and fails a test when a thread dies with an exception; ruff's line length is
100. Node tests are `node --test` over `.ts` files, with `jsdom` (web UI) or a stand-in `vscode` module (Workbench).

| Tests | What they cover |
| --- | --- |
| `tests/test_*.py` | core, notes, sign-in methods and tokens, server, commands, packages, licences, versions, release scripts and installer |
| `tests/api/` | every group of routes, a live server, the UI's page, and `contract.json` against the app |
| `tests/dicom/` | the archive, index, matching, transcoding, drawing, TLS, the listener and caller over loopback, commands |
| `tests/informatics/` | stores, search and retrieval against a stand-in archive, commands |
| `tests/vendors/` | sealing, opening, URLs, validation, settings, commands |

### 15.2 Claude Code setup and releases

`.claude/CLAUDE.md`: keep notebook cells clean; never commit unless asked. Skills (each run only when asked, none
pushes): `commit-funday-session`, `squash-funday-to-evolution`, `squash-evolution-to-main`, `plan-generation`,
`reverse-engineer-repo`, `review-repo`, `save-session-memories`, `hard-reset-git-repo`.

| Branch | Role | Receives |
| --- | --- | --- |
| `funday` | working branch | one commit per piece of work, each bumping the patch |
| `evolution` | the current generation | one tagged commit per minor release |
| `main` | closed generations | one tagged commit per generation |

| Script (`.claude/scripts/`) | What it does |
| --- | --- |
| `bump-version.sh <patch\|minor\|major\|x.y.z> [--dry-run]`, `--files` | The one list of version files |
| `docs-stale.sh <base> <tip>` | Exits 1 when the generated documents' stamped commit is older than the code (anything outside `docs/` other than the project's own version) |
| `release.sh squash\|backup\|reset\|check-remote` | The branch-changing steps of a release, stopping at the first failure |
| `reset-check.sh` | What deleting `.git` would destroy: stashes, worktrees, tags |
| `scan-secrets.sh --cached\|<from> <to>` | Key files and added lines that look like secrets; exit 1 on hits, 2 when it could not run |

## 16. Known gaps

- **Platform:** password sign-in needs Linux PAM; the installer covers only Ubuntu and Debian. No containers, service
  units or CI; `docker/` is empty.
- **Browser extension:** a skeleton that shows its name and does not talk to the server.
- **Data at rest:** archives, indexes, worklists and teaching files are not encrypted. Private notes are private only in
  the web app, as they are the server account's files.
- **DICOM:** Verification, Storage and Query/Retrieve only (no Storage Commitment, Modality Worklist or MPPS). DICOM has
  no access control by user, so the archive and the study search are all or nothing (owner only).
- **Web UI and API:** profiles can't be created, cloned or deleted, settings documents can't be written (the DICOM
  listener's can be changed), note folders can't be registered and sign-in keys can't be managed from the web; those
  are command line only. The web UI offers no
  Ed25519 sign-in. A download from the archive is held in the browser before it is saved. One study is retrieved at a
  time.
- **Command line:** no commands for worklists or teaching files.
- **Sign-in:** an access token keeps working until it expires after signing out; challenges, one-time codes and
  Microsoft flows are held in memory, so a restart drops them.
- **Sectra:** a launch query can be replayed within its time window, and the unseal route opens it without sign-in.
- **Teaching files:** nothing checks free text for patient details.
- **Workbench:** if VS Code is killed or crashes, what it started keeps running.
