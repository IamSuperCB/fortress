# Implementation prompts

Generated from commit 8461b69 on 2026-12-30.

Prompts that, followed in order from an empty repository, build what is there today. Each is one step that the earlier
ones make possible. Where a prompt names a section, the exact fields, limits and status codes are in
`ARCHITECTURE.md`.

Three rules hold in every step:

- Importing a module creates and reads nothing, and asking a command for help makes no file or folder.
- A message, a log line or an error response never holds a secret, a document's content or patient data.
- Each step ends with its tests passing and its README saying what now exists.

## 1. Repository skeleton

Start a GPL-3.0-only repository with a `uv` project in `python/` (Python 3.12 or newer, hatchling) holding the packages
`iamsupercb`, `solitude` and `multitude`, each with a `__version__`; a Vite, React and TypeScript web project in
`react/`; a VS Code extension project in `workbench/`; and a Manifest V3 extension in `chromium/` whose popup shows its
name and which asks for no permissions. Node projects need Node 22.18 and test with `node --test`. Keep one version
everywhere and test that the copies agree. Each project carries the licence, and a build that bundles others' code
writes their notices. Add a VS Code workspace file, and `.dotfiles/install-ubuntu.sh`, which checks git, curl, uv,
Python, Node and each project's dependencies and installs only what is missing, with `--check` and `--no-project`.

Deliverables:
- `python/` with `pyproject.toml`, lock file, three packages and tests for imports, versions and licences
- `react/`, `workbench/`, `chromium/` skeletons with `test`, `typecheck` and `build`
- `.dotfiles/install-ubuntu.sh`, `fortress.code-workspace`, `.gitignore`, `LICENSE`, READMEs

## 2. Release model and tooling

Set up three branches: `funday` for daily work (each commit bumps the patch), `evolution` for minor releases (one tagged
commit each) and `main` for closed generations. Write the scripts that hold the risky steps: one that knows every
version file and bumps them, one that says whether the generated documents are older than the code, one that squashes,
backs up, resets and checks the remote, stopping at the first failure, one that says what a history reset would destroy,
and one that flags likely secrets in a diff. Write the Claude Code instructions and skills that use them. Nothing
pushes. See ARCHITECTURE.md §15.

Deliverables:
- `.claude/CLAUDE.md`, `.claude/scripts/*.sh`, `.claude/skills/*/SKILL.md`, `.claude/README.md`
- `tests/test_release_scripts.py`, running the scripts and the installer's `--check` on made-up repositories

## 3. Core: errors, places and files

In `iamsupercb`, add the `CoreError` base and its children, command-line helpers that print text and JSON safely,
logging, the system and account, the data tree under `$XDG_DATA_HOME` or `~/.local/share` for each app's core and
profiles, owner-only folders and files with atomic staged writes, and a cross-process lock. See §3 of ARCHITECTURE.md.

Deliverables:
- `errors`, `clikit`, `log`, `osinfo`, `paths`, `permissions`, `locks` with tests, including a drive that ignores modes

## 4. Config documents and profiles

Add JSON documents per scope, read strictly (a JSON object, bounded depth) and written atomically; first-write-wins
seeding from environment variables; redaction of secrets by type, key name and inside strings; a registry of the
documents that have a Pydantic model, so writing one is validated and bad fields are named without their values; and
profiles (create, clone the settings only, delete, reset) whose names ignore case.

Deliverables:
- `config`, `documents`, `profiles` with tests

## 5. The two applications' command line

Give `solitude` and `multitude` the same Typer command tree from one `register(app, name)`: `--profile` (also
`IAMSUPERCB_PROFILE`), `status`, `paths`, `config`, `core config`, `profile`. Commands that concern the core work
without the profile; the rest refuse a missing one. Add port checking and a "Stop …? [Y/n]" shutdown that keeps serving
while it asks.

Deliverables:
- `commands`, `lifecycle`, both `cli` and `__main__` modules, command tests

## 6. Web server

Add a FastAPI server: the core `fastapi` settings (ARCHITECTURE.md §6.1), an app factory, `serve` with TLS checks and
warnings, the health and OS routes, safe error handlers, a request size limit, a host check on loopback, and the built
UI served with a strict Content Security Policy and cache rules.

Deliverables:
- `fastapi/settings`, `app`, `server`, `spa`, `limits`, `cli`, `api/core/{health,osinfo}` with tests and a live-server
  test

## 7. Sign-in

Add three ways of signing in that each give a principal: the server account's password through PAM with a lockout; an
Ed25519 challenge signed with a registered key; and Microsoft Entra ID with an allowed list. Issue short JWT access
tokens and single-use refresh tokens bound to one app and one sign-in, remember spent ones on disk, and add sign-out.
Add the owner rule: in `multitude` only the server's account signed in by password is the owner. Add the key commands.
See ARCHITECTURE.md §5.

Deliverables:
- `fastapi/auth/` (settings, idp, tokens, stores, dependencies, principal, methods), its routes and
  `fastapi auth` commands, with tests of every refusal

## 8. Reading settings and profiles over the web

Add routes for core settings, paths and config documents and for profiles' names, paths and config documents, redacted,
for the owner, with profile names checked.

Deliverables:
- `api/core/{settings,paths,config}`, `api/profiles/{__init__,scope,config,paths}` with tests

## 9. Web UI foundation

Build the UI: sign-in, a session kept in the tab with one refresh shared by waiting requests, every endpoint named in
`contract.json` and checked by a Python test, hash routing, a sidebar with a profile picker, light and dark themes, the
core and profile pages, and a banner when the server no longer offers an endpoint or serves a newer build.

Deliverables:
- `react/src/` (`auth`, `api`, `contract`, `route`, `sync`, `App`, pages) with `node --test` tests
- `tests/api/test_contract.py`

## 10. Notes library and commands

Add Markdown and text notes in the core, in each profile and in registered folders, with strict path rules, check-outs
that expire, saving against the revision read, private and shared notes in the multi-user app, pictures beside a note,
and drawing Mermaid blocks with `mmdc`. See ARCHITECTURE.md §7.

Deliverables:
- `notes/` (`safepath`, `locations`, `locks`, `store`, `export`, `cli`) with tests

## 11. Notes over the web and in the UI

Add the same note routes under the core and each profile, with a status for each refusal, and the notes pages: list,
preview that never turns HTML into elements or fetches other sites' pictures, Mermaid drawn as a picture in strict mode,
plain editor, check-outs, and unsaved text kept in the tab with a warning before it is lost.

Deliverables:
- `fastapi/api/notes`, `api/core/notes`, `api/profiles/notes` with tests
- `react/src/notes/`, the two Notes pages

## 12. Rich editor

Let a `.md` note be edited in a Rich editor built on Milkdown that keeps the exact text of what is not changed. Give it
a bar showing and changing the Markdown at the cursor, a language box for code blocks, block handles and a `/` menu,
and picture paste, drop and drag. Check it in a real browser, not only in jsdom.

Deliverables:
- `notes/{rich,RichEditor,FormatBar,format,outline,arrivals,clipboard,choice}` with tests

## 13. DICOM archive

Add the DICOM foundations (errors, AE titles, status codes, transfer syntaxes, silencing library logs) and one archive
per profile: two layouts recorded in a marker, atomic staged storing, a lock, a rebuildable SQLite index, wildcard
matching that refuses empty filters, and copying and moving between profiles. Add `dicom archive`.
See ARCHITECTURE.md §8.1.

Deliverables:
- `dicom/{errors,remote,status,transfer_syntaxes,netlog,filter_options}`, `dicom/repo/`, `dicom/archive_cli` with tests

## 14. Conversion and drawing

Add lossless conversion between little endian, RLE, JPEG-LS Lossless and JPEG 2000 Lossless that keeps pixel values and
the instance's UID and checks what it wrote, and drawing a frame as PNG with windowing, VOI and palette handling, behind
an `imaging` extra. Add `dicom syntaxes` and `dicom render`.

Deliverables:
- `dicom/{transcode,render,contexts,cli}` with tests

## 15. DICOM listener

Add the listener: its core document and AE titles (each serving one profile, refusing every caller until one is listed
or any is allowed), changes made under a lock, and a server answering C-ECHO, C-STORE, C-FIND, C-GET and C-MOVE with
permanent rejections, caps on waiting connections, a free-space limit and TLS. A service follows the document and
reopens the socket only when it must; the web server hosts it. Add `dicom scp`. See ARCHITECTURE.md §8.4 to §8.6.

Deliverables:
- `dicom/{receive,tls}`, `dicom/scp/`, `fastapi/scp_host`, tests over loopback

## 16. Calling other systems

Add `dicom scu` echo, store, find, get and move, with the profile's `dicom_scu` settings, TLS, clear reasons when an
association fails, one file's failure never stopping the others, and retrievals that must name what they want.

Deliverables:
- `dicom/scu/` and its commands with tests

## 17. Listener and archive over the web

Add the owner-only routes for the listener (status, settings without file paths, AE titles, callers, destinations) and
for browsing a profile's archive: studies searched by a posted body, series, instances, tags, images, downloads,
deletion and copy or move, sorted and paged on the server. Build the DICOM overview, SCP and Archives pages.
See ARCHITECTURE.md §8.9 and §8.10.

Deliverables:
- `dicom/repo/browse`, `fastapi/api/{dicom,core/dicom,profiles/dicom}` with tests
- `react/src/dicom/`, the three DICOM pages with tests

## 18. Vendors and Sectra

Add a vendor pattern: a registry of named integrations, a per-profile opt-in document, a connection document for each
with `settings` and `status` (C-ECHO), and routes that are `404` until the profile switches the vendor on. Sectra is the
first. See ARCHITECTURE.md §10.1 and §10.2.

Deliverables:
- `dicom/{connection,connection_cli}`, `vendors/`, `fastapi/api/profiles/vendors/`, the Sectra status page, tests

## 19. Sectra URL launch

Implement the shared-secret launch format of the Sectra .NET SDK exactly (HKDF keys, AES-256-GCM with the tag before the
ciphertext, HMAC over .NET ticks, nonce and data), with opening that verifies the signature before anything else and
names the step that failed. Add `launch` and `unseal`, the launch route with the rule for which PACS user a caller may
be, the one route without sign-in that opens a sealed query, and the Launch page. See ARCHITECTURE.md §10.3, §10.4 and
§10.6.

Deliverables:
- `vendors/sectra/launcher/`, routes and the Launch page, tests against fixed vectors and every failure stage

## 20. Testing a launcher

Add validation that runs every check of a pasted launch URL, reporting pass, fail or skipped for each, returning what
was sealed only when it is authentic and in time, over a posted route and a Validate page.

Deliverables:
- `launcher/validate`, `POST …/sectra/validate`, the Validate page, tests

## 21. Worklists and teaching files

Add `informatics`: per-user worklists and profile-wide teaching files with their limits and pick lists, checked so that
a launch could use every identifier, written atomically under a lock. Only a teaching file's author changes it. Add the
routes and pages, launching into a reused or new viewer tab when Sectra is on, and export of a case as Markdown, PDF or
JSON without its identifiers. See ARCHITECTURE.md §9.1.

Deliverables:
- `informatics/{_store,worklists,teaching}`, their routes, `react/src/informatics/`, the pages, tests

## 22. Finding and retrieving studies

Add the profile's `informatics` connection, a Study Root search of an archive and a C-MOVE of one study to this app's own
listener, refused at once with a reason when there is no AE title to receive it or the listener is not running. Add
`informatics find` and `retrieve`, the owner-only routes and the Find studies page. See ARCHITECTURE.md §9.2 to §9.5.

Deliverables:
- `informatics/{settings,query,cli}`, `…/informatics/{studies,__init__}`, the Find studies and Informatics pages, tests
  against a stand-in archive

## 23. Workbench

Add `overview`, a command that says as JSON where each app's server and listener are and which documents it holds,
writing nothing. Build the VS Code sidebar on it: start, stop and probe each server without ever signing in, run each
project's checks, dev servers and setup, copy the colour theme on request, and stop only what the window started. Show
it only when the repository is open. See ARCHITECTURE.md §12.

Deliverables:
- `iamsupercb/overview`, `workbench/src/{core,vscode,testing}`, tests, a packaged `.vsix`

## 24. Documentation

Write the README of every folder and subsystem for its readers, with the command and route tables checked against the
code, and generate `ARCHITECTURE.md` and this file from the source, stamped with the commit they describe.

Deliverables:
- READMEs, `docs/README.md`, `docs/ARCHITECTURE.md`, `docs/IMPLEMENTATION_PROMPTS.md`
