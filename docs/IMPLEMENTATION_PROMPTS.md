# fortress implementation prompts

Generated from commit b771e10 on 2026-12-29.

Each prompt is one build step, in dependency order. Run them one at a time from an empty repository and check a
step before starting the next. Exact field names, shapes and status codes are in `docs/ARCHITECTURE.md`; a
prompt names the section where they matter.

## 1. Repository skeleton

Create a monorepo called `fortress`, licensed `GPL-3.0-only`, with `python/`, `react/`, `chromium/`,
`workbench/`, `docker/` (a README only for now), `docs/`, `media/`, `.claude/` and `.dotfiles/`. `python/` is
one uv project, `iamsupercb` (Python 3.12 or later, hatchling), with three packages under `src/`:
`iamsupercb`, `solitude` and `multitude`; pytest with branch coverage (an unhandled thread exception is an
error) and ruff at 100 columns. The other three projects are TypeScript and Vite on Node 22.18 or later, tested
with `node --test`. `chromium/` is a Manifest V3 extension whose popup shows its name, built with React, asking
for no permissions. Every project carries the same version and a copy of the licence. One script holds the only
list of places the version lives and writes all of them; it never stages or commits. An installer for Ubuntu
and Debian installs what is missing, with a mode that only checks.

Deliverables:

- the folder layout, `README.md`, `LICENSE`, `.gitignore` (virtual environments, caches, builds, `.vsix`,
  `*.pem`, `.env*`, `docker/secrets`, `docker/certs`) and a multi-root `fortress.code-workspace`
- the uv project and the three Node projects, each building and testing when empty
- `.claude/scripts/bump-version.sh <patch|minor|major|x.y.z> [--dry-run] | --files`
- `.dotfiles/install-ubuntu.sh [--check] [--no-project]`
- tests that every copy of the version agrees, every project carries the licence and the packages import

## 2. Core library

Build the part both apps share. Errors the user may see are `CoreError` subclasses. Data lives under
`$XDG_DATA_HOME` (when absolute) or `~/.local/share`, in `iamsupercb/<app>/core` and `.../profiles/<name>`,
each with `config/` and `ephemeral/`; nothing is created by importing or asking for help. Files are owner-only
and replaced whole through a synced temporary file; say so when a filesystem can't keep them private and write
no settings there. Settings are JSON documents seeded once, with secrets redacted wherever shown, recognised by
field name and, for documents with a model, by type. Profiles ignore case; `default` always exists.
`docs/ARCHITECTURE.md` §3.5, §4 and §13.

Deliverables:

- `errors`, `log`, `osinfo`, `permissions`, `locks` (`fcntl.flock`), `paths`, `config`, `documents`, `profiles`
- create, clone (settings only), delete, reset and resolve a profile, under a lock
- tests that redirect `HOME` and `XDG_DATA_HOME` so the real data folder is never touched

## 3. Command line

Give `solitude` and `multitude` the same Typer command line through one `register(app, name)`. `-p/--profile`
(or `IAMSUPERCB_PROFILE`) picks the profile. A command that fails prints one line and exits 1. `profile delete`
and `reset` ask first and never act on the profile in use. `overview` prints the folders, document names and
listening addresses as one JSON object without writing any document (§14.2). Add port checks and a loop that
runs a service until `SIGTERM`, asking before stopping on Ctrl+C.

Deliverables:

- `commands`, `clikit`, `lifecycle`, `overview`; `python -m solitude` and `python -m multitude`
- `status`, `paths`, `overview`, `profile ...`, `config list|show|set`, `core config list|show|set` (refusing
  the reserved sign-in documents)

## 4. Web server

Add FastAPI and uvicorn. `serve` reads the core document `fastapi` (ports 8000 and 8001), checks TLS files and
the port, and runs. Cut query strings from the access log, switch telemetry off, never echo a malformed
request's content in a `422`, answer the server's own data faults with a fixed `500`, limit bodies to 11 MiB,
allow only local host names and serve `/docs` only when bound to loopback. Serve a single-page build at `/`
with the security headers and Content Security Policy of §3.4.

Deliverables:

- `fastapi/{app,server,settings,limits,cli}.py` and the `spa` package
- `serve`, `fastapi settings`, `GET /api/core/health`
- tests with a test client and with a live server

## 5. Sign-in and the first routes

Implement one identity provider per app with three methods: the password of the account the server runs as
(PAM, with lockout), Ed25519 keys (challenge and signature, with a domain line), and Microsoft Entra ID
(authorization code, bound to the browser by cookies and finished with a one-time code). Issue JWT access and
single-use refresh tokens; a reused refresh token ends its sign-in; record used ids on disk and fail closed.
Then expose what the app holds, read-only. In `multitude` only the server's own account is the owner; there,
settings, folders and documents are for the owner. §3 and §13.1.

Deliverables:

- `fastapi/auth/` with `fastapi_auth` and `fastapi_keys`, and `fastapi auth settings|keys ...`
- `/api/core/auth/...`, `core/{osinfo,settings,paths,config}`, `/api/profiles` and a profile's paths and config
- tests for each method, token reuse, lockout, and that every route is closed unless meant to be open

## 6. Notes library and commands

Keep Markdown and text notes as files in the core, in a profile, or in a folder the user registers (read-only
unless asked; never inside the data folder or around it). Refuse unsafe paths and links that leave the
location. A change needs a check-out that expires, and a save names the revision it started from. In a
multi-user app notes are private or shared, and only a shared note's creator may delete or hide it. Pictures
live beside their note and are checked by content. Export Mermaid diagrams with `mmdc`. §5.

Deliverables:

- `notes/{safepath,locations,locks,store,export,cli}.py` and the core document `notes`
- the `notes` commands of §9

## 7. Notes over the web

Expose one set of note routes for every location, with `403`, `404`, `409`, `413`, `415`, `422` and `423` as
in §8.2. Registered folders are the owner's. Only the command line can force a check-in.

Deliverables:

- the note routes under `/api/core/notes/{location}` and `/api/profiles/{profile}/notes`, pictures served with
  `nosniff` and `no-store`

## 8. DICOM archive

Give each profile an archive in one of two layouts, recorded in a marker file, with a SQLite index that is only
a cache of the files. Name files by validated UIDs, never write through a linked study folder, match queries as
the standard does without date ranges, and copy or move between profiles without losing what changed
meanwhile. Silence `pydicom` and `pynetdicom` logging. §6.1.

Deliverables:

- `dicom/{errors,status,sop_classes,transfer_syntaxes,netlog}.py` and `dicom/repo/`
- `dicom archive copy|move` with filters, `--dry-run`, `--overwrite` and `--yes`

## 9. Conversion and drawing

Convert between transfer syntaxes without losing a pixel value: uncompressed little endian and RLE always,
JPEG-LS and JPEG 2000 Lossless with an `imaging` extra (`numpy`, `pillow`, `pyjpegls`, `pylibjpeg` and its
plugins). Verify what was compressed; refuse rather than approximate. Draw a frame as a PNG, applying the
modality and VOI steps, palettes and colour. §6.2.

Deliverables:

- `dicom/{transcode,render}.py`, `dicom syntaxes` and `dicom render`

## 10. Asking other DICOM systems

Add C-ECHO, C-STORE, C-FIND, C-GET and C-MOVE as a client using the profile's `dicom_scu` document, with TLS.
`get` stores into the profile's archive byte for byte. `get` and `move` must name what they want exactly.
§6.3 and §6.5.

Deliverables:

- `dicom/{remote,tls,receive,contexts}.py`, `dicom/scu/`, and `dicom scu echo|store|find|get|move`

## 11. The DICOM listener

One port answers several called AE titles, each serving one profile's archive, configured in the core document
`dicom_scp`. It is off until enabled and refuses everyone until a caller is listed. Bound the waiting
connections, honour free disk space, and answer C-ECHO, C-STORE, C-FIND, C-GET and C-MOVE. A service follows
the document every 3 seconds, reopening the port only when it must; the web server hosts it, and a command runs
it alone. Changes are single locked operations shared by the command line and the web. §6.4.

Deliverables:

- `dicom/scp/` with settings, AE titles, handlers, server and service; `dicom scp ...`
- the listener hosted in the web server, and `/api/core/dicom/scp...` for the owner, answering no server path
- tests over real loopback associations, including TLS

## 12. Web UI: shell, sign-in and core pages

Build a single page with no router or state library. Every endpoint is named in `contract.json`, and a Python
test checks the server offers each. Keep the session in the tab's storage, renew it once on a `401`, and keep
the page in the address after `#`. Add the pages for health, settings, OS, paths, config and profiles, a
profile picker, a theme switch (dark by default), and a banner when the tab has fallen behind the server. §10.

Deliverables:

- `react/src/{contract.json,contract.ts,auth.ts,api.ts,route.ts,App.tsx}`, the sign-in page (password and
  Microsoft) and the core and profile pages, with `node --test` tests of the `.ts` logic
- `dev` and `dev:multitude` servers that proxy to ports 8000 and 8001

## 13. Web UI: notes

Add the notes pages: a folder tree, check-out and check-in, a plain editor with preview, and a Milkdown editor
for `.md` that does not rewrite what was not edited. Keep unsaved text in the tab's storage and line endings as
they were. Paste, drop and choose pictures, and let an upload finish into the note after its view has gone.
Show Mermaid diagrams as pictures under strict settings, render no raw HTML and fetch no remote pictures.

Deliverables:

- `react/src/notes/` and the two notes pages, with tests (including the editor, in `jsdom`)
- a check in a real browser: focus and event order differ from `jsdom`

## 14. Web UI: DICOM and the listener

Add a DICOM overview that leads to its sub-pages, and the SCP page: state, settings, and AE titles with their
callers and destinations, changing one thing at a time.

Deliverables:

- the `dicom` and `dicom/scp` pages and their tests

## 15. Browsing an archive

Let the owner look through a profile's archive: studies, series, instances, images and tags, each sorted and
paged by the server, with a search that keeps patient names out of addresses. Download files and zips, delete,
and copy or move to another profile, logging who and how many. §6.1, §8.1 and §14.1.

Deliverables:

- `dicom/repo/browse.py`, `/api/profiles/{profile}/dicom/archive/...`, and the Archives pages

## 16. Vendors and Sectra: library and commands

A vendor is a named integration with one DICOM system, switched on per profile in the document `vendors`. Each
vendor has a settings document and a C-ECHO check. Sectra adds Uniview launch URLs sealed exactly as §7.1
describes (compatible with the Sectra .NET shared-secret reference), private study lists, and teaching files
shared by the profile and changed by their authors, written whole and owner-only. §7 and §13.1.

Deliverables:

- `vendors/{base,registry,common_cli,cli}.py` and `vendors/sectra/` with `launcher/`, `worklists`, `teaching`
- `vendors sectra settings|status|launch|unseal`
- tests of the wire format with fixed nonces and times, and of every store limit

## 17. Vendors over the web

Serve the vendor routes only to a profile that has the vendor on. Every signed-in user may launch, but anyone
who is not the owner only as their own PACS user, taken from their sign-in and never from an editable name.
Add one anonymous route that opens a sealed query, reads only, and answers the same `404` for a missing profile
and a vendor that is off. §3, §7 and §8.

Deliverables:

- `/api/profiles/{profile}/vendors/...` including `sectra/{settings,status,launch,worklists,teaching,unseal}`

## 18. Web UI: vendors

Show a Vendors section when the chosen profile has one. For Sectra: status, Launch, Study list and Teaching
files. Never store or put in the address what is typed there. Open launches in a tab created in the click, with
an option to reuse it. Export a case as Markdown, PDF (loaded only when asked) or JSON, never with its
identifiers. §10 and §14.3.

Deliverables:

- `react/src/vendors/` and `pages/vendors/sectra/`, `pdfmake`, their contract entries and tests

## 19. Finding and retrieving Sectra studies

Search Sectra with C-FIND and retrieve one study with C-MOVE to an AE title of this server that serves the
profile. Refuse what Sectra can't be asked before calling it, explain its status codes, cap the results, and
refuse a retrieval up front when the listener is off. Over the web this is the owner's only. §7.2.

Deliverables:

- `vendors/sectra/query.py`, `vendors sectra find|retrieve`, `POST .../sectra/studies/{search,retrieve}`
- the Find studies page, with results kept in memory until sign-out
- tests in which this app's own listener stands in for Sectra

## 20. Workbench

Build a VS Code extension that shows a sidebar in a trusted window with `fortress.code-workspace` open: start
and stop each app's server, open its UI and log, show its documents and folders, run each project's checks and
dev servers, and set up or package. Keep the logic in plain TypeScript tested with Node, and the editor layer
thin. Never sign in, never install without a dialog, and stop only what it started. §12.

Deliverables:

- `workbench/src/{core,vscode,testing}`, `npm run package` making a `.vsix`

## 21. Release workflow

Set up three branches: `funday` for work (each commit bumps the patch), `evolution` for minor releases
(tagged) and `main` for closed generations. Write Claude Code skills for planning, committing, releasing,
reverse-engineering the docs, reviewing, saving memories and resetting history, with the branch-changing steps
in scripts that stop at the first failure, a secret scan, and a check that the two generated documents are not
older than the code. Nothing commits unasked and nothing pushes. §17.

Deliverables:

- `.claude/CLAUDE.md`, `.claude/skills/*`, `.claude/scripts/{release,docs-stale,scan-secrets,reset-check}.sh`
- tests that run the scripts on made-up repositories

## 22. Documentation

Give every project and Python package a short README for its reader: what it is, how to run it, its settings
and its limits. Keep `docs/` for the documents that guide the next generation, with a README that says which is
which.

Deliverables:

- the READMEs, `docs/README.md`, and `docs/ARCHITECTURE.md` and `docs/IMPLEMENTATION_PROMPTS.md` regenerated
  from the finished source
