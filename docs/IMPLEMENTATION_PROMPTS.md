# Implementation prompts

Generated from commit cf1bd80 on 2026-12-27.

Twenty build steps that, followed in order from an empty repository, lead to what is here. Each
step relies only on earlier ones. "Section N" means that section of `ARCHITECTURE.md`, which holds
the exact shapes, defaults and status codes; take them from there.

Rules for every step: write tests with the code; a test or a trial run uses a throwaway
`XDG_DATA_HOME`; errors and logs never carry secrets or patient data.

## 1. Repository and projects

Set up a monorepo licensed GPL-3.0-only with `python/` (one uv project, Python 3.12+, ruff at 100
columns, pytest with branch coverage), `react/` and `chromium/` (React 19, Vite, TypeScript,
`node --test`), `workbench/` (a VS Code extension in TypeScript), `docs/`, `docker/` and `.claude/`.
Keep one version in every place that names it, with a script that writes them all and a test that
they agree. Add a secret scan of a diff, a skill that checks and commits staged work on `funday`
with a patch bump, and an installer for Ubuntu and Debian with a `--check` that changes nothing.

Deliverables:
- Root `README.md`, `LICENSE`, `.gitignore`, `fortress.code-workspace`
- The four project skeletons, each with a README
- `.claude/CLAUDE.md`, `bump-version.sh`, `scan-secrets.sh`, the commit skill
- `.dotfiles/install-ubuntu.sh`

## 2. Library ground: errors, folders and private files

Start the `iamsupercb` package. Define the error hierarchy, logging that configures only the
package's logger, operating-system facts, the data folder layout for a chosen app and profile
(section 3), owner-only files and folders that refuse a filesystem which ignores permissions, atomic
replacement through a staged temporary file, and an exclusive file lock. Make nothing on disk until
something is written.

Deliverables:
- `errors.py`, `log.py`, `osinfo.py`, `paths.py`, `permissions.py`, `locks.py`

## 3. Settings documents and profiles

Store settings as JSON documents (section 4): replace whole, seed once with first writer winning,
refuse names that aren't plain, bound the nesting. Map documents to pydantic models that refuse
unknown fields and name the bad field, never its value; let environment variables seed them.
Redact secrets by type, by name and inside URLs (section 4.8). Add profiles: list, create, clone
settings only, delete and reset, with the refusals of section 7, safe against two processes.

Deliverables:
- `config.py`, `documents.py`, `profiles.py`

## 4. The two command lines

Make `solitude` and `multitude` as thin Typer apps that register one shared command set under their
own name: `status`, `paths`, `core config`, `config` and `profile`, with `--profile/-p` and
`IAMSUPERCB_PROFILE`. A failure is one line on stderr. Add the port check and the "stop?" question
that `SIGTERM` skips.

Deliverables:
- `clikit.py`, `lifecycle.py`, `commands.py`
- `solitude/` and `multitude/`, with scripts and `python -m` entry points

## 5. Web server

Add the FastAPI server: the `fastapi` document, TLS as a pair, loopback by default with a trusted
host list and API docs only there, a body limit, no telemetry, an access log without query strings,
422 answers that never echo input and 500 answers without detail. Serve a built single-page app
with the headers of section 6. Ctrl+C asks through the event loop so requests go on. Add
`serve`, `fastapi settings` and `GET /api/core/health`.

Deliverables:
- `fastapi/{app,server,settings,cli,limits}.py`, `fastapi/spa/`, `fastapi/api/core/health.py`
- `serve` on both command lines

## 6. Sign-in

Add the identity provider of section 6: password sign-in as the server's account through PAM with a
lockout; Ed25519 challenge and signature with registered public keys; Microsoft Entra
authorization-code sign-in restricted to one directory and an allowed list, with a time limit, never
keeping Microsoft's tokens, returning through a one-time code tied to the browser. Issue access and
refresh tokens per app: single-use refresh, reuse ends the sign-in, a maximum age, sign-out. Keep
used token ids on disk and refuse rather than forget when the file is unreadable. Gate routes by
signed-in and by owner (section 2).

Deliverables:
- `fastapi/auth/` with its three methods
- `fastapi/api/core/auth/`, `GET /api/core/auth/principal`
- `fastapi auth settings` and `fastapi auth keys generate|add|list|remove`

## 7. Read routes

Expose what the command line shows: system facts, the loaded server and sign-in settings, paths,
documents and profiles, read-only and with secrets hidden, owner-only where section 8.1 says.

Deliverables:
- `fastapi/api/core/{osinfo,settings,paths,config}.py`, `fastapi/api/profiles/`

## 8. Web app shell

Build the interface in `react/`: a session kept in the tab's storage, one API client that renews
the token once and only one renewal at a time, every endpoint listed in one contract file that a
server test checks, hash routing, a profile picker, themes, sign-in with password and Microsoft, a
banner when the server has moved on, and the Health, Settings, OS, Paths and Config pages. Add a
dev proxy for each app and write the third-party licenses into the build.

Deliverables:
- `react/src/` shell, pages, `contract.json`
- `python/tests/api/test_contract.py`

## 9. Notes library and commands

Add notes (section 9): the core's, each profile's and registered folders. Validate paths so nothing
leaves a location, even through links; check the opened file again. A revision per content, check-outs
with a lifetime, conflicts refused, private and shared notes with a recorded creator in
`multitude`, pictures checked by their first bytes, limits on size and count. Keep a registered
folder's own permissions. `notes edit` never loses typed text. Export Mermaid diagrams with
mermaid-cli, all or none.

Deliverables:
- `notes/{safepath,locations,locks,store,export,cli}.py`
- The `notes` commands

## 10. Notes over the web

One set of note routes used for core, registered and profile locations (section 8.2), with the
status codes of section 8, no forced check-in, pictures sent and served as bytes, and registered
folders only for the owner.

Deliverables:
- `fastapi/api/notes.py`, `fastapi/api/core/notes.py`, `fastapi/api/profiles/notes.py`

## 11. Notes in the web app: plain editor

A list by folder, check-out and save with Ctrl+S, typed text kept in the tab until saved and asked
about before it is lost, a choice when the note changed meanwhile, share and make private, delete,
pictures by button and paste, and a preview that renders no HTML, fetches no outside picture,
follows links inside the location and draws Mermaid as a picture. A text box must not change the
note's line endings.

Deliverables:
- `react/src/notes/`, the two Notes pages

## 12. Rich editor

Add Milkdown for `.md`, loaded only when chosen, keeping unedited text exactly. Report after a
pause, longer for large notes, and at once on blur, save and page leave. A pasted or dropped picture
is uploaded and lands where it was asked for, even if the upload ends after the editor or the view
is gone; a paste with real text stays text; a dragged picture moves; no picture from elsewhere is
ever requested. Fall back to the plain editor if it fails. Try it in a real browser, not only jsdom.

Deliverables:
- `rich.ts`, `RichEditor.tsx`, `clipboard.ts`, `arrivals.ts`

## 13. DICOM archive

Start `dicom/` with lazy library imports and silenced library logging. An archive per profile in two
layouts, recorded once (section 10.1), safe across processes, never following a UID or a link out;
one set of matching rules; a SQLite cache that only narrows what is read; copy and move between
profiles that never lose an instance.

Deliverables:
- `dicom/{errors,netlog,filter_options,archive_cli,cli}.py`, `dicom/repo/`
- `dicom archive copy|move`

## 14. Conversion and drawing

Transfer syntax lookup by UID, name or keyword; lossless conversion only, verified, leaving an
instance unchanged on failure (section 10.4); PNG rendering with windowing. Codecs go in an
`imaging` extra.

Deliverables:
- `dicom/{transfer_syntaxes,transcode,render}.py`
- `dicom syntaxes`, `dicom render`

## 15. DICOM caller

The `dicom_scu` settings and echo, store, find, get and move (section 10.2), with TLS, one-line
`[PASS]`/`[FAIL]` output, exact requests required for get and move, and received instances written
byte for byte with a free-space check.

Deliverables:
- `dicom/{remote,tls,contexts,receive,status,sop_classes}.py`, `dicom/scp/retrieval.py`
- `dicom/scu/`

## 16. DICOM listener

One port for all AE titles (section 10.3): nobody admitted until enabled and allowed, per-title
profile, callers and move destinations; bounded waiting connections; TLS handshake off the accept
thread; stalled callers dropped. A service that follows the `dicom_scp` document while running,
restarting the socket only when it must. Refuse to delete a profile an AE title serves.

Deliverables:
- `dicom/scp/`, the `dicom scp` commands

## 17. DICOM over the web

Run the listener inside the web server, and add the owner-only routes of section 8.3, which make
the same changes as the command line, log who made them and never return a server path. Add the
DICOM page: status, settings and AE titles.

Deliverables:
- `fastapi/scp_host.py`, `fastapi/api/core/dicom.py`
- `react/src/dicom/`, the DICOM page

## 18. Browser extension

A Manifest V3 popup that shows the name and asks for no permissions.

Deliverables:
- `chromium/` with its manifest test

## 19. Workbench

Add `<app> overview` (section 13), then a sidebar for this repository only: start and stop the web
servers it starts and nothing else, show what runs and answers, open documents and folders, run the
checks, dev servers and watchers, set up on request after a dialog, and copy the colour theme. Keep
the logic free of `vscode` so it can be tested, and the page under a strict content policy.

Deliverables:
- `overview.py`
- `workbench/src/extension.ts`, `workbench/src/{core,vscode,testing}/`, a `.vsix` package

## 20. Releases and the generation's documents

Complete the branch flow (section 14): release `funday` to `evolution` with a minor bump and tag,
close a generation onto `main`, check generated docs aren't older than the code, plan a generation
from the docs, regenerate these two documents from the source, review the repository, save session
notes, and reset history when asked. No skill pushes.

Deliverables:
- `release.sh`, `docs-stale.sh`, `reset-check.sh` and tests for them
- The remaining skills and `.claude/README.md`
