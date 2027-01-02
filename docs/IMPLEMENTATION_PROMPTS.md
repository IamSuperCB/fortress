# Implementation prompts

Generated from commit bab023d on 2027-01-01.

Twenty-three build steps that, run in order from an empty repository, would produce what this one
holds. Each builds on those before it. `docs/ARCHITECTURE.md` is the reference for shapes: section
6 for every settings document and its file, section 8 for every route and answer.

Conventions for every step:

- Ship tests with the code, and run them before calling the step done.
- Tests never touch the real data folder (`XDG_DATA_HOME` points at a temporary one), never check a
  real password and never call a real system. Each outside system gets a loopback stand-in.
- Never install or upgrade a dependency without being asked. Run Python with `uv run --no-sync`.
- Each package has a README that says how to use it and what it refuses.
- Nothing secret or about a patient goes into a log line, an address or an error message.

## 1. Bootstrap the repository

Lay out a monorepo under GPL-3.0-only with a Python project, a React app, a Manifest V3 browser
extension, and folders for Docker, dotfiles, documents and Claude Code setup. The Python project is
`uv` managed, Python 3.12 or newer, with a library `iamsupercb` and two apps, `solitude` (one user)
and `multitude` (several), each with an entry point. Write an installer for Ubuntu and Debian that
checks before it installs.

Deliverables:
- `python/pyproject.toml`, `uv.lock`, `src/iamsupercb`, `src/solitude`, `src/multitude`, `tests/`
- `react/` and `chromium/` with Vite, React, TypeScript and `node --test`
- `.dotfiles/install-ubuntu.sh` with `--check` and `--no-project`
- `LICENSE` and a copy in each built package, with a test that they agree
- `fortress.code-workspace`, READMEs

## 2. Versions and releases

One version number, three branches: `funday` for work, `evolution` for releases, `main` for closed
generations. Write the scripts that change versions and branches, and skills that drive them. No
script pushes, and each stops at its first failure leaving the branches as they were.

Deliverables:
- `.claude/CLAUDE.md`: never auto-commit
- `.claude/scripts/`: `bump-version.sh`, `release.sh`, `docs-stale.sh`, `scan-secrets.sh`,
  `reset-check.sh`
- skills to commit a session, squash `funday` to `evolution`, close a generation, plan one,
  reverse-engineer the documents, review the repository, save memories and hard-reset git
- `tests/test_versions.py`, and tests that run the scripts on made-up repositories

## 3. Names, folders and safe writing

Write where data lives and how it is written. The base is `$XDG_DATA_HOME` if absolute, else
`~/.local/share`; each app has `core` and `profiles/<name>`, each with `config` and `ephemeral`.
Folders are `0700` and files `0600`, and a private write is refused where that cannot be had. Files
are replaced whole. Nothing is made until it is asked for, and one context asks without making.

Deliverables:
- `paths` (with `looking()`), `permissions` (`staged`, `create_private_file`, `make_private_dirs`),
  `locks`, `errors`, `log`, `osinfo`

## 4. Documents, secrets and profiles

Settings are JSON objects checked against Pydantic models that forbid unknown fields. A model's
document is created from its environment variables the first time and read from the file after.
Showing a document redacts secrets by type, by key name and inside text. Profiles are folders:
create, clone (documents only), delete, reset.

Deliverables:
- `config` (first writer wins, depth limit 100, reserved names), `documents`, `profile_settings`,
  `profiles`

## 5. The command line

Give both apps one command line with `--profile`/`-p` and `IAMSUPERCB_PROFILE`: status, paths,
config, core config, profile. One failure is one line on stderr and exit 1. Add the helpers that
check a port and ask before stopping on Ctrl+C.

Deliverables:
- `commands.register(app, name)`, `clikit`, `lifecycle`

## 6. The web server

A FastAPI app with `serve` and `fastapi settings`. On loopback it trusts only loopback host names
and serves `/docs`. Bodies are limited and refuse unknown fields, a `422` repeats nothing, the
access log drops query strings, telemetry is off, and a built web UI is served with a strict content
security policy.

Deliverables:
- `fastapi/{app,server,settings,limits,cli}`, `fastapi/spa`, `fastapi/api/body.py`
- `GET /api/core/health`

## 7. Signing in

Add three ways in, ending in one pair of JWTs: the server account's password through PAM, an
Ed25519 signature of a one-time challenge, and Microsoft Entra ID with an allowed list. Refresh
tokens work once, reuse ends the sign-in, and logout ends it. Limit password attempts by address and
in all. Keys are managed on the command line.

Deliverables:
- `fastapi/auth/` (settings, idp, tokens, stores, dependencies, methods)
- the routes under `/api/core/auth`, `fastapi auth keys`
- tests with a made-up PAM and a made-up Microsoft

## 8. Who may read what

Add the read routes, and the difference between the apps: in `multitude` only the server's own
account, signed in by password, is the owner. Add `overview`, which reports what an app holds as
JSON and creates nothing.

Deliverables:
- `require_owner`; routes for system information, settings, paths and documents, core and profile
- `overview` on both apps
- a test that lists the owner's routes and fails when a new route is in neither list

## 9. Notes

Markdown and text files in the core, a profile or a registered folder. Private and shared in
`multitude`. Check out before changing, save against the revision read, pictures beside the note,
and no path or link that leaves the location.

Deliverables:
- `notes/{store,locations,safepath,locks,export}` and its CLI group
- the note routes, which check the sign-in before reading a body

## 10. The web UI

A React app over the routes so far: sign-in of all three kinds, a sidebar of Core and Profile pages,
themes, and notes with a plain editor and a Rich one that keeps the text it does not change. List
every endpoint in one file and test it against the server. Keep tested logic in `.ts` files.

Deliverables:
- `react/src/` with `contract.json`, renewal of the session, the drift check and the notes pages
- `tests/api/test_contract.py`

## 11. The DICOM archive

An archive for each profile, by study and series or flat, with the layout recorded when first
opened. Find with DICOM matching, copy, move and delete between profiles, and an index that lists it
fast and can always be rebuilt.

Deliverables:
- `dicom/repo/`, `dicom archive copy|move` with filters, `--dry-run` and `--yes`

## 12. Conversion and drawing

Convert among the uncompressed and lossless transfer syntaxes, verifying that the pixels survive,
and draw a frame as PNG with a size limit. These libraries are an optional extra.

Deliverables:
- `dicom/transcode.py`, `dicom/render.py`, `dicom syntaxes`, `dicom render`

## 13. The DICOM client

C-ECHO, C-STORE, C-FIND, C-GET and C-MOVE with TLS 1.2 or newer, from a profile's `dicom_scu`
settings with command line overrides.

Deliverables:
- `dicom/scu/`, `dicom/connection.py`, `turns`

## 14. The DICOM listener

One listener for all of an app's AE titles, each serving a profile, admitting the callers listed and
nobody by default. Refuse deflated syntaxes, keep free disk space, bound the connections that ask
for nothing, and run it beside the web server, following the settings as they change.

Deliverables:
- `dicom/scp/` with the service, and `dicom scp serve|enable|disable|settings|ae`
- network tests over loopback for each operation and each refusal

## 15. The listener in the web

Owner routes for its status, settings and AE titles, never showing certificate paths, and a DICOM
page with an SCP sub-page.

Deliverables:
- `/api/core/dicom/scp...` and `react/src/dicom/scp/`

## 16. The archive in the web

Owner routes and an Archives page over a profile's archive: studies, series, instances, tags and the
picture; sorting and paging on the server; searches posted so no name is in an address; streamed
downloads; delete, copy and move. No answer holds a server path.

Deliverables:
- `/api/profiles/{profile}/dicom/archive...` and `react/src/dicom/archives/`

## 17. Vendors, and Sectra launches

A vendor is switched on for a profile in `vendors`; its routes do not exist otherwise. Add Sectra: a
connection with C-ECHO, and sealed Uniview URL launches with open and validate. Match the sealing
scheme in section 12 byte for byte.

Deliverables:
- `vendors/{base,registry,cli}`, `vendors/sectra/` with `launcher/`
- tests of the seal against fixed values, and of every failing stage

## 18. Sectra in the web

Status, launch and validate routes, and the one open route that unseals. Who may launch as which
PACS user comes only from what the owner or Microsoft vouches for. Add the pages.

Deliverables:
- `/api/profiles/{profile}/vendors...`, `.../sectra/unseal`
- `react/src/vendors/`

## 19. Informatics

A profile's work about studies, belonging to no vendor: search an archive and retrieve from it into
this server's listener, worklists for each user, and teaching files shared by a profile's users.
Searching and retrieving are the owner's.

Deliverables:
- `informatics/` with its CLI, routes and pages, including exports that drop identifiers
- a stand-in archive for tests

## 20. Home Automation, with Philips Hue

One shape for any hub: rooms of lights and scenes, switched and dimmed by everyone signed in. Add
the Hue Bridge: pairing by its button, its certificate pinned and compared before anything is sent,
one request at a time.

Deliverables:
- `home/` (`model`, `hubs`, CLI, routes), `vendors/philips/hue/`
- `react/src/home/` with an overview and a Hue page
- a stand-in bridge that speaks TLS

## 21. Lutron Caséta

Add the Caséta Smart Hub as a second system: LEAP over TLS with the keys from pairing, lights,
scenes, fans and shades, with a look shared for a moment and dropped by any command.

Deliverables:
- `vendors/lutron/caseta/`, the fan and shade routes, and its page
- a stand-in hub

## 22. The Workbench

A VS Code extension with a sidebar: start and stop each app's server, show the listener, open
documents and folders, run each project's checks, and set up a machine. It reads through
`overview`, never signs in, stops only what it started, and installs only after a dialog.

Deliverables:
- `workbench/src/{core,vscode}`, with the core free of `vscode` imports and the editor layer tested
  against a stand-in
- the `package` script and the `.vsix`

## 23. Documents

Write the READMEs of every folder and package, then regenerate `docs/ARCHITECTURE.md` and
`docs/IMPLEMENTATION_PROMPTS.md` from the source, and review the repository.

Deliverables:
- READMEs that match the code
- the two stamped documents
- `docs/REPO_REVIEW.md`
