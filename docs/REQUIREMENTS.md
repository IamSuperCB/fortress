# Requirements

What this generation must do, and how each step is accepted. Behaviour not restated here is as described in
[`inherited/ARCHITECTURE.md`](inherited/ARCHITECTURE.md), with the changes in [`DECISIONS.md`](DECISIONS.md). Step
numbers are this generation's build order.

## Every step

- Python 3.12 or later, managed with `uv`; line length 100; type hints on public functions; one-line docstrings
  that say what, not how.
- Nothing happens on import: no folder is created, no file read, no network or heavy library loaded until needed.
- Every user-facing failure is a `CoreError`: a command prints one line and exits 1; a route answers a status code
  and a short `detail`.
- Files that may hold secrets are owner-only (0600, folders 0700) and replaced atomically.
- A config document is the truth once it exists. The environment seeds it once, an unknown key is an error, and a
  message names a bad field, never its value.
- No patient data and no secret in any log line, error, `overview` or response. Server paths appear only in local
  command output and in the paths, config and settings routes, which in `multitude` answer only the server's own
  account. DICOM responses never hold one.
- Linux and WSL2.
- Tests ship with the step and use throwaway data folders.
- A new dependency is recorded with its licence.

A step is accepted when its boxes below are ticked, the checks are clean and the owner has reviewed it.

| Project | Checks |
| --- | --- |
| `python/` | `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv lock --check` |
| Node projects | `npm test`, `npm run typecheck` where there is one, `npm run build` |

## Step 1: Skeletons and one version

- [x] `python/`, `react/`, `chromium/` and `workbench/` exist at `0.0.0`, each with a README, `GPL-3.0-only` in its
      manifest and a copy of `LICENSE`.
- [x] Each project tests and builds.
- [x] The version test reads all sixteen version places, and they agree after a patch, minor, major and explicit
      bump of a copy.
- [x] `.gitignore` covers virtual environments, caches, coverage, `dist/`, `node_modules/`, `*.vsix`, `*.pem`,
      `.env*`, `docker/secrets/` and `docker/certs/`.
- [x] The skeleton commit is tagged `skeleton`.

## Step 2: Library core

- [x] Data lives under `<base>/iamsupercb/<app>/`; a relative `XDG_DATA_HOME` is ignored.
- [x] Profile names are case-insensitive, and `default` always exists.
- [x] When several processes create a document at once, all get the first write.
- [x] Secrets are redacted by key name and by field type.
- [x] A secret is not written when owner-only permissions can't be set.

## Step 3: Command line and the two apps

- [x] `solitude` and `multitude` have the same command tree and separate data.
- [x] A missing profile is a one-line error.
- [x] `config set` refuses reserved core documents and invalid known documents (each as its model arrives).
- [x] `overview` returns names and folders, never document contents, and creates nothing.

## Step 4: Web server and sign-in

- [x] The server binds loopback by default (ports 8000 and 8001) and warns when exposed without TLS.
- [ ] Password, Ed25519 and Microsoft sign-in work; a switched-off method answers 404.
- [x] Five wrong passwords lock sign-in for 60 seconds. A challenge and an exchange code work once.
- [x] A refresh token works once, also across a restart. Logout ends it.
- [x] A Microsoft callback from a browser other than the one that started it is refused.
- [x] `/docs` and `/redoc` exist only on loopback.
- [x] `SIGTERM` stops the server without asking.

## Step 5: Read-only routes and serving the UI

- [x] Every route but health and sign-in answers 401 without a session.
- [x] In `multitude`, the paths, core config and settings routes answer only the server's own account.
- [x] No response holds a secret.
- [x] The UI is served with a content policy that allows only the app's own scripts.

## Step 6: Notes

- [x] Notes are `.md` or `.txt` up to 1 MiB; images up to 10 MiB, checked by their first bytes; at most 2000 notes
      are listed.
- [x] A change needs a check-out and the current revision; the statuses are 403, 404, 409, 413, 415, 422 and 423.
- [x] No path leaves its location, including through a symlink.
- [x] `multitude` keeps private and shared notes, only the creator deletes or hides a shared note, and the README
      says the server account can read private ones.
- [x] In `multitude`, only the server account can list, read or change registered folders over the web.
- [x] Export works with `mermaid-cli` and says clearly when it is missing.

## Step 7: DICOM archive and conversion

- [x] Each profile has one archive, its layout recorded once, written atomically.
- [x] A UID that is not digits separated by single dots, at most 64 characters, never reaches a path.
- [x] `archive copy|move` refuses an empty filter; `move` deletes only what the destination holds.
- [x] Only lossless conversion happens by itself.
- [x] Importing `iamsupercb` loads no `pydicom`; tests pass with and without the imaging extra.
- [x] Query time is measured against the agreed archive size.

## Step 8: SCU and SCP

- [x] The SCP is off by default, and an AE title with no allowed caller refuses everyone.
- [x] An AE title can't contain `/`, and changes are safe while the server and a command both run.
- [x] A store is refused below the free-space limit.
- [x] C-GET and C-MOVE need an exact identifier; C-MOVE goes only to listed destinations.
- [x] A profile that an AE title serves can't be deleted.
- [x] Echo, store, find, get and move round-trip between the two apps, with synthetic data only.

## Step 9: SCP hosting and web routes

- [x] A command-line change reaches a running server within 3 seconds.
- [x] In `multitude`, only the server's own account uses the DICOM routes.
- [x] No response holds a server path.

## Step 10: Web UI

- [x] Sign-in, the core and profile pages, notes with a plain editor and preview, and the DICOM page work.
- [x] Unsaved text survives a reload, and sign-out asks before discarding it.
- [x] Every endpoint in `contract.json` exists on the server.
- [x] Notes render without raw HTML, and Mermaid runs in strict mode.

## Step 11: Workbench, Rich editor, Chromium

- [x] The Workbench activates in this workspace, never signs in, stops only what it started and installs only
      after a dialog. (Activation seen in VS Code; the rest is tested against a stand-in for it.)
- [x] `npm run package` makes a `.vsix`.
- [x] The Rich editor keeps the exact text of a document it did not change.
- [x] The Chromium popup loads and asks for no permissions.

## Step 12: Release

- [x] `EVALUATION.md` records the result against these requirements.
- [x] On a fresh data folder, both apps run side by side: sign in, edit a note, exchange a DICOM instance and open
      the Workbench panel.
- [x] `v0.1.0` is tagged on `evolution`.

# Since `v0.1.0`

What was added after the generation's build steps, written down on 2027-01-01 from what it does. Each is accepted
like a step. The boxes left open have not been tried.

Their pages, and DICOM Archives, show patient identifiers to those who may use them. The rule above on responses
holds for everything else, and the rule on logs and errors for all of it.

## Sectra (`v0.3.0`)

A vendor is a named integration with another company's system.

- [x] A profile has no vendor until its `vendors` document lists it, and a vendor's routes answer `404` until then.
- [x] Sectra keeps its connection and launch settings in the profile's `vendor_sectra` document, shows them with the
      secret hidden, and checks the connection with a C-ECHO.
- [x] A launch URL is sealed as the Sectra reference SDK seals it. A value that would change how the receiver reads it
      is refused.
- [x] `unseal` needs no sign-in, opens a query only while it is young enough, and is left out of the access log.
- [x] Everyone signed in may launch. In `multitude` only the server's own account may name another PACS user.
- [x] A launch URL from any implementation can be validated, each check reported on its own (`v0.4.0`).
- [ ] A real Sectra system and Uniview accept the URLs.

## Informatics (`v0.4.0`)

- [x] Every profile has worklists, private to who made them, and teaching files, read by everyone using the profile
      and changed only by their author. The server's account may delete one.
- [x] A teaching case exports as Markdown, PDF or JSON without its identifiers.
- [x] The archive searched for studies is named in the profile's `informatics` document, apart from any vendor.
- [x] Searching and retrieving are for the server's own account. A retrieved study arrives at this app's DICOM
      listener, by C-MOVE.
- [x] Stored lists and cases are readable by the server's account only, and no log line says what was searched for.
- [ ] A real archive accepts the app and answers its searches.

## Home Automation (`v0.5.0`)

- [x] A core area for the hubs a profile has switched on, Philips Hue and Lutron Caséta, with an overview and a page
      for each.
- [x] A hub is paired and set up on the command line, and its key is never shown.
- [x] Rooms, lights and scenes, and Caséta's fans and shades, are seen and switched from the command line, the web API
      and the web UI, by everyone signed in.
- [ ] Hue's zones are seen and switched like rooms, from the command line, the web API and the web UI.
- [x] A hub is trusted only by what it showed when it was paired.
- [x] A hub that is off or slow is said to be, and holds up neither another hub nor the server.
- [ ] A real Hue bridge and a real Caséta hub do what is asked.
