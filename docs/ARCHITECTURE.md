# fortress architecture

Generated from commit b771e10 on 2026-12-29.

## 1. Overview

`fortress` is one repository with several projects that share a version (0.2.9 at this commit) and one
licence (`GPL-3.0-only`).

| Folder | What it is |
| --- | --- |
| `python/` | One uv project, `iamsupercb` (Python 3.12 or later, built with hatchling): the shared library and the apps `solitude` (one user) and `multitude` (several) |
| `react/` | The web UI (React 19, Vite, TypeScript), built into `react/dist` and served by either app |
| `workbench/` | A VS Code extension: a sidebar that runs the apps and the development commands |
| `chromium/` | A Manifest V3 browser extension, a skeleton |
| `.claude/` | Claude Code instructions, skills and the release scripts |
| `.dotfiles/` | The installer for the development tools |
| `docs/` | Documentation |
| `docker/`, `media/` | A README only; one picture |

What the software does:

- keeps **settings documents** and working data for named **profiles**;
- keeps **Markdown and text notes** as files, with check-outs, and private and shared notes in `multitude`;
- keeps a **DICOM archive** per profile, converts transfer syntaxes without loss, asks other DICOM systems
  and answers them;
- integrates one **vendor**, Sectra: a C-ECHO check, sealed Uniview launch URLs, study lists, teaching files,
  search and retrieval;
- serves all of it over a **web API with sign-in**, and a web UI on top.

`solitude` and `multitude` are the same code. `register(app, name)` gives both the same commands; what differs
is the name, and everything that follows from it: the data folder, the ports, the token issuer, cookie names,
default AE titles, and whether the app has several users (`paths.MULTI_USER_APPS = {"multitude"}`).

Rules that hold throughout:

- Importing a module or asking for help creates nothing and reads nothing. Folders are made when first used.
- A file the code writes is for its owner only (0600, folders 0700) and replaces the old one whole.
- A patient's name or ID is kept out of logs and out of addresses the server logs.
- Secrets are never shown back: settings are redacted wherever they are printed or served.

## 2. Component map

```mermaid
flowchart TB
    UI["Web UI (react/), in the browser"]
    WB["Workbench (workbench/), in VS Code"]
    subgraph PY["python/"]
        APPS["solitude and multitude command lines"]
        SRV["Web server: iamsupercb.fastapi"]
        VEND["iamsupercb.vendors: Sectra"]
        DICOM["iamsupercb.dicom: repo, transcode, render, scu, scp"]
        NOTES["iamsupercb.notes"]
        CORE["iamsupercb core: paths, config, documents, profiles, permissions, locks"]
    end
    DATA[("Data folder, one per app")]
    PACS["Other DICOM systems"]
    SECTRA["Sectra PACS and Uniview"]
    MS["Microsoft Entra ID"]

    UI -->|"HTTP(S) /api, bearer token"| SRV
    UI -.->|"opens a launch URL"| SECTRA
    WB -->|"uv run: overview, serve"| APPS
    WB -->|"GET /api/core/health"| SRV
    APPS --> CORE
    APPS --> NOTES
    APPS --> DICOM
    APPS --> VEND
    APPS -->|"serve"| SRV
    SRV --> NOTES
    SRV --> DICOM
    SRV --> VEND
    SRV --> CORE
    VEND --> DICOM
    VEND --> CORE
    DICOM --> CORE
    NOTES --> CORE
    CORE --> DATA
    DICOM <-->|"C-ECHO, C-STORE, C-FIND, C-GET, C-MOVE"| PACS
    VEND -->|"C-ECHO, C-FIND, C-MOVE"| SECTRA
    SECTRA -->|"C-STORE of what was retrieved"| DICOM
    SRV -->|"authorization-code flow"| MS
```

Dependencies point one way: `notes` and `dicom` use the core; `vendors` uses `dicom` and the core; `fastapi`
uses all of them; nothing in the library imports `fastapi`. Heavy libraries (Pydantic models, `pydicom`,
`pynetdicom`, the web server) load only when a command or a request needs them.

## 3. Security and sign-in

### 3.1 Who can do what

| Way in | What stands between it and the data |
| --- | --- |
| Command line | The operating system account. A command does anything the account can |
| Web API | A signed access token, except for health, the sign-in routes and the Sectra `unseal` route |
| DICOM listener | Off until enabled, and then nobody until a caller is listed. AE titles and addresses are not authentication; client certificates are (`tls_cafile`) |
| Sectra `unseal` route | Only a query sealed with the profile's shared secret opens |

The web API has two levels:

- **signed in** (`require_auth`);
- **owner** (`require_owner`, `acts_as_owner`): in `solitude` anyone signed in; in `multitude` only the account
  the server runs as, signed in with its password. A key or a Microsoft user is never the owner there.

| Routes | Level |
| --- | --- |
| `/api/core/health`, `/api/core/auth/methods/**`, `/api/core/auth/tokens/**` | none |
| `/api/core/auth/principal`, `/api/core/osinfo`, `/api/core/notes` and `core` notes | signed in |
| Notes in `external:NAME` locations | owner |
| `/api/core/settings`, `/paths`, `/config`, `/api/core/dicom/**` | owner |
| `/api/profiles`, `/api/profiles/{profile}/notes/**`, `/api/profiles/{profile}/vendors/**` | signed in |
| `/api/profiles/{profile}/paths`, `/config`, `/dicom/archive/**`, `.../vendors/sectra/studies/**` | owner |
| `/api/profiles/{profile}/vendors/sectra/unseal` | none |

DICOM has no users and no per-user access control, which is why everything about it is the owner's.

### 3.2 Ways of signing in

`GET /api/core/auth/methods` lists them as `{id, enabled, available, username, reason}`. A method that is
switched off answers `404` on its routes.

| `id` | Subject | How |
| --- | --- | --- |
| `os_user` | `os:<account>` | The password of the account the server runs as, checked by PAM (`service="login"`, `resetcreds=False`). Linux only |
| `ed25519` | `ed25519:<key id>` | A registered key signs a challenge. For programs; the web UI does not offer it |
| `msal` | `msal:<object id>` | Microsoft Entra ID, authorization-code flow. Off until set up |

**Password.** `LoginLockout` counts attempts before they are tried: after `login_max_attempts` (5) the account
is shut for `login_lockout_seconds` (60). Answers: `401` wrong password, `429` locked out, `503` the system
can't check passwords.

**Key.** `POST .../ed25519/challenge {key_id}` returns `{challenge_id, nonce, issuer}` for any well-formed id
(`^[A-Za-z0-9_-]{1,64}$`), so ids can't be probed. The client signs, with Ed25519, these four lines joined by
newlines and no trailing one, then posts `{challenge_id, signature}` (base64) to `.../ed25519/token`:

```text
iamsupercb-ed25519-challenge
<issuer>
<key_id>
<nonce>
```

A challenge lives `challenge_ttl_seconds` (60) and is used up whatever the outcome.

**Microsoft.** `/login` sends the browser to Microsoft and sets a cookie `iamsupercb_msal_<app>` (10 minutes,
`HttpOnly`, `SameSite=Lax`, scoped to the msal routes). `/callback` checks `state` against that cookie, asks
Microsoft for the identity (10 s time-out; `offline_access` excluded; a token cache that keeps nothing), and
requires the `tid` claim to equal `msal_tenant_id` and the `oid` or `upn` claim to be on `msal_allowed_users`
(case ignored; an empty list lets nobody in). `preferred_username` and `email` never admit anyone. It then
redirects to `/?code=<one-time code>` with a second cookie `iamsupercb_code_<app>` (60 s, `SameSite=Strict`,
path `/api/core/auth/tokens`), and the UI trades code and cookie at `POST /api/core/auth/tokens/exchange`. A
refusal redirects to `/?auth_error=forbidden` or `/?auth_error=failed`.

### 3.3 Tokens

A sign-in returns `{access_token, refresh_token, expires_in, token_type: "bearer"}`. Both are JWTs signed with
`jwt_secret_key` (`HS256` by default) and carry:

| Claim | Meaning |
| --- | --- |
| `iss` | `<issuer>:<app>`, so one app's tokens mean nothing to the other |
| `sub`, `amr`, `display` | subject, method and the name to show |
| `via` | the `msal_allowed_users` entry that admitted a Microsoft user, else empty |
| `type` | `access` or `refresh` |
| `jti`, `sid`, `auth_time` | token id, sign-in id and when that sign-in happened |
| `iat`, `exp` | issued and expiry; `exp` never passes `auth_time + session_expire_minutes` |

- Access tokens live `access_expire_minutes` (30), refresh tokens `refresh_expire_minutes` (7 days), and a
  sign-in can be renewed for `session_expire_minutes` (30 days).
- A refresh token works **once**. Used ids are kept in `core/ephemeral/spent_tokens.json` until they would have
  expired. One that comes back ends its whole sign-in. If the file can't be read, refreshing fails rather than
  forgetting.
- Renewing re-checks that the holder would still be let in: the method still on, the account or key still
  there, the Microsoft entry still allowed.
- `POST /tokens/logout {refresh_token}` ends the sign-in. Access tokens already issued work until they expire,
  and changing a password ends nothing.

### 3.4 What the web server does to requests and answers

- Query strings are cut from the access log, and uvicorn's `trace` level is lowered to `debug`.
- FastAPI's telemetry is switched off whatever the environment says.
- A `422` for a malformed request lists `loc`, `msg` and `type` only, never what was sent.
- A `CoreError` that no route handles answers `500 {"detail": "The server can't use its data."}` and is logged.
- On a loopback address: `TrustedHostMiddleware` allows only `localhost`, `127.0.0.1`, `[::1]` and the host set
  (against DNS rebinding), and `/docs` and `/redoc` exist. On any other address they do not.
- Request bodies are limited to 11 MiB.
- API answers that hold data carry `Cache-Control: no-store` (files and pictures: `private, no-store` and
  `X-Content-Type-Options: nosniff`).
- The web UI's files carry `nosniff` and `Referrer-Policy: no-referrer`; the page is `no-cache` with the policy
  below; files under `assets/` are cached for a year as immutable.

```text
default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:;
font-src 'self' data:; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'
```

### 3.5 Secrets and private data on disk

- `permissions.restrict_to_owner` sets 0700 and 0600 and reports a filesystem that ignores it (such as a
  Windows drive mounted in WSL without `metadata`); settings are then not written.
- `permissions.staged` writes a temporary file beside the target, restricts it, syncs it, and renames it.
- **Redaction** hides values whose field name holds `apikey`, `authorization`, `credential`, `passfile`,
  `passphrase`, `passwd`, `password`, `private`, `secret` or `token` (or is `pass` or `pwd`), passwords, tokens
  and bearer values inside URLs, and the query parameters `auth`, `code`, `key`, `pwd`, `sig` and `signature`.
  In documents with a model, secrets are also known by type, and names the user chose (AE titles, notes
  locations) are shown as they are.
- The DICOM libraries' own logging is switched off (`netlog.quiet`), because their messages can quote data.
- Notes, archives, study lists and teaching files are **not encrypted**.

## 4. Core library (`python/src/iamsupercb`)

| Module | What it does |
| --- | --- |
| `paths` | Chooses the app (`use_app`), and says where its core and profiles keep config and working data |
| `config` | JSON documents per scope: load, save, seed once, redact |
| `documents` | The documents that have a model: checking them and showing them |
| `profiles` | Create, clone, delete, reset and resolve profiles |
| `permissions`, `locks` | Owner-only files and atomic writes; `locked(path)`, an exclusive `fcntl.flock` |
| `commands`, `clikit` | The command line both apps share; `fail`, `echo_json`, `cli_errors` |
| `errors` | `CoreError` and the errors a user may be shown |
| `log` | `configure_logging(level)`, `get_logger(name)`; format `%(asctime)s %(levelname)s %(name)s: %(message)s` |
| `lifecycle` | `ensure_port_available`, and running a service until told to stop |
| `osinfo` | `current()`: `family` (`windows`, `macos`, `linux`, `other`), `version`, `distro`, `is_wsl2`, `username` |
| `overview` | What the apps hold and where they listen, as one JSON object, for the Workbench |

### 4.1 Where data lives

`base_dir()` is `$XDG_DATA_HOME` when that is an absolute path, else `~/.local/share`. An app's folder is
`<base>/iamsupercb/<app>/`:

```text
core/config/                     documents shared by every profile
core/ephemeral/                  working data: token records, locks, core notes
profiles/<profile>/config/       the profile's documents
profiles/<profile>/ephemeral/    its notes, DICOM archive and Sectra files
```

- The default profile is `default`. It always exists and can't be deleted.
- Profile and document names match `[A-Za-z0-9_-]+`. Profile names ignore case.
- `-p NAME` or `IAMSUPERCB_PROFILE` picks the profile. The commands `status`, `serve`, `fastapi`, `core`,
  `notes`, `dicom` and `overview` don't need it to exist; `paths`, `config` and `vendors` do.
- `profile clone` copies config documents only. `delete` and `reset` ask first, refuse the profile in use and a
  profile folder that is a link; `delete` also refuses a profile that a DICOM AE title serves.

### 4.2 Config documents

A document is `<scope>/config/<name in lower case>.json`, a JSON object written with two-space indents, no
`NaN`, at most 100 levels deep. `load_or_seed_config(name, default_factory, logger, scope)` creates a document
once: the first writer wins.

Documents with a model (`documents.MODELS`, by core-or-profile and name): core `fastapi`, `fastapi_auth`,
`notes`, `dicom_scp`; profile `dicom_scu`, `vendors`, `vendor_sectra`. `config set` and `core config set` check a
document against its model and replace it whole. `core config set` refuses `fastapi_auth` and `fastapi_keys`.
An invalid document raises `ConfigInvalidError` naming fields, never values. Fields are listed in §13.

Errors: `CoreError` with `ConfigNotFoundError`, `ConfigInvalidError`, `ProfileError`, `StorageError`,
`PortUnavailableError` and `NoteError` (`NoteNotFoundError`, `NoteExistsError`, `NoteConflictError`,
`NoteLockedError`, `NoteForbiddenError`, `NoteTooLargeError`, `NoteTypeError`). A command prints one as one line
and exits 1.

## 5. Notes (`iamsupercb.notes`)

| Module | What it does |
| --- | --- |
| `safepath` | What a path may be, and that nothing leaves its location |
| `locations` | The core, a profile or a registered folder, and the core document `notes` |
| `locks` | One record for each checked-out note |
| `store` | `Notes(location, user)` |
| `export` | A note's Mermaid diagrams, drawn by `mmdc` |
| `cli` | The `notes` commands |

**Locations** are named `core`, `profile:NAME` and `external:NAME`. A kept location stores notes under its
scope's `ephemeral/notes/`. An external location is a folder of the user's, registered in the core document
`notes`; it can't hold or lie inside the data folder, keeps its files' own permissions, and is read-only unless
registered with `--writeable`. External locations have no private notes; their check-outs are kept in the core.

**Paths** are relative and `/`-separated: up to 1024 characters, each part up to 255 bytes, no part starting
with a dot or ending in a dot or space, none of `<>:"\|?*` or control characters, and no device name (`con`,
`nul`, `com1`...). A link must end inside the location. Files are read with `O_NOFOLLOW`.

**Limits.** A note is `.md` or `.txt`, UTF-8, up to 1 MiB. At most 2000 are listed and the list says when it was
cut. A picture is `.png`, `.jpg`, `.jpeg`, `.gif` or `.webp`, up to 10 MiB, must begin as its type does, and is
kept in `<note>.assets/` (a taken name gets `-2`, `-3`, ...). Pictures are deleted with their note.

**Check-outs.** Changing, deleting, sharing a note or adding a picture needs it checked out to the caller. A
check-out lasts `checkout_hours` (8). `save(path, content, revision)` fails with a conflict when `revision`
(the SHA-256 of the file as read) is no longer current.

**Users and visibility.** A user is `User(subject, name)`; on the command line it is `os:<account>`. In
`multitude` a note is `private` or `shared` (new ones private). Everyone signed in reads and changes shared
notes; only the creator deletes one or makes it private. Private notes are private in the web API only: they
are ordinary files of the server's account.

**Export.** `notes export PATH --format svg|png --out FOLDER` draws each Mermaid block with `mmdc`
(`@mermaid-js/mermaid-cli`, installed separately) as `<stem>-<n>.<fmt>`, all of them or none, within 180 s.

## 6. DICOM (`iamsupercb.dicom`)

| Module | What it does |
| --- | --- |
| `repo` | The archive: two layouts, a query index, copying and moving between profiles, browsing |
| `transcode`, `transfer_syntaxes` | Lossless conversion, and naming a transfer syntax by UID, name or keyword |
| `render` | A frame as an 8-bit image (needs the `imaging` extra) |
| `scu` | Asking other systems: echo, store, find, get, move |
| `scp` | The listener: settings, AE titles, request handlers, and the service that follows them |
| `receive` | Keeping an instance a peer sends, for both of the above |
| `contexts`, `sop_classes`, `status`, `remote`, `tls`, `netlog`, `errors` | Presentation contexts, constants of the standard, AE titles and peers, TLS, silencing the libraries, `DicomError` and its kinds |

The optional extra `imaging` is `numpy`, `pillow`, `pyjpegls`, `pylibjpeg` and its `libjpeg`, `openjpeg` and
`rle` plugins.

### 6.1 The archive

One per profile, at `<profile>/ephemeral/dicom/archive/`:

```text
<study uid>/<series uid>/<instance uid>.dcm   layout "hierarchical" (default)
<instance uid>.dcm                            layout "filesystem"
.iamsupercb-repo.json                         which layout this archive is
.iamsupercb-index.sqlite                      a cache for listing and queries
.lock
```

`repo.factory` offers `open_repo`, `open_existing_repo` (creates nothing), `LazyArchive`, `archive_of` and
`transfer_between_profiles(source, destination, query, move=, overwrite=, dry_run=)`, which refuses the same
archive. The layout is recorded once; without a marker it is inferred from what is there.

- **The files are the record.** The index is brought up to date before each query (by modification time, size
  and inode; a file younger than 2 s is read again), is rebuilt when corrupt, and can be deleted.
- A UID names a file only if it is digits separated by single dots, at most 64 characters.
- Storing an instance again replaces it, and moves it if its study or series changed. The hierarchical layout
  never writes into a study or series folder that is a link.
- A move deletes from the source only what the destination has and what did not change meanwhile.
- A store into the archive of a deleted profile is refused.
- **Queries** (`repo.matching`) match whole values, case included; `*` and `?` are wildcards and `\` separates
  alternatives. Empty values, sequences, the query level and the character set are not matched on; there are no
  date ranges.

**Browsing** (`repo.browse`) serves the web pages: studies, a study's series, a series' instances and an
instance's elements, each sorted and paged (`Order(sort, descending=False, page=1, size=25)`), with a partial,
case-insensitive search over patient name, patient ID, accession number, modality and date. Rows with no value
sort last. Tag values are cut at 200 characters and 20 items, sequences at 8 levels, binary values shown as
`(N bytes)`. `zipped` streams `<series>/<instance>.dcm` entries.

### 6.2 Conversion and drawing

Any syntax is stored as it is. Conversion makes only Implicit VR Little Endian (`1.2.840.10008.1.2`), Explicit
VR Little Endian (`...1.2.1`) and RLE Lossless (`...1.2.5`), and with `imaging` JPEG-LS Lossless
(`...1.2.4.80`) and JPEG 2000 Lossless (`...1.2.4.90`). It decodes what `pydicom` can, deflated and big endian
included, but never makes those or anything lossy. Pixel values and the SOP Instance UID are kept, a compressed
result is decoded and compared before it is accepted, and an instance that can't be converted exactly is left
alone. `choose_syntax(current, accepted)` picks what to send.

`render.render_frame(dataset, frame=0, window=None)` applies the modality LUT and then a given window, a VOI
LUT, the instance's window, or the value range; inverts `MONOCHROME1`; handles palette and colour images; and
says why an image can't be drawn (`DicomError`) without quoting the instance.

### 6.3 Asking other systems (`scu`)

Settings are the profile's `dicom_scu` document. `Remote(host, port, ae_title)`; `open_association` applies
four time-outs and TLS with `server_hostname`.

| Call | Returns |
| --- | --- |
| `c_echo(settings, remote, calling)` | the status code, or `None` |
| `c_find(settings, remote, query, model, level, calling)` | `(code, matches, unreadable)`; asks for the level's keys |
| `c_move(..., destination)` | `Outcome(status, completed, failed, warning)` |
| `c_get(..., archive)` | `Outcome`; received instances are stored byte for byte |
| `c_store(settings, remote, paths, calling)` | `Stored(sent, total, failures, error)`; `0xBxxx` counts as sent |

Query models are `patient` and `study` (root `1.2.840.10008.5.1.4.1.2`); unique keys are `PatientID`,
`StudyInstanceUID`, `SeriesInstanceUID`, `SOPInstanceUID`. `get` and `move` must name what they want exactly.
One association asks for at most 128 presentation contexts.

### 6.4 The listener (`scp`)

One port serves every **called AE title** of the core document `dicom_scp`; each AE title is one profile's
archive.

- **Admission.** Nobody until `enabled` and a caller is listed (AE title, optionally an address or subnet) or
  `allow_any_caller` is set. Rejections carry diagnostics `0x07` (unknown called AE), `0x03` (caller not
  allowed), `0x01` (its profile is gone) and `0x02` (too many open); the reason is logged.
- **Limits.** `maximum_associations` counts admitted associations. Connections that have not asked yet: at most
  32 per address and 128 in all (or `maximum_associations` if larger); one more closes the longest waiting. A
  connection silent for `timeout` is dropped.
- **Services.** C-ECHO; C-STORE (kept byte for byte, refused `0xA700` when it would leave less than
  `min_free_mb` free, `0xC210` on a failure; retired storage classes not taken); C-FIND (one answer per unique
  key at the level asked); C-GET and C-MOVE (only for exactly named things; C-MOVE only to the AE title's listed
  destinations, `0xA801` otherwise, calling as that AE title, with TLS to a destination marked `tls`). Instances
  are converted to what the receiver accepts, or counted failed.

Status codes used (`dicom.status`): `0x0000` success, `0xFF00`/`0xFF01` pending, `0xFE00` cancel, `0xB000`
sub-operation warnings, `0xC000` unable to process, `0xA900` identifier mismatch, `0xA700` out of resources,
`0xA801` destination unknown, `0xC210` store failed.

**The service** (`scp.service.ScpService`) has the states `disabled`, `running`, `failed` and `no_ae_titles`.
It is run by the web server (in its lifespan) or by `dicom scp serve`, and re-reads the document every 3 s. A
changed host, port, time-out, client-certificate rule or TLS file (renewal included) reopens the socket and
lets open associations finish; other changes apply to the next association. Disabling it, or a document that
can't be read, ends everything. A failed start is retried only when the settings or TLS files change.

**Changing settings.** `scp.ae_titles` makes one change under a lock and returns `(before, after)`:
`set_enabled`, `change_settings`, `put_ae_title`, `serve_profile`, `remove_ae_title`, `add_callers`,
`open_to_any_caller`, `remove_callers`, `add_destination`, `remove_destinations`. Both the command line and the
web API use it.

### 6.5 TLS

TLS 1.2 or later; encrypted private keys are refused. A listener with `tls_cafile` requires a client
certificate unless `tls_require_client_cert` is false. A caller verifies the certificate and name unless
`tls_verify` is false. Listening beyond loopback without TLS is warned about.

## 7. Vendors (`iamsupercb.vendors`)

A vendor is a named integration with one DICOM system, switched on per profile.

| Module | What it does |
| --- | --- |
| `registry` | `VENDORS = {"sectra": SectraSettings}`, the profile document `vendors`, `enabled_vendors(scope)` |
| `base` | `VendorSettings` (`host`, `port`, `ae_title`, `remote_ae`, `timeout`; `load`, `peek`, `document_values`), and `check_status`, a C-ECHO returning `VendorStatus(vendor, reachable, status_code, detail)` |
| `common_cli` | `vendor_commands(help_text, load)`: every vendor's `settings` and `status` |
| `sectra/settings` | `SectraSettings`, the document `vendor_sectra` |
| `sectra/launcher/` | Sealing and opening Uniview launch queries |
| `sectra/query` | Search (C-FIND) and retrieve (C-MOVE) |
| `sectra/worklists`, `sectra/teaching`, `sectra/_store` | Study lists and teaching files |

A vendor is called with `ScuSettings` built from its own `ae_title` and `timeout`; the profile's `dicom_scu`
document has no say.

**Adding a vendor:** a package with a `VendorSettings` subclass (`vendor`, `document = vendor_<name>`,
`env_prefix`, `ae_title`, `remote_ae`), one entry in `registry.VENDORS` and one in `documents.MODELS`, a command
group built with `vendor_commands`, routes behind `only_if_enabled(<name>)`, and in the web UI `PAGES.vendors`,
`SUBPAGES`, page components and `contract.json`.

### 7.1 Launch URLs

A launch opens a patient and/or an accession in Uniview for a PACS user. The wire format is that of the Sectra
.NET reference SDK's shared-secret algorithm:

1. **Plain text:** `pat_id=..&mrn_integration_id=..` and/or `acc_no=..&acc_no_integration_id=..` (only complete
   pairs), then `user_id=..&time=<unix seconds>`. A value holding `&`, `=`, `#`, whitespace, a control
   character or half a surrogate pair is refused, since nothing is escaped.
2. **Keys:** the secret is 32 bytes, base64. With a random 12-byte nonce,
   `cipher_key = HKDF-SHA256(secret, info = "sectra/encryptedonetimesignature/cipherkey" + nonce)` and
   `signature_key` likewise with `".../signaturekey"`; no salt.
3. **Encrypt:** AES-256-GCM with a second random 12-byte nonce, laid out
   `version(1 byte = 2) | nonce(12) | tag(16) | ciphertext`.
4. **Sign:** `HMAC-SHA256(signature_key, ticks | nonce(32) | data) | ticks | nonce(32) | data`, where `ticks` is
   8 bytes, little endian: .NET ticks of now (`621355968000000000 + ms × 10000`) with the UTC kind bit
   `0x4000000000000000`.
5. **URL:** `<launch_url>?sharedSecretEncryptedUrlQuery=<url-encoded standard base64 of nonce | signed>`.

`make_request` builds the request (blank integration ids come from the settings) and `build_launch_url` seals it;
`fallback_url`, an absolute http(s) address without a query, is used when `launch_url` is blank.

**Opening** (`unseal`) checks the signature in constant time first, then the age (`max_age_seconds`, 300, and
`max_skew_seconds`, 60, ahead), and only then decrypts. It takes a whole URL, `name=value` or the bare value;
only percent escapes are decoded. A failure names its step: `input`, `encoding`, `length`, `signature`,
`expired`, `version`, `decrypt`, `text`. A URL is not single-use.

### 7.2 Search and retrieval

Sectra answers C-FIND and retrieves by **C-MOVE only** (conformance statement 27.1), so it sends what is
retrieved to this app's listener.

- `search(settings, patient_id=, patient_name=, accession_number=, study_date=, modality=)`: Study Root, study
  level. At least one value that is more than `*`. Plain printable ASCII without `\`; lengths 64, 64, 16 and 16
  for patient ID, name, accession number and modality; a date is `YYYYMMDD` or a range open at either end;
  modality is sent as `ModalitiesInStudy` in upper case; `issuer_of_patient_id` is sent as
  `IssuerOfPatientID`. Results without a valid study UID are dropped; the newest 1000 are returned with flags
  `more` and `unreadable`. Sectra itself returns nothing at all past its limit (750 unless changed).
- `move_destination(settings, scope)`: the AE title Sectra is told to send to: the configured one, or else the
  only one of this server that serves the profile. It must serve that profile and let someone call it.
- `retrieve(settings, study_uid, scope)`: a C-MOVE of one study, named by UID only. Returns
  `Retrieved(destination, sent, failed, warning, problem)`; raises when nothing was sent and the status failed.

### 7.3 Study lists and teaching files

Both live under `<profile>/ephemeral/sectra/`, are written whole under a folder lock (`.mutex`), hold patient
identifiers unencrypted, are removed by profile delete or reset and are not cloned. They are used over the web
only.

- **Study lists** are private to their owner (the signed-in subject): at most 100 lists of 1000 studies, names
  1 to 100 characters, unique ignoring case. A study has a patient ID and/or an accession number.
- **Teaching files** are read by everyone using the profile and changed only by their author: at most 100 files
  of 500 cases. A case has a title (200), a diagnosis, pick lists (`modality`, `body_region`, `subspecialty`,
  `difficulty`, `confirmed_by`), up to 20 tags of 50 characters without commas, five write-up fields of 4000
  characters each, and a patient ID and/or accession number. Damaged files are counted, not dropped silently.

## 8. Web server (`iamsupercb.fastapi`)

`create_app(settings=None, auth=None)` builds the app named after `paths.app_name()`: the identity provider, the
hosted DICOM listener (`app.state.scp`), the routers under `/api` (the files mirror the addresses), and last the
static UI. `serve` checks the TLS files, warns when other machines can reach it without TLS or nobody can sign
in, checks the port is free, and runs uvicorn. It exits 1 on a refusal and 3 if the server never started.

**Stopping.** Ctrl+C asks `Stop the <app> server? [Y/n]` while requests are still answered; a second Ctrl+C
means yes, `SIGTERM` stops at once, and a background process takes `SIGINT` as yes.

**The UI.** `spa_dist_dir`, or `react/dist` of this repository when the package runs from it. Unknown addresses
without a file suffix answer the page; `api`, `docs` and `redoc` stay `404`. Without a build the server serves
the API only.

### 8.1 Routes

Everything is under `/api`. Levels are in §3.1; bodies and answers in §14.

| Method and path | Does |
| --- | --- |
| `GET core/health` | `{status, version, app}` |
| `GET core/auth/methods` | the ways of signing in |
| `POST core/auth/methods/os_user/token` | password sign-in |
| `POST core/auth/methods/ed25519/challenge`, `.../token` | key sign-in |
| `GET core/auth/methods/msal/login`, `.../callback` | Microsoft sign-in (303 redirects) |
| `POST core/auth/tokens/exchange`, `/refresh`, `/logout` (204) | one-time code, renewal, sign-out |
| `GET core/auth/principal` | who is signed in |
| `GET core/osinfo`, `core/paths`, `core/settings` | the system, the app's folders, what the server loaded |
| `GET core/config`, `core/config/{name}` | core documents, redacted |
| `GET core/notes` | the note locations the caller may use |
| `core/notes/{location}/...` | the note routes below |
| `GET core/dicom/scp` | listener status |
| `GET`, `PATCH core/dicom/scp/settings` | settings; a change answers `{settings, restarts_listener}` |
| `GET`, `POST (201) core/dicom/scp/ae-titles` | list, add |
| `GET`, `PUT`, `DELETE (204) core/dicom/scp/ae-titles/{ae_title}` | read, serve another profile, remove |
| `POST`, `DELETE .../{ae_title}/callers` | allow; remove with `?caller=` (repeatable) `&host=` |
| `PUT .../{ae_title}/allow-any-caller` | open or close |
| `POST`, `DELETE .../{ae_title}/destinations` | add; remove with `?destination=` (repeatable) |
| `GET profiles` | `{names}` |
| `GET profiles/{profile}/paths`, `/config`, `/config/{name}` | a profile's folders and documents |
| `profiles/{profile}/notes/...` | the note routes below |
| `GET profiles/{profile}/vendors` | `{enabled, owner}` |
| `GET .../vendors/sectra/settings`, `/status` | connection settings (nothing of the launch settings); C-ECHO |
| `POST .../vendors/sectra/launch` | a sealed launch URL |
| `GET`, `POST (201) .../sectra/worklists`; `DELETE (204) .../{worklist_id}` | your study lists |
| `POST (201) .../{worklist_id}/studies`; `DELETE (204) .../studies/{study_id}` | their studies |
| `GET`, `POST (201) .../sectra/teaching`; `GET .../teaching/options`; `DELETE (204) .../{file_id}` | teaching files |
| `POST (201) .../{file_id}/cases`; `PUT`, `DELETE (204) .../cases/{case_id}` | cases |
| `POST .../sectra/studies/search`, `/retrieve` | search Sectra; have it send a study |
| `GET .../sectra/unseal?sharedSecretEncryptedUrlQuery=` | open a sealed query, without sign-in |
| `POST .../dicom/archive/studies/search` | a page of studies |
| `GET`, `DELETE .../archive/studies/{study_uid}` | a study with a page of series; delete |
| `GET`, `DELETE .../studies/{study_uid}/series/{series_uid}` | a series with a page of instances; delete |
| `GET .../studies/{study_uid}/zip`, `.../series/{series_uid}/zip` | download |
| `GET`, `DELETE .../archive/instances/{instance_uid}` | `{frames}`; delete |
| `GET .../instances/{instance_uid}/tags`, `/image?frame=`, `/file` | elements, a PNG, the file |
| `POST .../dicom/archive/transfer` | copy or move to another profile |

Note routes, the same under `core/notes/{location}` and `profiles/{profile}/notes`:
`GET /files`; `GET /note?path=&visibility=`; `POST /note` (201); `PUT /note?path=`; `DELETE /note?path=` (204);
`POST /visibility`, `/checkout`, `/checkin`; `GET /image?path=`; `POST /image?path=&name=` (201, the picture as
the body).

Searches take their terms in a body, so patient names stay out of addresses. A UID in an address is digits and
dots only, so no address is a wildcard.

### 8.2 Errors

| Source | Status |
| --- | --- |
| No or bad access token | `401` with `WWW-Authenticate: Bearer` |
| Not the owner; another's PACS user; not the teaching file's author; a note rule (`NoteForbiddenError`) | `403` |
| Unknown profile, note, document, instance, AE title, worklist, case; a vendor the profile has not enabled; a sign-in method switched off | `404` |
| Exists already; changed since read; callers listed while opening to anyone; no usable listener or AE title for a retrieval | `409` |
| `NoteTooLargeError`, `NoteTypeError` | `413`, `415` |
| Invalid value or document, an image that can't be drawn, a query that can't be unsealed | `422` |
| `NoteLockedError` (not checked out to you) | `423` |
| Too many password attempts | `429` |
| The server's own data can't be used | `500` |
| Sectra could not or would not | `502` |
| Password sign-in not available | `503` |

## 9. Command line

`solitude` and `multitude` (also `python -m <app>`) have the same tree. `-p`/`--profile` (env
`IAMSUPERCB_PROFILE`, default `default`) goes before the command.

```text
<app>
  status | paths | overview | serve
  fastapi
    settings
    auth
      settings
      keys  generate --out FILE [--label TEXT] | add FILE [--label TEXT] | list | remove KEY_ID
  core config  list | show NAME | set NAME (--json TEXT | --json-file FILE)
  config       list | show NAME | set NAME (--json TEXT | --json-file FILE)
  profile      list | current | create NAME | clone SOURCE NEW_NAME | delete NAME [--yes] | reset NAME [--yes]
  notes        (all but locations take -l/--location, default core; most take --visibility)
    list | show PATH | write PATH (--text TEXT | --file FILE) | edit PATH
    checkout PATH | checkin PATH [--force] | delete PATH [--yes]
    image PATH FILE | export PATH [--format svg|png] [--out FOLDER] | visibility PATH private|shared
    locations  list | add NAME FOLDER [--writeable] | remove NAME
  dicom
    syntaxes | render FILE [--out FILE] [--frame N] [--center C --width W]
    archive  copy SOURCE DESTINATION [filters] [--dry-run] [--overwrite]
             move SOURCE DESTINATION [filters] [--dry-run] [--overwrite] [--yes]
    scp
      serve | enable | disable
      settings              (shows them)
        set [--host] [--port] [--timeout] [--max-pdu-length] [--maximum-associations] [--transfer-syntax]...
            [--repo-type] [--tls-certfile] [--tls-keyfile] [--tls-cafile]
            [--tls-require-client-cert/--no-tls-require-client-cert] [--min-free-mb]
      ae
        list | add AE_TITLE [PROFILE] [--transfer-syntax]... [--repo-type] | remove AE_TITLE
        callers       list AE_TITLE | add AE_TITLE [CALLER]... [--host H] [--allow-any]
                      remove AE_TITLE [CALLER]... [--host H] [--allow-any]
        destinations  list AE_TITLE | add AE_TITLE DEST HOST PORT [--tls] [--transfer-syntax]...
                      remove AE_TITLE DEST...
    scu   (each takes [--host] [--port] [--remote-ae-title] [--local-ae-title])
      echo | store PATHS... [--transfer-syntax]...
      find [filters] [--query-model study|patient] [--query-retrieve-level L]
      get  [filters] [--query-model] [--query-retrieve-level] [--transfer-syntax]...
      move --destination AE_TITLE [filters] [--query-model] [--query-retrieve-level]
  vendors sectra
    settings | status
    launch --user-id U [--patient-id] [--accession] [--mrn-integration-id] [--acc-no-integration-id]
    unseal QUERY [--max-age SECONDS] [--any-age]
    find [--patient-id] [--patient-name] [--accession] [--study-date] [--modality]
    retrieve --study-instance-uid UID
```

`filters` are `--patient-id`, `--patient-name`, `--study-instance-uid`, `--series-instance-uid`,
`--sop-instance-uid`, `--modality`, `--study-date`; an empty one is refused. Output that scripts read:
`copied= skipped= failed= removed=` (archive), `sent= failed= total=` (store), `found=` (find),
`completed= failed= warning=` (get and move), `[PASS]`/`[FAIL]` lines. A failure exits 1.

## 10. Web UI (`react/`)

A single page, no router library and no state library. Dependencies: `react`, `react-markdown` with
`remark-gfm`, `mermaid`, `@milkdown/crepe` and `@milkdown/kit` (the Rich editor), `pdfmake`.

| In `react/src/` | What |
| --- | --- |
| `contract.json`, `contract.ts` | Every endpoint the UI calls, by name. No path is written elsewhere; `python/tests/api/test_contract.py` checks the server has each |
| `auth.ts`, `api.ts` | The session and the calls. A `401` renews once (one renewal at a time) and retries; a refused renewal ends the session |
| `route.ts`, `useRoute.ts` | The page, kept after `#`: `#/<section>/<page>[/<sub>]?<params>` |
| `sync.ts`, `createSyncStore.ts`, `SyncBanner.tsx` | Every 60 s while visible: is the server serving another build, or has it lost an endpoint |
| `useApiResource.ts`, `useAction.ts`, `download.ts` | Reading, changing and saving a file |
| `notes/`, `dicom/`, `vendors/`, `pages/` | Parts and pages. Logic that is tested is in `.ts` files, as `node --test` does not run `.tsx` |

**Pages.** `core`: `health`, `settings`, `os`, `paths`, `config`, `notes`, `dicom` (an overview that leads to
`dicom/scp` and `dicom/archives`). `profile`: `paths`, `config`, `notes`. `vendors`: `sectra`, with
`launch`, `studies`, `teaching` and `find`. An unknown address shows Health. The Vendors section appears only
when the chosen profile has one switched on; Find studies only for the owner. Pages of a profile take it from the
address, else the remembered one, else `default`.

**Kept in the browser.**

| Where | Key | Value |
| --- | --- | --- |
| `sessionStorage` | `iamsupercb.session` | `{access_token, refresh_token}` |
| `sessionStorage` | `iamsupercb.draft:` + JSON `[user, location, visibility, path]` | `{content, revision}`: text not saved |
| `localStorage` | `iamsupercb.profile` | the profile picked |
| `localStorage` | `iamsupercb.theme` | `dark` (default), `light` or `system` |
| `localStorage` | `iamsupercb.editor` | `plain` (default) or `rich` |

What is typed into a launch, search or case form is never stored or put in the address.

**Notes.** A plain text box with a preview, or for `.md` the Rich editor (Milkdown), which keeps the exact text
of what is not changed. Both keep the note's line endings. Pictures can be pasted, dropped or chosen; an upload
that ends after its view has left still lands in the note. Drafts survive a reload, and closing the tab asks
first. Raw HTML is not rendered, other sites' pictures are not fetched, and Mermaid runs with `securityLevel:
strict` and is shown as an image.

**Archives.** Studies, series, instances, image and tags, with download, delete and copy or move. Sorting and
paging (25, 50 or 100 rows) are done by the server; how each list was left is kept while the page is up. A
download is held in the browser before it is saved.

**Sectra.** Status; Launch (make, open, copy and unseal; `fallback_url` is this server's `unseal` route);
Study list; Teaching files with export to Markdown, PDF or JSON; Find studies with Retrieve and a link into
Archives. A launch from a list opens a tab, reused if **Reuse the viewer tab** is on. The last search and its
results are held in memory until sign-out or reload.

Development: `npm run dev` (proxies `/api` and `/openapi.json` to port 8000; `dev:multitude` to 8001),
`npm test`, `npm run typecheck`, `npm run build` (writes `THIRD-PARTY-LICENSES.md`).

## 11. Browser extension (`chromium/`)

Manifest V3, name `iamsupercb`, a popup that shows its name, no permissions. `npm run build` makes `dist/`, to be
loaded unpacked. It does not talk to the server.

## 12. Workbench (`workbench/`)

A VS Code extension (engine `^1.146.0`, `extensionKind: workspace`, not available in untrusted workspaces) that
activates on `fortress.code-workspace`. `core/` is plain TypeScript without `vscode`; `vscode/` is the layer that
touches the editor; `testing/` stands in for the `vscode` module.

| Tab | What it does |
| --- | --- |
| Solitude, Multitude | Start, stop, restart the server; open the UI and `/docs`; read the log; whether the DICOM port answers; open config documents and folders |
| Dev | Checks (one or all, one at a time), dev servers and watch builds, terminals, Setup |
| Settings | Copy the workspace's colour theme to the user's settings |

- It never signs in. It runs `uv run --no-sync <app> overview` for folders and addresses, reads
  `GET /api/core/health` to see whose server answers (over TLS only if it shows the very certificate the server's
  settings name), and connects to the DICOM port without sending anything. It polls every 5 s while visible.
- It stops only what it started, by process group (`SIGTERM`, then `SIGKILL`); on window close each has 2 s.
- Commands use the login shell's `PATH`. Nothing is installed except from Setup, after a dialog:
  `.dotfiles/install-ubuntu.sh`, or package the `.vsix` and install it.
- The page is a webview with a nonce; messages from it are checked against a fixed list (`core/messages.ts`).
- The servers it starts use the real data folder.

## 13. Configuration and persistence

### 13.1 Settings documents

All are JSON objects. For every document with a model: a missing field takes its default, an unknown field is
refused, and `null` is refused unless the table says otherwise. Documents are created ("seeded") the first time
something needs them, from the environment variables named; after that only the document counts.

**`fastapi`** (core). Seeded from `IAMSUPERCB_FASTAPI_<FIELD>`.

| Field | Type | Default | Meaning |
| --- | --- | --- | --- |
| `host` | text, not empty | `127.0.0.1` | Address to listen on |
| `port` | 1 to 65535 | 8000 (`solitude`), 8001 (`multitude`) | |
| `log_level` | `critical`, `error`, `warning`, `info`, `debug`, `trace` | `info` | |
| `tls_certfile`, `tls_keyfile` | path | `""` (plain HTTP) | Set both or neither |
| `spa_dist_dir` | path | `""` (`react/dist` of this repository) | UI build to serve |

**`fastapi_auth`** (core). Seeded from `IAMSUPERCB_FASTAPI_AUTH_<FIELD>` with a new random secret; the
environment never supplies the secret.

| Field | Type | Default |
| --- | --- | --- |
| `jwt_secret_key` | secret, at least 32 characters | required; seeded at random |
| `jwt_algorithm` | `HS256`, `HS384`, `HS512` | `HS256` |
| `issuer` | text | `iamsupercb` |
| `access_expire_minutes`, `refresh_expire_minutes`, `session_expire_minutes` | above 0 | 30, 10080, 43200 |
| `challenge_ttl_seconds`, `login_max_attempts` | above 0 | 60, 5 |
| `login_lockout_seconds` | 0 or more | 60 |
| `os_user_enabled`, `ed25519_enabled` | bool | `true` |
| `msal_enabled` | bool | `false`; needs client id, tenant id and secret |
| `msal_client_id`, `msal_redirect_uri` | text | `""` (the redirect is worked out from the server's address) |
| `msal_tenant_id` | letters, digits, `.`, `-` | `""` |
| `msal_client_secret` | secret | `""` |
| `msal_scopes`, `msal_allowed_users` | list | `[]` (no allowed users: nobody) |

**`fastapi_keys`** (core, no model): `{"<key id>": {"public_key": "<base64 of the 32 raw bytes>", "label": ""}}`.
Missing means no keys. A key without a usable `public_key` is ignored; without a `label` it is shown as its id.
Written by `fastapi auth keys`.

**`notes`** (core). Not created by reading; a missing document means the defaults.

| Field | Type | Default |
| --- | --- | --- |
| `checkout_hours` | above 0, at most 720 | 8 |
| `external` | `{name: {path, writeable}}`; `writeable` defaults to `false` | `{}` |

**`dicom_scp`** (core). Seeded from `IAMSUPERCB_DICOM_SCP_<FIELD>` (not `ae_titles`), with every field written.
`null` means the default for `enabled`, `transfer_syntaxes`, `repo_type`, `tls_certfile`, `tls_keyfile`,
`tls_cafile` and `min_free_mb` (an earlier generation wrote unset values so).

| Field | Type | Default |
| --- | --- | --- |
| `enabled` | bool | `false` |
| `host` | address or name, at most 253 of `A-Za-z0-9._:%-` | `127.0.0.1` |
| `port` | 1 to 65535 | 11112 (`solitude`), 11113 (`multitude`) |
| `timeout` | seconds, 1 or more | 30 |
| `max_pdu_length` | 0 or more (0 is unlimited) | 16382 |
| `maximum_associations` | 1 or more | 10 |
| `transfer_syntaxes` | list of UIDs, names or keywords | `[]` (every one) |
| `repo_type` | `hierarchical`, `filesystem` | `hierarchical` |
| `tls_certfile`, `tls_keyfile`, `tls_cafile` | path | `""`; the last two need the first |
| `tls_require_client_cert` | bool | `true` (with `tls_cafile`) |
| `min_free_mb` | 0 or more (0 is no limit) | 1024 |
| `ae_titles` | `{ae title: entry}` | one, the app's name in capitals, serving `default`, with no callers |

An AE title is 1 to 16 printable ASCII characters, without `\` or `/`, edge spaces, and not `.` or `..`. Its
entry:

| Field | Type | Default, and `null` |
| --- | --- | --- |
| `profile` | profile name | required |
| `allowed_callers` | list of `{ae_title, host}`; `host` is an IP address or subnet, `""` or `null` any | `[]`; `null` the same |
| `allow_any_caller` | bool; not with `allowed_callers` | `false`; `null` the same |
| `move_destinations` | list of `{ae_title, host, port, tls, transfer_syntaxes}`, each title once; `tls` `false`, `transfer_syntaxes` `[]` (both accept `null`) | `[]`; `null` the same |
| `transfer_syntaxes` | list | `[]` (the listener's); `null` the same |
| `repo_type` | layout or `null` | `null` (the listener's) |

**`dicom_scu`** (profile). Seeded from `IAMSUPERCB_DICOM_SCU_<FIELD>`. `null` means the default for
`transfer_syntaxes` and the four TLS texts.

| Field | Default |
| --- | --- |
| `ae_title` | `SOLITUDE_SCU` or `MULTITUDE_SCU` |
| `default_remote_host`, `default_remote_port`, `default_remote_ae` | `localhost`, 104, `REMOTE_SCP` |
| `timeout`, `max_pdu_length` | 30, 16382 |
| `transfer_syntaxes` | `[]` |
| `tls`, `tls_verify` | `false`, `true` |
| `tls_cafile`, `tls_certfile`, `tls_keyfile`, `tls_server_hostname` | `""`; a key needs a certificate |

**`vendors`** (profile): `{"enabled": []}`, names from the registry, each once. Missing means none; reading does
not create it.

**`vendor_sectra`** (profile). Seeded from `IAMSUPERCB_VENDORS_SECTRA_<FIELD>`.

| Field | Type | Default |
| --- | --- | --- |
| `host`, `port` | text, 1 to 65535 | `localhost`, 104 |
| `ae_title` | AE title | `SOLITUDE_SECTRA` or `MULTITUDE_SECTRA` |
| `remote_ae` | AE title | `SECTRA` |
| `timeout` | 1 or more | 30 |
| `launch_shared_secret` | secret: base64 of 32 bytes, or `""` | `""` (launching not set up) |
| `launch_url` | `""` or starts `http://` or `https://` | `""` |
| `mrn_integration_id`, `acc_no_integration_id` | text | `""` |
| `max_age_seconds`, `max_skew_seconds` | 0 to 2^31-1 | 300, 60 |
| `move_destination` | AE title or `""` | `""` (the only one serving the profile) |
| `issuer_of_patient_id` | at most 64 plain ASCII, no `*?\` | `""` |

Any other name is free: `config set` stores whatever object it is given.

### 13.2 Environment variables

| Variable | Effect |
| --- | --- |
| `XDG_DATA_HOME` | Where data folders live, when absolute |
| `IAMSUPERCB_PROFILE` | The profile, like `-p` |
| `IAMSUPERCB_FASTAPI_*`, `IAMSUPERCB_FASTAPI_AUTH_*`, `IAMSUPERCB_DICOM_SCP_*`, `IAMSUPERCB_DICOM_SCU_*`, `IAMSUPERCB_VENDORS_SECTRA_*` | Seed values; a list is JSON or comma-separated |
| `VISUAL`, `EDITOR` | The editor `notes edit` opens |

## 14. Data shapes

`T | null` marks a value that may be absent in that sense; other fields are always present.

### 14.1 Request and response bodies

Request bodies (`?` may be left out, with the default shown if it is not `null` or empty):

```text
sign-in      {password} | {key_id} | {challenge_id, signature} | exchange {code} | refresh, logout {refresh_token}
notes        new {path, content?, visibility?}; change {content, revision} (path and visibility in the query);
             visibility {path, visibility}; checkout, checkin {path, visibility?}
listener     PATCH any of {enabled, host, port, timeout, max_pdu_length, maximum_associations,
             transfer_syntaxes, repo_type, tls_require_client_cert, min_free_mb}
AE title     add {ae_title, profile} and any field of its entry (§13.1); serve {profile}; allow-any {allow};
             caller {ae_title, host?}; destination {ae_title, host, port, tls?, transfer_syntaxes?}
launch       {user_id?, patient_id?, mrn_integration_id?, accession_number?, acc_no_integration_id?,
              fallback_url?}
study lists  new list or teaching file {name}; study {patient_id?, mrn_integration_id?, accession_number?,
              acc_no_integration_id?, user_id?}; case (add or change) Case without id, created, updated
Sectra       search {patient_id?, patient_name?, accession_number?, study_date?, modality?}; retrieve {study_uid}
archive      search {patient_name?, patient_id?, accession_number?, modality?, date?, sort?=study_date,
              descending?=true, page?=1, size?=25}
transfer     {destination, study_uid, series_uid?, move?=false, overwrite?=false}
```

Response bodies, sign-in and core:

```text
TokenPair    {access_token, refresh_token, expires_in: int, token_type: "bearer"}
Challenge    {challenge_id, nonce, issuer}
MethodInfo   {id: "os_user"|"ed25519"|"msal", enabled: bool, available: bool, username: str|null, reason: str|null}
principal    {subject, method, display}
health       {status: "ok", version, app}
OSInfo       {family, version, distro: str|null, is_wsl2: bool, username}
settings     {fastapi: {...}, fastapi_auth: {...}}                secrets "<redacted>"
paths        {app_root, config_dir, ephemeral_dir}                 a profile's: {config_dir, ephemeral_dir}
names        {names: [str]}                                        profiles and documents
```

Notes:

```text
locations    {locations: [{id, writeable: bool, has_visibility: bool}]}
Listing      {notes: [{path, visibility: "private"|"shared"|null, size: int, modified: float, lock: Lock|null}],
              truncated: bool, writeable: bool, has_visibility: bool}
Note         {path, visibility, content, revision: sha256 hex, modified: float, lock: Lock|null}
Lock         {user, expires: float, mine: bool}                    times are Unix seconds
Picture      {link: "![stem](<note>.assets/<name>)", path}
```

`visibility` is `null` where a location has none.

DICOM listener:

```text
ScpStatus    {state, enabled: bool, detail: str|null, host: str|null, port: int|null, tls: bool,
              started_at: datetime|null, active_associations: int, outdated_associations: int,
              ae_titles: [{ae_title, profile, problem: str|null, received: int, last_activity: datetime|null}]}
settings     the dicom_scp fields except ae_titles and the TLS files, plus tls_certfile_set,
             tls_keyfile_set, tls_cafile_set: bool          (no server path is ever answered)
AE title     {ae_title, profile, allowed_callers, allow_any_caller, move_destinations,
              transfer_syntaxes, repo_type}                  lists: {ae_titles: [AE title]}
```

DICOM archive (values are text as stored; an absent attribute is `""`):

```text
studies      {studies: [{study_uid, patient_name, patient_id, accession_number, study_date, description,
              modalities: [str], series: int, instances: int}], total, page, all, left_out}
study        {study, series: [{series_uid, number, modality, description, instances}], total, page}
series       {study, series, instances: [{instance_uid, number}], total, page}
tags         {lines: [{depth: int, tag, name, vr, value}], total, page}
instance     {frames: int}                                     0 when there is no image
delete       {removed: int, failed: int}
transfer     {copied, skipped, failed, removed}
```

`total` counts the rows of the list, `all` every study whatever is searched for, `left_out` the files that
can't be listed. A page past the end answers the last page.

Vendors:

```text
vendors      {enabled: [str], owner: bool}
Connection   {vendor, host, port, ae_title, remote_ae, timeout, move_destination, issuer_of_patient_id}
status       {vendor, reachable: bool, status_code: int|null, detail}
LaunchUrl    {url}
Unsealed     {parameters: {name: value}, sealed_at: datetime, utc_kind: bool}
Worklist     {id, name, studies: [{id, patient_id|null, mrn_integration_id|null, accession_number|null,
              acc_no_integration_id|null, user_id|null}]}            GET answers [Worklist]
Case         {id, title, diagnosis, modality, body_region, subspecialty, difficulty, tags: [str],
              clinical_history, findings, differential, teaching_points, confirmed_by, references,
              patient_id, mrn_integration_id, accession_number, acc_no_integration_id,
              created, updated}                                       blank fields null
TeachingFile {id, name, author, mine: bool, created, cases: [Case]}   no owner identity
library      {files: [TeachingFile], unreadable: int}
options      {modality, body_region, subspecialty, difficulty, confirmed_by: [str]}
Found        {studies: [{study_uid, patient_id, issuer_of_patient_id, patient_name, accession_number,
              study_date, study_time, description, modalities: [str], instances: int|null}],
              more: bool, unreadable: bool}
Retrieved    {destination, sent: int, failed: int, warning: int, problem: ""|text}
```

A study of a list with `user_id` `null` launches as whoever launches it; `null` integration ids come from the
settings.

### 14.2 `overview`

`<app> overview` prints:

```text
{app, server: {host, port, tls_certfile, error: null} | {error},
 dicom_scp: {enabled, host, port, tls, ae_titles: [{ae_title, profile}], error: null} | {error},
 core: {config_dir, ephemeral_dir, documents: [{name, file}]},
 profiles: [{name, config_dir, ephemeral_dir, documents: [{name, file}]}]}
```

`tls_certfile` is absolute or `""`. The reserved documents are left out.

### 14.3 Files on disk

Under `<base>/iamsupercb/<app>/` (§4.1):

| File | Content | When missing or empty |
| --- | --- | --- |
| `<scope>/config/<name>.json` | a settings document (§13.1) | see each document |
| `core/ephemeral/spent_tokens.json` | `{"<token id>": <expiry>, "ended:<sign-in id>": <until>}`, Unix seconds; entries are dropped once past | missing: nothing used. Unreadable: refreshing fails until it is deleted |
| `core/ephemeral/{spent_tokens,profiles,dicom_scp}.lock`, `core/config/.fastapi_keys.lock` | lock files | |
| `<scope>/ephemeral/notes/**` | notes and their `<note>.assets/` | |
| `<scope>/ephemeral/notes_private/<user>/**` | `multitude` private notes; `<user>` is the subject in `a-z0-9-` (at most 40) + `-` + 12 hex of its SHA-256 | |
| `<scope>/ephemeral/notes_owners.json` | `{"<note path>": "<subject>"}`, who created each shared note | a note with no record is anyone's to delete; an unreadable file refuses |
| `<scope>/ephemeral/notes_locks/<sha256 of the file's real path>.json`, `.lock` | `{"subject", "name", "expires": <Unix seconds>}` | missing, broken or expired: not checked out |
| `<profile>/ephemeral/dicom/archive/**.dcm` | DICOM Part 10 files | |
| `.../archive/.iamsupercb-repo.json` | `{"type": "hierarchical"` or `"filesystem"}` | the layout is inferred from the files |
| `.../archive/.iamsupercb-index.sqlite` (mode 0600) | `user_version` 3; `folders(path TEXT PRIMARY KEY, mtime INTEGER)`; `files(folder, name, mtime, size, inode, readable, PatientID, PatientName, StudyInstanceUID, SeriesInstanceUID, SOPInstanceUID, Modality, StudyDate, AccessionNumber, StudyDescription, SeriesDescription, SeriesNumber, InstanceNumber; PRIMARY KEY (folder, name))`, the named attributes `TEXT` | rebuilt |
| `<profile>/ephemeral/sectra/worklists/<sha256 of owner>.json` (one `.mutex` lock for the folder) | `{"owner", "worklists": [Worklist]}` | missing: no lists; `worklists` and `studies` default `[]` |
| `<profile>/ephemeral/sectra/teaching/<32 hex>.json` (one `.mutex` lock for the folder) | `{"id", "name", "owner", "author", "created", "cases": [Case]}` | `cases` defaults `[]`; a file whose id is not its name counts as damaged |

Files the user asks to be written elsewhere: a private key as unencrypted PKCS#8 PEM (`keys generate --out`), a
drawn frame as PNG, exported diagrams, and from the browser:

- a DICOM file or a zip of `<series uid>/<instance uid>.dcm`;
- a teaching case as Markdown, PDF or JSON. All three are made from the same fields, which hold no identifiers:
  `{teaching_file, author, title, diagnosis, modality, body_region, subspecialty, difficulty, confirmed_by,
  tags, clinical_history, findings, differential, teaching_points, references, created, updated}`. The file
  name is the title, cleaned and cut to 80 characters.

## 15. Key flows

### 15.1 Sign-in and renewal

```mermaid
sequenceDiagram
    participant UI as Web UI
    participant API as Web server
    participant PAM
    participant Spent as spent_tokens.json
    UI->>API: POST /api/core/auth/methods/os_user/token (password)
    API->>PAM: authenticate the server's account
    PAM-->>API: accepted
    API-->>UI: access token and refresh token
    UI->>API: any call with the access token
    API-->>UI: 401 once the token has expired
    UI->>API: POST /api/core/auth/tokens/refresh
    API->>Spent: record the refresh token as used
    API-->>UI: a new pair
    UI->>API: the call again
    UI->>API: the same refresh token again (copied or stale)
    API->>Spent: end that whole sign-in
    API-->>UI: 401, sign in again
```

### 15.2 Microsoft sign-in

```mermaid
sequenceDiagram
    participant UI as Browser
    participant API as Web server
    participant MS as Microsoft Entra ID
    UI->>API: GET /api/core/auth/methods/msal/login
    API-->>UI: 303 to Microsoft, with a flow cookie
    UI->>MS: sign in
    MS-->>UI: redirect to the callback with code and state
    UI->>API: GET /api/core/auth/methods/msal/callback
    API->>MS: trade the code for the identity
    MS-->>API: ID token claims
    API->>API: check the directory and the allowed list
    API-->>UI: 303 to /?code=one-time, with a code cookie
    UI->>API: POST /api/core/auth/tokens/exchange
    API-->>UI: access token and refresh token
```

### 15.3 Changing a note

```mermaid
sequenceDiagram
    participant UI as Web UI
    participant API as Web server
    participant Files as Note files and locks
    UI->>API: GET .../note?path=a.md
    API-->>UI: content and revision
    UI->>API: POST .../checkout
    API->>Files: record who holds it, and until when
    UI->>UI: typing is kept as a draft in the tab
    UI->>API: PUT .../note (content, revision)
    API->>Files: compare the revision, then replace the file whole
    alt the file changed meanwhile
        API-->>UI: 409
    else
        API-->>UI: the note with its new revision
    end
    UI->>API: POST .../checkin
```

### 15.4 Receiving images

```mermaid
sequenceDiagram
    participant CLI as dicom scp command or web API
    participant Doc as dicom_scp.json
    participant SCP as Listener service
    participant Peer as Sending system
    participant Arc as Profile's archive
    CLI->>Doc: enable, add an AE title and a caller
    SCP->>Doc: re-read every 3 seconds
    SCP->>SCP: open the port
    Peer->>SCP: associate with a called AE title
    alt not listed
        SCP-->>Peer: rejected, with a standard reason
    else
        SCP-->>Peer: accepted
        Peer->>SCP: C-STORE
        SCP->>Arc: check free space, keep the bytes as sent
        SCP-->>Peer: 0x0000
    end
```

### 15.5 Search Sectra and retrieve a study

```mermaid
sequenceDiagram
    participant UI as Find studies (owner)
    participant API as Web server
    participant SCP as This server's listener
    participant S as Sectra
    UI->>API: POST .../vendors/sectra/studies/search
    API->>S: C-FIND, study root, study level
    S-->>API: matching studies
    API-->>UI: newest first
    UI->>API: POST .../vendors/sectra/studies/retrieve
    API->>SCP: is it running?
    alt no listener, or no AE title that fits
        API-->>UI: 409
    else
        API->>S: C-MOVE to an AE title of this server
        S->>SCP: C-STORE of each instance
        SCP->>SCP: keep it in the profile's archive
        S-->>API: final status and counts
        API-->>UI: sent, failed, warning, problem
    end
```

### 15.6 Launch Uniview, and open a sealed query

```mermaid
sequenceDiagram
    participant UI as Web UI
    participant API as Web server
    participant V as Uniview
    participant Who as Anyone with the URL
    UI->>UI: open the viewer tab in the click
    UI->>API: POST .../vendors/sectra/launch
    API->>API: settle the PACS user, seal the query
    API-->>UI: the launch URL
    UI->>V: load the URL in that tab
    V->>V: check the signature and time, sign the user in
    Who->>API: GET .../vendors/sectra/unseal (no token)
    API->>API: check the signature, then the age, then decrypt
    API-->>Who: the parameters, or 422
```

## 16. Deployment topology

Everything runs on one machine, as one operating system account. There is no container, service unit or CI
configuration in the repository (`docker/` holds only a README).

```mermaid
flowchart LR
    B["Browser"]
    E["VS Code with Workbench"]
    subgraph HOST["One Linux host or WSL, one account"]
        S["solitude serve: port 8000, listener port 11112"]
        M["multitude serve: port 8001, listener port 11113"]
        D[("Data folders, one per app")]
    end
    P["DICOM systems and Sectra"]
    B -->|"HTTP on loopback by default, HTTPS with TLS files"| S
    B --> M
    E --> S
    E --> M
    S --> D
    M --> D
    P <-->|"DICOM, when enabled and bound to a reachable address"| S
    P <--> M
```

- Both apps listen on `127.0.0.1` by default, and their DICOM listeners are off. Reaching other machines means
  setting `host` (with TLS files for the web server, and a listed caller or a client CA for DICOM). Under WSL2,
  Windows must pass the port through.
- The DICOM listener runs inside the web server, or alone with `dicom scp serve`. Not both: one port.
- **Platforms.** File locking uses `fcntl`, so Linux or macOS. Password sign-in needs Linux PAM. The installer
  covers Ubuntu and Debian.
- An installed package has no `react/dist` beside it, so `spa_dist_dir` must be set.

## 17. Development workflow

| Project | Checks |
| --- | --- |
| `python/` | `uv run pytest` (with branch coverage), `uv run ruff check .`, `uv run ruff format --check .`, `uv lock --check` |
| `react/`, `chromium/`, `workbench/` | `npm test`, `npm run typecheck`, `npm run build` |

`.dotfiles/install-ubuntu.sh [--check] [--no-project]` installs `git`, `curl`, `uv`, Python 3.12+, Node 22.18+
and each project's dependencies. The Python tests never touch the real data folder (`HOME` and `XDG_DATA_HOME`
are replaced), stand in for Sectra with this app's own listener, and also check the repository: every copy of the
version agrees and every project carries the licence.

**Branches.** `funday` takes one commit per piece of work, each bumping the patch version. `evolution` takes one
commit per minor release, tagged `v<x.y.0>`. `main` takes one commit per closed generation. Releases are made by
the skills under `.claude/skills/` with the scripts under `.claude/scripts/` (`bump-version.sh`, `docs-stale.sh`,
`release.sh`, `scan-secrets.sh`, `reset-check.sh`); nothing pushes on its own. The version lives in twelve
files, listed by `bump-version.sh --files`. `docs-stale.sh` refuses a release when anything but `docs/` and the
version changed after the commit these two documents are stamped with.

## 18. Known gaps

- **Skeletons.** `chromium/` only shows its name; `docker/` is empty. There is no CI.
- **Sectra** is built from the 27.1 conformance statement and tested against this app's own listener; no test
  contacts a real Sectra system or Uniview. Retrieval is C-MOVE of one study; nothing is sent to Sectra, and
  `vendors` has no commands for study lists or teaching files.
- **DICOM.** Queries have no date ranges, and the listener answers no `ModalitiesInStudy`; no lossy, big endian
  or deflated output; retired storage classes are refused; one `get` association covers about 120 storage
  classes; browsing reads the whole index for every page.
- **Encryption at rest.** None: notes, archives, study lists, teaching files and `fastapi_auth`'s secret are
  plain files protected by permissions only.
- **Sessions.** An access token outlives sign-out until it expires; changing the password ends nothing; there is
  no list of sessions and no roles beyond owner and signed in. Lockout counts are kept in memory.
- **Notes.** No search; private notes are private on the web only; the web can't force a check-in.
- **The `unseal` route** is anonymous by design, and a sealed URL can be opened again until it is too old.
- **Web UI.** Downloads are held in memory before being saved; English only; the key sign-in is not offered.
- **Teaching text** is not checked for patient details.
- **Workbench.** If VS Code is killed, what it started keeps running.
