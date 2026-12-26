# IamSuperCB Architecture

Generated from commit 87da1d5 on 2026-12-23.

This describes the whole repository as its source shows it at the commit above. It is the cross-subsystem
synthesis: each subsystem's own README goes deeper, and is linked where it matters. How the documents are
regenerated, and why they carry a stamp, is in [section 16](#16-development-workflow-and-tooling).

## Contents

1. [Overview](#1-overview)
2. [Component map](#2-component-map)
3. [Repository layout](#3-repository-layout)
4. [The library core](#4-the-library-core)
5. [The command lines](#5-the-command-lines)
6. [The web server](#6-the-web-server)
7. [Authentication and security](#7-authentication-and-security)
8. [Notes](#8-notes)
9. [DICOM](#9-dicom)
10. [The web UI](#10-the-web-ui)
11. [The Workbench](#11-the-workbench)
12. [The Chromium extension](#12-the-chromium-extension)
13. [Configuration and persistence](#13-configuration-and-persistence)
14. [Deployment topology](#14-deployment-topology)
15. [Key flows](#15-key-flows)
16. [Development workflow and tooling](#16-development-workflow-and-tooling)
17. [Testing](#17-testing)
18. [Known gaps](#18-known-gaps)

## 1. Overview

iamsupercb is one repository holding one Python library and the things built on it:

- **`iamsupercb`**, the library. It owns everything the two apps share: where data lives, JSON config
  documents, named profiles, the command-line commands, a web server, a notes store and DICOM. It has no
  command line of its own.
- **`solitude`** and **`multitude`**, two apps that mount the library's commands under their own name and keep
  their own data. `solitude` is the single-user app, `multitude` the one that several people sign in to (its
  notes can be private or shared). They are each a few lines: `register(app, "solitude")`.
- **`react/`**, a web UI that the web server serves from `react/dist`.
- **`workbench/`**, a VS Code extension: a sidebar for starting the apps and running the repository's checks.
- **`chromium/`**, a Manifest V3 browser extension with a popup and no permissions.
- **`.claude/`**, the Claude Code configuration: skills and scripts for versioning and releasing the repository.
- **`.dotfiles/`**, **`docker/`**, **`docs/`**, **`media/`**: a machine installer, an empty container folder,
  these documents, and an image.

The design rules that recur everywhere:

| Rule | Where it shows |
| --- | --- |
| **Nothing happens on import.** Directories are worked out when asked, and no file is read or written until a command runs. | `paths.py`; `pydicom` and `pynetdicom` are imported only when a DICOM command runs |
| **Core versus profile.** What runs once per app (the server, sign-in, the SCP, note locations) is *core*. What belongs to one named set of data is a *profile*. | [Section 4](#4-the-library-core) |
| **The document is the truth.** The environment only seeds a config document the first time. After that the file decides, and an unknown key is an error. | Every `*Settings` class has `extra="forbid"` |
| **Secrets stay in files only their owner reads.** Files are mode 0600 and folders 0700 (an access list on Windows). Anything shown to a person or a client is redacted by key name. | `permissions.py`, `config.redact_sensitive_values` |
| **One-line errors.** Every user-facing failure is a `CoreError`; a command line prints one line and exits 1, a route answers a status code. | `errors.py`, `clikit.cli_errors` |
| **Nothing about a patient in a log, an error or `overview`.** Logs name AE titles, UIDs and addresses only. | [Section 9](#9-dicom) |
| **Safe by default.** The server listens on loopback, the SCP is off, an AE title with no allowed caller refuses everyone, TLS is checked when on. | [Sections 6, 7 and 9](#6-the-web-server) |

## 2. Component map

```mermaid
flowchart LR
    user(["Person"])
    subgraph clients["Clients"]
        browser["Browser: web UI (react/dist)"]
        vscode["VS Code: Workbench sidebar"]
        chrome["Chromium: popup extension"]
        peer["Other DICOM systems"]
        ide["Terminal: solitude / multitude"]
    end
    subgraph apps["python/ (one process per app)"]
        cli["Typer command line"]
        web["FastAPI web server"]
        scp["DICOM SCP service"]
    end
    subgraph lib["iamsupercb library"]
        core["paths, config, profiles, permissions"]
        notes["notes store"]
        dicom["dicom: archive, SCU, SCP"]
        auth["sign-in and tokens"]
    end
    disk[("Data folder: core and profiles")]
    entra["Microsoft Entra ID"]

    user --> browser
    user --> vscode
    user --> ide
    browser -->|"HTTP /api and /"| web
    vscode -->|"runs overview, serve"| cli
    vscode -->|"probes the SCP port"| scp
    ide --> cli
    cli --> core
    cli --> notes
    cli --> dicom
    web --> auth
    web --> notes
    web --> core
    web -->|"hosts"| scp
    scp --> dicom
    peer -->|"DICOM"| scp
    dicom -->|"C-STORE, C-FIND, C-GET, C-MOVE"| peer
    auth -.->|"optional"| entra
    core --> disk
    notes --> disk
    dicom --> disk
    chrome -.->|"nothing yet"| web
```

Two kinds of process matter. The **command line** is short-lived: it reads and writes the data folder directly.
The **web server** is long-lived: it serves the API and the built web UI, and hosts the DICOM SCP on a worker
thread. The two share nothing but the data folder, so a change the command line makes (for example `dicom scp
enable`) reaches a running server through the files: the server re-reads the SCP's document every 3 seconds
and at once on `SIGUSR1`.

## 3. Repository layout

| Path | What it is | Own README |
| --- | --- | --- |
| `python/` | One uv project, three importable packages: `iamsupercb`, `solitude`, `multitude`. `pyproject.toml`, `uv.lock`, `tests/` | [python/README.md](../python/README.md) |
| `python/src/iamsupercb/` | The library: `osinfo`, `log`, `paths`, `profiles`, `config`, `permissions`, `commands`, `overview`, `clikit`, `lifecycle`, `errors`, and the subpackages `fastapi`, `notes`, `dicom` | [README](../python/src/iamsupercb/README.md) |
| `python/src/iamsupercb/fastapi/` | The web server: app factory, settings, sign-in, routes, the SCP host, serving the UI | [README](../python/src/iamsupercb/fastapi/README.md) |
| `python/src/iamsupercb/notes/` | The notes store: locations, check-outs, safe paths, export | [README](../python/src/iamsupercb/notes/README.md) |
| `python/src/iamsupercb/dicom/` | The archive, its index, the SCU, the SCP, conversion, rendering, TLS | [README](../python/src/iamsupercb/dicom/README.md) |
| `python/src/solitude/`, `python/src/multitude/` | The two apps: `cli.py` and `__main__.py` | [solitude](../python/src/solitude/README.md), [multitude](../python/src/multitude/README.md) |
| `react/` | The web UI: Vite, React 19, TypeScript | [react/README.md](../react/README.md) |
| `workbench/` | The VS Code extension | [workbench/README.md](../workbench/README.md) |
| `chromium/` | The Manifest V3 extension | [chromium/README.md](../chromium/README.md) |
| `.claude/` | `CLAUDE.md`, `scripts/` (`bump-version.sh`, `scan-secrets.sh`), `skills/` | [.claude/README.md](../.claude/README.md) |
| `.dotfiles/` | `install-ubuntu.sh`, an installer for Ubuntu and Debian with `--check` and `--no-project` | [README](../.dotfiles/README.md) |
| `docker/` | Nothing yet. `docker/secrets/` and `docker/certs/` are ignored by git | [README](../docker/README.md) |
| `docs/` | This document, `IMPLEMENTATION_PROMPTS.md`, `GENERATIONAL_SOFTWARE_ENGINEERING.md`, a README | [README](README.md) |
| `iamsupercb.code-workspace` | The VS Code workspace the Workbench waits for | |

All four projects share one version number, kept in twelve files and checked by `python/tests/test_versions.py`
(see [section 16](#16-development-workflow-and-tooling)).

## 4. The library core

### 4.1 Layers

```mermaid
flowchart BT
    errors["errors, log, osinfo"]
    perm["permissions"]
    paths["paths"]
    config["config"]
    profiles["profiles"]
    life["lifecycle, clikit"]
    notes["notes"]
    dicom["dicom"]
    fastapi["fastapi"]
    over["overview"]
    cmds["commands"]
    apps["solitude, multitude"]

    errors --> perm --> paths --> config --> profiles
    config --> notes
    profiles --> notes
    config --> dicom
    profiles --> dicom
    config --> fastapi
    notes --> fastapi
    dicom --> fastapi
    life --> fastapi
    fastapi --> over
    dicom --> over
    profiles --> cmds
    notes --> cmds
    dicom --> cmds
    fastapi --> cmds
    over --> cmds
    cmds --> apps
```

An arrow means "is used by". `commands` is the only module that knows the whole library, and it imports
`overview` only when `overview` runs because that pulls in the server's modules.

### 4.2 Modules

| Module | Responsibility | Public surface |
| --- | --- | --- |
| `osinfo` | The operating system, detected once at import | `CURRENT: OSInfo` (`family`, `version`, `distro`, `is_wsl2`, `username`); `OSFamily` (`WINDOWS`, `MACOS`, `LINUX`, `OTHER`); `process_username()`, which is the account the process runs as and is never taken from the environment or a request |
| `log` | Logging setup | `configure_logging(level)`, `get_logger(name)`; format `%(asctime)s %(levelname)s %(name)s: %(message)s` |
| `errors` | The error tree | `CoreError` and its children ([4.5](#45-errors)) |
| `permissions` | Owner-only files | `restrict_to_owner(path, is_dir=False)`, `make_private_dirs(path)`, and `staged(path, content)`, a context manager that writes an owner-only temp file beside `path` for the caller to move into place |
| `paths` | Where data lives | `use_app`, `app_name`, `base_dir`, `app_root`, `core_dirs`, `profile_dirs`, `scope_dirs`, `config_dir`, `ephemeral_dir`, `check_name`, `CORE`, `DEFAULT_PROFILE` |
| `config` | JSON config documents | `config_path`, `config_names`, `load_config`, `save_config`, `load_or_seed_config`, `redact_sensitive_values`, `is_reserved`, `RESERVED_NAMES` |
| `profiles` | Named profiles | `profile_names`, `current_profile`, `resolve`, `set_profile`, `create_profile`, `clone_profile`, `delete_profile`, `reset_profile` |
| `commands` | The shared command line | `register(app, name)`, `PROFILE_ENV = "IAMSUPERCB_PROFILE"`, `CORE_COMMANDS` |
| `overview` | What the app holds, for the Workbench | `overview() -> dict` |
| `lifecycle` | Starting, watching and stopping long-running commands | `ensure_port_available(host, port)`, `confirm_exit(label)`, `monitor_until_dead`, `monitor_until_dead_or_confirm_exit` |
| `clikit` | Command-line helpers | `fail(message)` (prints to stderr, exits 1), `cli_errors()` (a context manager that turns a `CoreError` into `fail`) |

### 4.3 Scopes: core and profiles

`paths.use_app(name)` names the app whose data this process uses and creates its core folder and its `default`
profile if they are missing. A *scope* then says which data is meant:

- `CORE`, the sentinel object, is what runs once per app whatever the profile is.
- A string is one profile's folder name.
- `None` is the active profile, which a command line chose with `--profile`.

```mermaid
flowchart TD
    base["base: XDG_DATA_HOME or ~/.local/share (Linux), ~/Library/Application Support (macOS), APPDATA (Windows)"]
    vendor["iamsupercb/"]
    app["solitude/ or multitude/"]
    core["core/"]
    profiles["profiles/"]
    prof["default/, work/, ..."]
    ccfg["config/ : fastapi.json, fastapi_auth.json, fastapi_keys.json, notes.json, dicom_scp.json"]
    ceph["ephemeral/ : notes, notes_private, notes_locks, notes_owners.json"]
    pcfg["config/ : dicom_scu.json, any document"]
    peph["ephemeral/ : notes, notes_private, notes_locks, dicom/archive"]

    base --> vendor --> app
    app --> core
    app --> profiles --> prof
    core --> ccfg
    core --> ceph
    prof --> pcfg
    prof --> peph
```

`base_dir()` ignores a relative `XDG_DATA_HOME` or `APPDATA`, so data never lands under the current directory.
A profile name is `[A-Za-z0-9_-]+` and is case-insensitive; a folder made by hand with capitals still counts
(`Default` is the default profile). `default` always exists and can be reset but not deleted or created.

Profile operations (`profiles.py`):

- `create_profile(name)` makes an empty folder (0700).
- `clone_profile(source, new_name)` copies the *config documents only*, never working data (notes, the DICOM
  archive), and removes the half-made profile if anything fails.
- `delete_profile` and `reset_profile` refuse the active profile, and `reset_profile` empties a profile and keeps
  its folder. Both delete the profile's notes (everyone's) and its DICOM archive.

### 4.4 Config documents

One file per document, `<name>.json`, in a scope's `config/` folder. `_normalize` lowercases the name and
requires `[a-z0-9_-]+`, so two spellings can never reach one file.

- **Writes are atomic.** `save_config` writes an owner-only temp file in the same folder (`staged`) and moves
  it over the document: a reader sees the old text or the new, never part of one.
- **First creation wins.** `load_or_seed_config(name, default_factory, logger, scope=...)` creates a missing
  document with a hard link (falling back to a rename on a filesystem without them), so when several processes
  create it at once the first write wins and all return it. The factory runs *before* writing, so a failure
  leaves nothing behind.
- **Reserved documents.** `RESERVED_NAMES = {"fastapi_auth", "fastapi_keys"}` are core documents another code
  path owns. `core config set` refuses them, and `overview` does not list them.
- **Redaction.** `redact_sensitive_values` replaces with `<redacted>` the value of any key whose name, lowercased
  with `_` and `-` dropped, contains `apikey`, `authorization`, `credential`, `passfile`, `passphrase`,
  `passwd`, `password`, `private`, `secret` or `token`. It also scrubs a password written into a URL
  (`scheme://user:password@host`) and sensitive `?key=value` query parameters. That is the only thing that hides
  a secret in anything shown to a person or a client, which is why the auth document names its lifetime
  `access_expire_minutes` and not `..._token_expire_minutes`.

### 4.5 Errors

```mermaid
flowchart TD
    core["CoreError"]
    core --> cnf["ConfigNotFoundError"]
    core --> cinv["ConfigInvalidError"]
    core --> perr["ProfileError"]
    core --> port["PortUnavailableError (also RuntimeError)"]
    core --> died["ServiceDiedError"]
    core --> note["NoteError"]
    core --> dicom["DicomError"]
    note --> n1["NoteNotFoundError"]
    note --> n2["NoteExistsError"]
    note --> n3["NoteConflictError"]
    note --> n4["NoteLockedError"]
    note --> n5["NoteForbiddenError"]
    note --> n6["NoteTooLargeError"]
    note --> n7["NoteTypeError"]
    dicom --> d1["DicomStoreError"]
    dicom --> d2["DicomNotFoundError"]
    dicom --> d3["DicomConflictError"]
    dicom --> d4["InvalidQueryError (also ValueError)"]
    dicom --> d5["DicomServerError"]
```

### 4.6 Lifecycle

`ensure_port_available(host, port)` binds each resolved address once (with `SO_REUSEADDR` on POSIX, as the server
does, so a just-stopped one is not "in use") and raises `PortUnavailableError` with a readable message.
`monitor_until_dead` polls watched handles and raises `ServiceDiedError` when one stops;
`monitor_until_dead_or_confirm_exit` turns Ctrl+C into the question `Stop <label>? [Y/n]` (anything but `n` or
`no` stops). The web server and `dicom scp serve` both stop this way.

## 5. The command lines

`solitude` and `multitude` are each `typer.Typer(no_args_is_help=True)` plus `register(app, name)`. The root has
no options of its own except `--profile`/`-p` (environment variable `IAMSUPERCB_PROFILE`, default `default`),
which `register` adds in its callback. The callback configures logging, calls `paths.use_app(name)` and, unless
the subcommand is a **core command** (`status`, `serve`, `fastapi`, `core`, `notes`, `dicom`, `overview`), makes
the profile active. A profile that does not exist is a one-line error naming `<app> profile list`, except for
`profile` itself, which continues as `default` so a missing profile can be created.

The two apps' trees are identical apart from the name. The `python -m` form also works (`__main__.py`).

```text
<app>                                  --profile/-p NAME
├── status                             the detected operating system
├── paths                              data directories of core and the active profile
├── overview                           what the app holds and where, as JSON (the Workbench reads it)
├── serve                              the web server (and the DICOM SCP when enabled)
├── fastapi
│   ├── settings                       the server settings, created the first time
│   └── auth
│       ├── settings                   the sign-in settings, secrets hidden
│       └── keys
│           ├── generate               make a key pair: register the public half, write the private half
│           ├── add                    register a public key made elsewhere
│           ├── list
│           └── remove                 its sessions end when their access token runs out
├── core
│   └── config
│       ├── list
│       ├── show NAME                  secrets redacted
│       └── set NAME                   --json TEXT | --json-file FILE (exactly one); reserved names refused
├── notes
│   ├── list, show, write, edit, checkout, checkin, delete, visibility, image, export
│   └── locations
│       ├── list
│       ├── add                        an external folder, read-only unless --writeable
│       └── remove                     the folder and its notes stay
├── dicom
│   ├── syntaxes                       every transfer syntax and what this install can do
│   ├── render FILE                    a frame to PNG (imaging extra)
│   ├── archive
│   │   ├── copy SRC DST               filters; --dry-run; --overwrite
│   │   └── move SRC DST               asks first unless --yes or --dry-run
│   ├── scp
│   │   ├── serve                      run the listener in the foreground; Ctrl+C asks
│   │   ├── enable
│   │   ├── disable
│   │   ├── settings                   show the document; settings set changes what is passed
│   │   └── ae
│   │       ├── list, add, remove
│   │       ├── callers       list | add | remove
│   │       └── destinations  list | add | remove
│   └── scu
│       └── echo, store, find, get, move
├── config                             the active profile's documents
│   ├── list
│   ├── show NAME
│   └── set NAME
└── profile
    ├── list
    ├── current
    ├── create NAME
    ├── clone SOURCE NEW_NAME          config documents only
    ├── delete NAME                    --yes skips the question
    └── reset NAME                     --yes skips the question
```

Which commands use a profile: the profile commands (`config`, `profile`) and `dicom scu` (its settings are the
profile's `dicom_scu` document). `dicom archive` names its profiles in the command, and the SCP's settings are a
core document, so neither uses `-p`.

Exit codes: 0 on success, 1 for any `CoreError` or a `fail(...)`, 3 when `serve` never started the server.
`dicom scu find|get|move` exit 1 whenever the operation did not succeed, and say why on stderr first.

## 6. The web server

`solitude serve` runs uvicorn on the FastAPI app that `create_app(settings=None, auth=None)` builds.

### 6.1 Settings

The core document `fastapi` (`FastapiSettings`, extra keys refused):

| Field | Default | Meaning |
| --- | --- | --- |
| `host` | `127.0.0.1` | Bind address |
| `port` | `8000` for `solitude`, `8001` for `multitude` (`APP_PORTS`) | Each app has its own so both can run |
| `log_level` | `info` | `critical`, `error`, `warning`, `info`, `debug` or `trace` |
| `tls_certfile`, `tls_keyfile` | empty | Both or neither (a validator enforces it) |
| `spa_dist_dir` | empty | The web UI build; empty means `react/dist` in this repository |

The environment (`IAMSUPERCB_FASTAPI_<FIELD>`) is read once, to create the document. `peek_fastapi_settings()`
gives what `serve` would use without creating the document, which is what `overview` calls.

### 6.2 What `serve` does

1. Load the settings. A TLS file that is not a file is one line (`tls_certfile not found: ...`).
2. Build the app. Warn if the host is not loopback and TLS is off ("passwords and tokens travel in clear
   text"), and warn if no sign-in method is usable.
3. `ensure_port_available`, then run `Server`, a uvicorn server that asks `Stop the <app> server? [Y/n]` on
   Ctrl+C (a second Ctrl+C takes the open question as yes).
4. Exit 3 if the server never started.

### 6.3 The app

```mermaid
flowchart TD
    req["Request"] --> lb["LimitBody: 413 over the cap"]
    lb --> th{"Bound to loopback?"}
    th -->|"yes"| trusted["TrustedHostMiddleware: only loopback names"]
    th -->|"no"| router
    trusted --> router["router /api"]
    router --> core["/api/core: health and sign-in open, the rest needs a session"]
    router --> profs["/api/profiles: all needs a session"]
    router --> spa["SPA mounted at / matches the rest"]
    core --> err["NoteError handler: note_error maps to status codes"]
    profs --> err
```

- **`LimitBody`** rejects a request whose `Content-Length` is above `MAX_BODY_BYTES` (`MAX_IMAGE_BYTES` plus
  1 MiB, because the largest thing sent is an image) with `413 {"detail": "The request is too large."}`, and
  counts the bytes of a body sent in pieces.
- **`TrustedHostMiddleware`** is added only when the server binds a loopback address, with the names
  `localhost`, `127.0.0.1`, `[::1]` and the bound host. It refuses another site's page that reaches this
  machine by DNS rebinding.
- **`/docs`, `/redoc` and `/openapi.json`** are on and need no sign-in. Their pages load scripts from a CDN.
- **`app.state`** holds `settings`, `scp` (a `ScpService`) and `idp` (an `IdentityProvider`).
- **The lifespan** runs `host_scp(app.state.scp)`: the SCP starts with the server and stops with it.

### 6.4 Routes

The file tree under `fastapi/api/` mirrors the URL tree. `require_auth` is the one dependency that reads a
bearer access token and answers `401 "Sign in required."` with `WWW-Authenticate: Bearer`.

| Route | Auth | Purpose |
| --- | --- | --- |
| `GET /api/core/health` | open | `{status, version, app}` |
| `GET /api/core/auth/methods` | open | Each method's `MethodInfo` (`id`, `enabled`, `available`, `username`, `reason`) |
| `POST /api/core/auth/methods/os_user/token` | open | Password sign-in |
| `POST /api/core/auth/methods/ed25519/challenge`, `.../token` | open | Key sign-in |
| `GET /api/core/auth/methods/msal/login`, `.../callback` | open | Microsoft sign-in (redirects, 303) |
| `POST /api/core/auth/tokens/exchange`, `.../refresh` | open | One-time code to tokens; renew a session |
| `GET /api/core/auth/principal` | session | Who is signed in (`subject`, `method`, `display`) |
| `GET /api/core/settings` | session | What this process loaded, redacted |
| `GET /api/core/osinfo` | session | The operating system |
| `GET /api/core/paths` | session | `app_root`, `config_dir`, `ephemeral_dir` |
| `GET /api/core/config`, `/config/{name}` | session | Core documents, redacted (`422` bad name, `404` none, `422` unreadable) |
| `GET /api/core/notes` | session | The core and external note locations |
| `.../api/core/notes/{location}/...` | session | The note routes ([section 8](#8-notes)) |
| `/api/core/dicom/...` | session | The SCP's status, settings and AE titles ([section 9.7](#97-the-scp-over-the-web)) |
| `GET /api/profiles` | session | `{names}` |
| `GET /api/profiles/{profile}/paths`, `/config`, `/config/{name}` | session | One profile's folders and documents, redacted |
| `/api/profiles/{profile}/notes/...` | session | The note routes for one profile |

A profile in the address is checked by `profile_folder`: `422 "Invalid profile name."` or `404 "No such profile."`.
Only the notes routes and the DICOM SCP routes write; everything else is read-only.

`SPAStaticFiles` serves `react/dist`. It answers a client-side route (no suffix, not under `api`) with
`index.html`. `index.html` is sent with `Cache-Control: no-cache` and `Content-Security-Policy: img-src 'self'
blob: data:`, so a note's Markdown cannot make the browser fetch pictures from elsewhere; files under `assets/`
are named after their content and cached for a year (`immutable`). Without a build, the server logs
"No web UI at ...: serving the API only" and serves the API alone. An installed wheel has no `react/dist`: set
`spa_dist_dir`.

### 6.5 Hosting the DICOM SCP

`fastapi/scp_host.py` (`REFRESH_SECONDS = 3.0`). `host_scp(service)` starts the service on a worker thread,
installs a `SIGUSR1` handler (where the platform has one) that calls `service.refresh(force=True)`, and starts a
task that calls `service.refresh` every 3 seconds. Everything the service does can block, so it all runs through
`run_in_threadpool`. A failure is logged and never stops the server. See the flow in
[section 15.5](#155-the-scp-follows-its-document).

## 7. Authentication and security

### 7.1 Methods

Three ways to prove who you are, each switched by a flag in the core `fastapi_auth` document. A switched-off
method's routes answer `404 "Not Found"`, so a client never mistakes a setting for a server that is out of date.

| Method | Subject | How |
| --- | --- | --- |
| `os_user` | `os:<user>` | The password of the account the *server* runs as, checked with PAM (`python-pam`, Linux and macOS) or `LogonUser` (`pywin32`, Windows). There is no user name in the request |
| `ed25519` | `ed25519:<key id>` | The client signs a one-time challenge with a private key. The server keeps only public keys in the core `fastapi_keys` document |
| `msal` | `msal:<object id>` | Microsoft Entra ID authorization-code flow. Needs `msal_client_id`, `msal_tenant_id`, `msal_client_secret`, and a non-empty `msal_allowed_users` (empty means nobody) |

`MethodInfo.available` says whether a method can work right now: `os_user` needs a known server account, a
supported platform and its library installed; `ed25519` needs at least one usable key; `msal` is available
when enabled.

### 7.2 Settings

The core document `fastapi_auth` (`AuthSettings`). The environment (`IAMSUPERCB_FASTAPI_AUTH_<FIELD>`) seeds
everything *except* the secret, so the environment can never supply `jwt_secret_key`: the first load generates
it with `secrets.token_urlsafe(32)`.

| Field | Default |
| --- | --- |
| `jwt_secret_key` | generated, at least 32 characters |
| `jwt_algorithm` | `HS256` (`HS384`, `HS512` allowed) |
| `issuer` | `iamsupercb` (the effective issuer is `iamsupercb:<app>`, so one app's tokens mean nothing to another) |
| `access_expire_minutes` | `30` |
| `refresh_expire_minutes` | `10080` (7 days) |
| `challenge_ttl_seconds` | `60` |
| `login_max_attempts`, `login_lockout_seconds` | `5`, `60` |
| `os_user_enabled`, `ed25519_enabled`, `msal_enabled` | `true`, `true`, `false` |
| `msal_client_id`, `msal_tenant_id`, `msal_client_secret`, `msal_redirect_uri` | empty (the redirect URI is worked out from the server's address when empty) |
| `msal_scopes`, `msal_allowed_users` | `[]` |

### 7.3 Tokens

`TokenService` issues a `TokenPair` (`access_token`, `refresh_token`, `token_type = "bearer"`, `expires_in`).
Both are JWTs with the claims `iss`, `sub`, `amr` (the method), `display`, `via`, `type` (`access` or
`refresh`), `jti`, `iat` and `exp`; all but `via` are required on decode. Times are checked against the
service's own clock, not the library's. A refresh token works **once**: `refresh()` records its `jti` in memory
until it would have expired, and a second use raises `TokenError`. `TokenError` never says why.

`IdentityProvider.refresh` also checks the session is still admitted: `os_user` must still be enabled; an
`ed25519` session needs the key to still be registered; an `msal` one needs the user still on the allowed list.
That is why removing a key ends its sessions when their access token runs out.

### 7.4 Defences, by threat

| Threat | Defence |
| --- | --- |
| Password guessing | `LoginLockout` counts attempts for the whole account (there is one): 5 attempts, then `429 "Too many attempts. Try again later."` for 60 seconds |
| Replayed challenge | A challenge is popped from an `ExpiringStore` before it is checked, so it is used up whatever the outcome; the signed text begins with a fixed domain line (`iamsupercb-ed25519-challenge`) plus issuer, key id and nonce |
| Probing which key ids exist | `start_challenge` answers for any key id; failure is a uniform `401 "Sign-in failed."` |
| A token in a redirect | Microsoft sign-in ends with `/?code=<one-time code>`, which `POST /tokens/exchange` redeems once within 60 seconds; the browser URL never carries a token |
| Microsoft account of the wrong directory or person | `tid` must equal `msal_tenant_id` and one of `preferred_username`, `upn`, `email` or `oid` must be in `msal_allowed_users`; Microsoft's own tokens are dropped after the ID token is read |
| A secret in a response | `redact_sensitive_values` on every config route and `/api/core/settings` |
| A secret in a file others can read | Owner-only modes on every file and folder the library creates |
| DNS rebinding | `TrustedHostMiddleware` on loopback binds |
| Large bodies | `LimitBody`, plus note and image caps |
| Clear-text credentials | Warnings at startup for a non-loopback host without TLS |
| A picture fetched from elsewhere by a note | The `img-src 'self' blob: data:` policy on `index.html` |

The in-memory stores (`ExpiringStore`: challenges, Microsoft flows, exchange codes) hold at most 1000 entries
each and drop the oldest. They are lost on restart, which at worst makes a sign-in start again.

### 7.5 Other security properties

- **Files:** `permissions.restrict_to_owner` sets 0600/0700 on POSIX and a protected owner-only access list on
  Windows. A failure is logged and does not block the write that asked for it.
- **Paths in notes:** `notes.safepath` accepts only relative, `/`-separated paths that cannot leave their
  location; hidden names, device names and characters some filesystem cannot hold are refused.
- **External note folders** may not contain or sit inside the iamsupercb data folder, which holds secrets and
  private notes.
- **No patient data** is logged: logs name AE titles, UIDs and addresses; errors that name a setting name its
  field, never its value; the `pynetdicom` log is kept to warnings.
- **No path to a client:** the SCP's status and the DICOM routes never include a server path.
- **A wrong sign-in answer says little:** `Wrong password.`, `Sign-in failed.`, `That sign-in code is not valid.`,
  `Your session has ended.`

## 8. Notes

Markdown and text notes, kept as files. `Notes(location, user)` (`notes/store.py`) is one user's view of one
location.

### 8.1 Locations

| Location id | Where | Writable | Visibility |
| --- | --- | --- | --- |
| `core` | the core `ephemeral/notes` | yes | private/shared in `multitude` |
| `profile:<name>` | the profile's `ephemeral/notes` | yes | private/shared in `multitude` |
| `external:<name>` | a folder registered in the core `notes` document | only if registered `writeable` | none |

`multitude` is in `MULTI_USER_APPS`, so its core and profile notes are `private` (one folder per user under
`notes_private/`, named by `User.key`, a readable form of the subject plus a 12-character hash) or `shared`.
`solitude` has one user and no visibility. A `User` is `(subject, name)`; the command line's user is
`local_user()`, the process account, which is the same person as signing in with that account's password.

The core `notes` document (`NotesSettings`): `checkout_hours` (default 8, above 0 and at most 720) and
`external`, a mapping of name to `{path, writeable}`.

### 8.2 Rules

- **Types and sizes:** `.md` and `.txt` notes up to 1 MiB (`MAX_NOTE_BYTES`); images (`.png`, `.jpg`, `.jpeg`,
  `.gif`, `.webp`) up to 10 MiB (`MAX_IMAGE_BYTES`), and the file's first bytes must match its extension. At
  most 2000 notes are listed (`MAX_LISTED`) and the answer says when it was cut (`truncated`).
- **Check-out:** changing a note needs it checked out to you. A check-out lasts `checkout_hours`; one record
  file per checked-out note, guarded by a file lock (`locks.held`) because the server and the command line are
  separate processes. `check_in(..., force=...)` is never forced from the web.
- **Optimistic concurrency:** `Note.revision` is a SHA-256 of the bytes; `save(path, content, revision,
  visibility)` fails with `NoteConflictError` if the note changed after the version the change started from.
- **Ownership:** a shared note is deleted or made private only by its creator (recorded in
  `notes_owners.json`); one with no recorded creator, such as a file added by hand, by anyone.
- **Images** belong to a note: they live in a folder named after the note's file plus `.assets`, are uploaded
  with `add_image(...)` (which returns the Markdown link relative to the note's folder) and are deleted with it.
- **Export:** `notes export` draws the note's Mermaid blocks to SVG or PNG with the installed `mermaid-cli`
  (timeout 180 s).

### 8.3 HTTP

`note_routes(opened)` builds the same routes for every location: `GET /files`, `GET|POST|PUT|DELETE /note`,
`POST /visibility`, `POST /checkout`, `POST /checkin`, `GET|POST /image`. Mounted at
`/api/core/notes/{location}` and `/api/profiles/{profile}/notes`. An image response carries
`X-Content-Type-Options: nosniff` and `Cache-Control: private, no-store`.

| Status | Raised as |
| --- | --- |
| 403 | `NoteForbiddenError`: the location is read-only, or only the creator may do this |
| 404 | `NoteNotFoundError` |
| 409 | `NoteExistsError` (name taken), `NoteConflictError` (changed) |
| 413 | `NoteTooLargeError` |
| 415 | `NoteTypeError` |
| 423 | `NoteLockedError`: not checked out to you |
| 422 | any other `NoteError` |

## 9. DICOM

DICOM is a core feature: one implementation, mounted by both apps as the `dicom` command, each app with its own
data. It has five parts, built from the bottom up.

```mermaid
flowchart BT
    arch["Archive: repo, index, matching"]
    conv["Transfer syntaxes, conversion, rendering, TLS"]
    scu["SCU: echo, store, find, get, move"]
    scp["SCP: listener, AE titles, routing"]
    web["Web routes, web UI page, Workbench line"]
    arch --> scu
    conv --> scu
    arch --> scp
    conv --> scp
    scu --> cli["dicom command line"]
    scp --> cli
    scp --> web
```

Only DICOM commands import the network library: `pydicom` and `pynetdicom` load when one runs, so the other
commands start as fast as before.

### 9.1 The archive

One archive per profile, in `<profile>/ephemeral/dicom/archive`, owner-only. `solitude` and `multitude` do not
share them. Both layouts implement the `DicomRepo` protocol: `store(dataset)`, `retrieve(uid)`, `find(query)`
(headers only), `exists(uid)`, `delete(uid)`.

| Layout (`RepoType`) | Where an instance is |
| --- | --- |
| `filesystem` | `<archive>/<SOPInstanceUID>.dcm` |
| `hierarchical` | `<archive>/<StudyInstanceUID>/<SeriesInstanceUID>/<SOPInstanceUID>.dcm` (no Patient level: PatientID is personal data and can change) |

- **The type is recorded once** in `.iamsupercb-repo.json` (`MARKER_NAME`), so a later settings change can never
  point a server at a layout that hides what is stored. `open_repo(root, requested)` uses the recorded type when
  it differs and logs a warning.
- **Writes are atomic** (temp name, then move), and a SOP Instance UID exists once: sent again under another
  study or series, the instance moves.
- **UIDs from peers** are accepted into a path only as digits and dots.
- **The index** is `.iamsupercb-index.sqlite`, a cache of the disk and never the record. Every query first brings
  it up to date (a folder is listed again only if its modification time changed, a file only if its time, size
  or inode did; anything younger than 2 seconds is always looked at again). `find` still reads each candidate
  file, so an answer is what a scan gives. A corrupt or locked index is rebuilt or skipped with one warning.
- **Matching** (`repo/matching.py`) is one set of rules for every repo and the index: `*` and `?` wildcards, a
  value matches in full, several values (a list or backslash-separated) are alternatives, and an empty value,
  a sequence or `QueryRetrieveLevel` is not matched on.
- **Between profiles:** `transfer_between_profiles(source, destination, move=...)` and the `dicom archive copy|move`
  commands, with the filters `--patient-id`, `--patient-name`, `--study-instance-uid`, `--series-instance-uid`,
  `--sop-instance-uid`, `--modality`, `--study-date`. An *empty* filter value is refused: from a script with an
  unset variable, "move this patient" would otherwise become "move everything". `move` deletes from the source
  only after the destination has stored the instance and reports it present. Output is
  `copied=<n> skipped=<n> failed=<n> removed=<n>`.

### 9.2 Transfer syntaxes, conversion, rendering, TLS

- Storage works in every transfer syntax `pynetdicom` knows (45). Without a codec an instance is stored, sent,
  retrieved and moved byte for byte in the syntax it came in.
- Conversion only ever picks a **lossless** target for you: uncompressed (the two little endians are one for
  this purpose), RLE Lossless, and with the `imaging` extra JPEG-LS Lossless and JPEG 2000 Lossless. Big
  Endian, Deflated and every lossy syntax are never chosen by themselves. A conversion keeps the pixels and the
  SOP Instance UID; compressing into a lossy syntax would make a new instance.
- `choose_syntax(current, accepted)` prefers the instance's own syntax, then a free relabel between the little
  endians, then a lossless compression. `transcode(dataset, target)` converts in place.
  `store_contexts(pairs, allowed)` builds the presentation contexts to ask for and never exceeds 128
  (`MAX_REQUESTED_CONTEXTS`).
- `render_frame(dataset, frame=0, window=None)` returns a Pillow image (8-bit `L` or `RGB`) and `render_png` the
  bytes; the modality LUT, then the window, then the instance's own, then its minimum and maximum; MONOCHROME1
  is inverted.
- The **`imaging` extra** (`pip install iamsupercb[imaging]`: numpy, Pillow and the JPEG, JPEG-LS and JPEG 2000
  codecs) is part of the repository's `dev` group, so a plain `uv sync` has it. Without it everything still
  works except rendering and the syntaxes that need those codecs.
- **TLS:** `build_server_context` and `build_client_context` give a context with TLS 1.2 as the least. A server
  with a `cafile` checks its clients' certificates; a client checks the server's certificate and name against
  `cafile` or the system's authorities; `verify=False` logs a warning. `warn_if_exposed(host, tls_on, what)`
  warns when a listener binds anything but loopback without TLS.

### 9.3 Status codes

`dicom/status.py` holds the standard's DIMSE values and one way to read them:

| Name | Value |
| --- | --- |
| `SUCCESS` | `0x0000` |
| `PENDING`, `PENDING_WARNING` | `0xFF00`, `0xFF01` |
| `CANCEL` | `0xFE00` |
| `SUB_OPERATIONS_WARNING` | `0xB000` |
| `UNABLE_TO_PROCESS` | `0xC000` |
| `IDENTIFIER_MISMATCH` | `0xA900` |
| `STORE_REJECTED` | `0xC210` (this package's own status for a C-STORE it could not persist) |

`status_code(status)` returns the `Status` of a response or `None`. `pynetdicom`'s `send_c_*` methods return an
empty `Dataset`, never `None`, after a timeout or an abort, so the status is always read this way.

### 9.4 The SCU

`dicom scu echo|store|find|get|move` asks other systems. Unlike the rest of `dicom`, it uses a profile, because
its settings are the profile's `dicom_scu` document (`ScuSettings`, extra keys refused, seeded once from
`IAMSUPERCB_DICOM_SCU_<FIELD>`):

| Field | Default |
| --- | --- |
| `ae_title` | `SOLITUDE_SCU` or `MULTITUDE_SCU` |
| `default_remote_host`, `default_remote_port`, `default_remote_ae` | `localhost`, `104`, `REMOTE_SCP` |
| `timeout` | `30` |
| `max_pdu_length` | `16382` (`0` is unlimited) |
| `transfer_syntaxes` | `[]` (every one) |
| `tls`, `tls_verify` | `false`, `true` |
| `tls_cafile`, `tls_certfile`, `tls_keyfile`, `tls_server_hostname` | empty |

`c_echo`, `c_find`, `c_get`, `c_move` and `c_store` take the settings as a parameter and keep nothing between
calls. Their commands print `[PASS] status=0x0000` or `[FAIL] ...`, `sent=<n> failed=<n> total=<n>`,
`found=<n>`, and `completed=<n> failed=<n> warning=<n>`. A bad file never stops the others in a `store`; a peer
that drops the association makes the rest one error. `find`, `get` and `move` exit 1 unless the operation
succeeded, so an unreachable peer, a wrong called AE title and an unknown move destination (`0xA801`) never
look like "found nothing".

### 9.5 The SCP

One listener serves every **called AE title** added to the `dicom_scp` core document (`ScpSettings`, seeded
once from `IAMSUPERCB_DICOM_SCP_<FIELD>`). Each AE title is the archive of one profile.

| Field | Default |
| --- | --- |
| `enabled` | `false` |
| `host`, `port` | `127.0.0.1`, `11112` (`solitude`) or `11113` (`multitude`) |
| `timeout` | `30` |
| `max_pdu_length`, `maximum_associations` | `16382`, `10` |
| `transfer_syntaxes` | `[]` (every one) |
| `repo_type` | `hierarchical` |
| `tls_certfile`, `tls_keyfile`, `tls_cafile`, `tls_require_client_cert` | empty, empty, empty, `true` |
| `ae_titles` | one, `SOLITUDE` or `MULTITUDE`, for the `default` profile |

Each `AeTitle`: `profile`, `allowed_callers` (a calling AE title from any host, or from an IP address or
subnet, never a name), `allow_any_caller`, `move_destinations` (`ae_title`, `host`, `port`, optionally `tls` and
`transfer_syntaxes`), optional `transfer_syntaxes` and `repo_type`. `allow_any_caller` and `allowed_callers`
together are an error.

**Safe defaults.** Nothing listens until asked. An AE title with no allowed caller refuses everyone. A refusal
tells the peer nothing about why: `0x03` (a caller that is not allowed), `0x07` (an AE title that does not
exist), `0x01` (a profile that is gone), and the reason goes to the log. AE titles are not authentication; the
authentication is the TLS client certificate, which a listener with a `tls_cafile` requires by default.

**What it answers.** C-ECHO; C-STORE (each instance kept in the syntax it arrived in; a failure status `0xC210`
for no SOP Instance UID, a dataset whose own SOP Class is not the negotiated one, or a repo that cannot store);
C-FIND from the archive with the shared matching; C-GET and C-MOVE only when the request names something
exactly (a wildcard or an empty identifier would be the whole archive); C-MOVE only to the destinations listed
on the AE title, over a new association from that AE title, and a TLS destination is always contacted with TLS.

**`ScpService`** is what the server holds: `start`, `refresh(force=False)`, `stop`, `status`. It applies the
document when it changes and restarts the listener only for what needs it (host, port, timeouts, TLS and its
files, which are watched for a renewed certificate). Its state is one of `disabled`, `running`, `failed`,
`no_ae_titles`. `ScpStatus` carries `state`, `enabled`, `detail` (why it failed, naming no path), `host`,
`port`, `tls`, `started_at`, `active_associations`, `outdated_associations` and, per AE title, `ae_title`,
`profile`, `problem`, `received` and `last_activity`. Changes to AE titles apply to the next association; an
open connection keeps the terms it was accepted on.

`dicom scp serve` runs the same listener in the foreground (`serve_standalone`); do not run it for the same
app and port as a web server that hosts the SCP.

### 9.6 What the server prints

At INFO unless noted, and never with a patient's name or ID, a TLS path or a secret: `DICOM SCP is off ...`,
WARNING `DICOM SCP is on but has no AE title, so it does not listen`, `DICOM SCP listening on host:port [(TLS)]
for AE -> profile, ...`, ERROR `The DICOM SCP did not start: ...`, `Association accepted: 'CT1' -> 'ARCHIVE' from
10.0.0.5 (profile work; presentation contexts: 2 accepted, 0 refused)`, WARNING `Association refused: ...`, and
`Association ... released: stored 2 instance(s), refused 0`. A change made in the web UI logs who made it and
what changed (`DICOM SCP settings changed (port=11120, enabled=True) by 'me' (os_user)`).

### 9.7 The SCP over the web

`/api/core/dicom` (`fastapi/api/core/dicom.py`), session required. DICOM has no user concept, so in
`multitude` (in `SERVER_ACCOUNT_ONLY`) only a session whose method is `os_user` may use these routes: any
other is answered `403 "Only the server's own account can see or change the DICOM SCP here."`.

| Route | Does |
| --- | --- |
| `GET /scp` | `ScpStatus` |
| `GET /scp/settings`, `PATCH /scp/settings` | The listener's settings; the change returns `{settings, restarts_listener}`, `422 "Nothing to change."` for an empty one |
| `GET /scp/ae-titles`, `POST /scp/ae-titles` (201) | List; add (409 if there is one) |
| `GET`, `PUT`, `DELETE /scp/ae-titles/{ae_title}` (204) | Read; serve another profile (404 if none); remove (the archive stays) |
| `POST`, `DELETE /scp/ae-titles/{ae_title}/callers` | Accept or stop accepting calling AE titles (`host`, `allow_any`) |
| `PUT /scp/ae-titles/{ae_title}/allow-any-caller` | Accept every caller (409 while callers are listed) |
| `POST`, `DELETE /scp/ae-titles/{ae_title}/destinations` | Allow or stop allowing a C-MOVE destination |

Each change is the same function the command line calls (`dicom.scp.ae_titles`): one read-check-write under a
lock, returning what it was and what it is, writing nothing if it raises. Errors are 404 (no such AE title,
caller or destination), 409 (already there, or callers listed) and 422 (an invalid value); they name no path.

## 10. The web UI

`react/` is a Vite + React 19 + TypeScript single-page app (`engines.node >=22.18.0`). `npm run build` (`tsc
--noEmit && vite build`) writes `react/dist`, which the web server serves at `/`. `npm run dev` runs the Vite dev
server and proxies `/api` and `/openapi.json` to `127.0.0.1:8000`; `npm run dev:multitude` proxies to `8001`.
Tests are `node --test`.

### 10.1 Structure

- `App.tsx` holds the session (`auth.ts`, kept in memory and copied to the tab's `sessionStorage` under
  `iamsupercb.session`), a nav with a **Core** group and a **Profile** group, and the page chosen.
  - Core pages: Health, Settings, OS, Paths, Config, Notes, DICOM.
  - Profile pages (for the profile chosen in `ProfilePicker`, remembered): Paths, Config, Notes.
- `Login` reads `GET /api/core/auth/methods` and shows a password form when `os_user` is available and a "Sign in
  with Microsoft" link when `msal` is. It finishes a Microsoft sign-in by exchanging the `?code=` in the address,
  or shows why it failed. Ed25519 sign-in is for programs and has no form.
- `contract.json` lists every endpoint the build calls (`method` and `path`); `contract.ts` builds URLs from it
  with `url("name")`, so no path is written twice.
- `api.ts` calls the API with the bearer token. On a 401 it renews the session with the refresh token, one
  refresh at a time (a refresh token works once), and retries; if that fails the session ends and the sign-in
  page says so.

### 10.2 Staying in step with the server

`sync.ts` is pure and testable in Node. It detects two ways this tab can fall behind:

- **drift:** the server no longer offers a route this build calls (`contract.json` against `/openapi.json`);
- **stale:** the server now serves a different build from the one running (the fingerprint of the hashed
  `assets/` in `index.html`).

`createSyncStore`, `useSyncStatus` and `SyncBanner`/`SyncStatusLine` poll and show the result.

### 10.3 Notes

`NotesBrowser` lists a location's notes as a collapsible outline (`outline.ts`), and `NoteView` shows one as a
**Preview** (`react-markdown`, `remark-gfm`, Mermaid diagrams drawn by `Mermaid.tsx`) and edits it either in a
plain text area or in the **Rich** editor (`RichEditor.tsx`, Milkdown Crepe with `preserveSource`, so a document
Milkdown does not change keeps its exact text; the choice is remembered, and the editor is loaded only when
used). Unsaved text is kept per user in the tab's `sessionStorage` (`drafts.ts`) and the sign-out asks before
discarding it. Check-out, save with the revision, visibility and image upload map one to one to the note
routes.

### 10.4 DICOM page

`pages/core/Dicom.tsx` with `dicom/Listener.tsx` (status and on/off), `SettingsSection.tsx` (the listener's
settings, with the restart notice), `AeTitles.tsx` and `AeTitleCard.tsx` (AE titles, callers, destinations). It
reports the 403 that `multitude` gives to anyone but the server's own account.

### 10.5 Theme

`theme.ts` and `ThemeSwitch.tsx` keep a preference of `dark` (the default), `light` or `system` in
`localStorage`; `system` follows the operating system's `prefers-color-scheme`.

## 11. The Workbench

A VS Code extension (`engines.vscode ^1.146.0`, `extensionKind: ["workspace"]`, untrusted workspaces
unsupported). It activates only where `iamsupercb.code-workspace` is open (`activationEvents:
workspaceContains:iamsupercb.code-workspace`), and sets the context key `iamsupercbWorkbench.visible` that its
view reads. It contributes one activity-bar container, "Workbench (<version>)", with one webview.

| Tab | What it does |
| --- | --- |
| **Solitude**, **Multitude** | Start, stop, restart, open the web UI and `/docs`, read the log; the SCP line (on or off, and whether its port answers); the config documents and folders |
| **Dev** | Per-project checks one at a time or **Run all**, each with its version and a tick, cross or spinner; terminals in each project; dev servers and watch builds; Setup (check the installation, run `.dotfiles/install-ubuntu.sh` only after a dialog, package and install the extension) |
| **Settings** | Copies the workspace's colour theme to the user settings |

Design points:

- **`src/core/`** is plain TypeScript with no `vscode` import, so Node tests cover it (`overview.ts`, `server.ts`,
  `dicom.ts`, `processes.ts`, `terminal.ts`, `repo.ts`, `render.ts`, `icons.ts`, `messages.ts`); **`src/vscode/`**
  is the thin layer that touches the editor (`panel.ts`, `tasks.ts`, `processes.ts`, `workbench.ts`, `open.ts`).
- **It never signs in.** It learns what an app holds by running `uv run --no-sync <app> overview` in `python/`
  (needs `python/.venv`; says "Python dependencies are not installed. See Dev, then Setup." otherwise) and parses
  the JSON (`parseOverview`). `Overview` has `app`, `server` (`host`, `port`, `tls_certfile` or an `error`),
  `dicom_scp` (`enabled`, `host`, `port`, `tls`, `ae_titles` or an `error`), `core` and `profiles`, each folder
  with its `config_dir`, `ephemeral_dir` and `documents`.
- **It asks the port, not the server.** For the SCP it connects and hangs up; for the web server it also reads
  `/api/core/health` and its `app`, to tell whose server answers. A connection that sends no request is not a
  DICOM association, so it is neither counted nor logged. For TLS it believes only the certificate the server's
  own `tls_certfile` names.
- **It stops only what it started**, stops those when the window closes, and installs only from Setup and only
  after a dialog.
- **The branch is read from `.git/HEAD`**, so it needs neither `git` nor VS Code's Git extension.
- **The page loads nothing but its own script and style**; icons are inline Codicons.

## 12. The Chromium extension

`chromium/` is a Manifest V3 extension: `manifest.json` names the extension `iamsupercb` and gives it an
`action` with a popup (`popup.html`, built from `src/popup/main.tsx`). It requests no permissions and does not
yet talk to a server. It builds with its own `package.json` (`npm test`, `npm run typecheck`, `npm run build`
into the ignored `chromium/dist`), and its version (also in `manifest.json`) is one of the twelve copies kept
in step.

## 13. Configuration and persistence

Everything is a file under the data folder of [section 4.3](#43-scopes-core-and-profiles).

| Document | Scope | Written by | Holds |
| --- | --- | --- | --- |
| `fastapi.json` | core | `serve`, `fastapi settings`, `core config set` | The server's settings |
| `fastapi_auth.json` | core, reserved | `serve` or `fastapi auth settings`, the first time | The signing secret and the sign-in options |
| `fastapi_keys.json` | core, reserved | `fastapi auth keys ...` | Registered Ed25519 public keys: `{key_id: {public_key, label}}` |
| `notes.json` | core | `notes locations add|remove` | `checkout_hours`, external folders |
| `dicom_scp.json` | core | any `dicom scp` command, the web UI | The SCP's settings and AE titles |
| `dicom_scu.json` | profile | `config set dicom_scu`, first SCU use | The SCU's settings |
| any other `<name>.json` | either | `config set` | A user's own document |

Working data lives in `ephemeral/` and is never copied by `profile clone`: `notes/`, `notes_private/`,
`notes_locks/`, `notes_owners.json` and the DICOM `archive/`, with its marker and index.

**Environment variables** (each seeds a document the first time; after that the document decides):

| Variable | Use |
| --- | --- |
| `IAMSUPERCB_PROFILE` | The active profile |
| `IAMSUPERCB_FASTAPI_<FIELD>` | The server's settings |
| `IAMSUPERCB_FASTAPI_AUTH_<FIELD>` | The sign-in settings, never the secret |
| `IAMSUPERCB_DICOM_SCP_<FIELD>` | The SCP's settings |
| `IAMSUPERCB_DICOM_SCU_<FIELD>` | The SCU's settings |
| `XDG_DATA_HOME` (Linux), `APPDATA` (Windows) | The base folder, when absolute |
| `VISUAL`, `EDITOR` | The editor `notes edit` opens (`VISUAL` first) |

**Concurrency.** Config writes are atomic renames; note changes and check-outs go through a file lock because
the server and a command line are separate processes; `ae_titles` changes are one read-check-write under a
lock; the DICOM index is a SQLite file that is safe to delete.

## 14. Deployment topology

The repository targets one person's machine (developed on WSL2), not a hosted service.

```mermaid
flowchart LR
    subgraph machine["One machine, one OS user"]
        subgraph s["solitude"]
            sw["web server :8000"]
            sp["DICOM SCP :11112"]
        end
        subgraph m["multitude"]
            mw["web server :8001"]
            mp["DICOM SCP :11113"]
        end
        data[("~/.local/share/iamsupercb/solitude and multitude")]
        vs["VS Code with the Workbench"]
        br["Browser"]
    end
    peers["Other DICOM systems"]
    ms["Microsoft Entra ID"]

    br -->|"http://127.0.0.1"| sw
    br --> mw
    vs -->|"uv run overview, serve"| s
    vs --> m
    sw --- sp
    mw --- mp
    s --> data
    m --> data
    peers -->|"DICOM, plain or TLS"| sp
    peers --> mp
    sw -.->|"OAuth redirect"| ms
```

- **Default exposure is nil:** the web server binds `127.0.0.1` and the SCP is off and, when on, also on
  `127.0.0.1`. Opening either to the network is a settings change, and both warn when they do so without TLS.
- **Two apps side by side:** distinct ports (8000/8001, 11112/11113), distinct AE titles, distinct data folders
  and distinct token issuers (`iamsupercb:solitude`, `iamsupercb:multitude`).
- **Installation** is `.dotfiles/install-ubuntu.sh` (Ubuntu and Debian; `--check` reports, `--no-project` skips
  the project's own dependencies), then `uv sync` in `python/` and `npm ci` in each Node project.
- **Containers:** `docker/` is a placeholder with ignored `secrets/` and `certs/` folders.
- **Packaging:** `python/` builds with hatchling into one wheel with the three packages and two console scripts,
  `solitude` and `multitude`. The wheel carries no web UI build; set `spa_dist_dir`.

## 15. Key flows

### 15.1 Password sign-in

```mermaid
sequenceDiagram
    participant B as Browser
    participant S as Server
    participant L as LoginLockout
    participant P as PAM
    B->>S: GET /api/core/auth/methods
    S-->>B: os_user available, username
    B->>S: POST /api/core/auth/methods/os_user/token {password}
    S->>L: begin()
    alt locked
        S-->>B: 429 Too many attempts
    else counted
        S->>P: authenticate(server account, password)
        alt wrong
            S-->>B: 401 Wrong password
        else right
            S->>L: succeeded()
            S-->>B: 200 TokenPair
        end
    end
    B->>S: GET /api/core/auth/principal (Bearer access)
    S-->>B: subject os:user, method os_user
```

### 15.2 Ed25519 sign-in

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server
    participant K as fastapi_keys
    C->>S: POST .../ed25519/challenge {key_id}
    S-->>C: challenge_id, nonce, issuer (for any key id)
    C->>C: sign "domain, issuer, key_id, nonce" with the private key
    C->>S: POST .../ed25519/token {challenge_id, signature}
    S->>S: pop the challenge (used up either way)
    S->>K: public key for key_id
    alt unknown key, bad signature, or expired
        S-->>C: 401 Sign-in failed
    else verified
        S-->>C: 200 TokenPair, subject ed25519:key_id
    end
```

### 15.3 Microsoft sign-in

```mermaid
sequenceDiagram
    participant B as Browser
    participant S as Server
    participant E as Entra ID
    B->>S: GET .../msal/login
    S->>S: initiate_auth_code_flow, keep it by state for 10 minutes
    S-->>B: 303 to Microsoft
    B->>E: sign in
    E-->>B: 303 to .../msal/callback?code&state
    B->>S: GET .../msal/callback
    S->>E: acquire token by auth code flow
    E-->>S: ID token claims
    alt wrong tenant or not on the allowed list
        S-->>B: 303 to /?auth_error=forbidden
    else allowed
        S-->>B: 303 to /?code=one-time-code
        B->>S: POST .../tokens/exchange {code}
        S-->>B: 200 TokenPair, subject msal:oid
    end
```

### 15.4 Renewing a session

```mermaid
sequenceDiagram
    participant B as Browser
    participant S as Server
    B->>S: any route, expired access token
    S-->>B: 401 Sign in required
    B->>S: POST .../tokens/refresh {refresh_token}
    S->>S: decode as refresh, still admitted?, jti unused?
    alt valid
        S->>S: record the jti as spent
        S-->>B: 200 new TokenPair
        B->>S: retry the route
    else spent, expired or withdrawn
        S-->>B: 401 Your session has ended
        B->>B: back to the sign-in page
    end
```

### 15.5 The SCP follows its document

```mermaid
sequenceDiagram
    participant U as Person
    participant C as Command line
    participant D as dicom_scp.json
    participant H as Server (host_scp)
    participant V as ScpService
    participant L as Listener
    U->>C: solitude dicom scp enable
    C->>D: enabled = true (atomic write)
    loop every 3 seconds, and on SIGUSR1
        H->>V: refresh()
        V->>D: read, compare with the applied one
    end
    V->>L: start on host:port with the AE titles
    V-->>H: state running
    U->>C: solitude dicom scp ae add ARCHIVE default
    C->>D: new AE title
    H->>V: refresh()
    V->>V: next association uses the new terms
```

### 15.6 A peer stores an instance

```mermaid
sequenceDiagram
    participant P as Peer (CT1)
    participant L as Listener
    participant R as Router
    participant A as Archive of the profile
    P->>L: A-ASSOCIATE (calling CT1, called ARCHIVE)
    L->>R: route the association
    alt unknown AE title, caller not allowed, profile gone
        R-->>L: Rejection
        L-->>P: A-ASSOCIATE-RJ (0x07, 0x03 or 0x01)
    else
        R-->>L: Route(profile, archive, syntaxes)
        L-->>P: A-ASSOCIATE-AC
        P->>L: C-STORE dataset
        L->>L: SOP class equals the negotiated one?
        L->>A: store (temp file, then move)
        L-->>P: 0x0000, or 0xC210
        P->>L: A-RELEASE
        L->>L: log "released: stored n"
    end
```

### 15.7 Editing a note

```mermaid
sequenceDiagram
    participant B as Browser
    participant S as Server
    participant N as Notes store
    B->>S: GET /note
    S->>N: read(path), returns content and revision
    B->>S: POST /checkout {path}
    S->>N: check_out: holds the lock file, records user and expiry
    S-->>B: NoteBody with lock.mine = true
    B->>S: PUT /note?path (content, revision)
    S->>N: save: checked out to this user, revision unchanged?
    alt someone changed it
        S-->>B: 409
    else
        S-->>B: 200 new revision
    end
    B->>S: POST /checkin
    S->>N: check_in
```

### 15.8 The Workbench reads an app

```mermaid
sequenceDiagram
    participant W as Workbench
    participant U as uv run --no-sync app overview
    participant F as Data folder
    participant S as Server port
    participant P as SCP port
    W->>U: execFile in python/
    U->>F: names and paths only
    U-->>W: JSON Overview
    W->>S: connect, GET /api/core/health
    S-->>W: app name, or nothing
    W->>P: connect and hang up
    P-->>W: answers or not
    W->>W: draw tab: running, SCP on and listening
```

## 16. Development workflow and tooling

### 16.1 Branches

The branch model is the repository's own methodology, written up in
[GENERATIONAL_SOFTWARE_ENGINEERING.md](GENERATIONAL_SOFTWARE_ENGINEERING.md): knowledge (these documents) is
inherited between generations, source code is not.

```mermaid
flowchart LR
    f["funday: one commit per piece of work, patch +1 each"]
    e["evolution: one commit per minor release, tag v-x.y.0"]
    m["main: one commit per closed generation"]
    f -->|"/squash-funday-to-evolution"| e
    e -->|"/squash-evolution-to-main"| m
    m -.->|"evolution and funday reset to main"| f
```

| Branch | Holds | Moved by |
| --- | --- | --- |
| `funday` | The working branch. Each commit bumps the patch version | `/commit-funday-session` |
| `evolution` | Brownfield development of the current generation. One squash commit per minor release, tagged `v<x.y.0>`. Created at `main` by the first release | `/squash-funday-to-evolution` |
| `main` | One commit per closed generation. Never a minor release | `/squash-evolution-to-main` |

None of the skills pushes: they print the push commands, and the person runs them.

### 16.2 Skills (`.claude/skills/`)

| Skill | Does |
| --- | --- |
| `commit-funday-session` | Commits what is staged, on `funday` only, after the version test, the checks for the staged paths and a secrets scan; bumps the patch |
| `squash-funday-to-evolution` | Squashes `funday` into `evolution`, bumps the minor (or `X.0.0` for the first release of a new generation), tags, resets `funday` to `evolution`. Needs a clean tree and fresh generated docs |
| `squash-evolution-to-main` | Closes the generation: one commit on `main`, tag, `evolution` and `funday` reset to `main`, the next major started on `funday`, then offers to reset `python/`, `react/`, `chromium/` and `workbench/` to the bootstrap skeletons with recommended dependency versions. `.claude/`, `docs/`, `.dotfiles/` and `docker/` are never touched |
| `reverse-engineer-repo` | Regenerates this document and `IMPLEMENTATION_PROMPTS.md` from source alone, never reading the old ones, and stamps them |
| `review-repo` | Full-repo review into `docs/REPO_REVIEW.md` |
| `save-session-memories` | Persists what a session decided to the memory system |
| `hard-reset-git-repo` | Destroys local history down to one bootstrap commit; only on `main`, only on a single-branch repository, after a fresh confirmation |

### 16.3 Scripts (`.claude/scripts/`)

- **`bump-version.sh <patch|minor|major|x.y.z> [--dry-run] | --files`** is the one list of the version copies.
  It writes them all, prints the new version, skips files that do not exist, and accepts `BUMP_ROOT` to work in
  a copy. `--dry-run` prints without writing (uv honours it; npm does not, so npm is never run for it).
  `--files` prints the paths. It does not stage or test.
- **`scan-secrets.sh --cached | <from> <to>`** lists key file names (`*.pem`, `*.key`, `.env*`) and added lines
  that look like private keys, cloud or GitHub or Slack tokens, or `password = "..."` assignments; exit 1 on hits.
  A hit is a flag for a person to read, not proof.

### 16.4 Versions

One version in twelve files: `python/pyproject.toml`, `python/uv.lock`, the `__version__` of `iamsupercb`,
`solitude` and `multitude`, and the `package.json` and `package-lock.json` of `react/`, `chromium/` and
`workbench/`, plus `chromium/public/manifest.json`. `python/tests/test_versions.py` checks sixteen places (also
the lock files' root packages and the Workbench sidebar title), and a test pins `--files` to what it reads.
`/commit-funday-session` refuses when they disagree.

The release number rule: a release is `<major>.<minor+1>.0` of `evolution`, unless `funday`'s major is greater,
in which case it is `<major>.0.0`. Closing a generation tags `main` with evolution's major and the next minor,
because a tag cannot name two commits; the next major is then started on `funday`.

### 16.5 The docs stamp

Each generated document carries `Generated from commit <short hash> on <date>.` under its title.
`/squash-funday-to-evolution` takes the stamp as its reference commit (or, when that commit was squashed away
and the document is unchanged since the last release, that release) and refuses when anything other than
`docs/**` and the version files changed after it. The consequence is an order of work: commit everything else
first, then run `/reverse-engineer-repo` on the clean tree, then commit the docs.

## 17. Testing

| Project | Command | Notes |
| --- | --- | --- |
| `python/` | `uv run --no-sync pytest -q`, `ruff check .`, `ruff format --check .`, `uv lock --check` | 2,174 tests at this commit, branch coverage over the three packages. `filterwarnings` turns a server or listener thread that dies with an exception into a failure. Line length is 100 |
| `react/` | `npm test`, `npm run build` | `node --test`; `contract`, `sync`, `profile`, notes and DICOM modules are pure and tested without a browser |
| `chromium/` | `npm test`, `npm run typecheck`, `npm run build` | |
| `workbench/` | `npm test`, `npm run typecheck`, `npm run build` | `src/core` has no editor dependency, so Node tests cover it |

`python/tests/` has `conftest.py`, a test module per library module, and `api/` and `dicom/` folders. The
fixtures use throwaway data folders, so no test touches the real one. The skills run only commands that cannot
install or change dependencies (never `uv sync`, `npm install` or `npm ci`).

## 18. Known gaps

- **No repository review yet.** `docs/REPO_REVIEW.md`, which `/review-repo` writes, does not exist.
- **No container.** `docker/` holds a README and ignored folders for secrets and certificates.
- **No CI configuration** in the repository: every check runs by hand or from a skill.
- **Not hardened for production.** One process, no per-route rate limit beyond the password lockout, no audit
  log of sign-ins beyond one INFO line.
- **Sessions live in memory.** Spent refresh ids, challenges, Microsoft flows and exchange codes are lost on
  restart. The signing secret persists, so a refresh token that was already used can be used once more after a
  restart until it expires.
- **Microsoft sign-in is untested against a real tenant**, only against its flow's shape.
- **Developed on Linux and WSL2 only.** The macOS and Windows paths (base folders, the Windows access list,
  `LogonUser`) are written and unit-tested where they can be, but never run on those systems.
- **DICOM limits:** no Patient level in the archive, no date-range matching, lossy JPEG 2000 cannot be produced,
  and in `multitude` DICOM has no per-user model (only the server's own account may use the SCP routes).
- **The Chromium extension is a placeholder:** a popup with nothing in it, and no connection to a server.
- **The password method has one account.** The lockout covers the whole account, and so does the account
  itself: the server's own OS user.
