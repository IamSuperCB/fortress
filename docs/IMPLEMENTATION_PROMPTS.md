# Implementation prompts

Generated from commit 3426f77 on 2026-12-31.

Run these in order in an empty repository. Each one assumes those before it, and ends with its tests passing and a
README beside the code it adds. Exact field names, shapes and statuses are in `docs/ARCHITECTURE.md`, cited by
section.

## 1. Repository rules and installer

Set up a monorepo licensed `GPL-3.0-only`. Add the licence text, a `.gitignore` for environments, caches, build
output, keys (`*.pem`, `.env*`) and `docker/secrets`, `docker/certs`, a VS Code multi-root workspace file
`fortress.code-workspace`, and project instructions for Claude Code that forbid commits nobody asked for. Write an
Ubuntu installer that adds only what is missing (git, curl, uv, Python 3.12+, Node 22.18+) and then installs the
projects from their lock files, with `--check` and `--no-project` (ARCHITECTURE.md section 12).

Deliverables:
- `LICENSE`, `README.md`, `.gitignore`, `fortress.code-workspace`, `.claude/CLAUDE.md`
- `.dotfiles/install-ubuntu.sh` and its README
- `docker/README.md` saying there is nothing there yet

## 2. Project skeletons with one version

Create four projects that share one version number: a `uv` Python package in `python/` with packages `iamsupercb`,
`solitude` and `multitude` and console scripts for the two apps; a Vite, React 19 and TypeScript app in `react/`; a
VS Code extension in `workbench/`; and a Manifest V3 extension in `chromium/` whose popup shows its name and which
asks for no permissions. Each has tests (`pytest` with branch coverage and `ruff`; `node --test`) and its own copy
of the licence. Add tests that every copy of the version and of the licence agrees.

Deliverables:
- `python/pyproject.toml`, `uv.lock`, the three packages with `__version__`
- `react/`, `workbench/`, `chromium/` with package and lock files
- `tests/test_versions.py`, `tests/test_licenses.py`, `tests/test_packages.py`

## 3. Release workflow

Work happens on `funday`, one commit per piece of work, each bumping the patch; `evolution` takes one tagged commit
per minor release; `main` one per generation. Write the Claude Code skills that do each step, and the scripts they
rely on, with tests run against throwaway repositories. Nothing commits, pushes or rewrites history unless asked,
and every guard stops without changing anything. A release is refused when `docs/ARCHITECTURE.md` or
`docs/IMPLEMENTATION_PROMPTS.md` is older than the code, judged by the `Generated from commit` line in each.

Deliverables:
- Skills: `commit-funday-session`, `squash-funday-to-evolution`, `squash-evolution-to-main`, `plan-generation`,
  `reverse-engineer-repo`, `review-repo`, `save-session-memories`, `hard-reset-git-repo`
- Scripts: `bump-version.sh`, `docs-stale.sh`, `release.sh`, `reset-check.sh`, `scan-secrets.sh`
- `.claude/README.md`, `tests/test_release_scripts.py`

## 4. Library foundations

In `iamsupercb`, write what everything else stands on: the error base class, logging, what the computer is, private
files and folders, inter-process locks, and where an app's data lives under `$XDG_DATA_HOME`, split into "core"
and profiles (ARCHITECTURE.md sections 2.1 and 2.4). Importing anything must create and read nothing. Tests never
touch the real data folder.

Deliverables:
- `errors`, `log`, `osinfo`, `permissions`, `locks`, `paths`
- Tests, with a fixture that points the data folder at a temporary one

## 5. Config documents

Add JSON settings documents per app and per profile: validated names, atomic owner-only writes, first-write-wins
seeding that also works without hard links, errors that never quote content, and redaction of secrets for display
(ARCHITECTURE.md section 2.3).

Deliverables:
- `config` with load, save, list, seed and redact
- Tests for concurrent seeding, damaged documents and redaction

## 6. Profiles and the command line

Add profiles (create, clone, delete, reset, with their refusals) and the command line both apps share: `typer`,
`--profile`/`-p` and `IAMSUPERCB_PROFILE`, errors as one line on stderr, and the commands `status`, `paths`,
`overview`, `core config`, `config` and `profile`. Register the document models in one place, so that `config set`
validates and `config show` redacts (ARCHITECTURE.md sections 2.2, 2.6 and 16).

Deliverables:
- `profiles`, `clikit`, `commands`, `documents`, `overview`
- `solitude/cli.py` and `multitude/cli.py`, differing only in the name

## 7. Web server

Add the FastAPI app and its settings document: a health route, `serve` with TLS, a port check and a confirmed
`Ctrl+C`, body limits, error answers that echo no input, loopback-only docs and host checking, and serving a built
web UI with a strict Content-Security-Policy (ARCHITECTURE.md sections 3 and 13.1).

Deliverables:
- `lifecycle`, `fastapi/app`, `settings`, `server`, `limits`, `errors`, `spa`
- `fastapi settings` and `serve` commands

## 8. Sign-in

Add three ways in, all ending in the same short access token and single-use refresh token: the server account's
password through PAM, an Ed25519 key signing a challenge, and Microsoft accounts on an allow list (off by
default). Sessions have a hard end, sign-out and a reused refresh token end them, and every refresh checks the
principal is still admitted. In `multitude` only the server's own account is the owner (ARCHITECTURE.md sections 4
and 13.2). Tests replace PAM and Microsoft.

Deliverables:
- `fastapi/auth/`: identity provider, the three methods, tokens, key registry, routes, dependencies
- `fastapi auth settings` and `fastapi auth keys` commands

## 9. Core and profile API

Expose settings (redacted), paths, config documents, the machine and the profile names over `/api`, with answers
that are not cached. Settings, paths and config documents are the owner's; the machine and the profile names are
for anyone signed in (ARCHITECTURE.md sections 3 and 15.1).

Deliverables:
- Routers for core and profiles, and the access rules, with tests for both apps

## 10. Web UI shell

Build the UI the server serves: hash routes, sign-in by each method, one shared token refresh, light, dark and
system themes, a profile picker, an error boundary per page, and pages for health, settings, the computer, paths
and config. Name every endpoint in `contract.json` and test from Python that the server has each; warn in the page
when the server no longer matches (ARCHITECTURE.md section 10).

Deliverables:
- `react/src` shell, pages and test helpers; `tests/api/test_contract.py`

## 11. Notes

Write notes as Markdown and text files in the core, per profile and in registered external folders: safe paths that
cannot leave the folder, size limits, pictures beside each note, check-out with expiry, revisions, private and
shared sets in `multitude`, and export of a note's Mermaid diagrams with `mmdc` (ARCHITECTURE.md sections 5, 13.3
and 14).

Deliverables:
- `notes/` and the `notes` commands, including `notes locations`

## 12. Notes API and editor

Give each notes location the same routes, and a page with a tree of notes, a preview, check-out, unsaved text kept
in the tab, pictures by paste or drop, and download as Markdown, PDF or JSON (ARCHITECTURE.md sections 10 and
15.2).

Deliverables:
- The notes router and the core and profile notes pages

## 13. Rich editor

Add a second way to edit a `.md` note, loaded only when chosen: Milkdown Crepe with a toolbar, block handles and a
choice of language for code blocks. It must save the Markdown it was given without rewriting what was not touched,
render no raw HTML and fetch no remote picture. Check focus, paste and drag in a real browser, not only jsdom.

Deliverables:
- The Rich editor and its plain/rich choice

## 14. DICOM archive

Store each profile's instances in one of two layouts, recorded once, with atomic writes, an SQLite index that can
be thrown away, wildcard queries, and copy or move between profiles (ARCHITECTURE.md sections 6.1 and 14).

Deliverables:
- `dicom/repo/`, `dicom/match`, `dicom/transfer`, and `dicom archive` commands

## 15. Transfer syntaxes, drawing and TLS

Convert an instance to what a peer accepts, never lossily and checked pixel for pixel; draw a frame as PNG; build
the TLS contexts. Compression and drawing go in an `imaging` extra (ARCHITECTURE.md section 6.4).

Deliverables:
- `dicom/transcode`, `dicom/render`, `dicom/tls`, `dicom render` and `dicom syntaxes`

## 16. DICOM client

Add C-ECHO, C-STORE, C-FIND, C-GET and C-MOVE with a settings document per profile (ARCHITECTURE.md sections 6.3
and 13.5).

Deliverables:
- `dicom/scu` and `dicom scu` commands, tested against a local listener

## 17. DICOM listener

Add one listener per app: AE titles that each serve a profile, callers admitted by title and address, caps that
stop idle connections crowding others out, a free-space floor, and a service the web server runs that follows the
settings while it is up, restarting only when it must (ARCHITECTURE.md sections 6.2 and 13.4).

Deliverables:
- `dicom/scp/`, `dicom scp` commands, the server's lifespan hook

## 18. Listener API and DICOM pages

Let the owner see the listener's state and change its settings, AE titles, callers and destinations over the API,
and add a DICOM section with an overview and an SCP page. TLS file paths never leave the server (ARCHITECTURE.md
section 15.3).

Deliverables:
- The core DICOM router and the DICOM overview and SCP pages

## 19. Workbench

Build the sidebar that runs both apps and the development commands: read each app through `overview`, check health
and the DICOM port, start and stop only its own processes, run tests and builds, and install the extension. Keep
everything that needs no editor in `core/`, and check every webview message against a list (ARCHITECTURE.md section
11).

Deliverables:
- `workbench/src` and `npm run package`

## 20. Browsing the archive

Add studies, series, instances, tags and frames to the archive, with search, sorting and paging on the server, zip
downloads, deletion and transfer between profiles, and an Archives page that drills down (ARCHITECTURE.md sections
6.1 and 15.3).

Deliverables:
- `dicom/repo/browse`, the profile archive router and the Archives page

## 21. Vendors, and Sectra

Introduce vendors a profile switches on, each with settings, a status check, commands, routes that are `404` when
off, and pages. Then Sectra: C-ECHO status, the sealed launch URL, opening and validating it, and whose PACS user
a caller may launch as (ARCHITECTURE.md sections 8, 8.1 and 13.6).

Deliverables:
- `vendors/base`, `vendors/registry`, `vendors/sectra/`, `vendors sectra` commands
- Sectra routes, and the launch and validate pages

## 22. Informatics

Add, per profile and independent of any vendor: a connection to an archive, study search and retrieval into this
server's own listener, a person's worklists, and shared teaching files. Launching them in a viewer goes through
Sectra's launch. Adopt worklists and teaching files left under `ephemeral/sectra/` (ARCHITECTURE.md sections 7,
13.6, 14 and 15.4).

Deliverables:
- `informatics/`, its commands, routers and pages

## 23. Shared profile settings, and Philips Hue

Put what profile settings share (seeding, peeking, saving with secrets) in one base class and move the existing
ones onto it. Then add the Hue bridge: pairing by its button, pinning its certificate, the CLIP v2 API with
retries and one request at a time (ARCHITECTURE.md sections 8.2 and 13.7). Test against a stand-in bridge.

Deliverables:
- `profile_settings`, `vendors/philips/hue/`, its commands and routes

## 24. Home Automation

Add a core section that describes a home the same way for any hub: rooms, lights and scenes, behind a `Hub`
protocol, with Hue as the first. Everyone signed in may see and switch; setting up stays on the command line
(ARCHITECTURE.md sections 9 and 15.5).

Deliverables:
- `home/`, the `home` commands and routes
- A Home Automation overview with every room's switch, and a Philips Hue rooms page

## 25. Lutron Caséta, with fans and shades

Add the Caséta hub as the second: pair with `pylutron-caseta` only, and speak LEAP over mutual TLS with your own
client afterwards. Extend the home model, API, command line and pages with fans and shades, keeping to the rules
for what a room's switch touches (ARCHITECTURE.md sections 8.3 and 9). Test against a stand-in hub.

Deliverables:
- `vendors/lutron/caseta/`, its commands and routes, and the Lutron Casetta page

## 26. Documentation

Read every README against the source and fill what is missing, then generate the two architecture documents with
`/reverse-engineer-repo`.

Deliverables:
- A current README for the repository, each project and each subsystem
- `docs/ARCHITECTURE.md`, `docs/IMPLEMENTATION_PROMPTS.md`
