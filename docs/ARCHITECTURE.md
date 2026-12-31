# Architecture

Generated from commit 3426f77 on 2026-12-31.

This repository is a monorepo. `python/` holds a library, `iamsupercb`, and two applications built on it:
`solitude`, for one user, and `multitude`, for several. Both have the same command line and the same web server.
`react/` is the web UI either server serves, `workbench/` a VS Code extension that runs the apps and the development
commands, `chromium/` a browser extension skeleton, `.claude/` the release workflow, `.dotfiles/` an installer, and
`docker/` is empty. All projects share one version number. The licence is `GPL-3.0-only`.

## 1. Component map

```mermaid
flowchart LR
  browser["Browser"]
  shell["Shell"]
  code["VS Code: workbench"]
  peers["DICOM systems"]
  hubs["Hue bridge, Caseta hub"]
  ms["Microsoft Entra"]

  subgraph py["python/"]
    apps["solitude, multitude"]
    subgraph lib["iamsupercb"]
      core["paths, profiles, config, permissions, locks"]
      web["fastapi: API, sign-in, web UI"]
      notes["notes"]
      dicom["dicom: listener, client, archive"]
      info["informatics"]
      vendors["vendors: sectra, philips, lutron"]
      home["home"]
    end
  end

  data[("XDG data folder")]

  browser -->|"HTTP(S) /api and /"| web
  shell --> apps
  code -->|"overview, serve, health"| apps
  apps --> web
  apps --> notes
  apps --> dicom
  apps --> info
  apps --> vendors
  apps --> home
  web --> notes
  web --> dicom
  web --> info
  web --> vendors
  web --> home
  web -.->|"sign-in"| ms
  dicom <-->|"DIMSE"| peers
  info --> dicom
  vendors --> dicom
  home --> vendors
  vendors -->|"HTTPS, LEAP"| hubs
  notes --> core
  dicom --> core
  info --> core
  vendors --> core
  web --> core
  core --> data
```

| Unit | Language and tools | Depends on |
| --- | --- | --- |
| `python/` | Python 3.12+, uv, hatchling; FastAPI, Pydantic 2, typer, uvicorn, pydicom, pynetdicom | nothing else in the repository |
| `react/` | React 19, TypeScript, Vite; Milkdown, Mermaid, pdfmake; `node --test` | the server's HTTP API |
| `workbench/` | TypeScript, Vite; VS Code 1.146+ | the apps' command line and health route |
| `chromium/` | TypeScript, React, Vite; Manifest V3 | nothing |
| `.claude/`, `.dotfiles/` | Markdown skills, Bash | the version files of the four projects |

Python runtime dependencies: `cryptography`, `fastapi`, `msal`, `pydantic`, `pydicom`, `pyjwt`, `pylutron-caseta`,
`pynetdicom`, `python-pam`, `typer`, `uvicorn`. The `imaging` extra adds `numpy`, `pillow`, `pyjpegls` and the
`pylibjpeg` family, for compression and for drawing images.

## 2. The library's foundations

Importing a module creates nothing and reads nothing.

### 2.1 Where data lives

`paths.use_app(name)` chooses the app. The base folder is `$XDG_DATA_HOME` when that is an absolute path, else
`~/.local/share`.

```text
<base>/iamsupercb/<app>/
  core/config/                  fastapi.json, fastapi_auth.json, fastapi_keys.json, notes.json, dicom_scp.json
  core/ephemeral/               spent_tokens.json, profiles.lock, dicom_scp.lock, notes/, notes_locks/, ...
  profiles/<profile>/config/    dicom_scu.json, informatics.json, vendors.json, vendor_*.json
  profiles/<profile>/ephemeral/ notes/, notes_locks/, dicom/archive/, informatics/{worklists,teaching}/
```

- "Core" is once per app. A scope is `paths.CORE`, a profile name, or `None` for the active profile.
- Folders are made when first used, with mode `0700`. Asking for help makes none.
- A profile's name is letters, digits, `_` and `-`, and is found without regard to case. `default` always exists.
- `paths.MULTI_USER_APPS` is `{'multitude'}`. That set is the only thing that makes an app multi-user.

### 2.2 Profiles

`profiles` lists, creates, clones, deletes and resets them. Creation is under `core/ephemeral/profiles.lock`.

| Operation | Rules |
| --- | --- |
| create | A new folder. The name must be free, whatever its case |
| clone | Copies the config documents only, not the data. A failure removes the new profile |
| delete | Not `default`, not the active profile, not a linked folder, and not one a DICOM AE title serves |
| reset | Empties the profile's folder. Not the active profile and not a linked folder |

### 2.3 Config documents

A document is `<config folder>/<name>.json`, with the name lowercased. `config` reads and writes them.

- It must be a JSON object, nested at most 100 deep (`MAX_DEPTH`).
- It is written with a 2-space indent, non-ASCII left as it is, no `NaN`, and a final newline.
- A save writes a temporary file and renames it over the document.
- Seeding, `load_or_seed_config`, is first-write-wins: the file is linked into place, and where a file system has
  no hard links, the folder is locked instead.
- A read error names the document and, for bad JSON, the line. It never quotes the content.

`documents.MODELS` maps each document with a model to it, keyed by whether it is a core one. `check_document`
validates against it, and `shown_document` validates and redacts. `documents.changing` takes the lock that a
change to `dicom_scp` or `notes` must hold.

A settings document (section 13; `notes` and `vendors` excepted) is **seeded from the environment only when it
does not exist yet**: for a field `x`, the variable is the model's prefix plus `X`. A list is JSON (`[...]`) or
comma-separated. Using the settings creates the document. A look that must not create, as `status` and `overview`
do, reads the file or else the environment. Once the file exists it alone counts.

Redaction (`config.redact_sensitive_values`) replaces with `<redacted>` the value of any key holding `apikey`,
`authorization`, `credential`, `passfile`, `passphrase`, `passwd`, `password`, `private`, `secret` or `token`, or
the word `pass` or `pwd`; secret-typed values; and, inside strings, URL passwords and tokens, bearer tokens and
sensitive query parameters.

### 2.4 Private files and locks

- `permissions.restrict_to_owner` sets `0600` or `0700` and checks that it took.
- `make_private_dirs` makes folders owner-only.
- `create_private_file` opens with `O_EXCL`: it never replaces a file, and deletes what it could not make private.
- `staged(path, content)` yields a temporary file beside `path`, already owner-only and synced, for the caller to
  rename into place. It fails where the file system cannot keep it private.
- `locks.locked(path)` holds an exclusive `flock` on a `0600` file, against other processes and threads.

### 2.5 Errors, command lines and running

- Every error a user may be shown is a `CoreError`. `clikit.cli_errors` turns one into a line on stderr and exit
  status 1. `clikit.printable` cleans text that came from elsewhere.
- `log.configure_logging(level)` writes `%(asctime)s %(levelname)s %(name)s: %(message)s` for the `iamsupercb`
  loggers. `trace` is `debug`.
- `lifecycle.ensure_port_available` checks a port first. `run_until_stopped` stops at once on `SIGTERM`, and on
  `SIGINT` asks `Stop X? [Y/n]`: only `n` or `no` carries on, and a background job or closed stdin means yes.
- `osinfo.current()` gives `family`, `version`, `distro`, `is_wsl2` and `username`.
- `overview.overview()` reports an app's folders, document names and addresses without creating anything.

### 2.6 The two apps

`solitude/cli.py` and `multitude/cli.py` call `iamsupercb.commands.register(app, name)`. The differences all follow
from the name:

| | `solitude` | `multitude` |
| --- | --- | --- |
| Data folder | `.../iamsupercb/solitude` | `.../iamsupercb/multitude` |
| Web port | 8000 | 8001 |
| DICOM port | 11112 | 11113 |
| Web callers | every signed-in caller is the owner | only the server's own account, by password, is the owner |
| Notes | one set per place | private and shared |

Every command takes `--profile` / `-p` (default `default`), also read from `IAMSUPERCB_PROFILE`. A profile that
does not exist is an error, except under `profile`. The commands `status`, `serve`, `fastapi`, `core`, `notes`,
`dicom` and `overview` do not select the profile when the app starts.

## 3. The web server

`fastapi.app.create_app(settings=None, auth=None)` builds the app for the chosen name.

- `docs_url` `/docs` and `redoc_url` `/redoc` exist only when `host` is loopback. `/openapi.json` is always served:
  the web UI compares itself against it.
- On loopback, `TrustedHostMiddleware` admits `localhost`, `127.0.0.1`, `[::1]` and the configured host.
- FastAPI's telemetry is turned off.
- A request that cannot be read is `422` with at most 20 problems (`loc`, `msg`, `type`; never the input).
  Any other `CoreError` is `500` with `The server can't use its data.`, and is logged.
- The API is under `/api`; the web UI is mounted at `/`.
- The lifespan runs the DICOM listener: start it, check its settings every 3 seconds, stop it.

`fastapi.server.Server` is uvicorn with query strings removed from the access log, and `SIGINT` asking before it
stops. `serve` checks that the TLS files exist, warns when another machine can reach a server without TLS or when no
sign-in method is usable, checks the port, and exits 3 if the server did not start.

| Limit (`fastapi/limits.py`) | Value |
| --- | --- |
| `MAX_BODY_BYTES` | 512 KiB, every request but the two below |
| `MAX_NOTE_BODY_BYTES` | 6 MiB + 64 KiB, creating and saving a note |
| `MAX_IMAGE_BODY_BYTES` | 11 MiB, adding a picture (`MAX_IMAGE_BYTES` is 10 MiB) |
| `MAX_BODY_KEYS` | 16 keys in a note route's body |
| `MAX_ERRORS` | 20 problems reported |

**Serving the web UI** (`fastapi/spa`). The folder is `spa_dist_dir`, else `react/dist` of the source checkout.
Without an `index.html` there, only the API is served. A path with no suffix that is not under `api`, `docs` or
`redoc` answers `index.html`. Responses carry `X-Content-Type-Options: nosniff` and `Referrer-Policy: no-referrer`;
HTML also `Cache-Control: no-cache` and a `Content-Security-Policy` that allows scripts, fonts and pictures from the
server itself (pictures also `blob:` and `data:`) and no framing; files under `assets/` are cached for a year.

Who may call what:

| Routes | Who |
| --- | --- |
| `/api/core/health`, `/api/core/auth/methods...`, `/api/core/auth/tokens/...` | anyone |
| `/api/profiles/{profile}/vendors/sectra/unseal` | anyone, where Sectra is on for the profile; else `404` |
| `/api/core/auth/principal`, `/api/core/osinfo`, `/api/core/notes...` (external folders: owner) | signed in |
| `/api/profiles`; per profile `notes`, `informatics` (not `studies`), `home`, `vendors` | signed in |
| `/api/core/{settings,paths,config,dicom}` | owner |
| per profile `paths`, `config`, `dicom/archive`, `informatics/studies` | owner |

A vendor's routes are `404` where the profile has not switched it on. A profile in a path is `422` when its name is
not valid and `404` when there is none. Signed-in answers carry `Cache-Control: no-store` or
`private, no-store`.

## 4. Sign-in and security

### 4.1 Methods

`fastapi.auth.idp.IdentityProvider` holds the three methods. A disabled method's routes are `404`.

| Method | Who it admits | Principal `subject` | Failure statuses |
| --- | --- | --- | --- |
| `os_user` | The password of the account the server runs as, through PAM, on Linux only | `os:<user>` | `401` wrong, `429` locked out, `503` unavailable |
| `ed25519` | A holder of a registered key, by signing a challenge | `ed25519:<key id>` | `401` |
| `msal` | A Microsoft account on the allow list (off by default) | `msal:<object id>` | a redirect with `auth_error` |

**Password.** After `login_max_attempts` failures the method refuses for `login_lockout_seconds`. The count is in
memory, and an attempt is counted before PAM is asked.

**Keys.** `POST .../ed25519/challenge {key_id}` gives `challenge_id`, `nonce` and `issuer`, kept in memory for
`challenge_ttl_seconds` and usable once. The signature is over the UTF-8 bytes of

```text
iamsupercb-ed25519-challenge
<issuer>
<key_id>
<nonce>
```

joined by newlines with none at the end. The issuer is `<issuer setting>:<app>`, so one app's signature is no use to
the other. A challenge is given for any key ID, so it tells nothing about which exist.

**Microsoft.** The authorization-code flow of `msal`, with a token cache that keeps nothing. `login` stores the flow
for 600 seconds, bound to the browser by a cookie. `callback` requires the token's `tid` to equal `msal_tenant_id`,
and its `oid` or `upn` to be on `msal_allowed_users`. It then redirects to `/?code=<one-time code>`, which lives 60
seconds, is bound to a cookie scoped to `/api/core/auth/tokens`, and is traded at `tokens/exchange`. A refusal
redirects to `/?auth_error=forbidden` or `/?auth_error=failed`.

### 4.2 Tokens and sessions

A sign-in gives an access token and a refresh token, both JWTs signed with `jwt_secret_key` (HS256 by default), with
claims `iss`, `sub`, `amr` (the method), `display`, `via` (what admitted an account), `type` (`access` or
`refresh`), `jti`, `sid` (the sign-in), `auth_time`, `iat` and `exp`.

- Access 30 minutes, refresh 7 days. No token outlives the sign-in's `session_expire_minutes` (30 days).
- A refresh token works once. It is recorded in `spent_tokens.json`; one that comes back ends the whole sign-in.
- At each refresh the principal must still be admitted: the method on, the same server account, the key still
  registered, or the Microsoft account still listed.
- Signing out (`204`, whatever token is sent) ends the sign-in. An access token already issued works until it
  expires.
- A protected route without a good access token is `401` with `WWW-Authenticate: Bearer`.

### 4.3 Owner

`acts_as_owner` is true for everyone in `solitude`. In `multitude` it is true only for the principal equal to the
server account's password sign-in: a key or a Microsoft account is never the owner. Owner-only routes answer `403`
`Only the server's own account can see this.`

### 4.4 What protects what

| Concern | Measure |
| --- | --- |
| Files | Data folder owner-only; secrets written only where they can be made private |
| Secrets in output | Redaction on every shown document; loaders never echo content; access log without queries |
| Network exposure | Web server and DICOM listener bind `127.0.0.1` unless told otherwise; both warn when exposed without TLS |
| Browser | CSP, no framing, `TrustedHostMiddleware` on loopback, tokens in the tab's storage only |
| DICOM callers | Called AE title, calling AE title and optionally source address; TLS with client certificates if set |
| Note paths | Names checked, links resolved and kept inside the folder, reads with `O_NOFOLLOW` |
| Hubs | The Hue bridge's certificate pinned at pairing; the Caséta hub checked against its own CA, both ways |
| Sectra links | Parameters encrypted and signed with the profile's shared secret, with an age limit |

Not protected: notes, DICOM files, worklists and teaching files are not encrypted on disk, and a plain DICOM
association carries images and names in clear text.

## 5. Notes

`notes.store.Notes(location, user)` works on one location:

| Location ID | Folder | Writeable | Private and shared |
| --- | --- | --- | --- |
| `core` | `core/ephemeral/notes` | yes | in `multitude` |
| `profile:<name>` | `profiles/<name>/ephemeral/notes` | yes | in `multitude` |
| `external:<name>` | a folder registered in the `notes` document | if registered so | no |

An external folder must exist and must neither contain the data folder nor be inside it.

In `multitude`, shared notes are in `notes/` and private ones in `notes_private/<user key>/`, where the user key is
the subject in lowercase with each run of other characters as one `-` (first 40), a `-`, and 12 hex digits of
its SHA-256.
`notes_owners.json` records who made each shared note; only its creator may delete it or make it private.

- A note is a `.md` or `.txt` file in UTF-8, at most 1 MiB. Its pictures (PNG, JPEG, GIF or WebP, at most 10 MiB,
  content checked against the suffix) are in a folder `<note name>.assets` beside it.
- A path is at most 1024 characters and a name 255 bytes. No name starts with a dot, ends with a dot or space,
  holds `< > : " \ | ? *` or control characters, or is a Windows device name.
- A listing holds at most 2000 notes and says when it is truncated.
- **Check-out.** Saving, deleting, moving or adding a picture needs a check-out, which expires after
  `checkout_hours`. Only the command line can force another's check-in.
- **Revisions.** A note's revision is the SHA-256 of its bytes. A save names the revision it started from, and
  fails if the note has changed.
- Writes are atomic. In an external folder the file's mode is kept.
- `notes export` draws a note's Mermaid diagrams to `<note name>-<n>.svg` (or `.png`) with `mmdc` (mermaid-cli,
  installed separately), only if all can be drawn, 180 seconds each at most.

HTTP statuses: `403` forbidden, `404` not found, `409` exists or changed, `413` too large, `415` wrong type,
`423` not checked out or checked out by another, `422` anything else.

## 6. DICOM

### 6.1 The archive

A profile's archive is `ephemeral/dicom/archive`. `dicom.repo.factory.open_repo` chooses between two layouts:

| `repo_type` | Path of an instance |
| --- | --- |
| `hierarchical` (default) | `<StudyInstanceUID>/<SeriesInstanceUID>/<SOPInstanceUID>.dcm` |
| `filesystem` | `<SOPInstanceUID>.dcm` |

- The layout is recorded in `.iamsupercb-repo.json` and kept, whatever is asked later. Without a record it is
  inferred from what is there.
- A UID is at most 64 digits and dots; nothing else becomes a path. A folder of a study or series that is a link is
  not written to.
- A write is atomic under the archive's `.lock`, and replaces other copies of the same instance.
- `.iamsupercb-index.sqlite` caches twelve header values of each file. It is refreshed from folder and file times
  (anything changed in the last 2 seconds is read again), rebuilt when its version or content is bad, and ignored in
  favour of reading every file when it cannot be used.
- A query matches with `*` and `?` wildcards; keys are combined with AND, and the values of one key with OR. There
  are no date or time ranges.

**Browsing** (`repo.browse`) lists studies, series, instances and tags. A study search matches part of a value in any
case. Sorting and paging happen on the server, and a page past the end gives the last one. Studies and series can be
downloaded as a zip and deleted.

**Transfer** between two profiles' archives copies or moves by query. An instance already there is skipped unless
overwriting. A move deletes the source only once the destination reports it, and only if it has not changed since.

### 6.2 The listener (SCP)

The core document `dicom_scp` configures one listener per app. `serve` runs it, or `dicom scp serve` alone.
`ScpService` has the states `disabled`, `running`, `failed` and `no_ae_titles`. It follows the document every
3 seconds. It restarts only when `host`, `port`, `timeout`, `tls_require_client_cert` or a TLS file changes; other
changes apply to new associations, and the status counts those still on the old terms. When it starts, it writes
every missing default into the document.

Admission of an association:

| Check | Rejection |
| --- | --- |
| The called AE title is listed | diagnostic 7, called AE title not recognised |
| The caller is allowed: `allow_any_caller`, or an entry with its AE title and, if given, its address or subnet | diagnostic 3, calling AE title not recognised |
| The AE title's profile exists | diagnostic 1, no reason given |
| Fewer than `maximum_associations` are open | transient, diagnostic 2, local limit exceeded |

Connections that have not yet asked for anything are capped at 32 per address and 128 in all, so they cannot crowd
out callers. With TLS, the handshake starts once data arrives. Each AE title serves one profile's archive.

| Service | Behaviour |
| --- | --- |
| C-ECHO | success |
| C-STORE | The SOP Class must be the negotiated one. `0xA700` when the disk would fall below `min_free_mb`; `0xC210` on any other failure; else success |
| C-FIND | Patient Root and Study Root. `0xFF00` per match, `0xFE00` cancelled, `0xA900` bad identifier, `0xC000` other failure |
| C-GET, C-MOVE | The identifier must name the level's unique key, with no wildcard. Instances are converted to what the peer accepts |
| C-MOVE destination | Only one listed in the AE title's `move_destinations`; any other is answered "destination unknown" (`0xA801`) |

### 6.3 The client (SCU)

`dicom scu` does C-ECHO, C-STORE, C-FIND, C-GET and C-MOVE with the profile's `dicom_scu` document. A query
declares `ISO_IR 100` or `ISO_IR 192` when it holds non-ASCII text. TLS verifies certificates unless `tls_verify`
is false, which is warned about.

### 6.4 Conversion, drawing and TLS

- A peer is sent the instance's own transfer syntax when it accepts it, else explicit or implicit little endian,
  else lossless RLE, JPEG-LS or JPEG 2000. Nothing lossy is ever made. A JPEG-LS or JPEG 2000 result is compared
  pixel for pixel, and refused if it differs or if bits beside the pixel values hold data.
- `dicom.render` draws a frame as PNG: grey with the modality LUT and VOI LUT or window, palette colour and RGB.
  It needs the `imaging` extra.
- Both TLS contexts require TLS 1.2 or later.

## 7. Informatics

Finding studies in an archive, keeping lists of them, and writing teaching cases. All three belong to a profile.

**Archive search** (`informatics.query`). The `informatics` document says where the archive is. `search` sends a
Study Root C-FIND at study level with at least one of patient ID, patient name, accession number, study date (a
day or a range `YYYYMMDD-YYYYMMDD`, open at either end) and modality, and returns at most 1000 studies, newest
first. `retrieve` sends a C-MOVE to an AE title of **this** server that serves the profile: `move_destination`, or the
only one. That title must allow a caller. The web route also needs the listener running (`409`); a failure of the
archive is `502`.

**Worklists** are a person's own lists of studies, one file per owner. At most 100 lists of 1000 studies. A study
needs a `patient_id` or an `accession_number`.

**Teaching files** are shared by everyone using the profile: at most 100 files of 500 cases. Only a file's author
changes it or its cases. A case needs a title and a `patient_id` or an `accession_number`; it has at most 20 tags of
50 characters, and text fields of at most 4000.

Identifiers are at most 200 characters without `&`, `=`, `#`, whitespace or control characters. Changes are made
under a `.mutex` lock. Data kept by an earlier version under `ephemeral/sectra/` is moved on first use.

## 8. Vendors

A vendor is an integration with one company's system. A profile switches vendors on in its `vendors` document;
`vendors.registry.VENDORS` knows `sectra`, `philips` and `lutron`. Each has its own settings document, a `status`
check, commands under `vendors <name>`, routes under `/api/profiles/{profile}/vendors/` and pages in the web UI.

### 8.1 Sectra

**Status** is a C-ECHO to the configured PACS.

**Launch** makes a URL that opens a study in a viewer. The address is `launch_url`, else the `fallback_url` the
caller gives (an `http` or `https` address without a query; the web UI gives this server's own unseal route),
followed by `?sharedSecretEncryptedUrlQuery=<base64, URL-encoded>`.

The plain text is `pat_id=..&mrn_integration_id=..&acc_no=..&acc_no_integration_id=..&user_id=..&time=<Unix
seconds>`, leaving out what is not given. A patient or an accession must be given, each with its integration ID.

With `key` the 32-byte shared secret, a random 12-byte `n`, and HKDF-SHA256 with no salt:

```text
cipher key    = HKDF(key, 32, info = "sectra/encryptedonetimesignature/cipherkey" + n)
signature key = HKDF(key, 32, info = "sectra/encryptedonetimesignature/signaturekey" + n)
encrypted     = 0x02 | gcm nonce (12) | tag (16) | AES-256-GCM ciphertext
packed        = ticks (8, little-endian) | random (32) | encrypted
value         = base64( n (12) | HMAC-SHA256(signature key, packed) (32) | packed )
```

`ticks` is .NET ticks (`621355968000000000` at the Unix epoch, 10000 to a millisecond) with bit 62 set for UTC.

**Opening** checks the signature, then the age (`max_age_seconds` 300, `max_skew_seconds` 60), then decrypts.
`validate` instead reports each check in turn: `input`, `encoding`, `length`, `signature`, `age`, `version`,
`decrypt`, `text`, `format`, `user_id`, `time`, `identifiers`, as `pass`, `fail` or `skipped`.

**The open unseal route** stands in for a viewer: it gives the parameters of a launch query sealed with this
profile's secret, to anyone who holds one that is still young enough. A failure is `422` with the check in brackets.

**Whose PACS user.** The owner may name any `user_id`. Anyone else is launched as themselves: the account name for a
password, the key's label for a key, the user principal name for Microsoft (when that is what admits them); naming
another, or having no name, is `403`.

### 8.2 Philips Hue

- **Pairing** posts `{"devicetype": "<app>#iamsupercb"}` to `/api` every 2 seconds until the bridge's button is
  pressed (error type 101 until then), for 30 seconds by default. The certificate shown at the first request is
  pinned for the rest. It saves `application_key`, `certificate_sha256` and `bridge_id`.
- **Requests** go to the CLIP v2 API, `/clip/v2/resource`, with the header `hue-application-key`, only to the pinned
  certificate, one at a time per bridge. `429` and `503` are tried 4 times. A reply is at most 4 MiB.
- A room's switch acts on its `grouped_light`; a scene is recalled with `{"recall": {"action": "active"}}`.

### 8.3 Lutron Caséta

- **Pairing** uses `pylutron_caseta.pairing.async_pair`, the only use of that library, and waits for the button on
  the back of the hub. It saves `private_key`, `certificate` and `hub_ca`.
- **Requests** are LEAP: JSON lines over TLS on port 8081 with the client certificate, each with a `ClientTag`. It
  reads `/area`, `/device`, `/virtualbutton` and `/zone/{id}/status`, and writes to
  `/zone/{id}/commandprocessor` (`GoToLevel`, `GoToFanSpeed`, `Stop`) and
  `/virtualbutton/{id}/commandprocessor` (`PressAndRelease`).
- Device types are sorted into dimmer, switch, outlet, fan and shade; others are not shown. Scenes are the
  programmed virtual buttons.

## 9. Home Automation

`home.hubs.Hub` is the protocol a home system implements: `overview`, `switch_room`, `switch_light`,
`recall_scene`, `set_fan`, `set_shade`, `stop_shade`. `HUBS` maps `lutron` and `philips` to their adapters. A
profile's hubs are the enabled vendors among them. `home.model` is what every hub is described with.

`wanted(on, brightness)` is the rule for a change: at least one of them; a brightness is 1 to 100 and switches on;
off with a brightness is refused.

| | Philips Hue | Lutron Caséta |
| --- | --- | --- |
| Scenes | each room's own | the whole home's |
| A room is switched | as one, by the bridge | one light at a time |
| On, with no brightness | as it was before | 100%, for those that are off |
| Fans and shades | none | per room, and in no room |

For a Caséta room: **on** leaves plug-in switches alone; **off** turns off every light, plug-ins too; a
**brightness** moves dimmers only, and the room's is the average of those on. A switch never moves a fan or shade.
A shade is 0 (closed) to 100 (open) percent.

HTTP statuses: `404` nothing of that ID, or the vendor is off; `409` not set up (not paired); `422` the change makes
no sense; `502` the hub cannot be reached or refuses. Listing all hubs never fails for one: that hub carries
`problem`. Everyone signed in may switch and move; pairing and settings are command line only.

## 10. Web UI

The page is named after `#`: `#/<section>/<page>[/<sub>]?<params>`. An unknown address shows `core/health`.

| Section | Pages (sub-pages) |
| --- | --- |
| Core | `health`, `settings`, `os`, `paths`, `config`, `notes`, `dicom` (`scp`, `archives`), `informatics` (`worklists`, `teaching`, `studies`), `home` (`hue`, `caseta`) |
| Profile | `paths`, `config`, `notes` |
| Vendors, only those the profile has on | `lutron`, `philips`, `sectra` (`launch`, `validate`) |

- Every endpoint is named in `src/contract.json`; a Python test checks the server has each.
- `api.ts` adds the access token; on `401` it refreshes once, shared by all requests in flight, and retries.
- **Out of date.** Every 60 seconds while the tab is visible it reads `/openapi.json` and `/`, and says if an
  endpoint it calls is gone or the server now serves another build.
- **Stored in the browser.** `sessionStorage`: `iamsupercb.session` (`access_token`, `refresh_token`) and unsaved
  note text, `iamsupercb.draft:` followed by the JSON of `[user, scope, visibility, path]`, holding `content` and
  `revision`. `localStorage`: `iamsupercb.profile`, `iamsupercb.theme` (`dark` by default, `light`, `system`) and
  `iamsupercb.editor` (`rich`, else plain).
- **Never stored.** Patient identifiers: teaching case drafts, study searches and launch forms live in memory only.
  The Archives page does keep study and series UIDs in the address, so they reach the browser's history.
- **Polling.** A home page asks its hub every 5 seconds, and the SCP page its status, while visible.
- **Notes** are edited as plain text with a preview, or for `.md` in a Rich editor (Milkdown Crepe), loaded only
  when chosen. Raw HTML is not rendered, remote pictures are not fetched, and Mermaid runs with
  `securityLevel: 'strict'`.
- **Sectra viewer.** With "Reuse the viewer tab", launches go to one window named `iamsupercb-sectra-viewer`.
- The development server proxies `/api` and `/openapi.json` to port 8000, or 8001 with `--mode multitude`. The build
  writes `THIRD-PARTY-LICENSES.md`.

## 11. Workbench and browser extension

**`workbench/`** is a sidebar that appears in a trusted window on a folder holding `fortress.code-workspace`. Its
tabs are Solitude, Multitude, Dev and Settings.

- It reads each app with `uv run --no-sync <app> overview` and never signs in. It asks the web port's
  `/api/core/health` who is there (checking the certificate against `tls_certfile` over HTTPS) and whether the DICOM
  port answers, every 5 seconds while it is seen.
- It stops only what it started, ending the whole process group and killing what takes longer than 2 seconds on
  close. A server started elsewhere is shown and left alone.
- Dev runs each project's tests, type check and build, and Python's lint, format and lock checks; starts Vite dev
  servers and watch builds; and, after a dialog, runs the installer or packages and installs the extension.
- `src/core` has no `vscode` import; `src/vscode` is the thin layer over the editor. The webview's messages are
  checked against a fixed list.

**`chromium/`** is a Manifest V3 extension with one popup that shows its name. It asks for no permissions.

## 12. Tooling, releases and tests

**Installer.** `.dotfiles/install-ubuntu.sh` installs what is missing of git, curl, uv, Python 3.12+ and Node
22.18+, then `uv sync --locked` and `npm ci`. `--check` changes nothing and exits 1 naming what is missing;
`--no-project` stops after the tools.

**Branches.** `funday` is the working branch, one commit per piece of work, each bumping the patch. `evolution` gets
one commit per minor release, tagged `v<x.y.0>`. `main` gets one commit per closed generation. The skills in
`.claude/skills/` do each step (`commit-funday-session`, `squash-funday-to-evolution`, `squash-evolution-to-main`),
and also plan a generation, regenerate these documents, review the repository, save session memories and reset
history. None runs by itself and none pushes.

| Script in `.claude/scripts/` | Purpose |
| --- | --- |
| `bump-version.sh` | The one list of the twelve files that hold the version; writes them all |
| `docs-stale.sh <base> <tip>` | Exits 1 when these documents are older than the code, by their stamp line |
| `release.sh` | `squash`, `backup`, `reset`, `check-remote`: the branch changes of a release |
| `reset-check.sh` | What deleting `.git` would destroy beyond commits |
| `scan-secrets.sh` | Key files, private keys, tokens and password assignments in a diff |

**Tests.** `python/tests` (pytest with branch coverage; `ruff`, line length 100), and `node --test` in `react/`,
`workbench/` and `chromium/`. A server or listener thread that dies with an exception fails the Python run. Tests
also guard the versions, the licence copies, the web UI's contract and the release scripts.

## 13. Configuration

One rule holds for every document with a model: **an unknown key makes it invalid, a missing key takes the default,
and `null` is invalid** unless the table says `null` is accepted. An invalid document is reported by field name,
never by value. All are under `core/config/` or `profiles/<p>/config/`.

### 13.1 Core `fastapi` (`IAMSUPERCB_FASTAPI_`)

Seeded on first use. The server reads it at start.

| Field | Type | Default | Meaning and limits |
| --- | --- | --- | --- |
| `host` | string | `127.0.0.1` | Address to listen on; not empty |
| `port` | int | 8000, `multitude` 8001 | 1-65535 |
| `log_level` | string | `info` | `critical`, `error`, `warning`, `info`, `debug`, `trace` |
| `tls_certfile` | string | `""` | With `tls_keyfile`, both or neither; empty is plain HTTP |
| `tls_keyfile` | string | `""` | |
| `spa_dist_dir` | string | `""` | Empty is `react/dist` of the checkout |

### 13.2 Core `fastapi_auth` (`IAMSUPERCB_FASTAPI_AUTH_`)

Seeded on first use; `config set` cannot change it.

| Field | Type | Default | Meaning and limits |
| --- | --- | --- | --- |
| `jwt_secret_key` | secret | generated on seeding | **Required**, 32+ characters; never read from the environment |
| `jwt_algorithm` | string | `HS256` | `HS256`, `HS384`, `HS512` |
| `issuer` | string | `iamsupercb` | Not empty |
| `access_expire_minutes` | int | 30 | > 0 |
| `refresh_expire_minutes` | int | 10080 | > 0 |
| `session_expire_minutes` | int | 43200 | > 0 |
| `challenge_ttl_seconds` | int | 60 | > 0 |
| `login_max_attempts` | int | 5 | > 0 |
| `login_lockout_seconds` | int | 60 | 0 or more |
| `os_user_enabled` | bool | true | |
| `ed25519_enabled` | bool | true | |
| `msal_enabled` | bool | false | Needs the client ID, tenant ID and client secret |
| `msal_client_id` | string | `""` | |
| `msal_tenant_id` | string | `""` | The directory's ID; letters, digits, `.`, `-` |
| `msal_client_secret` | secret | `""` | |
| `msal_redirect_uri` | string | `""` | Empty is built from the server's address |
| `msal_scopes` | list | `[]` | |
| `msal_allowed_users` | list | `[]` | Object IDs or user principal names; empty admits nobody |

### 13.3 Core `notes`

Not seeded: with no document, the defaults hold and no external folder is registered.

| Field | Type | Default | Meaning |
| --- | --- | --- | --- |
| `checkout_hours` | number | 8 | > 0, at most 720 |
| `external` | object | `{}` | Name to `{"path": string (required), "writeable": bool, default false}` |

### 13.4 Core `dicom_scp` (`IAMSUPERCB_DICOM_SCP_`; `ae_titles` not from the environment)

Seeded on first use.

| Field | Type | Default | Meaning and limits; `null` |
| --- | --- | --- | --- |
| `enabled` | bool | false | `null` accepted: default |
| `host` | string | `127.0.0.1` | |
| `port` | int | 11112, `multitude` 11113 | 1-65535 |
| `timeout` | int | 30 | Seconds, 1+ |
| `max_pdu_length` | int | 16382 | 0 is no limit |
| `maximum_associations` | int | 10 | 1+ |
| `transfer_syntaxes` | list | `[]` | Empty is all. `null` accepted: default |
| `repo_type` | string | `hierarchical` | Or `filesystem`. `null` accepted: default |
| `tls_certfile`, `tls_keyfile`, `tls_cafile` | string | `""` | The last two need the first. `null` accepted: default |
| `tls_require_client_cert` | bool | true | Applies when `tls_cafile` is set |
| `min_free_mb` | int | 1024 | 0 turns the check off. `null` accepted: default |
| `ae_titles` | object | `{"SOLITUDE": {"profile": "default"}}` (the app's name) | `{}` means none: state `no_ae_titles` |

An AE title is 1-16 printable ASCII characters without `\` or `/`, no space at either end, not `.` or `..`. Its
entry:

| Field | Type | Default | Meaning; `null` |
| --- | --- | --- | --- |
| `profile` | string | **required** | The profile whose archive it serves |
| `allowed_callers` | list | `[]` | `{"ae_title": required, "host": "" (any) or an IP address or subnet}`. Empty admits nobody. `null` accepted for the list and for `host` |
| `allow_any_caller` | bool | false | Not with `allowed_callers`. `null` accepted: default |
| `move_destinations` | list | `[]` | `{"ae_title", "host", "port"` (all required), `"tls": false, "transfer_syntaxes": []}`. `null` accepted for the list, `tls` and `transfer_syntaxes`. No title twice |
| `transfer_syntaxes` | list | `[]` | Empty takes the listener's. `null` accepted |
| `repo_type` | string or null | null | `null` takes the listener's |

### 13.5 Profile `dicom_scu` (`IAMSUPERCB_DICOM_SCU_`)

| Field | Type | Default | Meaning; `null` |
| --- | --- | --- | --- |
| `ae_title` | string | `SOLITUDE_SCU` / `MULTITUDE_SCU` | |
| `default_remote_host` | string | `localhost` | Not empty |
| `default_remote_port` | int | 104 | 1-65535 |
| `default_remote_ae` | string | `REMOTE_SCP` | |
| `timeout` | int | 30 | 1+ |
| `max_pdu_length` | int | 16382 | 0+ |
| `transfer_syntaxes` | list | `[]` | Empty is all. `null` accepted |
| `tls` | bool | false | |
| `tls_verify` | bool | true | |
| `tls_cafile`, `tls_certfile`, `tls_keyfile`, `tls_server_hostname` | string | `""` | A key needs a certificate. `null` accepted |

### 13.6 Profile connections to a PACS

`informatics` (`IAMSUPERCB_INFORMATICS_`) and `vendor_sectra` (`IAMSUPERCB_VENDORS_SECTRA_`) share these:

| Field | Type | `informatics` default | `vendor_sectra` default |
| --- | --- | --- | --- |
| `host` | string | `localhost` | `localhost` |
| `port` | int | 104 | 104 |
| `ae_title` | string | `SOLITUDE_INFO` / `MULTITUDE_INFO` | `SOLITUDE_SECTRA` / `MULTITUDE_SECTRA` |
| `remote_ae` | string | `ARCHIVE` | `SECTRA` |
| `timeout` | int | 30 | 30 |

`informatics` adds `move_destination` (string, `""`: the only AE title serving the profile) and
`issuer_of_patient_id` (string, `""`, at most 64 plain ASCII without `*`, `?`, `\`).

`vendor_sectra` adds:

| Field | Type | Default | Meaning |
| --- | --- | --- | --- |
| `launch_shared_secret` | secret | `""` | Base64 of 32 bytes; empty: no launch |
| `launch_url` | string | `""` | `http(s)` address of the viewer; empty: the fallback the caller gives |
| `mrn_integration_id` | string | `""` | Used when a launch gives none |
| `acc_no_integration_id` | string | `""` | Used when a launch gives none |
| `max_age_seconds` | int | 300 | 0 to 2147483647 |
| `max_skew_seconds` | int | 60 | 0 to 2147483647 |

`move_destination` and `issuer_of_patient_id` were once in this document: there they are ignored when empty and
refused when set.

### 13.7 Profile `vendors` and the hubs

`vendors` (not seeded; absent means none): `{"enabled": []}`, names among `sectra`, `philips`, `lutron`, none twice.

`vendor_philips_hue` (`IAMSUPERCB_VENDORS_PHILIPS_HUE_`), paired when `host`, `application_key` and
`certificate_sha256` are all set:

| Field | Type | Default | Limits |
| --- | --- | --- | --- |
| `host` | string | `""` | At most 253 letters, digits, `.`, `_`, `:`, `%`, `-` |
| `port` | int | 443 | 1-65535 |
| `timeout` | int | 10 | 1-300 |
| `application_key` | secret | `""` | Letters, digits, `_`, `-`, at most 128 |
| `bridge_id` | string | `""` | At most 64 |
| `certificate_sha256` | string | `""` | 64 lowercase hex digits, or empty |

`vendor_lutron_caseta` (`IAMSUPERCB_VENDORS_LUTRON_CASETA_`), paired when `host`, `private_key`, `certificate` and
`hub_ca` are all set: `host` (`""`), `port` (8081), `timeout` (10, 1-300), `private_key` (secret, `""`),
`certificate` (`""`), `hub_ca` (`""`); the last three are PEM text of at most 8192 characters.

## 14. Other files the code writes

All are owner-only unless in an external notes folder or chosen by the user.

| File | Shape | Missing, `null` or damaged |
| --- | --- | --- |
| `core/config/fastapi_keys.json` | `{"<16 hex key id>": {"public_key": base64 of the 32 raw bytes, "label": string}}` | Missing: no keys. A bad entry is unusable. An absent `label` shows as the ID |
| `core/ephemeral/spent_tokens.json` | `{"<jti>": expiry, "ended:<sid>": end of the sign-in}`, Unix seconds | Missing: none spent. Expired entries are dropped on the next write. Unreadable: sign-in refresh fails until it is deleted |
| `notes_locks/<sha256 of the file's path>.json` | `{"subject": string, "name": string, "expires": Unix seconds}` | Missing, unreadable or expired: not checked out |
| `notes_owners.json` (`multitude`) | `{"<path within shared notes>": "<subject>"}` | A note with no entry has no creator, so any holder of its check-out may remove it. Unreadable: an error |
| `dicom/archive/.iamsupercb-repo.json` | `{"type": "hierarchical" or "filesystem"}` | Missing: inferred, else `hierarchical`. Unreadable: an error |
| `dicom/archive/.iamsupercb-index.sqlite` | `user_version` 3; `folders(path, mtime)`; `files(folder, name, mtime, size, inode, readable, PatientID, PatientName, StudyInstanceUID, SeriesInstanceUID, SOPInstanceUID, Modality, StudyDate, AccessionNumber, StudyDescription, SeriesDescription, SeriesNumber, InstanceNumber)` | Missing or bad: rebuilt. `mtime` -1: read again. `readable` 0: a file that is not DICOM |
| `dicom/archive/**/*.dcm` | DICOM Part 10, in the transfer syntax received | |
| `informatics/worklists/<sha256 of the owner>.json` | `{"owner": string, "worklists": [{"id", "name", "studies": [Study]}]}` | Missing: no worklists. Invalid: reported as damaged |
| `informatics/teaching/<32 hex>.json` | `TeachingFile`: `{"id", "name", "owner", "author", "created", "cases": [Case]}` | Invalid, or an `id` that is not the file's name: counted as unreadable |
| `*.lock`, `.lock`, `.mutex` | empty | |
| `<--out>` of `fastapi auth keys generate` | unencrypted PKCS#8 PEM private key | Never replaces a file |

A worklist `Study` is `{id, patient_id, mrn_integration_id, accession_number, acc_no_integration_id, user_id}`;
all but `id` are a string or `null`, meaning not given: a launch then takes the profile's integration ID and the
caller's own name. A teaching `Case` is `id`, `created`, `updated` (ISO 8601, UTC), `title`, `tags` (list) and these
strings or `null`, meaning not filled in: `diagnosis`, `modality`, `body_region`, `subspecialty`, `difficulty`,
`clinical_history`, `findings`, `differential`, `teaching_points`, `confirmed_by`, `references`, `patient_id`,
`mrn_integration_id`, `accession_number`, `acc_no_integration_id`.

The fixed choices: `modality` CT, MR, US, XR, MG, NM, PT, RF, XA, Other; `difficulty` Basic, Intermediate, Advanced;
`confirmed_by` Pathology, Surgery, Follow-up, Imaging only, Unconfirmed; `body_region` Head, Neck, Spine, Chest,
Heart, Breast, Abdomen, Pelvis, Upper limb, Lower limb, Whole body, Other; `subspecialty` Neuro, Head and neck,
Thoracic, Cardiac, Breast, Abdominal, Genitourinary, Musculoskeletal, Paediatric, Nuclear medicine, Interventional,
Emergency, Other.

## 15. HTTP API

All paths are under `/api`. A failure is `{"detail": string}`, except a request that cannot be read:
`{"detail": [{"loc", "msg", "type"}]}`. Every field below is always present; `| null` says when there is nothing to
give.

### 15.1 Sign-in and core

| Route | Body → answer |
| --- | --- |
| `GET core/health` | `{status: "ok", version, app}` |
| `GET core/auth/methods` | `[MethodInfo]` |
| `POST core/auth/methods/os_user/token` | `{password ≤1024}` → `TokenPair` |
| `POST core/auth/methods/ed25519/challenge` | `{key_id}` → `{challenge_id, nonce, issuer}` |
| `POST core/auth/methods/ed25519/token` | `{challenge_id, signature}` → `TokenPair` |
| `GET core/auth/methods/msal/login`, `.../callback` | redirects (`303`) |
| `POST core/auth/tokens/exchange` | `{code}` → `TokenPair`; `401` |
| `POST core/auth/tokens/refresh` | `{refresh_token}` → `TokenPair`; `401` |
| `POST core/auth/tokens/logout` | `{refresh_token}` → `204` |
| `GET core/auth/principal` | `{subject, method, display}` |
| `GET core/osinfo` | `{family: windows\|macos\|linux\|other, version, distro: str\|null, is_wsl2, username}` |
| `GET core/settings` | `{fastapi: {...}, fastapi_auth: {...}}`, redacted |
| `GET core/paths` | `{app_root, config_dir, ephemeral_dir}` |
| `GET core/config`, `.../{name}` | `{names: [str]}`; the document, redacted (`404`, `422`) |
| `GET profiles` | `{names: [str]}` |
| `GET profiles/{p}/paths` | `{config_dir, ephemeral_dir}` |
| `GET profiles/{p}/config`, `.../{name}` | as for core |

```text
TokenPair   {access_token, refresh_token, expires_in: seconds, token_type: "bearer"}
MethodInfo  {id: "os_user"|"ed25519"|"msal", enabled, available,
             username: str|null (os_user, when enabled), reason: str|null (why unavailable)}
```

### 15.2 Notes

The same routes under `core/notes/{location}/` (`core` or `external:<name>`) and `profiles/{p}/notes/`.
`GET core/notes` answers `{locations: [{id, writeable, has_visibility}]}`.

| Route | Body or query → answer |
| --- | --- |
| `GET files` | `{notes: [NoteInfo], truncated, writeable, has_visibility}` |
| `GET note?path&visibility` | `Note` |
| `POST note` | `{path, content="", visibility=null}` → `201 Note` |
| `PUT note?path&visibility` | `{content, revision}` → `Note` |
| `DELETE note?path&visibility` | `204` |
| `POST visibility` | `{path, visibility}` → `Note` |
| `POST checkout`, `POST checkin` | `{path, visibility=null}` → `Note` |
| `GET image?path&visibility` | the picture |
| `POST image?path&name&visibility` | the bytes → `201 {link: Markdown, path}` |

```text
NoteInfo {path, visibility: "private"|"shared"|null (no such distinction), size, modified, lock: Lock|null}
Note     {path, visibility, content, revision, modified, lock: Lock|null (not checked out)}
Lock     {user: name, expires: Unix seconds, mine}
```

### 15.3 DICOM

Core, owner only, under `core/dicom/`:

| Route | Body → answer |
| --- | --- |
| `GET scp` | `ScpStatus` |
| `GET scp/settings` | the document without `ae_titles` and the TLS paths, plus `tls_certfile_set`, `tls_keyfile_set`, `tls_cafile_set` |
| `PATCH scp/settings` | any of `enabled`, `host`, `port`, `timeout`, `max_pdu_length`, `maximum_associations`, `transfer_syntaxes`, `repo_type`, `tls_require_client_cert`, `min_free_mb` → `{settings, restarts_listener}`; an empty body or a `null` is `422` |
| `GET scp/ae-titles`, `.../{title}` | `{ae_titles: [AeTitle]}`; `AeTitle` |
| `POST scp/ae-titles` | entry with `ae_title` → `201 AeTitle`; `409` if there |
| `PUT scp/ae-titles/{title}` | `{profile}` → `AeTitle` |
| `DELETE scp/ae-titles/{title}` | `204` |
| `POST`, `DELETE .../callers` | `{ae_title, host}`; `?caller=..&host=` → `AeTitle` |
| `PUT .../allow-any-caller` | `{allow}` → `AeTitle`; `409` while callers are listed |
| `POST`, `DELETE .../destinations` | destination; `?destination=..` → `AeTitle` |

```text
ScpStatus {state: disabled|running|failed|no_ae_titles, enabled, detail: str|null (why failed),
           host: str|null, port: int|null (settings unread), tls, started_at: datetime|null (not running),
           active_associations, outdated_associations,
           ae_titles: [{ae_title, profile, problem: str|null, received, last_activity: datetime|null}]}
AeTitle   the entry of section 13.4 with its ae_title
```

`received` and `last_activity` count since the process started.

A profile's archive, owner only, under `profiles/{p}/dicom/archive/`. Lists take `page` (1+), `size` (1-200,
default 25), `sort` and `descending`.

| Route | Answer |
| --- | --- |
| `POST studies/search` (`patient_name`, `patient_id`, `accession_number`, `modality`, `date`) | `{studies: [StudyRow], total, page, all, left_out}` |
| `GET studies/{uid}` | `{study: StudyRow, series: [SeriesRow], total, page}` |
| `GET studies/{uid}/series/{uid}` | `{study, series: SeriesRow, instances: [{instance_uid, number}], total, page}` |
| `GET .../zip` (study or series) | `application/zip` |
| `GET instances/{uid}` | `{frames}`; 0 is no image |
| `GET instances/{uid}/tags` | `{lines: [{depth, tag, name, vr, value}], total, page}` |
| `GET instances/{uid}/image?frame` | `image/png` |
| `GET instances/{uid}/file` | `application/dicom` |
| `DELETE` study, series or instance | `{removed, failed}` |
| `POST transfer` `{destination, study_uid, series_uid?, move=false, overwrite=false}` | `{copied, skipped, failed, removed}` |

```text
StudyRow  {study_uid, patient_name, patient_id, accession_number, study_date: "YYYYMMDD", description,
           modalities: [str], series: count, instances: count}
SeriesRow {series_uid, number: str, modality, description, instances: count}
```

A value an instance does not hold is `""`. `404` not found, `409` conflict, `422` a bad value.

### 15.4 Informatics, under `profiles/{p}/informatics/`

| Route | Body → answer |
| --- | --- |
| `GET settings` | `{host, port, ae_title, remote_ae, timeout, move_destination, issuer_of_patient_id}` |
| `GET status` | `{reachable, status_code: int\|null (no answer), detail}` |
| `GET worklists`, `POST worklists {name}` | `[Worklist]`; `201 Worklist` |
| `DELETE worklists/{id}`, `.../studies/{id}` | `204` |
| `POST worklists/{id}/studies` | the identifiers and `user_id` → `201 Study` |
| `GET teaching` | `{files: [{id, name, author, mine, created, cases: [Case]}], unreadable}` |
| `GET teaching/options` | `{modality, body_region, subspecialty, difficulty, confirmed_by}`, each a list |
| `POST teaching {name}`, `DELETE teaching/{id}` | `201` file; `204` |
| `POST`, `PUT`, `DELETE teaching/{id}/cases[/{id}]` | the case's fields → `Case` (`201` on `POST`); `204` |
| `POST studies/search` | `{patient_id, patient_name, accession_number, study_date, modality}` → `Found` |
| `POST studies/retrieve` | `{study_uid}` → `{destination, sent, failed, warning, problem: "" when none}` |

```text
Found {studies: [{study_uid, patient_id, issuer_of_patient_id, patient_name, accession_number, study_date,
                  study_time, description, modalities: [str], instances: int|null (not told)}],
       more: there are over 1000, unreadable: some could not be read}
```

Worklists: `404`, `409`, `422`. Teaching: `403` not the author, `404`, `409`, `422`.

### 15.5 Home and vendors, under `profiles/{p}/`

| Route | Body → answer |
| --- | --- |
| `GET home`, `GET home/{vendor}` | `{hubs: [HubView]}`; `HubView` |
| `PUT home/{vendor}/rooms/{id}`, `lights/{id}` | `{on?, brightness? 1-100}` → `204` |
| `POST home/{vendor}/scenes/{id}/recall`, `shades/{id}/stop` | `204` |
| `PUT home/{vendor}/fans/{id}` | `{speed: off\|low\|medium\|medium-high\|high}` → `204` |
| `PUT home/{vendor}/shades/{id}` | `{position: 0-100}` → `204` |
| `GET vendors` | `{enabled: [str], owner: bool}` |
| `GET vendors/philips/hue/settings` | `{vendor, host, port, timeout, bridge_id, paired}` |
| `GET vendors/lutron/caseta/settings` | `{vendor, host, port, timeout, paired}` |
| `GET vendors/sectra/settings` | `{vendor, host, port, ae_title, remote_ae, timeout}` |
| `GET vendors/{...}/status` | `{vendor, reachable, status_code: int\|null, detail}` (`status_code` is `null` for hubs) |
| `POST vendors/sectra/launch` | `{user_id?, patient_id?, mrn_integration_id?, accession_number?, acc_no_integration_id?, fallback_url?}` → `{url}` |
| `POST vendors/sectra/validate` | `{query}` (1-8192) → `Validation` |
| `GET vendors/sectra/unseal?sharedSecretEncryptedUrlQuery=` | `{parameters: {name: value}, sealed_at, utc_kind}` |

```text
HubView    {vendor, name, problem: str|null (why it can't be asked), rooms: [Room], other_lights: [Light],
            scenes: [Scene], other_fans: [Fan], other_shades: [Shade]}
Room       {id, name, on, brightness: int|null (none dims), lights, scenes, fans, shades}
Light      {id, name, on, brightness: int|null (cannot be dimmed)}
Fan        {id, name, speed: str|null (not told)}
Shade      {id, name, position: int|null (not told)}
Scene      {id, name}
Validation {valid, checks: [{name, result: pass|fail|skipped, detail}], parameters: object|null (not opened),
            sealed_at: datetime|null, utc_kind: bool|null}
```

## 16. Command line

Both apps have the same tree; `<app> [--profile|-p NAME]` comes first.

```text
status | paths | overview | serve
fastapi settings
fastapi auth settings
fastapi auth keys generate --out FILE [--label] | add FILE [--label] | list | remove KEY_ID
core config list | show NAME | set NAME (--json TEXT | --json-file FILE)
config list | show NAME | set NAME (--json TEXT | --json-file FILE)
profile list | current | create NAME | clone SOURCE NEW_NAME | delete NAME [--yes] | reset NAME [--yes]
notes list [--location|-l ID]
notes show|write|edit|checkout|checkin|delete PATH [--location] [--visibility]
      write: [--text] [--file]     checkin: [--force]     delete: [--yes]
notes image PATH FILE [--location] [--visibility]
notes export PATH [--location] [--visibility] [--format svg|png] [--out]
notes visibility PATH private|shared [--location]
notes locations list | add NAME FOLDER [--writeable] | remove NAME
dicom syntaxes
dicom render FILE [--out] [--frame] [--center] [--width]
dicom archive copy|move SOURCE DESTINATION [filters] [--dry-run] [--overwrite]     move: [--yes]
dicom scp serve | enable | disable
dicom scp settings set [--host] [--port] [--timeout] [--max-pdu-length] [--maximum-associations]
      [--transfer-syntax]... [--repo-type] [--tls-certfile] [--tls-keyfile] [--tls-cafile]
      [--tls-require-client-cert | --no-tls-require-client-cert] [--min-free-mb]
dicom scp ae list | add AE_TITLE [PROFILE] [--transfer-syntax]... [--repo-type] | remove AE_TITLE
dicom scp ae callers list AE | add AE [CALLER]... [--host] [--allow-any] | remove AE [CALLER]... [--host] [--allow-any]
dicom scp ae destinations list AE | add AE DESTINATION HOST PORT [--tls] [--transfer-syntax]...
      | remove AE DESTINATION...
dicom scu echo | store PATH... | find | get | move --destination AE
      all: [--host] [--port] [--remote-ae-title] [--local-ae-title]
informatics settings | status
informatics find [--patient-id] [--patient-name] [--accession] [--study-date] [--modality]
informatics retrieve --study-instance-uid UID
home show
home set (--room NAME | --light NAME) [--on | --off] [--brightness 1-100] [--vendor]
home scene NAME [--room] [--vendor]
home fan NAME off|low|medium|medium-high|high [--room] [--vendor]
home shade NAME open|close|stop|0-100 [--room] [--vendor]
vendors lutron caseta settings | status | pair [--host] | devices [--raw]
vendors philips hue settings | status | pair [--host] [--port] [--wait 0-300]
vendors sectra settings | status | unseal QUERY [--max-age] [--any-age]
vendors sectra launch --user-id ID [--patient-id] [--accession] [--mrn-integration-id] [--acc-no-integration-id]
```

The DICOM filters are `--patient-id`, `--patient-name`, `--study-instance-uid`, `--series-instance-uid`,
`--sop-instance-uid`, `--modality` and `--study-date`; `find`, `get` and `move` of `dicom scu` also take
`--query-model` and `--query-retrieve-level`, and `store` and `get` take `--transfer-syntax`.

## 17. Deployment

Everything runs on one Linux machine (developed on WSL2), from a source checkout, under the user's own account.
There are no containers, services or installers beyond the script above.

```mermaid
flowchart TB
  subgraph host["One Linux account"]
    s["solitude serve: web 8000, DICOM 11112"]
    m["multitude serve: web 8001, DICOM 11113"]
    d1[("iamsupercb/solitude")]
    d2[("iamsupercb/multitude")]
    dist["react/dist"]
  end
  b["Browser"] --> s
  b --> m
  s --> d1
  m --> d2
  s --> dist
  m --> dist
  lan["DICOM peers, hubs, PACS"] <--> s
  lan <--> m
```

Both listen on loopback until `host` is changed. To serve other machines, set `host` and the TLS files in `fastapi`,
and, for DICOM, `host`, the TLS files and the callers in `dicom_scp`.

## 18. Key flows

### 18.1 Password sign-in and renewal

```mermaid
sequenceDiagram
  participant B as Browser
  participant S as Server
  participant P as PAM
  B->>S: POST auth/methods/os_user/token
  S->>P: authenticate the server account
  P-->>S: yes
  S-->>B: access and refresh tokens
  B->>S: request with access token
  S-->>B: 401 once it has expired
  B->>S: POST auth/tokens/refresh
  S->>S: record the refresh token as spent
  S-->>B: new pair
  B->>S: the request again
```

### 18.2 Key sign-in

```mermaid
sequenceDiagram
  participant C as Client with the private key
  participant S as Server
  C->>S: POST auth/methods/ed25519/challenge with key_id
  S-->>C: challenge_id, issuer, nonce
  C->>C: sign the four lines
  C->>S: POST auth/methods/ed25519/token
  S->>S: take the challenge and verify with the registered key
  S-->>C: tokens
```

### 18.3 Microsoft sign-in

```mermaid
sequenceDiagram
  participant B as Browser
  participant S as Server
  participant M as Microsoft
  B->>S: GET auth/methods/msal/login
  S-->>B: redirect to Microsoft and a flow cookie
  B->>M: sign in
  M-->>B: redirect to the callback
  B->>S: GET auth/methods/msal/callback
  S->>M: redeem the authorization code
  S->>S: check the directory and the allow list
  S-->>B: redirect with a one-time code and its cookie
  B->>S: POST auth/tokens/exchange
  S-->>B: tokens
```

### 18.4 Finding a study and retrieving it

```mermaid
sequenceDiagram
  participant U as Web UI or CLI
  participant S as App
  participant A as Archive
  participant L as This app's listener
  U->>S: search
  S->>A: C-FIND study level
  A-->>S: matches
  S-->>U: studies, newest first
  U->>S: retrieve a study UID
  S->>A: C-MOVE to the profile's AE title
  A->>L: association and C-STORE per instance
  L->>L: admit the caller and store in the profile's archive
  L-->>A: success
  A-->>S: counts
  S-->>U: sent, failed, warning
```

### 18.5 Sectra launch and check

```mermaid
sequenceDiagram
  participant B as Browser
  participant S as Server
  participant V as Viewer or unseal route
  B->>B: open a blank tab inside the click
  B->>S: POST vendors/sectra/launch
  S->>S: choose the PACS user, encrypt and sign
  S-->>B: URL
  B->>V: the tab goes to the URL
  V->>V: verify the signature and age, then decrypt
```

### 18.6 Switching a room

```mermaid
sequenceDiagram
  participant B as Web UI
  participant S as Server
  participant H as Hub
  B->>B: show the new state at once
  B->>S: PUT home/philips/rooms/id
  S->>H: find the room and change its grouped light
  H-->>S: done
  S-->>B: 204
  B->>S: GET home/philips every 5 seconds
  S->>H: read the resources
  S-->>B: rooms as they are
```

### 18.7 Changing a note

```mermaid
sequenceDiagram
  participant U as User
  participant S as Server
  U->>S: check out
  S-->>U: note, revision, lock
  U->>U: type, kept in the tab
  U->>S: save with the revision
  S->>S: verify the check-out and the revision
  S-->>U: note with a new revision
  U->>S: check in
```

## 19. Known gaps

- No real Hue bridge, Caséta hub or Sectra system has been used to prove the integrations. For Caséta, which way a
  shade's 0-100 runs and how a fan's speed is read are as `pylutron-caseta` has them, and unconfirmed.
- Vendors are switched on, configured and paired on the command line only. There is no device discovery and no live
  update: pages poll.
- Signing out does not revoke an access token already issued.
- Challenges, one-time codes, Microsoft flows and the password lockout are in the server's memory: a restart drops
  them, and two server processes would not share them.
- Nothing is encrypted at rest.
- The local archive matches without date or time ranges, and nothing is transcoded lossily.
- A download in the web UI is held in the browser's memory, so very large studies are too much for it.
- Linux only: PAM, `flock` and `/proc` are used, and there are no macOS or Windows install scripts.
- `chromium/` is a skeleton and `docker/` holds nothing.
