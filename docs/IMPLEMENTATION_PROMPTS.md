# Implementation prompts

Generated from commit 934b277 on 2026-12-26.

Followed in order from an empty repository, these prompts build what is here today. Each is one step that leaves the
tests passing. [`ARCHITECTURE.md`](ARCHITECTURE.md) describes the result.

These rules hold in every step:

- Tests and trial runs use a temporary `XDG_DATA_HOME`. Running any app command creates folders.
- A secret is never printed, logged or returned. A network answer never holds a server path. A DICOM message or log
  line never holds patient data.
- Importing a library module creates and reads nothing, and the apps load the DICOM and web libraries only when a
  command needs them.
- Every folder that is added gets a README, and every behaviour a test.

## 1. Repository and four skeletons

Make a monorepo under `GPL-3.0-only` with a README, `.gitignore` (environments, caches, build output, `*.pem`,
`.env*`, `docker/secrets/`, `docker/certs/`), a `fortress.code-workspace` with one folder per top-level directory, and
an empty `docker/` with a README. Add four projects at version `0.0.0`: `python/` (one uv project `iamsupercb` with
the packages `iamsupercb`, `solitude` and `multitude` under `src/`, Python 3.12+, hatchling, pytest with coverage,
ruff at 100 columns), and `react/`, `chromium/` and `workbench/` (Vite, TypeScript, `node --test`). Give each project
a copy of the licence, and test that the copies and the version numbers agree.

Deliverables:

- `LICENSE`, `README.md`, `.gitignore`, `fortress.code-workspace`, `docker/README.md`
- `python/`, `react/`, `chromium/`, `workbench/` with manifests, lock files and one smoke test each
- `python/tests/test_versions.py`, `test_licenses.py`, `test_packages.py`

## 2. Versioning and committing

Write `bump-version.sh`: the one list of the files that hold the version, with `<patch|minor|major|x.y.z>`,
`--dry-run` and `--files`. Write `scan-secrets.sh`, which takes `--cached` or two commits and exits 1 when a diff adds
key files, private keys, tokens or password assignments. Add a skill that commits staged work on the `funday` branch
only, after checking that versions agree and the tests for the changed folders pass, bumps the patch, and never
pushes. Add project instructions: never commit unless asked.

Deliverables:

- `.claude/scripts/bump-version.sh`, `scan-secrets.sh`
- `.claude/skills/commit-funday-session/SKILL.md`, `.claude/CLAUDE.md`, `.claude/README.md`

## 3. Installer

Write an installer for Ubuntu and Debian that sets up git, curl, uv, Python 3.12+, Node 22.18+ and each project's
dependencies from its lock file, with `--check` (change nothing) and `--no-project`.

Deliverables:

- `.dotfiles/install-ubuntu.sh`, `.dotfiles/README.md`

## 4. Errors, logging and safe files

In `iamsupercb`, add a `CoreError` hierarchy, `configure_logging` (only this library's logger takes the level),
`osinfo.current()`, helpers for commands (`fail`, `echo_json`, `cli_errors`), a cross-process file lock, and file
permissions: folders 0700, files 0600, a `staged` context that writes a private temporary file beside the target and
refuses when the filesystem can't keep it private.

Deliverables:

- `errors.py`, `log.py`, `osinfo.py`, `clikit.py`, `locks.py`, `permissions.py`, and their tests

## 5. Data folders and documents

Add `paths`: the data folder is `$XDG_DATA_HOME` (if absolute) or `~/.local/share`, then `iamsupercb/<app>`, with a
`core/` scope and `profiles/<name>/`, each with `config/` and `ephemeral/`; `multitude` is the multi-user app. Add
`config`: lowercase JSON documents, strict loading that never echoes content, atomic saving, first-write-wins seeding,
and redaction by field name, by secret type and in URLs. Add `documents`: a registry of the documents that have a
Pydantic model, seeding from environment variables with a prefix, and checking and showing a document. Refusals name
the bad fields, never their values.

Deliverables:

- `paths.py`, `config.py`, `documents.py`, and their tests

## 6. Profiles

Add create, clone (settings documents only), delete and reset. `default` always exists and can't be deleted, the
profile in use can't be deleted or reset, and a linked folder is refused. Names ignore case.

Deliverables:

- `profiles.py` and its tests

## 7. Running and stopping

Add `ensure_port_available`, a `Stop X? [Y/n]` question, `run_until_stopped` for a command that serves until Ctrl+C
or `SIGTERM`, and `monitor_until_dead` with a variant that can be asked to stop.

Deliverables:

- `lifecycle.py` and its tests

## 8. The command line and the two apps

Add `commands.register(app, name)`, with `--profile` (`-p`, `IAMSUPERCB_PROFILE`) and the commands `status`, `paths`,
`core config`, `config` and `profile`. `config set` takes exactly one of `--json` and `--json-file`, checks a
registered document against its model, and refuses the documents only their own commands may write. Make `solitude`
and `multitude` call it.

Deliverables:

- `commands.py`, `solitude/`, `multitude/`, their READMEs, `test_commands.py`

## 9. Web server

Add `FastapiSettings` (host `127.0.0.1`, port 8000 for solitude and 8001 for multitude, log level, TLS files given
together, the UI's folder), seeded from `IAMSUPERCB_FASTAPI_*`. Build the app with a body limit of 11 MiB, trusted
`Host` names on loopback, no telemetry, `/docs` on loopback only, a `422` that never repeats what was sent, and a
`500` with no detail. Add `serve` (checks the port and TLS files, warns about clear text, asks before stopping, cuts
query strings from the access log), `fastapi settings`, and `GET /api/core/health`.

Deliverables:

- `fastapi/app.py`, `server.py`, `settings.py`, `limits.py`, `cli.py`, `api/core/health.py`, and tests

## 10. Tokens and password sign-in

Add `AuthSettings` (document `fastapi_auth`, a generated signing secret never taken from the environment). Issue a
30-minute access token and a 7-day single-use refresh token as JWTs whose issuer includes the app. Keep spent ids on
disk. Before a refresh, check the holder is still admitted. Check the password of the server's own account with PAM
on Linux, counting attempts and locking out before checking. Add the routes for the list of methods, the password,
the principal, refresh and logout, and the guards `require_auth`, `require_method` (a method that is off answers
`404`) and `no_store`.

Deliverables:

- `fastapi/auth/` (settings, stores, tokens, principal, idp, dependencies, methods/os_user), its routes and tests

## 11. Key sign-in

Keep Ed25519 public keys in the document `fastapi_keys`. A client asks for a challenge (given for any key id, used
once, 60 seconds), signs the issuer, key id and nonce, and gets tokens. Add the commands to generate, add, list and
remove keys.

Deliverables:

- `fastapi/auth/methods/ed25519.py`, its routes, `fastapi auth keys`, and tests

## 12. Microsoft sign-in

Add the Entra ID authorization-code flow, off by default, with an allowed list that admits nobody when empty. Tie the
flow to the browser with a cookie, check the directory id, cache no Microsoft token, and hand the page a 60-second
one-time code that only the same browser can exchange.

Deliverables:

- `fastapi/auth/methods/msal.py`, the `login`, `callback` and `exchange` routes, and tests

## 13. Read-only routes and the owner

Add routes for OS information, settings (redacted), paths, config documents of the core and of each profile, and the
list of profiles. Add `require_owner`: in `multitude`, only the server's own account signed in with its password may
read settings, paths and documents.

Deliverables:

- `fastapi/api/core/`, `fastapi/api/profiles/`, `fastapi/api/documents.py`, `test_read_routes.py`

## 14. Serving the web UI

Serve a built single-page app at `/` with a Content Security Policy that allows only its own scripts, long caching
for `assets/` only, and the page for unknown addresses outside `api`, `docs` and `redoc`.

Deliverables:

- `fastapi/spa/`, `test_spa.py`

## 15. Note paths, places and check-outs

Add strict relative paths for `.md` and `.txt` notes and their `.assets/` pictures, resolving links so nothing
leaves its location; the three kinds of location (core, profile, registered external folder, which may not overlap
the data folder); and check-out records that expire.

Deliverables:

- `notes/safepath.py`, `locations.py`, `locks.py`, the `NotesSettings` model

## 16. The note store

Add list, read, create, save, delete, visibility, check-out, check-in and pictures for one user's view of a location.
Saving needs a check-out and the revision it started from. In `multitude`, notes are private per user or shared, and
only a shared note's creator may delete or unshare it. Limit notes to 1 MiB, pictures to 10 MiB and lists to 2000.

Deliverables:

- `notes/store.py` and `test_notes.py`

## 17. Notes on the command line

Add `notes` commands for every operation, forced check-in, editing in `VISUAL` or `EDITOR` through a temporary copy
kept if saving fails, registering folders, and export that draws `mermaid` blocks with `mmdc` or writes nothing.

Deliverables:

- `notes/cli.py`, `export.py`, `notes/README.md`, `test_notes_cli.py`, `test_notes_export.py`

## 18. Note routes

Serve the same routes for `/api/core/notes/{core|external:NAME}` and `/api/profiles/{profile}/notes`, with `403`,
`404`, `409`, `413`, `415`, `423` and `422` by kind of failure. External folders are for the owner only.

Deliverables:

- `fastapi/api/notes.py`, `api/core/notes.py`, `api/profiles/notes.py`, `test_note_routes.py`

## 19. DICOM foundations

Add errors that carry no patient data or path, silencing of the DICOM libraries' logging, status codes, SOP classes,
transfer syntaxes, the models of peers (allowed caller, destination) and TLS contexts (1.2 or later).

Deliverables:

- `dicom/errors.py`, `netlog.py`, `status.py`, `sop_classes.py`, `transfer_syntaxes.py`, `remote.py`, `tls.py`, tests

## 20. The archive

Keep instances per profile in a `hierarchical` or `filesystem` layout recorded once, with safe UIDs, private files, a
SQLite query index that is rebuilt when damaged and never trusted over the files, C-FIND style matching, lazy
creation that can't bring back a deleted profile, and copy and move between profiles with a dry run. A move removes
only what the destination confirmed and nothing that changed meanwhile.

Deliverables:

- `dicom/repo/` and its tests

## 21. Conversion, rendering and the archive commands

Convert losslessly between explicit and implicit little endian, RLE and, with an `imaging` extra, JPEG-LS and JPEG
2000, verifying the decoded pixels. Choose presentation contexts (at most 128). Render a frame to PNG with a window.
Add `dicom syntaxes`, `dicom render` and `dicom archive copy|move` with query filters.

Deliverables:

- `dicom/transcode.py`, `contexts.py`, `render.py`, `filter_options.py`, `archive_cli.py`, `cli.py`, tests

## 22. Calling other systems

Add `ScuSettings` (profile document `dicom_scu`) and echo, store, find, get and move, with TLS. Get and move need
exact names. Add the code that keeps a received instance: check its UID and SOP class, keep the data set byte for
byte, and refuse when free space would run low.

Deliverables:

- `dicom/scu/`, `dicom/receive.py`, the `dicom scu` commands, `test_scu.py`

## 23. Listener settings

Add `ScpSettings` (core document `dicom_scp`): off by default, loopback, port 11112 or 11113, AE titles that each
serve one profile with allowed callers and C-MOVE destinations. Make every change under one cross-process lock. Add
`dicom scp enable|disable|settings|ae ...`, and refuse to delete a profile an AE title serves.

Deliverables:

- `dicom/scp/settings.py`, `ae_titles.py`, `ae_cli.py`, `cli.py`, tests

## 24. The listener

Answer echo, store, find, get and move for each AE title against its profile's archive. Admit by called and calling
AE title and address, shake hands for TLS on each connection's thread, send C-MOVE only to listed destinations, and
log sessions without patient data.

Deliverables:

- `dicom/scp/server.py`, `echo.py`, `store.py`, `find.py`, `get.py`, `move.py`, `retrieval.py`, `test_scp.py`

## 25. Running the listener

Add a service that follows the document (open a new socket only when host, port, timeout, client certificates or TLS
files change; stop when disabled or unreadable) and reports its state and counts. Run it for the web server's
lifetime, looking every 3 seconds, and alone with `dicom scp serve`.

Deliverables:

- `dicom/scp/service.py`, `fastapi/scp_host.py`, `test_scp_service.py`, `dicom/README.md`

## 26. Listener routes

Under `/api/core/dicom`, owner only, give status, settings (`PATCH` says whether the port reopens) and AE titles with
their callers and destinations. Apply each change at once and log who made it. Return no TLS path, only whether each
is set.

Deliverables:

- `fastapi/api/core/dicom.py`, `test_dicom_routes.py`

## 27. Overview

Add `overview`, a command that prints as JSON where the app listens, its DICOM listener, folders, document names and
profiles, without creating anything.

Deliverables:

- `overview.py`, the `overview` command, `test_overview.py`

## 28. Web UI shell

Build the single-page app: every endpoint listed in `contract.json` and checked against the server from Python, a
session kept per tab with one shared renewal, sign-in by password and Microsoft, hash routes, a profile picker, a
theme switch, the read-only pages, and a once-a-minute check for a server that has changed.

Deliverables:

- `react/src/` (App, auth, api, contract, sync, routing, pages for health, settings, OS, paths and config),
  `react/README.md`, `python/tests/api/test_contract.py`

## 29. Notes in the browser

Add the note browser with check-out, a plain editor that keeps line endings, drafts that survive a reload, a preview
with no raw HTML or remote pictures and Mermaid in strict mode, picture upload, and links that arrive after the
editor has moved on.

Deliverables:

- `react/src/notes/`, the core and profile Notes pages, and tests

## 30. Rich editor

Add an optional editor for `.md` notes assembled from Milkdown Crepe's parts, loaded only when chosen, that leaves
text the user did not edit as it was. Round-trip tests come first.

Deliverables:

- `notes/RichEditor.tsx`, `rich.ts`, `outline.ts`, `RichBoundary.tsx`, the editor choice, `rich.test.ts`

## 31. DICOM in the browser

Add a page with the listener's status, its settings and its AE titles, callers and destinations.

Deliverables:

- `react/src/dicom/`, `pages/core/Dicom.tsx`, tests

## 32. Workbench core

Write, without importing `vscode`, the logic of a sidebar with the tabs Solitude, Multitude, Dev and Settings:
reading `overview`, probing health (pinning the server's certificate) and the DICOM port, starting and stopping
process groups it owns, the list of checks and watchers, the workspace theme copy, the HTML with a nonce policy and
escaping, and an allow-list for messages.

Deliverables:

- `workbench/src/core/` and its tests

## 33. Workbench in VS Code

Connect the core to VS Code: activate only in a trusted window with `fortress.code-workspace`, one webview view,
checks as tasks, confirmation before installing, the login shell's `PATH`, stopping everything it started when
closed, and `npm run package` for a `.vsix`.

Deliverables:

- `workbench/src/extension.ts`, `vscode/`, `testing/`, `package.json` contributions, `media/`, `README.md`

## 34. Browser extension

Make `chromium/` a Manifest V3 extension with a popup showing its name and no permissions.

Deliverables:

- `chromium/public/manifest.json`, `popup.html`, `src/popup/`, `manifest.test.ts`, `README.md`

## 35. Releases, documents and review

Add the skills that release `funday` to `evolution` (one tagged commit per minor version) and close a generation from
`evolution` to `main`, with the branch changes in a script that stops at the first failure and backs up first, and a
check that the generated docs are not older than the code. Add skills that regenerate these two documents from source
alone, review the repository into a findings file, save session memories and reset history. Nothing pushes.

Deliverables:

- `.claude/scripts/release.sh`, `docs-stale.sh`, `test_release_scripts.py`
- `.claude/skills/` squash-funday-to-evolution, squash-evolution-to-main, reverse-engineer-repo, review-repo,
  save-session-memories, hard-reset-git-repo
