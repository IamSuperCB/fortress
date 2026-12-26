# Repository review

Findings from `/review-repo`. A fixed finding keeps its entry and is marked `[FIXED <date>]`.

**How each was checked.** *Reproduced*: run again during this review, with synthetic data in a throwaway data
folder. *Read*: confirmed in the source, not run (where a review agent did run it, the entry says so).

## Review History

- **2026-12-26, first review, at `e494da9`.** Baseline: Python 1215 tests pass at 99% coverage, ruff and lock
  checks clean; `react` 60, `chromium` 1 and `workbench` 50 tests pass, types and builds clean. `npm audit`: 4 low
  in `react` (katex, not bundled), 2 moderate in `workbench` (under `vsce`, development only). No Python
  dependency audit tool is installed. Found: 0 Critical, 1 High, 16 Medium, 26 Low, 9 documentation, 6
  efficiency or simplification, 7 test gaps.
- **2026-12-26, fixes on top of `e494da9`.** Fixed: H1, M1, M2, M3, M5, M11, M14, M15, and with
  them A7 and T2; A5, E6, T1, T3 and T7 are rewritten to what is left. Each fix has tests; those for the DICOM
  and Python faults and the two for the note view fail on the old code. Baseline: Python 1241 tests at 99%,
  `react` 68, `chromium` 1, `workbench` 50; ruff, lock, types and builds clean. No new sweep was made. Open:
  9 Medium, 26 Low.

## Critical

None found.

## High

- **H1 [FIXED 2026-12-26] The Rich editor rewrites what is typed in a `.txt` note.** `react/src/notes/NoteView.tsx:374`.
  Rich is offered for every note and the choice is remembered. Typing ` 2*3 [x]` in a `.txt` note saves
  `2\*3 \[x]`; existing text in an edited paragraph is escaped too, and edited lists are laid out again. Text in
  blocks not edited is kept. Fix: offer Rich for `.md` only. *Reproduced.*
  *Fixed:* Rich is now offered for `.md` notes only (`offersRich`, `react/src/notes/choice.ts`); `NoteView.test.ts` covers it.

## Medium

- **M1 [FIXED 2026-12-26] A deleted profile comes back, holding patient data.** `python/src/iamsupercb/dicom/scp/server.py:71`.
  An open association keeps the name of its profile. Remove or repoint its AE title, delete the profile, and the
  next store on that association answers success and makes `profiles/<name>` again with the instance in it.
  Fix: refuse the store if the profile is gone, or end the association. *Reproduced.*
  *Fixed:* A profile's archive may not make the profile folder (`archive_of`, `make_private_dirs(within=)`), so the late store is refused.
- **M2 [FIXED 2026-12-26] One instance can make a whole archive unqueryable.** `python/src/iamsupercb/dicom/repo/index.py:179`.
  A name that decodes to half a character (character set `utf-7`) is stored with success; after that every query
  answers `0xC000`, and nothing names the file. The handlers at `index.py:55-64` don't catch
  `UnicodeEncodeError`. Fix: index such a file as unreadable. *Reproduced.*
  *Fixed:* Such a file is now indexed as unreadable, and a file name that is not UTF-8 makes every file be read; C-FIND answers.
- **M3 [FIXED 2026-12-26] `archive move` can delete a version it never copied.**
  `python/src/iamsupercb/dicom/repo/transfer.py:64`. An instance sent again into the source between the copy and
  the delete is deleted; the destination holds the old version. Fix: under the lock, delete only if the file is
  unchanged since it was read. *Reproduced with an injected re-send.*
  *Fixed:* A move takes the file's version before reading it and deletes only that version, under the lock; a newer one stays and counts as failed.
- **M4 [OPEN] Idle connections lock out allowed callers.** `python/src/iamsupercb/dicom/scp/server.py:247`.
  Sockets that send nothing count against `maximum_associations` (default 10) until they time out, and have no
  cap of their own: 300 added 355 threads. Matters when the listener is not on loopback and client certificates
  are not required. *Reproduced.*
- **M5 [FIXED 2026-12-26] Some `null` fields an earlier generation may have written are refused.**
  `python/src/iamsupercb/dicom/remote.py:78`, `python/src/iamsupercb/dicom/scp/settings.py:96`. Only an AE title's
  `transfer_syntaxes` and `repo_type` accept `null`. Refused: a move destination's `transfer_syntaxes`, a
  caller's `host`, the listener's `transfer_syntaxes`, `repo_type` and `tls_*`, and the sender's
  `transfer_syntaxes` and `tls_*`. A refused listener document stops the listener. That the old code wrote these
  is **not confirmed**: the copy tried in step 11 had neither a destination nor an any-host caller. *Refusal
  reproduced.*
  *Fixed:* Every field named here may be `null`, meaning unset (`null_is_unset`). Whether the old code wrote them is still not confirmed.
- **M6 [OPEN] Anyone can forge log lines, when Microsoft sign-in is on.**
  `python/src/iamsupercb/fastapi/auth/methods/msal.py:111`. The callback's `?error=` value is logged raw (the
  MSAL library passes it through), newlines included, and this log is the only record of sign-ins. Fix: log it
  only if it looks like an error code. *Read; the reviewer reproduced it.*
- **M7 [OPEN] A stalled Microsoft can stop the whole API.**
  `python/src/iamsupercb/fastapi/auth/methods/msal.py:46-53` sets no timeout, and `msal.py:71-76` builds the client
  under a lock. `/login` needs no sign-in, so waiting requests fill the thread pool. Fix: pass `timeout=`.
  *Read; the reviewer reproduced it with a simulated hang.*
- **M8 [OPEN] A session that is renewed never ends.** `python/src/iamsupercb/fastapi/auth/tokens.py:116-126`.
  Each refresh gives a new refresh token. Someone who uses a stolen one first keeps the chain; the owner's
  sign-out with the old token does not end it, and neither does a password change. A user removed in Entra keeps
  renewing. Fix: end the chain when a used token comes back, and give it a maximum age. *Read; the reviewer
  reproduced the stolen-token case.*
- **M9 [OPEN] Ctrl+S just after typing rebuilds the Rich editor.** `react/src/notes/NoteView.tsx:149`,
  `react/src/notes/RichEditor.tsx:53`. The save is right, but the cursor, undo history and focus are lost, so
  further typing goes nowhere. *Reproduced.*
- **M10 [OPEN] A picture added in the Rich editor can vanish without a message.**
  `react/src/notes/NoteView.tsx:184`, `react/src/notes/rich.ts:109`. If the note is switched or the editor rebuilt
  while it uploads, the file is stored and never linked. *Reproduced.*
- **M11 [FIXED 2026-12-26] A late upload in the plain editor overwrites newer unsaved text.**
  `react/src/notes/NoteView.tsx:197-209`. Paste a picture, open another note, come back and type: when the upload
  ends, it writes its old copy of the text over the new. Needs a slow upload. *Reproduced.*
  *Fixed:* The link now goes into the note's text as it is when the upload ends (`react/src/notes/arrivals.ts`). A note not opened again before the tab reloads keeps the picture unlinked.
- **M12 [OPEN] "Copy image" then paste in the Rich editor does not attach the picture.**
  `react/src/notes/rich.ts:81`. The clipboard holds both HTML and a file, the HTML wins, and the note gets a link
  to the other site, which the page then refuses to show. *Reproduced with a simulated clipboard.*
- **M13 [OPEN] Each keystroke fetches every picture again in the plain editor's preview.**
  `react/src/notes/NotesBrowser.tsx:75`, `react/src/notes/Preview.tsx:76`. A new `follow` function each render
  remounts every picture and diagram: 10 keystrokes made 10 more image requests. *Reproduced.*
- **M14 [FIXED 2026-12-26] The release's docs check skips whole version files.**
  `.claude/skills/squash-funday-to-evolution/SKILL.md:72`. A new dependency, entry point or extension permission
  in `pyproject.toml`, a `package.json` or `manifest.json` leaves the docs counted as fresh. Fix: ignore only the
  version lines. *Read; the reviewer reproduced it in a clone.*
  *Fixed:* The check is now `.claude/scripts/docs-stale.sh`, which ignores only the project's own version in a version file.
- **M15 [FIXED 2026-12-26] The release command blocks carry on after a failure.**
  `.claude/skills/squash-funday-to-evolution/SKILL.md:146-161`, and the same shape in `squash-evolution-to-main`.
  Run as one script with `evolution` checked out in another worktree, the release lands on `funday` and step 5
  then drops the session commits (still on `funday-backup`). This repository has one worktree. Fix: chain with
  `&&` and check the branch after each switch. *Read; the reviewer reproduced it in a clone.*
  *Fixed:* Squash and reset are now `.claude/scripts/release.sh`, which stops at the first failure and resets only a tagged, backed-up release; the other blocks are chained with `&&`.
- **M16 [OPEN] `hard-reset-git-repo` can destroy stashes.** `.claude/skills/hard-reset-git-repo/SKILL.md:22-24`.
  It checks branches, remotes and status, not `git stash list` or tags, and deleting `.git` loses them. *Read.*

## Low/Informational

- **L1 [OPEN]** Two processes can create profiles that differ only in case.
  `python/src/iamsupercb/profiles.py:51-55`. *Read; the reviewer reproduced it with a forced race.*
- **L2 [OPEN]** A failed private-key write leaves a truncated file, a traceback, and then "exists already".
  `python/src/iamsupercb/permissions.py:49-55`. *Read; the reviewer reproduced it.*
- **L3 [OPEN]** A very deeply nested config document ends `config show` in a `RecursionError`.
  `python/src/iamsupercb/config.py:206-221`. Only a hand-edited file gets there. *Reproduced.*
- **L4 [OPEN]** `core config set notes` can overwrite a location added at the same moment: `changing` locks only
  `dicom_scp`. `python/src/iamsupercb/documents.py:59-65`. *Read.*
- **L5 [OPEN]** A notes location or AE title named `private`, `token` or `secret` is shown as `<redacted>` whole.
  `python/src/iamsupercb/config.py:214`. *Reproduced.*
- **L6 [OPEN]** Redaction misses keys `pwd` and `smtp_pass`, a token used as a URL's user name, a URL password
  containing `/`, and a `Bearer` value. `python/src/iamsupercb/config.py:21-35`. The word list is inherited.
  *Reproduced.*
- **L7 [OPEN]** `<app> <group> --help` creates the data folders. `python/src/iamsupercb/commands.py:146-165`. Known
  since step 3. *Read.*
- **L8 [OPEN]** The Microsoft allowed list also matches `preferred_username` and `email`, which can change.
  `python/src/iamsupercb/fastapi/auth/methods/msal.py:19`. Inherited; needs a real tenant to judge. *Read.*
- **L9 [OPEN]** A `422` for a bad transfer syntax repeats what was sent, against the promise at
  `python/src/iamsupercb/fastapi/app.py:37`. From `python/src/iamsupercb/dicom/transfer_syntaxes.py:29`. *Read.*
- **L10 [OPEN]** The server answers nothing while "Stop the server?" is open.
  `python/src/iamsupercb/fastapi/server.py:66`. *Read; the reviewer reproduced it.*
- **L11 [OPEN]** An installed package under a folder that has its own `react/package.json` serves that project's
  build. `python/src/iamsupercb/fastapi/spa/__init__.py:35-40`. *Read.*
- **L12 [OPEN]** A shared note is left with no owner if the owner record fails after the file is written or moved.
  `python/src/iamsupercb/notes/store.py:328-330` and `385-387`. *Reproduced.*
- **L13 [OPEN]** `notes edit` deletes the typed copy on Ctrl+C or a failing editor.
  `python/src/iamsupercb/notes/cli.py:145-157`. *Reproduced.*
- **L14 [OPEN]** Checking out a note that can't be read fails but keeps the lock for 8 hours.
  `python/src/iamsupercb/notes/store.py:443-448`. *Reproduced.*
- **L15 [OPEN]** A study folder replaced by a link is found by `exists` but not by queries, and storing the
  instance under another study deletes the file through the link.
  `python/src/iamsupercb/dicom/repo/hierarchical.py:27`, `filesystem.py:77`. Needs a hand-made link.
  *Reproduced.*
- **L16 [OPEN]** A reload within 200 ms of typing in the Rich editor loses it without asking.
  `react/src/notes/rich.ts:94`. *Reproduced.*
- **L17 [OPEN]** After a session ends, closing the tab drops unsaved drafts without asking.
  `react/src/App.tsx:85-91`. *Reproduced.*
- **L18 [OPEN]** Pasting Markdown with an outside picture into the Rich editor puts that address on an `<img>`.
  The served page's content policy blocks the request; the development server has none.
  `react/src/notes/rich.ts:73-95`. *Read; the reviewer reproduced it.*
- **L19 [OPEN]** Workbench: pressing Start while a Stop is still ending the old process group loses track of the
  new process. `workbench/src/core/processes.ts:144` deletes by key. The window is about the grace time. *Read.*
- **L20 [OPEN]** Workbench: closing the window can leave a server running, when it does not end on `SIGTERM` at
  once. The grace before `SIGKILL` (`workbench/src/core/processes.ts:80`) is 5 s, all the time VS Code allows.
  *Read; the reviewer saw `solitude serve` alive after 7 s with a request still arriving.*
- **L21 [OPEN]** `install-ubuntu.sh --check` can download Python when none that fits is installed.
  `.dotfiles/install-ubuntu.sh:90`. Fix: `UV_PYTHON_DOWNLOADS=never`. *Read; the reviewer reproduced it.*
- **L22 [OPEN]** The Workbench health probe has an idle timeout but no deadline, so a slow answer stops the
  panel refreshing. `workbench/src/core/server.ts:54-91`. *Read; the reviewer reproduced it.*
- **L23 [OPEN]** A task that can't start shows only a failed mark: the error is dropped.
  `workbench/src/vscode/tasks.ts:52-55` resolves before it rejects. *Read.*
- **L24 [OPEN]** The Log and Terminal icons are clipped: drawn to 24 units, shown in a 16-unit box.
  `workbench/src/core/icons.ts:45`. *Read.*
- **L25 [OPEN]** `scan-secrets.sh` reports no secrets when `git diff` fails, and misses a file renamed to a key
  name. `.claude/scripts/scan-secrets.sh:20-31`. *Read; the reviewer reproduced it.*
- **L26 [OPEN]** Closing a generation replaces `funday-backup`, losing the last release's commit-by-commit copy.
  `.claude/skills/squash-evolution-to-main/SKILL.md:79`. It says so and shows the old tip. *Read.*

## Architecture/Doc Consistency

- **A1 [OPEN]** `docs/ARCHITECTURE.md` and `docs/IMPLEMENTATION_PROMPTS.md` are still the earlier generation's,
  stamped with a commit that is not in this repository. `/reverse-engineer-repo` replaces them before release.
- **A2 [OPEN]** `python/src/solitude/README.md:157` calls the UI an empty skeleton.
- **A3 [OPEN]** `python/src/iamsupercb/overview.py:63` says it opens no document; it reads two.
- **A4 [OPEN]** `python/src/iamsupercb/dicom/README.md:58` says files added by hand are seen. One not named
  `<SOPInstanceUID>.dcm` is found by queries but can't be retrieved. *Reproduced.*
- **A5 [OPEN]** `react/README.md` says unsaved text is kept and asked about; see M10, L16, L17.
- **A6 [OPEN]** `docs/DECISIONS.md:115` says a picture's address is never put into the page; see L18.
- **A7 [FIXED 2026-12-26]** The lock comment at `python/src/iamsupercb/dicom/repo/filesystem.py:20` covers one change, not a
  transfer; see M3.
  *Fixed:* A move now checks under the lock that the file is unchanged, which closes what the comment did not cover.
- **A8 [OPEN]** `README.md:12`, `.dotfiles/README.md:8` and `.dotfiles/install-ubuntu.sh:6` say `--check` changes
  nothing; see L21.
- **A9 [OPEN]** `workbench/README.md:14-15` overstates what is stopped and installed; see L19 to L21.

## Simplification/Efficiency

- **E1 [OPEN]** `monitor_until_dead`, `monitor_until_dead_or_confirm_exit`, `Watched` and `ServiceDiedError` are
  used only by tests. `python/src/iamsupercb/lifecycle.py:94-115`.
- **E2 [OPEN]** `save_fastapi_settings` is used only by a test. `python/src/iamsupercb/fastapi/settings.py:68`.
- **E3 [OPEN]** Every store, exists, retrieve and delete lists all series folders.
  `python/src/iamsupercb/dicom/repo/hierarchical.py:27`. Per store: 3 ms with 1 series, 207 ms with 10,000, the
  archive size of `docs/DECISIONS.md:79`, where only queries were measured. *Reproduced.*
- **E4 [OPEN]** The Rich editor blocks the page while it writes out a large note: about 0.5 s at 100 KB after
  each pause. `react/src/notes/rich.ts:94`. *Read; the reviewer measured it.*
- **E5 [OPEN]** With DICOM TLS on, the Workbench's 5 s port check logs a failed handshake warning each time.
  `workbench/src/vscode/workbench.ts:196`, `python/src/iamsupercb/dicom/scp/server.py:200`. *Read.*
- **E6 [OPEN]** Two upload paths with different guarantees (`richPicture`, `addPictures`); sending the Rich one through
  `arrivals.ts` too would fix M10.

## Test Coverage Gaps

- **T1 [OPEN]** Of the `.tsx` files only `NoteView` has a test, and only for the plain editor. Nothing covers Ctrl+S,
  pictures or the clipboard in the Rich editor, or the preview's requests (M9, M10, M12, M13).
- **T2 [FIXED 2026-12-26]** No test deletes a profile while something is still writing to it. This hid M1.
  *Fixed:* `test_a_deleted_profile_stays_deleted` and `test_a_store_never_brings_a_profile_back`.
- **T3 [OPEN]** No DICOM test opens silent sockets against the listener (M4).
- **T4 [OPEN]** No test reads what a failed Microsoft sign-in logs, or refuses a refresh after a user leaves the
  allowed list; the no-echo test covers only the password route (M6, L9).
- **T5 [OPEN]** No test creates profiles at once, fails a private-file write, or covers the shapes in L6.
- **T6 [OPEN]** No Workbench test stops during a start, restarts, hides the view, runs the page script or fails a
  task.
- **T7 [OPEN]** The release scripts are now tested; the rest of the skills' text is not, and nothing checks that
  `--check` leaves the machine unchanged (L21).
