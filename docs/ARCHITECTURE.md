# Architecture

Generated from commit 934b277 on 2026-12-26.

This repository is one monorepo with a Python library, two applications built on it, a web UI, a VS Code extension
and a browser extension skeleton. The applications manage settings, profiles, notes and DICOM archives from the
command line, and serve the same things over the web with sign-in.

The sections are:

1. [Components](#1-components)
2. [Security model](#2-security-model)
3. [Library core](#3-library-core)
4. [Web server](#4-web-server)
5. [Notes](#5-notes)
6. [DICOM](#6-dicom)
7. [Web UI](#7-web-ui)
8. [Workbench](#8-workbench)
9. [Browser extension](#9-browser-extension)
10. [Configuration and persistence](#10-configuration-and-persistence)
11. [Deployment](#11-deployment)
12. [Key flows](#12-key-flows)
13. [Command line](#13-command-line)
14. [Testing, versions and releases](#14-testing-versions-and-releases)
15. [Known gaps](#15-known-gaps)

## 1. Components

| Folder | What is in it |
| --- | --- |
| `python/src/iamsupercb/` | The shared library: data folders, config, profiles, notes, DICOM, the web server |
| `python/src/solitude/` | The single-user app (web port 8000, DICOM port 11112) |
| `python/src/multitude/` | The multi-user app (web port 8001, DICOM port 11113) |
| `react/` | The web UI (Vite, React 19, TypeScript) |
| `workbench/` | A VS Code extension that runs the apps and the development commands |
| `chromium/` | A Manifest V3 extension with a popup that shows its name |
| `.claude/` | Skills and scripts for committing, releasing, documenting and reviewing |
| `.dotfiles/` | The installer for Ubuntu and Debian |
| `docker/` | Nothing yet |

```mermaid
flowchart LR
  subgraph clients["Who calls"]
    browser["Web UI in a browser"]
    prog["Program with an Ed25519 key"]
    wb["Workbench in VS Code"]
    cli["solitude / multitude commands"]
    peers["Other DICOM systems"]
  end
  subgraph server["The process of solitude serve or multitude serve"]
    api["Routes under /api"]
    spa["The react/dist build at /"]
    scp["DICOM listener"]
  end
  lib["iamsupercb library"]
  data[("The app's data folder")]
  pam["PAM"]
  ms["Microsoft Entra ID"]

  browser -->|"HTTP or HTTPS, bearer token"| api
  browser --> spa
  prog --> api
  wb -->|"runs serve and overview"| cli
  wb -->|"health check"| api
  peers <-->|"DIMSE, TLS optional"| scp
  cli <-->|"DICOM requests"| peers
  api --> lib
  scp --> lib
  cli --> lib
  lib --> data
  api --> pam
  api <--> ms
```

The two apps are a few lines each: they build a `typer` application and call
`iamsupercb.commands.register(app, name)`. The name decides where data is, which ports are used, and whether the app
has several users (`paths.MULTI_USER_APPS` holds `multitude`). Importing a library module creates and reads nothing.
The DICOM and web server libraries load only when a command needs them.

## 2. Security model

### Who can sign in

| Way | Route | What it needs | Subject |
| --- | --- | --- | --- |
| Password | `POST /api/core/auth/methods/os_user/token` | The password of the account the server runs as, checked by PAM (`login` service, `resetcreds=False`). Linux only | `os:<account>` |
| Key | `.../methods/ed25519/challenge`, then `.../token` | An Ed25519 public key registered in `fastapi_keys` | `ed25519:<key id>` |
| Microsoft | `GET .../methods/msal/login` | An Entra ID app registration, and the user on `msal_allowed_users`. Off by default | `msal:<object id>` |

`GET /api/core/auth/methods` lists them, with whether each is enabled and available. A method that is switched off
answers `404` on its routes.

- **Password attempts** are counted before the password is checked. After `login_max_attempts` (5) the account is
  closed for `login_lockout_seconds` (60), and the route answers `429`.
- **A key challenge** is given for any key id, so none can be found by asking. It lasts `challenge_ttl_seconds` (60)
  and is used up whatever the outcome. The client signs `iamsupercb-ed25519-challenge`, the issuer, the key id and
  the nonce, joined by newlines.
- **Microsoft** uses the authorization-code flow with `response_mode=query`. A cookie ties the sign-in to the browser
  that started it (10 minutes), the answer's directory must equal `msal_tenant_id`, and one of
  `preferred_username`, `upn`, `email` or `oid` must be on the list. Microsoft's tokens are not cached. The callback
  redirects to `/?code=...` with a one-time code (60 seconds) and a second cookie, and only a browser holding that
  cookie can trade the code at `/api/core/auth/tokens/exchange`.

### Sessions

A sign-in gives an access token (30 minutes) and a refresh token (7 days). Both are JWTs signed with
`jwt_secret_key` (`HS256` by default), with the claims `iss`, `sub`, `amr`, `display`, `via`, `type`, `jti`, `iat`
and `exp`. The issuer is `<issuer>:<app>`, so one app's tokens mean nothing to the other.

A refresh token works once: its id is written to `core/ephemeral/spent_tokens.json` until it would have expired.
Before a refresh, the holder is checked again: the method must still be enabled, the key still registered, the
Microsoft user still on the list. `POST .../tokens/logout` spends the refresh token. Access tokens are not tracked, so
one stays good until it expires.

### What a signed-in user may do

`require_auth` refuses a request without a valid access token (`401`). `require_owner` adds, in `multitude` only,
that the caller is the account the server runs as, signed in with its password (`403` otherwise). In `solitude`
everyone signed in passes.

| Guard | Routes |
| --- | --- |
| None | Health, the list of sign-in methods, signing in, refresh and logout |
| Signed in | Principal, OS information, the list of profiles, the core's and each profile's notes |
| Owner | Settings, paths, config documents (core and profile), DICOM, registered note folders |

### Hardening

- When the server listens on a loopback address, only the `Host` names `localhost`, `127.0.0.1`, `[::1]` and the
  configured host are accepted, against DNS rebinding.
- `/docs` and `/redoc` exist only on loopback, as they load scripts from a CDN. `/openapi.json` is always served: the
  web UI reads it.
- The UI's HTML carries a Content Security Policy that allows only the app's own scripts and fetches nothing from
  elsewhere, and can't be framed. Files are sent with `nosniff` and `no-referrer`.
- A validation error (`422`) names the fields, never what was sent. A failure of the server's own data answers `500`
  with no detail. Query strings are cut from the access log, and FastAPI's telemetry is off.
- A request body is at most 11 MiB (`MAX_BODY_BYTES`).
- Answers of routes that need a session, and of the sign-in routes, carry `Cache-Control: no-store`.
- Without TLS files, passwords, tokens, images and names travel in clear text. The server and the listener warn when
  other machines can reach them that way.

### Data at rest

In the data folder, files are 0600 and folders 0700. A file is written to a temporary file beside it, made private,
synced and renamed. Where the filesystem can't keep it private (a Windows drive under WSL without `metadata`), it is
not written. A registered note folder is its owner's: a file there keeps its mode, and a new one follows the umask.
Secrets are replaced with `<redacted>` wherever a document is shown: by field name, by Pydantic's secret types, and
in the passwords and secret parameters of URLs.

## 3. Library core

| Module | What it does |
| --- | --- |
| `errors` | `CoreError` and its kinds; a command prints one as a line, a route answers it with a status |
| `log` | `configure_logging(level)`, `get_logger(name)` |
| `osinfo` | `current() -> OSInfo`: family, version, distribution, WSL2, account |
| `permissions` | `restrict_to_owner`, `make_private_dirs(path, within=None)`, `create_private_file`, `staged` |
| `locks` | `locked(path)`: an exclusive `flock` other processes and threads respect |
| `paths` | Where data is; `use_app(name)`, scopes and profiles |
| `config` | JSON documents and redaction |
| `documents` | The registry of documents that have a Pydantic model |
| `profiles` | Create, clone, delete and reset |
| `lifecycle` | `ensure_port_available`, `confirm_exit`, `run_until_stopped`, `monitor_until_dead` |
| `clikit` | `fail`, `echo_json`, `cli_errors` |
| `overview` | `overview()`: folders, document names and where the app listens, without creating anything |

**Scopes.** `paths.Scope` is `CORE` (once per app), a profile's name, or `None` for the active profile. Each scope has
a `config/` folder for documents and an `ephemeral/` folder for working data. Names match `[A-Za-z0-9_-]+`, profile
names ignore case, and `default` always exists.

**Documents.** `load_config`, `save_config` and `load_or_seed_config` work on lowercase `<name>.json` files.
`save_config` replaces a document whole. Seeding is first-write-wins between processes, by hard link, or by a folder
lock where links don't work. `fastapi_auth` and `fastapi_keys` are written only by their own commands.
`documents.MODELS` maps five documents to their models, which `config set` checks before writing and `config show`
uses to know which fields are secret.

**Profiles.** `clone_profile` copies the config documents only. `default` can't be deleted. The active profile and a
profile folder that is a link can't be deleted or reset. A profile that a DICOM AE title serves can't be deleted.

## 4. Web server

`create_app(settings=None, auth=None)` in `fastapi/app.py` builds the app: the settings and sign-in documents, an
`IdentityProvider`, an `ScpService` run for the app's lifetime, the `/api` router, and last the UI at `/`.
`serve` checks that the TLS files exist and the port is free. Ctrl+C asks `Stop ...? [Y/n]` before stopping;
`SIGTERM` stops at once.

The route files mirror the addresses, under `fastapi/api/`.

| Route | Answers with |
| --- | --- |
| `GET /api/core/health` | The app's name and version |
| `GET /api/core/auth/principal` | Who is signed in |
| `POST /api/core/auth/tokens/exchange`, `refresh`, `logout` | Tokens for a code; a new pair; `204` |
| `GET /api/core/osinfo` | The system the server runs on |
| `GET /api/core/settings`, `/paths` | What the server loaded at start, redacted; the app's folders |
| `GET /api/core/config`, `/config/{name}` | The core documents, redacted |
| `GET /api/profiles` | The profiles' names |
| `GET /api/profiles/{profile}/paths`, `/config`, `/config/{name}` | A profile's folders and documents |
| `/api/core/notes...`, `/api/profiles/{profile}/notes...` | [Notes](#5-notes) |
| `/api/core/dicom/scp...` | [The listener](#6-dicom) |

**The UI.** `spa.mount_spa` serves `spa_dist_dir`, or `react/dist` of the repository the package runs from, if it
holds an `index.html` at start. An address without a file suffix that is not under `api`, `docs` or `redoc` gets the
page. The page is `no-cache`; files under `assets/` are cached for a year.

## 5. Notes

Markdown (`.md`) and text (`.txt`) files, UTF-8, up to 1 MiB. `Notes(location, user)` in `notes/store.py` is one
user's view of one location.

| Location | Id | Who reaches it |
| --- | --- | --- |
| The core's | `core` | Command line and web |
| A profile's | `profile:NAME` | Command line; web as `/api/profiles/{profile}/notes` |
| A registered folder | `external:NAME` | Command line; web for the owner only. Read-only unless registered `--writeable` |

**Private and shared.** In `multitude`, core and profile notes are private to their user or shared. Each user's
private notes are in a folder named from their subject (readable part plus a hash), and `notes_owners.json` records
who created each shared note: only that user can delete it or make it private. A damaged owner record stops the
operation rather than being forgotten. Private notes are private in the web app only; the server's account can read
the files.

**Changing a note** needs it checked out: a record per file in `notes_locks/`, kept for `checkout_hours` (8).
`revision` is the SHA-256 of the file, and a save names the revision it started from.

**Paths** are relative and `/`-separated. No part starts with a dot, ends with a dot or space, is a device name or
holds a character some filesystem can't. `safepath.inside` resolves links and refuses one that leaves the location;
`read_inside` checks again once the file is open. A registered folder can't hold, or be inside, the data folder.

**Pictures** (`.png`, `.jpg`, `.jpeg`, `.gif`, `.webp`, up to 10 MiB) must begin as their type does. They live in
`<note file>.assets/` and are deleted with the note. A list holds at most 2000 notes and says when it was cut.

**Export** draws each fenced `mermaid` block with the `mmdc` program of `mermaid-cli` (180 seconds each), and writes
nothing unless all can be drawn.

### Routes

The same under `/api/core/notes/{location}` and `/api/profiles/{profile}/notes`. `GET /api/core/notes` lists the
locations. Without `visibility`, a private note is found before a shared one.

| Route | Sends | Answers with |
| --- | --- | --- |
| `GET /files` | | `notes`, `truncated`, `writeable`, `has_visibility` |
| `GET /note?path=` | | `path`, `visibility`, `content`, `revision`, `modified`, `lock` |
| `POST /note` | `path`, `content`, `visibility` | The new note (`201`) |
| `PUT /note?path=` | `content`, `revision` | The saved note |
| `DELETE /note?path=` | | `204` |
| `POST /visibility`, `/checkout`, `/checkin` | `path`, `visibility` | The note |
| `GET /image?path=` | | The picture |
| `POST /image?path=&name=` | The picture as the body | `link`, `path` (`201`) |

Errors: `403` read-only or not the creator, `404` not there, `409` exists or changed, `413` too large, `415` not a
note or picture, `423` not checked out to you, `422` anything else. The web can't force a check-in.

## 6. DICOM

| Module | What it does |
| --- | --- |
| `repo` | Each profile's archive: two layouts, a query index, copy and move between profiles |
| `transcode`, `contexts` | Lossless conversion; which presentation contexts to ask for |
| `render` | A frame as a PNG (needs the `imaging` extra) |
| `scu` | Echo, store, find, get and move to another system |
| `scp` | The listener, its settings and AE titles |
| `receive` | Keeping an instance a peer sends, for the listener and for C-GET |
| `remote`, `tls`, `status`, `sop_classes`, `transfer_syntaxes`, `netlog` | Peers, TLS and the standard's constants |

`netlog.quiet()` silences the DICOM libraries' logging, whose messages can quote patient data. Errors from
`dicom/errors.py` never hold patient data or a path.

### Archive

Under a profile's `ephemeral/dicom/archive/`: `<Study>/<Series>/<SOPInstanceUID>.dcm` (`hierarchical`, the default)
or `<SOPInstanceUID>.dcm` (`filesystem`), with the layout recorded once in `.iamsupercb-repo.json`. Every layout
offers `store`, `retrieve`, `find`, `exists`, `version` and `delete(uid, unchanged_since=None) -> bool`.

- A UID names a file only if it is digits separated by single dots, at most 64 characters.
- The files are the record. `.iamsupercb-index.sqlite` holds seven attributes to narrow a query, is brought up to
  date before each one, and is rebuilt if damaged. If it can't be used, every file is read.
- A query matches whole values; `*` and `?` are wildcards, `\` separates alternatives, case counts. Empty values and
  sequences are not matched on, and there are no date ranges.
- `LazyArchive` makes the archive on its first store. `archive_of(profile)` never makes the profile's own folder, so
  a store after a profile is deleted is refused.
- `transfer` copies what a query matches. A move removes a source instance only after the destination reports it, and
  keeps one that was stored again in the source in the meantime, counting it as failed.

### Conversion

`transcode(dataset, target)` converts in place or leaves the instance as it was. It makes only explicit and implicit
little endian and RLE, plus JPEG-LS Lossless and JPEG 2000 Lossless with the `imaging` extra. Pixel values and the
SOP Instance UID are kept: the JPEG codecs refuse an instance with data in the unused bits, and their output is
decoded and compared. `choose_syntax` picks the instance's own syntax if the peer takes it, then uncompressed, then
a lossless compression.

### Asking other systems

The profile's `dicom_scu` document holds who to call as (`SOLITUDE_SCU` or `MULTITUDE_SCU`), the default remote
(`localhost`, `104`, `REMOTE_SCP`), the timeout (30 s), the maximum PDU (16382), the transfer syntaxes and TLS. With
`tls`, the certificate must name the host called, or `tls_server_hostname`; `tls_verify: false` turns the check off
and logs a warning.

`store` sends what it can over one association and reports each file that did not arrive. `get` asks for the network
library's usual storage classes, since one association holds at most 128 contexts. `get` and `move` need what they
fetch named exactly.

### Listener

The core document `dicom_scp` holds one listener and its `ae_titles`; each AE title is the archive of one profile,
with `allowed_callers` (an AE title, optionally from an address or subnet), `allow_any_caller`,
`move_destinations`, and optionally its own `transfer_syntaxes` and `repo_type`. It is off by default, listens on
`127.0.0.1`, and admits nobody until a caller is listed. AE titles and addresses are not authentication: set
`tls_cafile` to require a client certificate.

- **Rejections:** `0x07` no such AE title, `0x03` caller not allowed, `0x01` its profile is gone. The reason goes to
  the log.
- **C-ECHO** and **C-STORE.** An instance is kept byte for byte in the syntax it arrived in. It is refused if its SOP
  class is not the negotiated one (`0xC210`), or if it would leave less than `min_free_mb` (1024) free (`0xA700`).
- **C-FIND** answers one result for each thing at the level asked, from the archive.
- **C-GET** and **C-MOVE** answer only when the request names what it wants exactly. C-MOVE sends only to the AE
  title's listed destinations (`0xA801` otherwise), calling as that AE title, and always with TLS to one marked `tls`.
- A TLS handshake runs on the connection's own thread, so a silent connection does not keep others out.

`ScpService` follows the document: `refresh` applies a change, and a change of host, port, timeout, client
certificate rule or TLS file opens a new socket and lets open associations finish. Its state is `disabled`,
`running`, `failed` or `no_ae_titles`. Disabling it, or a document that can't be read, ends open associations. The
web server looks at the document every 3 seconds; `dicom scp serve` does the same alone.

`scp/ae_titles.py` makes each change under a lock shared by processes, so the command line and the web routes can
change the document at the same time.

### Routes

Under `/api/core/dicom`, owner only.

| Route | What it does |
| --- | --- |
| `GET /scp` | State, port and what each AE title received |
| `GET`, `PATCH /scp/settings` | Settings; a change answers `settings` and `restarts_listener` |
| `GET`, `POST /scp/ae-titles` | List; add |
| `GET`, `PUT`, `DELETE /scp/ae-titles/{ae_title}` | Read; serve another profile; remove |
| `POST`, `DELETE .../callers` | Allow; remove with `?caller=` (repeatable) and `&host=` |
| `PUT .../allow-any-caller` | Open or close to any caller |
| `POST`, `DELETE .../destinations` | Add; remove with `?destination=` (repeatable) |

A change applies at once and is logged with who made it. Errors are `404`, `409` or `422`. No answer holds a server
path: TLS files appear as `tls_certfile_set` and the like, and are set from the command line.

## 7. Web UI

A single-page app in `react/`. `src/contract.json` lists every endpoint it calls; `python/tests/api/test_contract.py`
checks the server has them, and the running UI compares them with `/openapi.json` once a minute while visible. It
also notices when the server serves another build, by the names under `assets/`.

- **Session.** `auth.ts` holds the tokens in memory and in `sessionStorage`. `api.ts` renews them once on a `401`,
  one request for all, and ends the session if that is refused.
- **Sign-in page.** Password and Microsoft. Keys are for programs.
- **Pages**, named after `#` in the address. Core: Health, Settings, OS, Paths, Config, Notes, DICOM. Profile: Paths,
  Config, Notes.
- **Notes.** A plain text box with a preview, which keeps a note's own line endings. For `.md` notes also the Rich
  editor, assembled from Milkdown Crepe's parts with `preserveSource`, so text that is not edited is not rewritten.
- **Drafts.** Unsaved text is kept in `sessionStorage` under the user, location, visibility and path. The browser asks
  before the tab closes, and signing out asks before discarding it.
- **Preview safety.** HTML in a note is not turned into elements. Pictures from other sites are not fetched; a note's
  pictures are fetched with the token. Mermaid runs in `strict` mode and is shown as a `data:` picture.
- **Pictures that arrive late.** A link from an upload goes into the note as it is then (`notes/arrivals.ts`), at the
  place asked for, or at the end if the text before it changed. It waits in memory while the note is closed.
- **Local choices** are in `localStorage`: theme (`iamsupercb.theme`), profile (`iamsupercb.profile`) and editor
  (`iamsupercb.editor`).

The development server proxies `/api` and `/openapi.json` to port 8000, or 8001 with `--mode multitude`.

## 8. Workbench

A VS Code extension for a trusted window that has `fortress.code-workspace`. It runs on the workspace side and shows
one sidebar view with the tabs Solitude, Multitude, Dev and Settings.

- `src/core/` is plain TypeScript with no `vscode` import; `src/vscode/` is the layer that touches the editor.
- It never signs in. It reads each app with `uv run --no-sync <app> overview`, asks `/api/core/health` who is on the
  port (with TLS, only the certificate the app names is accepted), and checks that the DICOM port answers. Ports are
  asked every 5 seconds while the view is shown, and the apps read again every sixth time.
- Servers and watchers run in their own process group. It stops only what it started, with `SIGTERM` and after 5
  seconds `SIGKILL`, including when the window closes. Programs are found on the login shell's `PATH`.
- Checks run as VS Code tasks. Installing tools and packaging the extension ask first.
- It can copy the workspace's colour theme settings to the user's own, after showing what would change.
- The page has its own style and script, allowed by a nonce, and every value shown is escaped. Messages from it are
  accepted only if they match a fixed list.

## 9. Browser extension

`chromium/` is a Manifest V3 extension built with Vite and React: a popup that shows its name, and no permissions.

## 10. Configuration and persistence

### Data folder

`$XDG_DATA_HOME` if it is an absolute path, else `~/.local/share`, then `iamsupercb/<app>/`:

```text
core/config/          fastapi, fastapi_auth, fastapi_keys, notes, dicom_scp
core/ephemeral/       notes/, notes_private/, notes_owners.json, notes_locks/, spent_tokens.json, locks
profiles/<p>/config/       dicom_scu and any other document
profiles/<p>/ephemeral/    notes/ (and its records), dicom/archive/
```

### Documents

| Document | Scope | Model | Holds |
| --- | --- | --- | --- |
| `fastapi` | core | `FastapiSettings` | `host`, `port`, `log_level`, `tls_certfile`, `tls_keyfile`, `spa_dist_dir` |
| `fastapi_auth` | core | `AuthSettings` | Methods, token lifetimes, lockout, `jwt_secret_key`, the `msal_*` settings |
| `fastapi_keys` | core | none | Each key id with its public key and label |
| `notes` | core | `NotesSettings` | `checkout_hours`, `external` (name to `path`, `writeable`) |
| `dicom_scp` | core | `ScpSettings` | The listener and its AE titles |
| `dicom_scu` | profile | `ScuSettings` | Outgoing calls |

Unknown fields are refused. In `dicom_scp` and `dicom_scu`, fields that are optional or may be empty accept `null`.
`tls_certfile` and `tls_keyfile` of `fastapi` are set together or not at all.

### Environment

| Variable | Use |
| --- | --- |
| `XDG_DATA_HOME` | Where data folders are |
| `IAMSUPERCB_PROFILE` | The profile, as `--profile` |
| `IAMSUPERCB_FASTAPI_<FIELD>` | Seeds `fastapi` |
| `IAMSUPERCB_FASTAPI_AUTH_<FIELD>` | Seeds `fastapi_auth`, except the signing secret |
| `IAMSUPERCB_DICOM_SCP_<FIELD>` | Seeds `dicom_scp`, except `ae_titles` |
| `IAMSUPERCB_DICOM_SCU_<FIELD>` | Seeds `dicom_scu` |
| `VISUAL`, `EDITOR` | The editor of `notes edit` |

A seed is read once, when the document is first made. A list is given as JSON or separated by commas.

## 11. Deployment

Each app is one process on one machine: the web server, with the DICOM listener inside it when enabled. Both apps can
run at once. By default both listen on loopback only. To let other machines in, set `host` and the TLS files. Stop a
server with `SIGTERM` under a service manager. An installed package has no `react/dist` beside it, so set
`spa_dist_dir`.

`.dotfiles/install-ubuntu.sh` installs git, curl, uv, Python 3.12+, Node 22.18+ and each project's dependencies;
`--check` changes nothing. There are no container images.

## 12. Key flows

### Password sign-in and renewal

```mermaid
sequenceDiagram
  participant B as Browser
  participant S as Server
  participant P as PAM
  B->>S: POST /api/core/auth/methods/os_user/token
  S->>S: count the attempt (429 when locked out)
  S->>P: check the account's password
  P-->>S: accepted
  S-->>B: access and refresh token
  B->>S: a request with an expired access token
  S-->>B: 401
  B->>S: POST /api/core/auth/tokens/refresh
  S->>S: still admitted, and not spent before
  S-->>B: a new pair
  B->>S: the request again
```

### Microsoft sign-in

```mermaid
sequenceDiagram
  participant B as Browser
  participant S as Server
  participant M as Microsoft
  B->>S: GET /api/core/auth/methods/msal/login
  S-->>B: 303 to Microsoft, with a flow cookie
  B->>M: sign in
  M-->>B: redirect to the callback
  B->>S: GET /api/core/auth/methods/msal/callback
  S->>M: trade the code for the identity
  S->>S: check directory and allowed list
  S-->>B: 303 to /?code=..., with a code cookie
  B->>S: POST /api/core/auth/tokens/exchange
  S-->>B: access and refresh token
```

### Changing a note

```mermaid
sequenceDiagram
  participant U as UI
  participant S as Server
  participant F as Files
  U->>S: GET note
  S->>F: read
  S-->>U: content and revision
  U->>S: POST checkout
  S->>F: write the check-out record
  U->>U: typing is kept as a draft
  U->>S: PUT note with content and revision
  S->>F: compare the revision, then replace the file
  S-->>U: the saved note (409 if it had changed)
  U->>S: POST checkin
```

### Receiving an instance

```mermaid
sequenceDiagram
  participant P as Peer
  participant L as Listener
  participant A as Archive
  P->>L: A-ASSOCIATE, called AE title
  L->>L: AE title, caller and profile (reject 0x07, 0x03 or 0x01)
  L-->>P: accepted
  P->>L: C-STORE
  L->>L: SOP class and free space
  L->>A: store the data set byte for byte
  L-->>P: status
```

### C-MOVE

```mermaid
sequenceDiagram
  participant P as Caller
  participant L as Listener
  participant A as Archive
  participant D as Destination
  P->>L: C-MOVE to a destination AE title
  L->>L: is it listed, and does the request name things exactly
  L->>A: find the instances
  L->>D: new association, calling as the AE title
  loop each instance
    L->>A: retrieve, and convert if needed
    L->>D: C-STORE
    L-->>P: pending
  end
  L-->>P: final status
```

## 13. Command line

`multitude` has the same commands as `solitude`. `--profile NAME` (`-p`) goes before the command. The groups
`status`, `serve`, `fastapi`, `core`, `notes`, `dicom` and `overview` don't need the profile to exist.

```text
status | paths | overview | serve
fastapi settings
fastapi auth settings
fastapi auth keys  generate --out [--label] | add FILE [--label] | list | remove KEY_ID
core config        list | show NAME | set NAME (--json | --json-file)
config             list | show NAME | set NAME (--json | --json-file)
profile            list | current | create NAME | clone SOURCE NEW_NAME | delete NAME [--yes] | reset NAME [--yes]
notes              list | show PATH | write PATH (--text | --file) | edit PATH | delete PATH [--yes]
                   checkout PATH | checkin PATH [--force] | image PATH FILE
                   export PATH [--format] [--out] | visibility PATH private|shared
                   (most take --location/-l and --visibility)
notes locations    list | add NAME FOLDER [--writeable] | remove NAME
dicom syntaxes
dicom render FILE  [--out] [--frame] [--center --width]
dicom archive      copy | move SOURCE DESTINATION [filters] [--dry-run] [--overwrite]   (move: [--yes])
dicom scu          echo | store PATHS... | find | get | move --destination
                   [--host --port --remote-ae-title --local-ae-title]     (store, get: [--transfer-syntax])
dicom scp          serve | enable | disable
dicom scp settings shows them; set [--host --port --timeout --max-pdu-length --maximum-associations
                        --transfer-syntax --repo-type --tls-certfile --tls-keyfile --tls-cafile
                        --tls-require-client-cert --min-free-mb]
dicom scp ae       list | remove AE_TITLE | add AE_TITLE [PROFILE] [--transfer-syntax] [--repo-type]
dicom scp ae callers       list | add | remove AE_TITLE [CALLER...] [--host] [--allow-any]
dicom scp ae destinations  list AE_TITLE | remove AE_TITLE DESTINATIONS...
                           add AE_TITLE DESTINATION HOST PORT [--tls] [--transfer-syntax]
```

Filters are `--patient-id`, `--patient-name`, `--study-instance-uid`, `--series-instance-uid`, `--sop-instance-uid`,
`--modality` and `--study-date`. `find`, `get` and `move` also take `--query-model` and `--query-retrieve-level`.

## 14. Testing, versions and releases

| Project | Checks |
| --- | --- |
| `python/` | `uv run pytest` (with coverage), `uv run ruff check .`, `uv run ruff format --check .`, `uv lock --check` |
| `react/`, `chromium/`, `workbench/` | `npm test` (`node --test`), `npm run typecheck`, `npm run build` |

Tests run on a temporary data folder. `tests/test_versions.py` checks that every copy of the version agrees,
`tests/test_licenses.py` that each project carries the licence, and `tests/test_release_scripts.py` runs the release
scripts on a made-up repository. `node --test` runs `.ts` files but not `.tsx`, so tested logic lives in `.ts`, and
the note view's test loads it through Vite.

One version is shared by all projects and written by `.claude/scripts/bump-version.sh`. Work happens on `funday`,
one commit per piece of work, each bumping the patch. `evolution` takes one squash commit per minor release, and
`main` one per closed generation. The squash skills run `docs-stale.sh`, which fails if anything outside `docs/` other
than the project's version changed after the commit a generated doc names, and `release.sh`, whose `squash` and
`reset` stop at the first failure. Nothing is pushed by any skill.

## 15. Known gaps

- **Linux only.** Password sign-in needs PAM on Linux, reading notes uses `/proc/self/fd`, and locks use `fcntl`.
  The installer covers Ubuntu and Debian.
- **No user accounts.** The password is the server account's. Other people need Microsoft sign-in or a key, and the
  web UI offers no key sign-in.
- **Private notes** can be read by the server's account.
- **Sessions** have no absolute end: each refresh gives a new refresh token. Access tokens can't be revoked.
- **Sign-in state in memory.** Challenges, codes, Microsoft flows and the lockout are lost on restart and are not
  shared between processes.
- **Microsoft calls** have no timeout of their own.
- **DICOM** queries have no date ranges or `ModalitiesInStudy`; retired storage classes are not taken; only lossless
  syntaxes are made.
- **Skeletons.** The browser extension does nothing, `docker/` is empty, and there is no CI configuration.
- **Unused code.** `lifecycle.monitor_until_dead` and `monitor_until_dead_or_confirm_exit` are used by neither app.
- **Open defects** found by review are tracked in [`REPO_REVIEW.md`](REPO_REVIEW.md).
