# IamSuperCB implementation prompts

Generated from commit 87da1d5 on 2026-12-23.

A numbered sequence of build prompts. Followed in order from an empty repository, each one adds a piece that
depends only on the pieces before it, and together they plausibly produce the repository that
[ARCHITECTURE.md](ARCHITECTURE.md) describes. Each prompt is written to be given to a coding agent on its own:
it says what to build, the rules to keep, and ends with the **Deliverables** that show it is done.

## How to use these prompts

- Give one prompt at a time, in order, and run the checks it names before the next. A prompt may rely on the
  names and files created by earlier ones and by nothing later.
- Commit after each prompt (the repository's own flow is in Part H). Never commit a secret.
- The **standing rules** below apply to every prompt. Repeat them at the top of each session.

**Standing rules**

1. Python 3.12 or later, managed with `uv`; line length 100; `ruff check` and `ruff format --check` clean; type
   hints on every public function; one-line docstrings that say what, not how.
2. Nothing happens on import: no directory is created, no file read, no network or heavy library loaded until a
   command or function that needs it runs.
3. Every user-facing failure is a `CoreError` subclass. A command line prints one line to stderr and exits 1; a
   route answers a status code and a short `detail`.
4. Files that may hold secrets are written readable only by their owner (0600, folders 0700) and are replaced
   atomically.
5. A config document is the truth once it exists: the environment seeds it once, and an unknown key is an
   error. A message that names a bad setting names its field and never its value.
6. Nothing about a patient, no secret and no server path in a log line, an error, `overview` or a response to a
   client.
7. Every prompt ships tests. Tests use throwaway data folders and never touch the real one. Commands that only
   check (tests, lint, type checks, builds) may run; never run `uv sync`, `npm install` or `npm ci` as part of a
   check.

## Part A. Repository and tooling

### 1. The repository and four project skeletons

Create the repository: `LICENSE` (MIT), a `.gitignore` (virtual environments, caches, coverage, `dist/`,
`node_modules/`, `*.vsix`, `*.pem`, `.env`, `.env.*`, `docker/secrets/`, `docker/certs/`), a root `README.md`,
an `iamsupercb.code-workspace` file with the folders and recommended extensions, and four project folders at
version `0.0.0`:

- `python/`: a uv project named `iamsupercb`, built with hatchling, `requires-python >=3.12`, three packages under
  `src/` (`iamsupercb`, `solitude`, `multitude`), pytest with coverage and ruff configured, and a `README.md`.
- `react/`: Vite, React 19 and TypeScript, `engines.node >=22.18.0`, scripts `dev`, `build` (`tsc --noEmit &&
  vite build`), `typecheck` and `test` (`node --test`).
- `chromium/`: a Manifest V3 extension built with Vite and React, with a popup and no permissions.
- `workbench/`: a VS Code extension built with Vite, with `activationEvents` of
  `workspaceContains:iamsupercb.code-workspace`, `extensionKind` of `workspace`, and untrusted workspaces
  unsupported.

Also create `docker/` (a README only; its `secrets/` and `certs/` stay ignored), `.dotfiles/` (an
`install-ubuntu.sh` for Ubuntu and Debian with `--check` and `--no-project`, and a README) and `docs/`.

Deliverables: the four skeletons build and their tests pass with no tests yet; `uv run pytest` runs; `npm run
build` passes in each Node project; every folder has a README.

### 2. One version, kept in twelve places

All four projects share one version. Write `python/tests/test_versions.py`, which reads the version from
`python/pyproject.toml`, `python/uv.lock`, the `__version__` of each of the three packages, the `package.json`
and `package-lock.json` of `react/`, `chromium/` and `workbench/`, `chromium/public/manifest.json`, and the
Workbench's sidebar title (`Workbench (x.y.z)`), and fails with the per-file versions when any differ. Write
`.claude/scripts/bump-version.sh <patch|minor|major|x.y.z> [--dry-run] | --files`: it is the single list of
those files, writes every copy (`uv version` for Python, `npm version --no-git-tag-version --ignore-scripts`
for each Node project, `sed` for the three `__version__` values, the manifest and the sidebar title), prints the
new version, skips a file that does not exist, honours `BUMP_ROOT` to work in a copy, and never stages or tests.
`--dry-run` must not run npm. Add a test that `--files` is exactly the set of files the version test reads.

Deliverables: `bump-version.sh` with the three modes; the version test; a test that pins `--files`; all
sixteen version places agree after each of patch, minor, major and an explicit version in a throwaway copy.

### 3. Claude configuration, secrets scan and the commit skill

Add `.claude/CLAUDE.md` (never auto-commit; commit only when asked; keep notebook cells clean), the script
`.claude/scripts/scan-secrets.sh --cached | <from> <to>` (lists key file names `*.pem`, `*.key`, `.env*`, and
added lines that look like private keys, AWS or GitHub or Slack tokens, or `password = "..."` assignments; exit
1 on any hit; a hit is a flag, never proof), and the skill `.claude/skills/commit-funday-session/SKILL.md`: it
works only on the `funday` branch, refuses when the version test fails or a version file is partially staged,
runs the checks that match the staged paths (Python: `pytest`, `ruff check`, `ruff format --check`, `uv lock
--check`; each Node project: its tests, type check and build), runs the secrets scan, writes a commit message
grouped by concern, bumps the patch version with the script unless the version was changed by hand, commits
with `git commit -F`, and never pushes.

Deliverables: the two files and the script, `.claude/README.md` describing them, and a rehearsal of the skill in
a throwaway clone.

## Part B. The library core

### 4. Operating system, logging and errors

In `iamsupercb/`, write `osinfo.py` (`OSFamily` with `WINDOWS`, `MACOS`, `LINUX`, `OTHER`; a frozen `OSInfo`
with `family`, `version`, `distro`, `is_wsl2`, `username`; `CURRENT = detect()` at import; `is_wsl2` is true
only when the kernel release says `wsl2`; `process_username()` reads the account the process runs as from the
system and never from the environment), `log.py` (`configure_logging(level)` with the format `%(asctime)s
%(levelname)s %(name)s: %(message)s`, and `get_logger`) and `errors.py` with `CoreError` and its children:
`ConfigNotFoundError`, `ConfigInvalidError`, `ProfileError`, `PortUnavailableError` (also a `RuntimeError`),
`ServiceDiedError`, `NoteError` with `NoteNotFoundError`, `NoteExistsError`, `NoteConflictError`,
`NoteLockedError`, `NoteForbiddenError`, `NoteTooLargeError` and `NoteTypeError`.

Deliverables: the three modules and their tests (`test_osinfo.py`), with the platform faked in the tests.

### 5. Owner-only files and where data lives

Write `permissions.py`: `restrict_to_owner(path, is_dir=False)` (0600/0700 on Linux and macOS, a protected
owner-only access list through `pywin32` on Windows, a failure logged and never raised), `make_private_dirs`,
and `staged(path, content)`, a context manager that writes an owner-only temp file beside `path` (before the
content goes in), yields it for the caller to move into place, and removes it afterwards. Write `paths.py`:
`VENDOR = "iamsupercb"`, `DEFAULT_PROFILE = "default"`, the `CORE` sentinel, `use_app(name)` (validates the
name, creates the app's core folder and its `default` profile if missing, and changes nothing if it raises),
`app_name`, `base_dir` (`$XDG_DATA_HOME` or `~/.local/share` on Linux, `~/Library/Application Support` on macOS,
`%APPDATA%` on Windows; a relative environment value is ignored), `app_root`, `core_dirs`, `profile_dirs`,
`scope_dirs`, `config_dir`, `ephemeral_dir`, `check_name` (`[A-Za-z0-9_-]+`), `active_profile`, `use_profile`.
A folder made by hand with capitals, such as `Default`, counts as the default profile.

The layout is `<base>/iamsupercb/<app>/core/{config,ephemeral}` and
`<base>/iamsupercb/<app>/profiles/<profile>/{config,ephemeral}`.

Deliverables: both modules with tests (`test_permissions.py`, `test_paths.py`) that cover each platform's base
folder, a relative environment value, and a case-variant default profile.

### 6. Config documents

Write `config.py`: one JSON object per file `<name>.json` in a scope's `config/` folder, names lowercased and
restricted to `[a-z0-9_-]+`. `config_path`, `config_names`, `load_config` (not found, unreadable, not JSON and
not an object are distinct `Config*Error`s), `save_config` (atomic, through `staged`), `load_or_seed_config(name,
default_factory, logger, scope=...)` (the factory runs before anything is written; creation is a hard link, with a
fallback for a filesystem without them, so concurrent creators all return the first write), `RESERVED_NAMES =
{"fastapi_auth", "fastapi_keys"}` with `is_reserved`, and `redact_sensitive_values` (a key whose name, lowercased
and with `_` and `-` removed, contains `apikey`, `authorization`, `credential`, `passfile`, `passphrase`,
`passwd`, `password`, `private`, `secret` or `token` has its value replaced by `<redacted>`; a password inside
a URL and sensitive query parameters are scrubbed too).

Deliverables: `config.py` and `test_config.py`, including a concurrent-creation test and redaction cases.

### 7. Profiles

Write `profiles.py`: `profile_names`, `current_profile`, `resolve(name)` (the folder's real spelling, the default
always resolving), `set_profile`, `create_profile` (refuses `default` and an existing one), `clone_profile`
(config documents only, never working data; removes the half-made profile if anything fails), `delete_profile`
(refuses `default` and the active profile) and `reset_profile` (empties a profile and keeps its folder; refuses
the active one). Names are case-insensitive.

Deliverables: `profiles.py` and `test_profiles.py`.

### 8. Lifecycle and command-line helpers

Write `lifecycle.py`: `ensure_port_available(host, port)` (binds each resolved address once, with `SO_REUSEADDR`
on POSIX, and raises `PortUnavailableError`), `confirm_exit(label)` (asks `Stop <label>? [Y/n]`, anything but `n`
or `no` is yes, and an unreadable terminal is yes), `monitor_until_dead` and `monitor_until_dead_or_confirm_exit`
(raise `ServiceDiedError` with the handle's own error as the cause). Write `clikit.py`: `fail(message)` (stderr,
exit 1) and `cli_errors()` (turns a `CoreError` into `fail`).

Deliverables: both modules and `test_lifecycle.py`.

### 9. The shared command line and the two apps

Write `commands.py` with `register(app, name)`: a callback taking `--profile`/`-p` (env `IAMSUPERCB_PROFILE`,
default `default`) that configures logging, calls `paths.use_app(name)`, and, unless the subcommand is one of the
core commands (`status`, `serve`, `fastapi`, `core`, `notes`, `dicom`, `overview`), makes the profile active; a
missing profile is one line naming `<app> profile list`, except for the `profile` group itself, which continues
as `default`. Commands: `status`, `paths`, `overview` (imports `overview` lazily), `core config list|show|set`,
`config list|show|set` (the same three for the active profile; `set` takes exactly one of `--json` and
`--json-file`, requires an object, and refuses a reserved name in core) and `profile list|current|create|clone|
delete|reset` (`delete` and `reset` ask unless `--yes`, and say that notes and the DICOM archive go with them).
Mount heavy groups (`serve`, `fastapi`, `notes`, `dicom`) from their own modules as they exist. Write the two
apps as a few lines each: `register(app, "solitude")` and `register(app, "multitude")`, with `__main__.py`, and
the console scripts `solitude` and `multitude`.

Deliverables: `commands.py`, `solitude/cli.py`, `multitude/cli.py`, `test_commands.py`, and READMEs for the
library and for each app.

### 10. The overview

Write `overview.py`: `overview()` returns `{"app", "server", "dicom_scp", "core", "profiles"}`. `server` has
`host`, `port`, `tls_certfile` (made absolute) and `error: null`, or just an `error` string; `dicom_scp` has
`enabled`, `host`, `port`, `tls` (a boolean), `ae_titles` (a count) and `error`; `core` and each profile have
`config_dir`, `ephemeral_dir` and `documents` (`name` and `file`, reserved core documents hidden); a profile
folder with a name no command could use is skipped. It only reads, creates nothing, and never returns what is in
a document. Until the web server and DICOM exist, return the parts that do.

Deliverables: `overview.py`, `test_overview.py`, and the `overview` command printing it as JSON.

## Part C. The web server

### 11. Server settings, the app factory and `serve`

In `iamsupercb/fastapi/`, write `settings.py`: the core document `fastapi` as `FastapiSettings` (`host`
`127.0.0.1`; `port` 8000 for `solitude` and 8001 for `multitude`; `log_level`; `tls_certfile` and `tls_keyfile`,
both or neither; `spa_dist_dir`), seeded from `IAMSUPERCB_FASTAPI_<FIELD>`, plus `load_fastapi_settings`,
`peek_fastapi_settings` (creates nothing), `save_fastapi_settings`, `is_loopback` and `describe(exc)`. Write
`limits.py` (`LimitBody`: `413` for a declared or counted body over the cap), `app.py` (`create_app(settings,
auth)`: title and version, `LimitBody` at `MAX_IMAGE_BYTES + 1 MiB`, `TrustedHostMiddleware` only on a loopback
bind, `/docs` and `/redoc` on, `app.state.settings|scp|idp`, a lifespan that hosts the SCP, the `NoteError`
handler, the `/api` router and the SPA mounted last), `server.py` (a uvicorn `Server` that asks before stopping
on Ctrl+C), `api/core/health.py` (`GET /api/core/health` returning `status`, `version`, `app`), and `cli.py`
(`serve`, `fastapi settings`): `serve` checks the TLS files, warns on a non-loopback host without TLS and when no
sign-in method is usable, checks the port, runs the server and exits 3 if it never started. Stub the SCP host
and the sign-in until their prompts.

Deliverables: the modules, `tests/api/` with the first route tests, and the `serve` and `fastapi settings`
commands.

### 12. Tokens and the identity provider

Write `fastapi/auth/settings.py` (`AuthSettings` in the core document `fastapi_auth`: `jwt_secret_key` of at
least 32 characters, generated on first load and never supplied by the environment; `jwt_algorithm`; `issuer`;
`access_expire_minutes` 30; `refresh_expire_minutes` 10080; `challenge_ttl_seconds` 60; `login_max_attempts` 5;
`login_lockout_seconds` 60; the three method switches; the `msal_*` fields, with `msal_enabled` requiring the
client id, tenant id and secret), `stores.py` (`ExpiringStore`: bounded to 1000, thread-safe, values taken once),
`principal.py` (a frozen `Principal` with `subject`, `method`, `display`, `admitted_as`), `tokens.py`
(`TokenService`: `issue_pair`, `decode`, `refresh`; JWTs with `iss`, `sub`, `amr`, `display`, `via`, `type`, `jti`,
`iat`, `exp`; a refresh token works once; an injectable clock; `TokenError` never says why), `idp.py`
(`IdentityProvider`: the issuer is `<issuer>:<app>`, the lockout, the stores, `refresh` that checks the session
is still admitted, exchange codes of 60 seconds, `methods()`, `any_method_available()`) and `dependencies.py`
(`require_auth`: `401 "Sign in required."` with `WWW-Authenticate: Bearer`).

Deliverables: the modules and tests with a fake clock for expiry, single-use refresh and capacity.

### 13. The three sign-in methods and their routes

Write `auth/methods/os_user.py` (PAM on Linux and macOS, `LogonUser` on Windows, `LoginLockout`, `info`),
`ed25519.py` (`KeyRegistry` over the core `fastapi_keys` document read on every use, `generate_keypair`,
`canonical_challenge` with a fixed domain first line, `sign_challenge`, `start_challenge` that answers for any key
id, `verify_challenge` that uses the challenge up whatever the outcome), and `msal.py` (`ConfidentialClientApplication`
built lazily, `redirect_uri`, `start`, `complete` that checks the tenant and the allowed users, `MsalError` and
`MsalForbidden`). Routes under `/api/core/auth`: `GET /methods`, `POST /methods/os_user/token` (`503`, `429`,
`401`), `POST /methods/ed25519/challenge` and `/token`, `GET /methods/msal/login` and `/callback` (303
redirects to `/?auth_error=failed|forbidden` or `/?code=...`), `POST /tokens/exchange` and `/tokens/refresh`
(`401 "Your session has ended."`), `GET /principal`. A switched-off method answers `404`. Add the commands
`fastapi auth settings` and `fastapi auth keys generate|add|list|remove`.

Deliverables: the three methods, the routes, the commands, and tests that cover lockout, challenge reuse, a bad
signature, a removed key ending a session, a wrong tenant, and an exchange code used twice.

### 14. Read-only core and profile routes

Write `api/documents.py` (`list_documents`, `read_document`: redacted, `422` for a bad name, `404`, `422` for an
unreadable document), `api/core/{settings,osinfo,paths,config}.py` and `api/profiles/{scope,paths,config}.py`
(`profile_folder`: `422 "Invalid profile name."`, `404 "No such profile."`), mounting every route but health and
sign-in behind `require_auth`. `GET /api/core/settings` returns what the process loaded, redacted.

Deliverables: the routes and tests in `tests/api/` that prove each answers `401` without a session and never
returns a secret.

### 15. Serving the web UI

Write `fastapi/spa/__init__.py`: `default_dist_dir()` (the `react/dist` of this repository, found by looking for
`react/package.json`), `resolve_dist_dir`, `SPAStaticFiles` (a client-side route, with no suffix and not under
`api`, gets `index.html`; `index.html` gets `Cache-Control: no-cache` and `Content-Security-Policy: img-src
'self' blob: data:`; files under `assets/` get a year and `immutable`), and `mount_spa` (logs and serves the API
only when there is no build).

Deliverables: the module and tests with a fake `dist` folder.

## Part D. Notes

### 16. The notes store

In `iamsupercb/notes/`, write `safepath.py` (relative `/`-separated paths up to 1024 characters and parts up to
255 bytes, no hidden parts, no device names, no characters some filesystem cannot hold, `.md` and `.txt` notes,
five image types, nothing that leaves the location), `locations.py` (the core `notes` document with
`checkout_hours` and `external` folders, `Location`, `core_location`, `profile_location`, `external_location`
checked again on every use, `find_location`, `add_external` and removal; an external folder may not contain or
sit inside the iamsupercb data folder), `locks.py` (`Checkout`, `held`, a cross-process file lock with a Windows
branch, one record per checked-out note) and `store.py` (`User`, `local_user`, `Notes(location, user)` with
`list_notes`, `read`, `read_image`, `create`, `save(path, content, revision, visibility)`, `delete`,
`set_visibility`, `add_image`, `check_out`, `check_in(force=False)`; notes up to 1 MiB, images up to 10 MiB with
their first bytes matching their extension, at most 2000 listed; a SHA-256 revision for optimistic concurrency;
`multitude` keeps private and shared notes, with `notes_owners.json` recording creators).

Deliverables: the four modules and `test_notes.py`, covering conflicts, check-out expiry, ownership, traversal
attempts and the external-folder rules.

### 17. The notes command line and export

Write `notes/cli.py` (`list`, `show`, `write` from `--text` or `--file`, `edit` through `VISUAL` or `EDITOR` that
checks out, saves and checks in, `checkout`, `checkin`, `delete`, `visibility`, `image`, `export`, and `locations
list|add|remove`) and `notes/export.py` (`mermaid_blocks(text)` that finds the fenced code blocks tagged `mermaid`, and the installed
`mermaid-cli` drawing them to SVG or PNG with a 180 second timeout).

Deliverables: the two modules, `test_notes_cli.py` and `test_notes_export.py`, mounted as `notes` in
`commands.py`.

### 18. The notes routes

Write `fastapi/api/notes.py`: `note_routes(opened)` builds `GET /files`, `GET|POST|PUT|DELETE /note`, `POST
/visibility`, `/checkout`, `/checkin` and `GET|POST /image` for any location; `note_error` maps `NoteForbiddenError`
to 403, not found to 404, exists and conflict to 409, too large to 413, type to 415, locked to 423, and any other
`NoteError` to 422; an image is sent with `nosniff` and `private, no-store`. Mount it at
`/api/core/notes/{location}` (with `GET /api/core/notes` listing `core` and the external locations) and at
`/api/profiles/{profile}/notes`.

Deliverables: the routes and tests that prove each status, and that `solitude` has no visibility while
`multitude` does.

## Part E. DICOM

### 19. Foundations

In `iamsupercb/dicom/`, write `errors.py` (`DicomError` and `DicomStoreError`, `DicomNotFoundError`,
`DicomConflictError`, `InvalidQueryError` also a `ValueError`, `DicomServerError`), `status.py` (the DIMSE codes
and `status_code(status)`), `sop_classes.py` (query and retrieve SOP classes, `resolve_query_uid`, query level
defaults), `transfer_syntaxes.py` (`parse_transfer_syntax` by UID, name or keyword; `normalize_transfer_syntaxes`;
`resolve_transfer_syntaxes`; `MAX_REQUESTED_CONTEXTS = 128`) and `remote.py` (`validate_ae_title` of 1 to 16
printable ASCII characters with no backslash and no leading or trailing space, `AllowedCaller` from any host or an
IP or subnet, `Destination`). Add the `pydicom` and `pynetdicom` dependencies, imported only inside the functions
that need them.

Deliverables: the modules and tests; importing `iamsupercb` must still not import `pydicom`.

### 20. The archive

Write `dicom/repo/`: `protocol.py` (`DicomRepo`: `store`, `retrieve`, `find`, `exists`, `delete`),
`matching.py` (`*` and `?`, full match, alternatives, empty values and sequences ignored), `filesystem.py` and
`hierarchical.py` (atomic writes, UIDs of digits and dots only, an instance moves when resent under another
study), `index.py` (a SQLite cache of the disk that is brought up to date before each query, never the record,
rebuilt when corrupt), `factory.py` (`archive_dir`, `profile_archive_dir`, `open_repo` that honours the recorded
type in `.iamsupercb-repo.json`, `open_existing_repo`, `LazyArchive`, `transfer_between_profiles`) and
`transfer.py`. Write `archive_cli.py` and `filter_options.py` (`dicom archive copy|move` with the seven filters,
`--dry-run`, `--overwrite`, `--yes`, an empty filter refused, `copied= skipped= failed= removed=` output) and
`dicom/cli.py` mounting `syntaxes`, `render`, `archive`, `scp` and `scu` as they exist. Make `profile delete` and
`profile reset` say the archive goes too.

Deliverables: the package, `tests/dicom/` for it, and a README for `iamsupercb/dicom/`.

### 21. Conversion, rendering and TLS

Write `transcode.py` (`can_decode`, `can_encode`, `choose_syntax` preferring the instance's own syntax, then a
free little-endian relabel, then lossless compression, `transcode` in place with a `DicomError` that names the
syntax and the reason), `contexts.py` (`store_contexts` asking for one convertible context per SOP class and one
single-syntax context per file syntax, never more than 128; `accepted_syntaxes`), `render.py` (`render_frame`,
`render_png`: modality LUT, window, MONOCHROME1 inversion, a `DicomError` when it cannot draw), `tls.py`
(`build_server_context`, `build_client_context` with TLS 1.2 as the least, `warn_if_exposed`) and `netlog.py`
(keeps the network library's log to warnings). Add the `imaging` extra (numpy, Pillow and the JPEG, JPEG-LS and
JPEG 2000 codecs) and make the development group depend on it. Add `dicom syntaxes` and `dicom render`.

Deliverables: the modules, tests that run without the extra where they can and say so where they cannot.

### 22. The SCU

Write `dicom/scu/`: `settings.py` (`ScuSettings`, the profile's `dicom_scu` document, seeded from
`IAMSUPERCB_DICOM_SCU_<FIELD>`, extra keys refused, a key file needing its certificate), `association.py`
(`resolve_remote`, `open_association`, `operation_succeeded`, `tally_suboperations`), `echo.py`, `store.py` (one
association for every file, a bad file never stops the others, a dropped association is one error), `find.py`,
`get.py`, `move.py`, and `cli.py` (`dicom scu echo|store|find|get|move`; `--host`, `--port`, `--remote-ae-title`,
`--local-ae-title` for one run, the filters, `--query-model`, `--query-retrieve-level`, `--transfer-syntax`;
`find`, `get` and `move` exit 1 whenever the operation did not succeed and say why first; `echo` explains where
it went when nothing answers).

Deliverables: the package, tests against a local listener, and the SCU section of the DICOM README.

### 23. SCP settings and AE-title management

Write `dicom/scp/settings.py` (`ScpSettings`, `AeTitle`, the core document `dicom_scp`, `ensure_document` that
completes a document without changing a value, `load_scp_settings`, `validate_document`; defaults: `enabled`
false, host `127.0.0.1`, port 11112 for `solitude` and 11113 for `multitude`, timeout 30, PDU 16382, ten
associations, layout `hierarchical`, TLS client certificates required when a CA is set, one AE title named like
the app for the `default` profile) and `ae_titles.py` (`set_enabled`, `change_settings`, `put_ae_title`,
`remove_ae_title`, `add_callers`, `open_to_any_caller`, `remove_callers`, `add_destination`, `remove_destinations`:
each one read-check-write under a lock returning `(before, after)` and writing nothing if it raises; an AE title
with neither callers nor `allow_any_caller` refuses everyone).

Deliverables: both modules and tests, including a malformed and a misspelt document.

### 24. The SCP listener

Write `dicom/scp/server.py` (`ScpListener`, `Route`, `Rejection`, `ScpEvents`, `start_scp`: routing by called AE
title to the profile's archive, rejection codes `0x03`, `0x07` and `0x01` with the reason only in the log, TLS
with required client certificates, a warning when an association is accepted with no presentation context), the
handlers `echo.py`, `store.py` (`make_handle_store`: keeps the arriving syntax, `0xC210` for no SOP Instance UID,
a SOP class that is not the negotiated one, or a repo that fails), `find.py`, `get.py`, `move.py` (exact
identifiers only, only the destinations listed, TLS destinations always contacted with TLS), `retrieval.py`
(`names_what_to_retrieve`, `convert_for_peer`, `stream_local_retrievals`), and `service.py` (`ScpService` with
`start`, `refresh(force=False)`, `stop`, `status`; `ScpStatus` and `ScpAeTitleStatus`; the states `disabled`,
`running`, `failed`, `no_ae_titles`; restarts only for host, port, timeouts and TLS including renewed
certificate files; counts what each AE title received and the open connections whose terms have since changed;
the log lines for each event, none holding a patient or a path).

Deliverables: the listener and handlers, tests that run a real listener on a free port, and the SCP section of
the DICOM README.

### 25. Hosting the SCP and its command line

Write `fastapi/scp_host.py` (`host_scp(service)`: start on a worker thread, a `SIGUSR1` handler that forces a
refresh where the platform has one, a task refreshing every 3 seconds, stop on exit; a failure is logged and never
stops the server) and `dicom/scp/cli.py` plus `ae_cli.py` (`dicom scp serve|enable|disable|settings|settings set`,
`dicom scp ae list|add|remove`, `callers list|add|remove` with `--host` and `--allow-any`, `destinations
list|add|remove`; `serve` runs the listener in the foreground and asks on Ctrl+C). Wire `app.state.scp` and the
lifespan in `create_app`, and the `dicom_scp` part of `overview`.

Deliverables: the host and commands, a test that a document change reaches a running service within a refresh,
and the `SIGUSR1` path.

### 26. The SCP routes

Write `fastapi/api/core/dicom.py` under `/api/core/dicom`: `GET /scp` (status), `GET|PATCH /scp/settings`
(`{settings, restarts_listener}`, `422 "Nothing to change."`), the AE-title routes (`GET|POST /scp/ae-titles`,
`GET|PUT|DELETE /scp/ae-titles/{ae_title}`, `POST|DELETE .../callers`, `PUT .../allow-any-caller`,
`POST|DELETE .../destinations`) calling the same `ae_titles` functions as the command line, answering 404, 409 and
422 without naming a path, and logging who changed what. In `multitude` only a session whose method is `os_user`
may use them (`403`).

Deliverables: the routes and tests that cover each status, the `multitude` restriction, and that the status never
contains a server path.

## Part F. The web UI

### 27. The UI foundation

In `react/`, write `contract.json` and `contract.ts` (every endpoint the UI calls, built with `url("name")`),
`auth.ts` (the session in memory and `sessionStorage` under `iamsupercb.session`), `api.ts` (bearer token, one
refresh at a time on a `401`, retry once, end the session if it fails), `useApiResource.ts`, `Loadable.tsx`,
`ErrorBoundary.tsx`, `sync.ts` (pure: `missingEndpoints`, `contractStatus`, `assetFingerprint`, the drift and
stale checks), `createSyncStore.ts`, `useSyncStatus.ts`, `SyncBanner.tsx`, `SyncStatusLine.tsx`, `title.ts`,
`theme.ts` and `ThemeSwitch.tsx` (`dark` by default, `light` or `system` kept in `localStorage`), and the Vite
config that proxies `/api` and `/openapi.json` to port 8000, or 8001 in `--mode multitude`. Add the `dev:multitude`
script.

Deliverables: the files, `contract.test.ts`, `sync.test.ts`, `createSyncStore.test.ts`, `profile.test.ts`.

### 28. Sign-in and the core and profile pages

Write `pages/core/auth/Login.tsx` (reads `/api/core/auth/methods`, shows a password form for `os_user` and a
"Sign in with Microsoft" link for `msal`, exchanges `?code=` or shows `?auth_error=`), `App.tsx` (the session,
a Core group with Health, Settings, OS, Paths, Config, Notes and DICOM, and a Profile group with Paths, Config
and Notes for the profile chosen in `ProfilePicker`, remembered in `profile.ts`; sign-out clears drafts after
asking), and the pages `Health`, `Settings`, `OsInfo`, `Paths`, `Config`, `KeyValues.tsx` and `ConfigBrowser.tsx`.

Deliverables: the pages, `npm run build` passes, and the server serves the build at `/`.

### 29. Notes in the UI

Write `notes/NotesBrowser.tsx` (a collapsible outline from `outline.ts`), `NoteView.tsx`, `Preview.tsx`
(`react-markdown` and `remark-gfm`), `Mermaid.tsx` and `diagram.ts`, `RichEditor.tsx` and `rich.ts` (Milkdown Crepe
with `preserveSource` so a document the editor does not change keeps its exact text; measure round trips before
changing it), `RichBoundary.tsx`, `NoteImage.tsx`, `links.ts`, `urls.ts`, `state.ts` and `drafts.ts` (unsaved text
per user in `sessionStorage`), and the pages `core/Notes.tsx` and `profiles/Notes.tsx`. Check-out, save with the
revision, visibility and image upload call the note routes.

Deliverables: the components and `notes.test.ts`, `outline.test.ts`.

### 30. DICOM in the UI

Write `pages/core/Dicom.tsx` with `dicom/Listener.tsx` (status and on/off), `SettingsSection.tsx`, `AeTitles.tsx`,
`AeTitleCard.tsx`, `useAction.ts`, `state.ts` and `urls.ts`, showing the restart notice and the `403` that
`multitude` gives to anyone but the server's own account.

Deliverables: the page and `dicom.test.ts`.

## Part G. Workbench and Chromium

### 31. The Workbench core

In `workbench/src/core/`, write plain TypeScript with no `vscode` import: `overview.ts` (`APPS`, `parseOverview`,
`loadOverview` running `uv run --no-sync <app> overview` in `python/`, refusing politely when `.venv` is missing),
`server.ts` (`webUrl`, `docsUrl`, `opensInEditor`, a health probe that tells whose server answers and trusts only
the certificate the server's own `tls_certfile` names), `dicom.ts` (connect and hang up on the SCP port),
`processes.ts`, `terminal.ts` (the shell's activate command for `python/.venv`), `repo.ts` (the branch read from
`.git/HEAD`), `actions.ts`, `messages.ts`, `render.ts`, `icons.ts` (inline Codicons), `theme.ts` and
`visibility.ts`.

Deliverables: the modules and Node tests for each.

### 32. The Workbench extension

Write `src/extension.ts` and `src/vscode/{panel,tasks,processes,workbench,open,theme,visibility}.ts`: one webview
with the Solitude, Multitude, Dev and Settings tabs; server start, stop, restart, open and log; the SCP line;
config documents opened as files; checks per project and **Run all**; dev servers and watch builds; Setup (check the
installation, run `.dotfiles/install-ubuntu.sh` only after a dialog, package and install the extension); the
`iamsupercbWorkbench.visible` context key; stops what it started and nothing else, and when the window closes.

Deliverables: the extension, `npm run package` makes a `.vsix`, and the workbench README.

### 33. The Chromium popup

Write `chromium/src/popup/main.tsx` and `popup.html`, the manifest with an `action` popup and no permissions, a
test, a type check and a build to `chromium/dist`.

Deliverables: the extension loads unpacked in Chromium and shows its popup.

## Part H. Releases and documents

### 34. The three-branch release flow

Write the skills `squash-funday-to-evolution` and `squash-evolution-to-main`. The first, from `funday` with a
clean tree, squashes into `evolution` (created at `main` the first time), bumps the minor (or `X.0.0` when
`funday`'s major is greater), tags `v<version>` with the commit body as the tag message, and resets `funday` to
`evolution`, after copying `funday` to `funday-backup`; it requires the generated docs to be fresh. The second,
when `funday` equals `evolution`, squashes into `main` as the closing release (evolution's major, next minor),
resets both branches to `main`, starts the next major on `funday`, and asks whether to reset `python/`, `react/`,
`chromium/` and `workbench/` to the root commit's skeletons with recommended stable dependency versions, never
touching `.claude/`, `docs/`, `.dotfiles/` and `docker/`. Neither pushes. Update `hard-reset-git-repo` to stop on
an `evolution` branch, and write `docs/GENERATIONAL_SOFTWARE_ENGINEERING.md`.

Deliverables: the two skills, the updated README of `.claude/`, and rehearsals of both in a throwaway clone.

### 35. Generated documents

Write the skills `reverse-engineer-repo` (regenerates `docs/ARCHITECTURE.md` and `docs/IMPLEMENTATION_PROMPTS.md`
from source alone, never reading the old ones, each stamped `Generated from commit <hash> on <date>.`),
`review-repo` (a full-repo review into `docs/REPO_REVIEW.md`) and `save-session-memories`, and `docs/README.md`
explaining the stamp: `/squash-funday-to-evolution` refuses when anything other than `docs/**` and the version
files changed after the stamped commit.

Deliverables: the three skills, `docs/README.md`, and the first generated documents.
