# Repository review

Findings from `/review-repo`. A fixed finding keeps its entry and is marked `[FIXED <date>]`; one
left as it is by decision, `[ACCEPTED <date>]`.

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
- **2026-12-27, second review, at `da728f4`.** Baseline: Python 1336 tests pass at 99% coverage, ruff check and format
  and lock clean; `react` 85, `chromium` 1 and `workbench` 63 tests pass, types and builds clean. `npm audit` as
  before: 4 low in `react`, 2 moderate in `workbench` (development only). Since the last entry: 54 fixed, L8 still
  partly open. Five review agents re-checked the fixes and swept again. New: 1 Critical, 3 High, 8 Medium, 17 Low,
  1 documentation, 3 test gaps. This round's fixes caused H2, M18 and A10, and L35 follows from M8. Some earlier
  fixes are narrower than their titles: M4 (H2, H3), M5 (L40, L41), M10 (M20), M11 (H4), M12 (M21), L6 (M18) and
  L26 (M23).
- **2026-12-27, fixes on top of `da728f4`.** Fixed: C1, H2, H3, H4, M18, M23 and A10; T8 and T9 are partly done.
  Each code fix has tests that fail on the old code. Baseline: Python 1359 tests at 99%, `react` 88; ruff, format,
  lock, types and builds clean. `chromium` and `workbench` are unchanged. No new sweep was made. Open: 1 partial
  (L8), 6 Medium, 17 Low, 3 test gaps.
- **2026-12-27, fixes on top of `1bd7747`.** Fixed: M19, M20, M21 and M22, each with tests that fail on the old code.
  Baseline: `react` 101 tests, types and build clean; nothing outside `react/` and the documents changed. New: L44,
  seen while trying them. No new sweep was made. Open: 1 partial (L8), 2 Medium, 18 Low, 3 test gaps.
- **2026-12-27, fixes on top of `6413a01` (`v0.2.0`).** Fixed: M17, M24, L8, L27 to L34, L36 to L44, T8, T9 and T10;
  L35 is left as it is, by decision. Each code fix has tests that fail on the old code. Baseline: Python 1397 tests at
  99%, `react` 108; ruff, format, lock and the web build clean. `chromium` and `workbench` are unchanged. No new sweep
  was made. Open: none.
- **2026-12-30, third review, at `e1b089f` (`v0.4.0`).** Baseline, from the release run on the same code: Python 2104
  tests pass at 99% coverage, ruff check and format and lock clean; `react` 210, `chromium` 1 and `workbench` 63 tests
  pass, types and builds clean. `npm audit`: 4 low in `react`, 2 moderate in `workbench` (development only), none in
  `chromium`. Nothing was open to re-check. Five review agents swept the tree, mostly what is new since `v0.2.0`: DICOM
  sending and the archive pages, Informatics, Sectra and the Rich editor's bar. New: 0 Critical, 0 High, 9 Medium,
  28 Low, 6 documentation, 6 efficiency or simplification, 6 test gaps. No regression of an earlier finding was seen;
  M25 comes of the fix for L31.
- **2026-12-30, fixes on top of `e1b089f`.** Fixed: M25 to M33, T11 and T12; T13 and T14 are partly done. Each code fix
  has tests that fail on the old code. Baseline: Python 2137 tests at 99% coverage, `react` 220; ruff, format, lock,
  types and the web build clean. `chromium` and `workbench` are unchanged. No new sweep was made. Open: 28 Low, 6
  documentation, 6 efficiency or simplification, 4 test gaps.
- **2026-12-31, fourth review, at `96580a3` (`v0.5.0`).** Baseline, from the release run on the same code: Python 2396
  tests pass at 99% coverage, ruff check and format and lock clean; `react` 248, `chromium` 1 and `workbench` 63 tests
  pass, types and builds clean. `npm audit`: 4 low in `react`, 2 moderate in `workbench` (development only), none in
  `chromium`. Of 44 open: A15 is fixed, 43 remain, and L56 and A14 are narrower. Five review agents swept the tree,
  mostly what is new since `v0.4.0`: Home Automation, the Echo button and the fixes for M25 to M33. New: 0 Critical, 0
  High, 5 Medium, 15 Low, 6 documentation, 4 efficiency or simplification, 5 test gaps. No earlier fault has come back,
  but the fixes for M26, M27, M30 and M31 are narrower than their titles (L83, L84, M35, L74), and L80 comes of the fix
  for M25. Open: 5 Medium, 43 Low, 11 documentation, 10 efficiency or simplification, 9 test gaps.
- **2026-12-31, fixes on top of `96580a3`.** Fixed: M34 to M38, L78, E13 and T17; T18 and T20 are narrower. The new and
  changed tests of behaviour fail on the old code; those of the new `turns` module have no old code to run on.
  Baseline: Python 2423 tests pass at 99% coverage, `react` 252; ruff, format, lock, types and the web build clean.
  `chromium` and `workbench` are unchanged. No new sweep was made. Open: 0 Medium, 42 Low, 11 documentation, 9
  efficiency or simplification, 8 test gaps.
- **2026-12-31, step 1 of the Low fixes, on top of `1bd90de`.** Fixed: L45 to L48 and L82 to L84; T21 is narrower. New,
  found while planning: L88. The new tests fail on the old code. Baseline: Python 2443 tests pass at 99% coverage;
  ruff, format and lock clean. `react`, `chromium` and `workbench` are unchanged. No new sweep was made. Open: 0
  Medium, 36 Low, 11 documentation, 9 efficiency or simplification, 8 test gaps.
- **2027-01-01, step 2 of the Low fixes, on top of `1da87c2`.** Fixed: L60, L63, L73 to L77, T18 and T19. The new page
  tests fail on the old code; those of the queue's new interface have no old code to run on. Tried in headless Chrome
  against a throwaway server and a stand-in Hue bridge. Baseline: `react` 270 tests, types and build clean; nothing
  outside `react/` and the documents changed. No new sweep was made. Open: 0 Medium, 29 Low, 11 documentation, 9
  efficiency or simplification, 6 test gaps.
- **2027-01-01, step 3 of the Low fixes, on top of `c5a55c0`.** Fixed: L61, L62, L64 (now confirmed) and L65. New, found
  while fixing: L89 and L90, fixed with them, and L91. There is a test of each fault fixed that fails on the old code.
  Tried in headless Chrome against a throwaway server. Baseline: `react` 282 tests, types and build clean; nothing
  outside `react/` and the documents changed. No new sweep was made. Open: 0 Medium, 26 Low, 11 documentation, 9
  efficiency or simplification, 6 test gaps.
- **2027-01-01, L91, on top of `08c5058`.** Fixed: L91, and L92, found while fixing it. Their tests fail on the old
  code. Tried in headless Chrome against a throwaway server. Baseline: `react` 285 tests, types and build clean; nothing
  outside `react/` and the documents changed. No new sweep was made. Open: 0 Medium, 25 Low, 11 documentation, 9
  efficiency or simplification, 6 test gaps.
- **2027-01-01, step 4 of the Low fixes, on top of `7440738`.** Fixed: L53, L54, L55, L80, L81 and T21. There is a test
  of each fault that fails on the old code. L80 and L81 were also tried with the command between two filesystems, and
  L54 and L55 in headless Chrome against a throwaway server. Baseline: 2457 Python tests, `react` 287; ruff, format,
  lock, types and builds clean. `chromium` and `workbench` are unchanged. No new sweep was made. Open: 0 Medium, 20 Low,
  11 documentation, 9 efficiency or simplification, 5 test gaps.
- **2027-01-01, step 5 of the Low fixes, on top of `aab4d82`.** Fixed: L50, L51, L52, L56, L57 and L58, and half of
  T14. There is a test of each fault that fails on the old code. Baseline: 2496 Python tests; ruff, format and lock
  clean. `react`, `chromium` and `workbench` are unchanged. No new sweep was made. Open: 0 Medium, 14 Low,
  11 documentation, 9 efficiency or simplification, 5 test gaps.
- **2027-01-01, step 6 of the Low fixes, on top of `c4c2c53`.** Fixed: L85, L86 and L87. There is a test of each
  fault that fails on the old code. The hubs are stand-ins on the loopback. Baseline: 2503 Python tests; ruff, format
  and lock clean. `react`, `chromium` and `workbench` are unchanged. No new sweep was made. Open: 0 Medium, 11 Low,
  11 documentation, 9 efficiency or simplification, 5 test gaps.
- **2027-01-01, step 7 of the Low fixes, on top of `ca8edb5`.** Fixed: L66 to L72. There is a test of each fault that
  fails on the old code. The scripts and the installer run on made-up repositories; no release, reset or install was
  run on this one. Baseline: 2527 Python tests; ruff, format and lock clean; 66 Workbench tests, typecheck and build
  clean. `react` and `chromium` are unchanged. No new sweep was made. Open: 0 Medium, 4 Low, 11 documentation,
  9 efficiency or simplification, 5 test gaps.
- **2027-01-01, step 8 of the Low fixes, on top of `3461f0f`.** Fixed: L59, L79 and L88, and L49 by documenting
  it. There is a test of each fault fixed in code that fails on the old code. The archives are stand-ins on the
  loopback, and PAM is faked. Baseline: 2549 Python tests; ruff, format and lock clean. `react`, `chromium` and
  `workbench` are unchanged. No new sweep was made. Open: 0 Medium, 0 Low, 11 documentation, 9 efficiency or
  simplification, 5 test gaps.
- **2027-01-01, step 1 of the open findings, on top of `7edec0c`.** Fixed: A11 to A14, A21 and T20, which the fix for
  L85 had closed. A21 was fixed in the code, with tests that fail on the old code. Baseline: 2552 Python tests at 99%
  coverage, `react` 287; ruff, format, lock and the web build clean. `chromium` and `workbench` are unchanged. No new
  sweep was made. Open: 6 documentation, 9 efficiency or simplification, 4 test gaps.
- **2027-01-01, step 2 of the open findings, on top of `68b1288`.** Fixed: A16, T15 and T16. The docs check's gap
  that A16 led to is fixed with it, with a test that fails on the old script. The new tests were run against broken
  copies of the scripts and caught each break. Baseline: 2566 Python tests at 99% coverage; ruff, format and lock
  clean. `react`, `chromium` and `workbench` are unchanged. No release, reset or push was run on this repository.
  No new sweep was made. Open: 5 documentation, 9 efficiency or simplification, 2 test gaps.
- **2027-01-01, step 3 of the open findings, on top of `44b64a5`.** Fixed: T13 and T14. The new tests were run
  against copies with a guard or a component broken, and caught each break. Baseline: 2550 Python tests at 99%
  coverage, fewer than before as one test of every route replaces 18 of single addresses; `react` 294; ruff, format,
  lock and the web build clean. `chromium` and `workbench` are unchanged. No new sweep was made. Open: 5
  documentation, 9 efficiency or simplification, 0 test gaps.
- **2027-01-01, step 4 of the open findings, on top of `877ecb0`.** Fixed: E7, E8 and E16. One test changed: it
  tried the cap of 20 problems with unknown keys, which are now one problem, so it tries it with 50 tags that are
  not text. Baseline: 2552 Python tests at 99% coverage; ruff, format and lock clean. `react`, `chromium` and
  `workbench` are unchanged. No new sweep was made. Open: 5 documentation, 6 efficiency or simplification, 0 test
  gaps.
- **2027-01-01, step 5 of the open findings, on top of `e34d1b8`.** Fixed: E9 and E15. Tests of the status pages,
  and of two late answers that no test covered, were written first and passed on the old code. A test of step 3
  that failed now and then, by typing before the saved settings were read back, now waits for them. Baseline: 304
  `react` tests; type check and web build clean; the status pages, launch, validation and archive search tried in
  headless Chrome against a throwaway server. `python`, `chromium` and `workbench` are unchanged. No new sweep was
  made. Open: 5 documentation, 4 efficiency or simplification, 0 test gaps.
- **2027-01-01, step 6 of the open findings, on top of `c18941c`.** Fixed: E10, E11, E12 (its teaching half accepted)
  and E14. Baseline: 2587 Python tests at 99% coverage; ruff, format and lock clean; archive images, a download,
  delete, move and the Caséta page tried in headless Chrome against a throwaway server and a stand-in hub. `react`,
  `chromium` and `workbench` are unchanged. No new sweep was made. Open: 5 documentation, 0 efficiency or
  simplification, 0 test gaps.
- **2027-01-01, step 7 of the open findings, on top of `2a9a0e1`.** Fixed: A17 to A20 and A22, by regenerating
  `ARCHITECTURE.md` and `IMPLEMENTATION_PROMPTS.md` from the source without reading the old ones, then checking
  each error against the new text. Their diagrams parse, and the names they quote are in the source. Baseline: no
  code changed and no tests were run. No new sweep was made. Open: 0 faults, 0 documentation, 0 efficiency or
  simplification, 0 test gaps.

## Critical

- **C1 [FIXED 2026-12-27] Decompressing a colour JPEG makes a copy that can't be drawn, and reports success.**
  `python/src/iamsupercb/dicom/transcode.py:137`. A JPEG image labelled `YBR_FULL_422`, the usual label, comes out with
  full-resolution pixels but keeps that label, which promises a third fewer bytes. C-GET, C-MOVE and `scu store` send it
  whenever an uncompressed syntax is chosen, and the listener prefers one; C-GET answers success. Fetched back into the
  archive that holds the good JPEG, it replaces it. Present in `v0.1.0`; no test uses such a source. Converting to RLE,
  JPEG-LS or JPEG 2000 is refused for the same reason (the reviewer's run). Fix: set `YBR_FULL` after decompressing;
  the reviewer tried it and every target then rendered as the source does. *Reproduced through the listener and
  `c_get`.*
  *Fixed:* The label is set to `YBR_FULL` after decompressing, and every target renders as the source does. JPEG 2000
  sources were already relabelled correctly. A copy already made with the old label is not repaired.

## High

- **H1 [FIXED 2026-12-26] The Rich editor rewrites what is typed in a `.txt` note.** `react/src/notes/NoteView.tsx:374`.
  Rich is offered for every note and the choice is remembered. Typing ` 2*3 [x]` in a `.txt` note saves
  `2\*3 \[x]`; existing text in an edited paragraph is escaped too, and edited lists are laid out again. Text in
  blocks not edited is kept. Fix: offer Rich for `.md` only. *Reproduced.*
  *Fixed:* Rich is now offered for `.md` notes only (`offersRich`, `react/src/notes/choice.ts`); `NoteView.test.ts` covers it.
- **H2 [FIXED 2026-12-27] One extra byte can stop the listener accepting anyone.**
  `python/src/iamsupercb/dicom/scp/server.py:430`. With the association limit full, an allowed caller sends its request,
  then one byte about 5 ms later, and keeps the socket open. The refusal is made while `_admitting` is held, and the
  library's `kill()` waits on a read that never ends, so every later caller gets no answer, also after the other
  associations are released. New with the fix for M4. Fix: decide under the lock and refuse after releasing it, with
  H3. *Reproduced.*
  *Fixed:* The refusal is made with the lock released.
- **H3 [FIXED 2026-12-27] A half-sent message is never timed out.** `python/src/iamsupercb/dicom/scp/server.py:252` accepts sockets
  with no timeout, and `server.py:271` takes it away after the TLS handshake. A caller that goes quiet mid-message, as
  one that loses power or network may, keeps its place: at the default, ten of them block everyone else. A `stop()`
  called meanwhile does not return, so after `disable` the status never answers. Both were in `v0.1.0`. Before a
  request, such a connection also outlasts `timeout`, against `dicom/README.md:163` (the reviewer's run). Fix: give
  accepted sockets a timeout; the reviewer found this frees the held places, and did not try `stop()` with it.
  *Reproduced.*
  *Fixed:* Every accepted socket has the `timeout` of the settings, for reads and writes alike, and `stop()` shuts
  what has not ended in 2 s. A caller that sends a byte just inside each `timeout` still keeps its place. The sockets
  the listener opens to a move destination are the library's, and were not changed or tried.
- **H4 [FIXED 2026-12-27] A save that ends late deletes the stored copy of what was typed since.**
  `react/src/notes/NoteView.tsx:182`. Press Save, open another note, come back and type before the save returns: the old
  view finds its own text unchanged and removes the draft, which by now holds the newer typing. The box still shows it,
  but leaving the note or reloading loses it, without asking. Needs a slow save. `v0.1.0` discarded the draft after
  every save; the fix since covers only staying on the note. Fix: remove the draft only if it still holds what was
  saved. *Reproduced in jsdom and headless Chrome.*
  *Fixed:* A save that ends late is taken in by whichever view of the note is open, so newer typing is kept and is
  not reported as overtaken. Tried in headless Chrome with both editors, against a made-up server.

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
- **M4 [FIXED 2026-12-27] Idle connections lock out allowed callers.** `python/src/iamsupercb/dicom/scp/server.py:247`.
  Sockets that send nothing count against `maximum_associations` (default 10) until they time out, and have no
  cap of their own: 300 added 355 threads. Matters when the listener is not on loopback and client certificates
  are not required. *Reproduced.*
  *Fixed:* The limit now counts only callers that asked. Connections that have not are capped at 32 from one address
  and 128 in all, the oldest closed first; with 300 silent sockets open a caller got in, beside about 70 threads.
  Those that are held still take processor time, as the library looks at each every millisecond.
- **M5 [FIXED 2026-12-26] Some `null` fields an earlier generation may have written are refused.**
  `python/src/iamsupercb/dicom/remote.py:78`, `python/src/iamsupercb/dicom/scp/settings.py:96`. Only an AE title's
  `transfer_syntaxes` and `repo_type` accept `null`. Refused: a move destination's `transfer_syntaxes`, a
  caller's `host`, the listener's `transfer_syntaxes`, `repo_type` and `tls_*`, and the sender's
  `transfer_syntaxes` and `tls_*`. A refused listener document stops the listener. That the old code wrote these
  is **not confirmed**: the copy tried in step 11 had neither a destination nor an any-host caller. *Refusal
  reproduced.*
  *Fixed:* Every field named here may be `null`, meaning unset (`null_is_unset`). Whether the old code wrote them is still not confirmed.
- **M6 [FIXED 2026-12-27] Anyone can forge log lines, when Microsoft sign-in is on.**
  `python/src/iamsupercb/fastapi/auth/methods/msal.py:111`. The callback's `?error=` value is logged raw (the
  MSAL library passes it through), newlines included, and this log is the only record of sign-ins. Fix: log it
  only if it looks like an error code. *Read; the reviewer reproduced it.*
  *Fixed:* Only an `error` shaped like a code is logged. Tried with the real library against a stand-in Microsoft.
- **M7 [FIXED 2026-12-27] A stalled Microsoft can stop the whole API.**
  `python/src/iamsupercb/fastapi/auth/methods/msal.py:46-53` sets no timeout, and `msal.py:71-76` builds the client
  under a lock. `/login` needs no sign-in, so waiting requests fill the thread pool. Fix: pass `timeout=`.
  *Read; the reviewer reproduced it with a simulated hang.*
  *Fixed:* A request to Microsoft gives up after 10 s (a connection that fails is tried twice), and while the client
  is being built other sign-ins are refused at once. Trading a code still holds its thread for that long. Tried only
  against a stand-in.
- **M8 [FIXED 2026-12-27] A session that is renewed never ends.** `python/src/iamsupercb/fastapi/auth/tokens.py:116-126`.
  Each refresh gives a new refresh token. Someone who uses a stolen one first keeps the chain; the owner's
  sign-out with the old token does not end it, and neither does a password change. A user removed in Entra keeps
  renewing. Fix: end the chain when a used token comes back, and give it a maximum age. *Read; the reviewer
  reproduced the stolen-token case.*
  *Fixed:* A used token that comes back ends the sign-in, so does signing out with any token of it, and a sign-in can
  be renewed for 30 days at most. Still so: a password change ends nothing, a user removed in Entra renews until the
  30 days are up, and so does whoever took a token whose owner never uses it again. A used token that has expired
  (7 days) no longer ends the sign-in by coming back to be renewed; signing out with it does.
- **M9 [FIXED 2026-12-26] Ctrl+S just after typing rebuilds the Rich editor.** `react/src/notes/NoteView.tsx:149`,
  `react/src/notes/RichEditor.tsx:53`. The save is right, but the cursor, undo history and focus are lost, so
  further typing goes nowhere. *Reproduced.*
  *Fixed:* The editor records the text it hands over, so that text coming back no longer starts it over. The cursor is
  also put back after a save: the editor is read-only meanwhile, which in a real browser takes the cursor away.
- **M10 [FIXED 2026-12-26] A picture added in the Rich editor can vanish without a message.**
  `react/src/notes/NoteView.tsx:184`, `react/src/notes/rich.ts:109`. If the note is switched or the editor rebuilt
  while it uploads, the file is stored and never linked. *Reproduced.*
  *Fixed:* A picture whose editor has been taken down goes into the note's text through `arrivals.ts`, at the end.
  Also fixed, found while fixing: a picture that arrived while a save was on its way was dropped when the save
  returned. A note not opened again before the tab reloads still keeps the picture unlinked, as in M11.
- **M11 [FIXED 2026-12-26] A late upload in the plain editor overwrites newer unsaved text.**
  `react/src/notes/NoteView.tsx:197-209`. Paste a picture, open another note, come back and type: when the upload
  ends, it writes its old copy of the text over the new. Needs a slow upload. *Reproduced.*
  *Fixed:* The link now goes into the note's text as it is when the upload ends (`react/src/notes/arrivals.ts`). A note not opened again before the tab reloads keeps the picture unlinked.
- **M12 [FIXED 2026-12-26] "Copy image" then paste in the Rich editor does not attach the picture.**
  `react/src/notes/rich.ts:81`. The clipboard holds both HTML and a file, the HTML wins, and the note gets a link
  to the other site, which the page then refuses to show. *Reproduced with a simulated clipboard.*
  *Fixed:* A paste whose HTML is one picture and no text attaches the file. Other HTML is pasted as before.
- **M13 [FIXED 2026-12-26] Each keystroke fetches every picture again in the plain editor's preview.**
  `react/src/notes/NotesBrowser.tsx:75`, `react/src/notes/Preview.tsx:76`. A new `follow` function each render
  remounts every picture and diagram: 10 keystrokes made 10 more image requests. *Reproduced.*
  *Fixed:* The preview keeps `onOpen` in a ref, so a new one no longer remounts anything.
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
- **M16 [FIXED 2026-12-26] `hard-reset-git-repo` can destroy stashes.** `.claude/skills/hard-reset-git-repo/SKILL.md:22-24`.
  It checks branches, remotes and status, not `git stash list` or tags, and deleting `.git` loses them. *Read.*
  *Fixed:* `reset-check.sh` makes stashes and other worktrees a reason to stop, and names the tags that would be lost.
- **M17 [FIXED 2026-12-27] Disabling the listener does not end a TLS connection that has not shaken hands.**
  `python/src/iamsupercb/dicom/scp/server.py:388`. `stop()` ends only what already has an association. A caller that had
  connected can still shake hands and store, with status 0, after `disable` or (read) after every AE title is removed.
  Fix: also shut down the waiting sockets. *Reproduced.*
  *Fixed:* `disable`, and removing every AE title, also end each connection still waiting to ask.
- **M18 [FIXED 2026-12-27] A password in a URL that begins with `#` or `?` is shown.** `python/src/iamsupercb/config.py:44`.
  `config show` and `GET /api/core/config/{name}` print it. `v0.1.0` hid it: broken by the fix for L6. Also shown, as
  before: the password after a user name that holds `@`, and a token given as `https://<token>:@host`. Fix: apply the
  earlier pattern as well. *Reproduced.*
  *Fixed:* All three are hidden. A password of digits followed by `/` still passes for a port when the URL has one,
  as in `user:2024/x@host`, and a token written as `<token>:x-oauth-basic@host` still shows.
- **M19 [FIXED 2026-12-27] A picture in the Rich editor replaces what is selected when its upload ends.**
  `react/src/notes/rich.ts:123`. With nothing clicked yet, "Add picture" on a note starting with `---` replaces that
  line, which breaks its front matter; after Ctrl+A during an upload only the picture is left. Undo brings the text
  back. `react/README.md:31` says the picture goes where the cursor was. Fix: remember the place when asked, and insert
  there without replacing. *Reproduced in headless Chrome (the `---` case; the reviewer the other).*
  *Fixed:* The place is remembered when the picture is asked for and nothing is replaced; with no cursor put yet, it
  goes at the end. Tried in headless Chrome.
- **M20 [FIXED 2026-12-27] Share or Make private during a Rich upload loses the picture.** `react/src/notes/NoteView.tsx:357`, `:414`.
  The button stays on, and the link is queued under the old visibility, which nothing reads: the file is stored, never
  linked, and nothing says so. What is left of M10. Fix: disable the button while uploading, or carry the link across.
  *Reproduced.*
  *Fixed:* The button is off while a picture of the note is on its way, also in a view opened meanwhile.
- **M21 [FIXED 2026-12-27] The plain editor attaches a picture instead of pasting the text that came with it.**
  `react/src/notes/NoteView.tsx:247`. Spreadsheet cells put text, HTML and a picture on the clipboard, and the text is
  not pasted. M12's rule was applied to the Rich editor only. Fix: take the file only when there is no text of its own.
  *Reproduced with a simulated clipboard.*
  *Fixed:* Both editors judge a paste the same way. Tried in headless Chrome with real pastes.
- **M22 [FIXED 2026-12-27] Dragging a picture to move it in the Rich editor uploads a copy.** `react/src/notes/rich.ts:135`. Chrome
  puts a file on a dragged picture, so it is uploaded and inserted where dropped, and the original stays. Fix: clear the
  drag's files when it starts inside the editor. *Reproduced in headless Chrome, not in a desktop browser.*
  *Fixed:* The files are taken off such a drag, so the picture is moved; a file dropped from outside is still
  attached. Tried in headless Chrome, and by hand on 2026-12-27: picture paste and drag in the Rich editor.
- **M23 [FIXED 2026-12-27] The next minor release drops the only branch holding `v0.1.0`'s history.**
  `.claude/skills/squash-funday-to-evolution/SKILL.md:100`. `git branch -f funday-backup funday` moves the branch off 14
  commits that no other branch or tag holds, which git may prune after about 30 days. Their files are in the `v0.1.0`
  commit, and the skill says it replaces the branch, so no file content is lost. L26 was fixed for closing a generation
  only. Fix before the release: `release.sh backup funday`. *Read; the reviewer reproduced it on a copy.*
  *Fixed:* The skill backs up through that script. On a copy of this repository it kept the older branch as
  `funday-backup-2198ec5`.
- **M24 [FIXED 2026-12-27] The printed force-push can delete commits on `origin/funday`.**
  `.claude/skills/squash-funday-to-evolution/SKILL.md:94`, `:168`; the same in `squash-evolution-to-main`. The skill
  fetches, compares only `evolution`, and prints `--force-with-lease`, which a fetch just before satisfies, so a commit
  pushed from elsewhere is dropped. There is none now. Fix: stop if `origin/funday` holds a commit that `funday` and its
  backup lack. *Read.*
  *Fixed:* `release.sh check-remote` stops when `origin` holds a commit that neither the branch nor a backup of it
  holds. Both squash skills run it, and the force-push it prints names the commit it expects to replace.
- **M25 [FIXED 2026-12-30] Notes can't be saved when the data folder is reached through a link.**
  `python/src/iamsupercb/notes/store.py:273`, `python/src/iamsupercb/permissions.py:36`. The file's folder is resolved
  and `within` is not, so `chain.index(within)` raises. With `$HOME`, `XDG_DATA_HOME`, a profile folder or the notes
  folder a link, every note save and picture upload ends in a `500`, or a traceback on the command line. Nothing is
  overwritten, and registered folders are not affected. In `v0.3.0` and `v0.4.0`, from the fix for L31. Fix: resolve
  both before comparing. The reviewer rated it High; nothing is lost, so it is Medium here. *Reproduced with a linked
  `XDG_DATA_HOME`.*
  *Fixed:* The folder a file goes in and the one that must exist are compared with links followed in both, for a save
  and for a move between private and shared.
- **M26 [FIXED 2026-12-30] A `scu` filter outside Latin-1 is sent as `?`, which matches anything.**
  `python/src/iamsupercb/dicom/filter_options.py:41`. No character set is named, so `山田` goes as `??` and `ID-Ł` as
  `ID-?`. `scu find --patient-name 山田` also lists a patient `Li` (the reviewer's run against the listener). With
  `get` or `move`, a system that honours wildcards there would fetch or move other patients; raise to High if one is
  found. Fix: name `ISO_IR 192`, or refuse the value, as `python/src/iamsupercb/informatics/query.py:91` does.
  *Reproduced: the bytes sent.*
  *Fixed:* A query that holds more than ASCII names its character set, `ISO_IR 100` where that will do and else `ISO_IR
  192`. A filter that is not text is refused before anything is sent. Not tried against a system that lacks UTF-8.
- **M27 [FIXED 2026-12-30] `scu store` skips linked subfolders and reports success.** `python/src/iamsupercb/dicom/scu/cli.py:165`.
  `os.walk` does not follow a link to a folder, so its files are never sent and nothing is counted as failed. Fix:
  follow it, guarding against loops, or count it as failed. *Reproduced on the walk.*
  *Fixed:* A linked folder is named and counted as failed, unless what it leads to is sent anyway. It is not followed,
  as it may lead to other patients' files (`DECISIONS.md`).
- **M28 [FIXED 2026-12-30] An enhanced multi-frame image is drawn without its window and rescale.**
  `python/src/iamsupercb/dicom/render.py:80`. Only top-level tags are read; Enhanced CT and MR keep these in the
  functional groups. The picture is stretched from its lowest to its highest value instead, and `--center` and
  `--width` are read against stored values, not Hounsfield units (read, not run). Fix: take them from the frame's
  shared or per-frame groups. *Reproduced.*
  *Fixed:* The rescale and window of the shared and then the frame's own group are used where the image has them there.
- **M29 [FIXED 2026-12-30] A launch drops a patient ID when its integration id is blank.**
  `python/src/iamsupercb/vendors/sectra/launcher/request.py:74`, `python/src/iamsupercb/vendors/sectra/launcher/url.py:55`.
  With only the accession group configured, a launch given both opens by accession alone, so a mistyped accession is not
  caught by the patient. A body whose `mrn_integration_id` is spaces does the same. A test
  (`python/tests/vendors/test_launcher_url.py`) asserts the drop, so it may be meant; `DECISIONS.md` does not say. Fix:
  refuse an identifier that has no integration id. *Reproduced.*
  *Fixed:* An identifier with no integration id, from the launch or the settings, is refused, and a blank id takes the
  one in the settings. So a site with one group set can no longer launch a worklist or teaching entry that holds both
  identifiers (`DECISIONS.md`).
- **M30 [FIXED 2026-12-30] One signed-in request can stall the server and take gigabytes of memory.**
  `python/src/iamsupercb/fastapi/app.py:37`, `python/src/iamsupercb/informatics/teaching.py:112`. A `422` lists every
  error, and `tags` has no limit: a 2 MB body of wrong tags gave a 91 MB answer, 1.1 GB more memory and `/health`
  silent for 2.6 s. A body with many unknown keys does the same. In `multitude` anyone signed in can send it. Fix: cap
  the errors answered, give `tags` a `max_length`, and set a small body limit that the note routes raise. *Read; the
  reviewer reproduced it.*
  *Fixed:* A body is at most 512 KiB, but for a note (6 MiB, what 1 MiB of text can be as JSON) and a picture (11 MiB).
  A refusal lists at most 20 problems, `tags` takes at most 100 items, and a note route says once that there are too
  many keys. Validating the worst bodies still taken costs at most 0.3 s and 50 MiB (measured in Pydantic, without
  FastAPI's copy of each error: 512 KiB of unknown keys, or a 6 MiB note body).
- **M31 [FIXED 2026-12-30] A delete, copy or move that ends late takes the user back and drops what they typed.**
  `react/src/pages/core/dicom/Archives.tsx:43`, `react/src/dicom/archives/Actions.tsx:41`, `:87`. The address is set
  even if the page was left for another page or profile. Deleting or sharing a note does the same
  (`react/src/notes/NoteView.tsx:259`, `:267`). Fix: go there only if the view is still up. *Read; the reviewer
  reproduced it.*
  *Fixed:* Only a user still where they asked is taken on. What ends later is said where they now are, and the archive
  list shown is read again. A new note is opened on the same rule.
- **M32 [FIXED 2026-12-30] A teaching case being written is lost without asking.**
  `react/src/pages/core/informatics/Teaching.tsx:181`, `:303`, `react/src/App.tsx:84`. Leaving the page, switching
  profile, Cancel or closing the tab drops the form: only note drafts are asked about. Fields also stay editable during
  a save, and what is typed then is discarded. Fix: ask, and disable the fields while busy. *Read; the reviewer
  reproduced it.*
  *Fixed:* A case being written is kept in memory while the app is open, so leaving the page or changing profile loses
  nothing and asks nothing. Cancel, Sign out and closing or reloading the tab ask. The fields are locked while it is
  saved, also in a view made after leaving.
- **M33 [FIXED 2026-12-30] The commit and release checks miss the tests that guard a change.**
  `.claude/skills/commit-funday-session/SKILL.md:84`, `:90`, `.claude/skills/squash-funday-to-evolution/SKILL.md:119`,
  `:122`. Checks are picked by folder. A change to `react/src/contract.json` runs only the web tests, which passed with
  a broken path that `python/tests/api/test_contract.py` catches. A change to `.claude/` or `.dotfiles/` counts as
  having no test, though `python/tests/test_release_scripts.py` covers both and a release then runs `release.sh`; a
  `LICENSE` copy skips `test_licenses.py` (read). Fix: name these paths and their tests. *Read; the reviewer reproduced
  the contract case.*
  *Fixed:* Both skills name these paths and their tests, and `react/index.html` with `test_spa.py`;
  `test_release_scripts.py` checks that they do.
- **M34 [FIXED 2026-12-31]** The listener accepts compressed (deflated) messages and inflates them with no limit.
  `python/src/iamsupercb/dicom/scp/server.py:161`, `python/src/iamsupercb/dicom/receive.py:32`,
  `python/src/iamsupercb/dicom/scp/find.py:45`, `get.py:28`, `move.py:69`. A query of about 200 KB that holds 200 MB of
  zeros took the listener's peak memory from 72 MB to 679 MB, and a store of the same size took it to 474 MB. The
  stored file costs about 400 MB each time it is read again (`python/src/iamsupercb/dicom/repo/files.py:92`). It takes
  a caller the listener admits, and a few larger messages could end the server. Setting `transfer_syntaxes` narrows
  storage only, not queries. Fix: don't offer Deflated on the listener, or inflate with a limit. *Reproduced for C-FIND
  and C-STORE; C-GET and C-MOVE are read.*
  *Fixed:* The listener offers no syntax that pynetdicom would inflate, for queries or storage, whatever
  `transfer_syntaxes` lists, so a caller offering only Deflated is refused that context. Sending to move destinations
  is unchanged, and our own `scu` commands still offer Deflated to the systems they call. Run again with a store: the
  old listener accepted it (`0x0000`), the new one refuses the association.
- **M35 [FIXED 2026-12-31]** Saving a note has its body read and parsed before the caller is checked, so anyone who can
  reach the server can make it hold megabytes without signing in. `python/src/iamsupercb/fastapi/api/notes.py:132`,
  `:137`. With no token, bad JSON answers `422` where other routes answer `401`, and a 5.7 MiB body of empty objects
  raised peak memory by 146 MB. Eight at once took it from 78 MB to 1.19 GB and left `/api/core/health` silent for 1.85
  s (the reviewer's run). The 6 MiB limit of M30 holds. Fix: take the body in a dependency after the sign-in check, as
  the picture route does, then validate it. *Reproduced.*
  *Fixed:* The note routes sign the caller in before FastAPI reads the body (`fastapi/api/notes.py`; `signed_in` in
  `fastapi/auth/dependencies.py`). Run again with no token: bad JSON answers `401`, and the 5.7 MiB body takes the
  server's peak memory from 65 to 66 MB, where the old code reached 213 MB. A body over the note limit that states its
  length is still answered `413`, unread. Someone signed in can still send several large notes at once.
- **M36 [FIXED 2026-12-31]** The queue that keeps a home page's commands in order belongs to one view, so leaving the
  page and coming back goes round it. `react/src/home/useHome.ts:65`, `:105`, `:119`. With a command still unanswered,
  a new one for the same thing is sent at once and the older queued one lands after it; Stop can't drop a queued shade
  position, which is then sent after the Stop. `docs/DECISIONS.md:193` says changes to one thing go one at a time, the
  latest last. Fix: keep one queue per profile for the whole app, and drop it on sign-out. *Reproduced in jsdom.*
  *Fixed:* One queue for the whole app, keyed by profile, vendor, kind and ID, and forgotten on sign-out. All who ask
  about one thing get one promise, which ends when everything asked has been sent. Leaving and coming back, Stop after
  coming back, and signing out are tested.
- **M37 [FIXED 2026-12-31]** A hub that stops answering can stall the whole server.
  `python/src/iamsupercb/vendors/philips/hue/client.py:93`,
  `python/src/iamsupercb/vendors/lutron/caseta/client.py:162`. Requests wait for the hub's lock with no limit, each
  holding one of the server's 40 worker threads. With 45 requests for a silent bridge (`timeout` 2 s), `/api/profiles`
  took 9.1 s to answer; at the default 10 s it would take longer. The web page doesn't ask again while one is
  unanswered, so it takes many tabs or a script, from anyone signed in. Fix: give up on the lock after a short wait and
  answer that the hub is busy. *Reproduced.*
  *Fixed:* `home/turns.py`, used by both clients: one request at a time to a hub, at most 8 waiting, none longer than
  the hub's `timeout`. One refused gets the client's own error ("busy ... try again"). Run again with a silent bridge
  (`timeout` 10 s) and 45 requests: `/api/profiles` answered in 0.04 s, where the old code gave nothing in 15 s; 43
  were told the bridge is busy and 2 that it did not answer. Each stuck hub can still hold 9 of the 40 threads.
- **M38 [FIXED 2026-12-31]** One hub that is off or not paired fails every `home` command, the other hub's too.
  `python/src/iamsupercb/home/cli.py:78`, `:121`, `:160`, `:185`. With the Hue bridge away, `show`, `set`, `fan`,
  `shade` and `scene` for Caséta things exit 1 with the Hue error and send nothing. `--vendor lutron` gets past it, but
  `show` has no `--vendor`. The web does not let one hub hide the others (`docs/DECISIONS.md:189`). Fix: note the hub
  that can't be asked and go on with the rest. *Reproduced.*
  *Fixed:* `home/cli.py` asks each hub inside its own `try`. A hub that is off, not paired or has settings that don't
  fit is left out, with a line on stderr. `show` lists the rest and exits 1; `set`, `scene`, `fan` and `shade` act on a
  name found on a hub that answers and exit 0. So where two hubs have the same name and one is away, only the other is
  switched. Run again with the Hue bridge away: `show` lists the Caséta hub and `set --room Kitchen --off` switches it.

## Low/Informational

- **L1 [FIXED 2026-12-26]** Two processes can create profiles that differ only in case.
  `python/src/iamsupercb/profiles.py:51-55`. *Read; the reviewer reproduced it with a forced race.*
  *Fixed:* A lock is held while the name is looked for and the folder made.
- **L2 [FIXED 2026-12-26]** A failed private-key write leaves a truncated file, a traceback, and then "exists already".
  `python/src/iamsupercb/permissions.py:49-55`. *Read; the reviewer reproduced it.*
  *Fixed:* A file that isn't written whole is removed, and the failure is one line.
- **L3 [FIXED 2026-12-27]** A very deeply nested config document ends `config show` in a `RecursionError`.
  `python/src/iamsupercb/config.py:206-221`. Only a hand-edited file gets there. *Reproduced.*
  *Fixed:* A config document may nest 100 deep; a deeper one is refused in one line.
- **L4 [FIXED 2026-12-26]** `core config set notes` can overwrite a location added at the same moment: `changing` locks only
  `dicom_scp`. `python/src/iamsupercb/documents.py:59-65`. *Read.*
  *Fixed:* Replacing `notes` takes the lock that adding and removing a location take.
- **L5 [FIXED 2026-12-27]** A notes location or AE title named `private`, `token` or `secret` is shown as `<redacted>` whole.
  `python/src/iamsupercb/config.py:214`. *Reproduced.*
  *Fixed:* The names of notes locations and AE titles are no longer taken for the names of secrets.
- **L6 [FIXED 2026-12-27]** Redaction misses keys `pwd` and `smtp_pass`, a token used as a URL's user name, a URL password
  containing `/`, and a `Bearer` value. `python/src/iamsupercb/config.py:21-35`. The word list is inherited.
  *Reproduced.*
  *Fixed:* `pwd` and `pass` count as whole words, and the three other shapes are hidden.
- **L7 [FIXED 2026-12-27]** `<app> <group> --help` creates the data folders. `python/src/iamsupercb/commands.py:146-165`. Known
  since step 3. *Read.*
  *Fixed:* The data folders are made when first used, not when an app is chosen.
- **L8 [FIXED 2026-12-27]** The Microsoft allowed list also matches `preferred_username` and `email`, which can change.
  `python/src/iamsupercb/fastapi/auth/methods/msal.py:25`. Inherited; needs a real tenant to judge. *Read.*
  *Fixed:* Only `oid` and `upn` are matched, and a refusal logs the object ID. A list of names that are not `upn`
  admits nobody now. A sign-in admitted by such a name before can still renew while the name stays listed. Not tried
  against a real tenant.
- **L9 [FIXED 2026-12-27]** A `422` for a bad transfer syntax repeats what was sent, against the promise at
  `python/src/iamsupercb/fastapi/app.py:37`. From `python/src/iamsupercb/dicom/transfer_syntaxes.py:29`. *Read.*
  *Fixed:* A model's refusal of a transfer syntax quotes nothing. The command line's `--transfer-syntax` still does.
- **L10 [FIXED 2026-12-27]** The server answers nothing while "Stop the server?" is open.
  `python/src/iamsupercb/fastapi/server.py:66`. *Read; the reviewer reproduced it.*
  *Fixed:* The answer is read through the server's event loop, so requests are answered while the question is open.
  A second signal still means yes, and an input that is a file or `/dev/null` does too.
- **L11 [FIXED 2026-12-27]** An installed package under a folder that has its own `react/package.json` serves that project's
  build. `python/src/iamsupercb/fastapi/spa/__init__.py:35-40`. *Read.*
  *Fixed:* Only a package run from `python/src` of a repository serves its `react/dist`.
- **L12 [FIXED 2026-12-26]** A shared note is left with no owner if the owner record fails after the file is written or moved.
  `python/src/iamsupercb/notes/store.py:328-330` and `385-387`. *Reproduced.*
  *Fixed:* The creator is recorded before the note is written or moved, and the record taken back if that fails.
- **L13 [FIXED 2026-12-26]** `notes edit` deletes the typed copy on Ctrl+C or a failing editor.
  `python/src/iamsupercb/notes/cli.py:145-157`. *Reproduced.*
  *Fixed:* The editor's copy is kept, and its place printed, whenever it differs from the note and was not saved.
- **L14 [FIXED 2026-12-26]** Checking out a note that can't be read fails but keeps the lock for 8 hours.
  `python/src/iamsupercb/notes/store.py:443-448`. *Reproduced.*
  *Fixed:* The note is read before the check-out is recorded.
- **L15 [FIXED 2026-12-26]** A study folder replaced by a link is found by `exists` but not by queries, and storing the
  instance under another study deletes the file through the link.
  `python/src/iamsupercb/dicom/repo/hierarchical.py:27`, `filesystem.py:77`. Needs a hand-made link.
  *Reproduced.*
  *Fixed:* A linked study or series folder is not part of the archive: nothing is found, stored or removed through it.
- **L16 [FIXED 2026-12-26]** A reload within 200 ms of typing in the Rich editor loses it without asking.
  `react/src/notes/rich.ts:94`. *Reproduced.*
  *Fixed:* The page tells the editor to write out what it holds before it asks whether it may be left. The editor
  also does so when the cursor leaves it.
- **L17 [FIXED 2026-12-26]** After a session ends, closing the tab drops unsaved drafts without asking.
  `react/src/App.tsx:85-91`. *Reproduced.*
  *Fixed:* The question is asked whether or not someone is signed in, for any unsaved text the tab holds.
- **L18 [FIXED 2026-12-26]** Pasting Markdown with an outside picture into the Rich editor puts that address on an `<img>`.
  The served page's content policy blocks the request; the development server has none.
  `react/src/notes/rich.ts:73-95`. *Read; the reviewer reproduced it.*
  *Fixed:* The elements made from pasted Markdown are made in a document apart from the page, so none asks for its
  address.
- **L19 [FIXED 2026-12-27]** Workbench: pressing Start while a Stop is still ending the old process group loses track of the
  new process. `workbench/src/core/processes.ts:144` deletes by key. The window is about the grace time. *Read.*
  *Fixed:* A stop forgets only the command it stopped.
- **L20 [FIXED 2026-12-27]** Workbench: closing the window can leave a server running, when it does not end on `SIGTERM` at
  once. The grace before `SIGKILL` (`workbench/src/core/processes.ts:80`) is 5 s, all the time VS Code allows.
  *Read; the reviewer saw `solitude serve` alive after 7 s with a request still arriving.*
  *Fixed:* On window close each has 2 s before `SIGKILL`, a stop already under way included, and so is what a command
  left running when it ended by itself. The Stop button still gives 5 s. With a real `solitude serve` and a request
  still arriving, closing took 5.1 s before and 2.1 s now.
- **L21 [FIXED 2026-12-26]** `install-ubuntu.sh --check` can download Python when none that fits is installed.
  `.dotfiles/install-ubuntu.sh:90`. Fix: `UV_PYTHON_DOWNLOADS=never`. *Read; the reviewer reproduced it.*
  *Fixed:* `--check` sets `UV_PYTHON_DOWNLOADS=never`. It also no longer reports the Python packages missing after a
  version bump.
- **L22 [FIXED 2026-12-27]** The Workbench health probe has an idle timeout but no deadline, so a slow answer stops the
  panel refreshing. `workbench/src/core/server.ts:54-91`. *Read; the reviewer reproduced it.*
  *Fixed:* The whole answer has 1.5 s, however it arrives.
- **L23 [FIXED 2026-12-27]** A task that can't start shows only a failed mark: the error is dropped.
  `workbench/src/vscode/tasks.ts:52-55` resolves before it rejects. *Read.*
  *Fixed:* The task's promise is rejected before it can be resolved, so the reason is shown.
- **L24 [FIXED 2026-12-27]** The Log and Terminal icons are clipped: drawn to 24 units, shown in a 16-unit box.
  `workbench/src/core/icons.ts:45`. *Read.*
  *Fixed:* Those two shapes have a box of their own. Looked at in headless Chrome.
- **L25 [FIXED 2026-12-26]** `scan-secrets.sh` reports no secrets when `git diff` fails, and misses a file renamed to a key
  name. `.claude/scripts/scan-secrets.sh:20-31`. *Read; the reviewer reproduced it.*
  *Fixed:* A diff that can't be made ends in exit 2, and a renamed file is listed under its new name. Two more ways it
  passed a token, found while fixing, are closed too: with `color.ui=always` set in git, and on a line that is not
  UTF-8. No tracked file here is like that and git has no colour setting.
- **L26 [FIXED 2026-12-26]** Closing a generation replaces `funday-backup`, losing the last release's commit-by-commit copy.
  `.claude/skills/squash-evolution-to-main/SKILL.md:79`. It says so and shows the old tip. *Read.*
  *Fixed:* Both backups are made by `release.sh backup`, which first keeps an older one that would lose commits as
  `<branch>-backup-<commit>`.
- **L27 [FIXED 2026-12-27]** A hand-made link in a shared notes folder lets another user take over a note.
  `python/src/iamsupercb/notes/store.py:244`, `:256`. The creator is recorded by the path asked for, so `alias/plan.md`
  has none: whoever checks it out may make it private or delete it. Fix: refuse when the resolved path differs.
  *Reproduced.*
  *Fixed:* The creator of a shared note is recorded and checked under the note's real path, so a linked folder stays
  usable.
- **L28 [FIXED 2026-12-27]** A note whose name is 249 bytes or more reports failure when shared or deleted, though it was.
  `python/src/iamsupercb/notes/store.py:397`, `:482`. `<name>.assets` is too long a name. Sharing also leaves the
  check-out recorded under the old place. *Reproduced.*
  *Fixed:* A note whose assets folder can't be named has none, so sharing and deleting it succeed.
- **L29 [FIXED 2026-12-27]** Adding a notes location whose folder name is not UTF-8 ends in a traceback.
  `python/src/iamsupercb/notes/locations.py:107`. *Reproduced.*
  *Fixed:* Such a folder is refused in one line.
- **L30 [FIXED 2026-12-27]** Any failed write in the data folder, a full disk included, says it "can't keep that file private".
  `python/src/iamsupercb/notes/store.py:277`. *Reproduced.*
  *Fixed:* A failed write gives the system's own reason.
- **L31 [FIXED 2026-12-27]** A deleted profile comes back, empty, when a view opened before the deletion saves.
  `python/src/iamsupercb/notes/locks.py:27`. The save fails, but the folder is made again. Fix: pass `within=` to
  `make_private_dirs`, as for M1. *Reproduced.*
  *Fixed:* A view of a deleted profile makes none of its folders again.
- **L32 [FIXED 2026-12-27]** A used refresh token can be traded again at the moment it expires.
  `python/src/iamsupercb/fastapi/auth/stores.py:78`. Expiry is checked before the lock, and the record of its use is
  dropped after it. Needs a stolen, used token and timing to the millisecond. Fix: refuse an expired one under the
  lock. *Reproduced with a stand-in clock.*
  *Fixed:* An expired token is refused under the lock that records its use.
- **L33 [FIXED 2026-12-27]** A background server sent `kill -INT` stops when someone next types in that shell.
  `python/src/iamsupercb/lifecycle.py:76`. It reads a terminal it does not own, and job control stops it. `input()`
  would have been stopped too. Fix: take it as yes when not in the foreground. *Reproduced.*
  *Fixed:* A server in the background is not asked and stops. Tried on a real terminal.
- **L34 [FIXED 2026-12-27]** `dicom scp serve` ignores setting changes while "Stop?" is open.
  `python/src/iamsupercb/lifecycle.py:104`. After `disable` the port stays open until the question is answered. Fix:
  wait with a timeout and keep calling `tick`. *Reproduced.*
  *Fixed:* The question is read without blocking, and changes are followed while it is open.
- **L35 [ACCEPTED 2026-12-27]** A renewal whose answer is lost, or a reload during it, ends the sign-in. `react/src/api.ts:76`. The tab
  still holds the used token and sends it again (M8). Drafts stay. Fix: allow an immediate repeat on the server, or
  record it in `DECISIONS.md`. *Read; the reviewer reproduced it.*
  *Kept as it is:* a short time in which a used token still works would serve a stolen one too. Recorded in
  `DECISIONS.md` and the README.
- **L36 [FIXED 2026-12-27]** Drawing a diagram fetches outside pictures where there is no content policy.
  `react/src/notes/Mermaid.tsx:20`. The served build blocks it; the development server does not, and
  `docs/DECISIONS.md:108` says a diagram loads nothing. Fix: put the image policy in `index.html` too. *Read; the
  reviewer reproduced it.*
  *Fixed:* `react/index.html` carries the served rule for pictures. Tried against `npm run dev` in headless Chrome,
  with and without it. A diagram that names an outside picture is shown as one that can't be drawn.
- **L37 [FIXED 2026-12-27]** A pasted or dropped picture is lost, without a word, if the text around it is replaced during the
  upload. `react/src/notes/rich.ts:135`. The library's placeholder goes with the text. Fix: insert it as for M19.
  *Reproduced.*
  *Fixed:* The Rich editor takes picture files itself, so their places last through any change. Tried in headless
  Chrome, with a dropped file and with a paste on a slowed connection.
- **L38 [FIXED 2026-12-27]** A link appended to a note without a final newline can vanish from view.
  `react/src/notes/arrivals.ts:44`. After a table it is an extra cell; after a code fence it is code. Fix: add a
  newline first. *Reproduced.*
  *Fixed:* An empty line goes before a link appended after what could take it in: a table, code or HTML.
- **L39 [FIXED 2026-12-27]** A draft equal to the saved note can't be discarded. `react/src/notes/NoteView.tsx:105`. If a save's
  answer is lost and saving again meets a `409`, no "Discard changes" is offered, yet the tab counts it as unsaved.
  Fix: forget a draft equal to the note just read. *Reproduced.*
  *Fixed:* A kept copy that matches the note just read is dropped.
- **L40 [FIXED 2026-12-27]** `"tls": null` on a move destination stops the listener. `python/src/iamsupercb/dicom/remote.py:96`.
  `allowed_callers`, `move_destinations`, `allow_any_caller`, `enabled` and `min_free_mb` refuse `null` too, though
  `dicom/README.md:147` says any field that may be left out may be `null`. *Reproduced.*
  *Fixed:* `null` is accepted wherever a field may be left out, apart from the listener's own fields that the README
  now says refuse it.
- **L41 [FIXED 2026-12-27]** `null` in a settings `PATCH` resets the setting. `python/src/iamsupercb/fastapi/api/core/dicom.py:126`.
  `{"transfer_syntaxes": null}` turns a list of accepted syntaxes into all of them. The command line can't send it.
  Fix: refuse `null` there. *Reproduced at `change_settings`; the route is read.*
  *Fixed:* A change over the web refuses `null`.
- **L42 [FIXED 2026-12-27]** The secret scan passes some secrets. `.claude/scripts/scan-secrets.sh:27-31`. It misses key files with
  non-ASCII names (git quotes them) or upper-case suffixes, and a token in a binary file. Fix: `core.quotePath=false`,
  `grep -i` on names, `--text` on the diff. *Reproduced.*
  *Fixed:* Names are read unquoted and in either case, and a binary file is read as text.
- **L43 [FIXED 2026-12-27]** The release script tests can commit to the real repository.
  `python/tests/test_release_scripts.py:29`. They pass on `GIT_DIR`, which git sets for hooks and `rebase -x`; this
  repository has no hook now. Fix: drop every `GIT_*` variable. *Read; the reviewer reproduced it on a copy.*
  *Fixed:* The tests drop every `GIT_*` variable.
- **L44 [FIXED 2026-12-27]** The Rich editor writes `<br />` for an empty line, and the preview shows it as text.
  `react/src/notes/rich.ts` (the library's commonmark preset, `remarkPreserveEmptyLinePlugin`). It comes of pressing
  Enter twice, or of deleting or moving a picture that had a paragraph to itself. Fix: leave that plugin out, or hide
  the tag in the preview; neither was tried. *Reproduced in headless Chrome.*
  *Fixed:* The preview shows a `<br />` that stands alone as an empty line; other HTML stays text. The Rich editor
  still writes it. Tried in headless Chrome.
- **L45 [FIXED 2026-12-31]** Nothing limits the size of an image before it is drawn.
  `python/src/iamsupercb/dicom/render.py:148`, `:170`. A 1.1 MB RLE file of 6000 by 6000 took 945 MB; one that claims
  far more could end the server when its owner opens it. Fix: cap rows times columns times samples. *Read; the reviewer
  measured it.*
  *Fixed:* A frame of more than 40 million values (rows by columns by samples) is refused before it is decoded
  (`MAX_VALUES` in `dicom/render.py`), which holds a drawing to about 1 GB. The measured 6000 by 6000 file holds 36
  million, and is still drawn.
- **L46 [FIXED 2026-12-31]** Deleting a study whose file was added by hand under another name answers success and
  removes nothing. `python/src/iamsupercb/dicom/repo/browse.py:323`. The README says such a file can't be deleted; the
  answer (`removed: 0, failed: 0`) does not. Fix: count it as failed. *Read; the reviewer reproduced it.*
  *Fixed:* A study or series delete counts as failed an instance whose file is still listed, and the log says why.
  Deleting the one instance still answers `404`.
- **L47 [FIXED 2026-12-31]** A `NumberOfFrames` that is not a number answers `500`, not `422`.
  `python/src/iamsupercb/dicom/render.py:158`. *Reproduced.*
  *Fixed:* Refused as an image that can't be drawn.
- **L48 [FIXED 2026-12-31]** `scu get` and `move` send filters a system may ignore, such as `--modality`, so more can
  come than was asked. `python/src/iamsupercb/dicom/scu/cli.py:266`, `:306`. Not tried against another PACS. Fix:
  refuse them, or say so in the help. *Read.*
  *Fixed:* `scu get` and `move` refuse `--patient-name`, `--modality` and `--study-date`, and leave them out of their
  help.
- **L49 [FIXED 2027-01-01]** A profile's connections (Informatics, Sectra) have no TLS, so a search sends patient names and IDs in
  clear text, and no document says so. `python/src/iamsupercb/dicom/connection.py:44-46`,
  `python/src/iamsupercb/informatics/query.py:177`. *Read.*
  *Fixed:* Documented, not built: the READMEs of Informatics, vendors and DICOM and `DECISIONS.md` say so.
- **L50 [FIXED 2027-01-01]** Validate passes a wrong `time`: milliseconds, `0` or a year old.
  `python/src/iamsupercb/vendors/sectra/launcher/validate.py:105`, against `python/src/iamsupercb/vendors/README.md:86`.
  Fix: compare it with the signed time. *Read; the reviewer reproduced it.*
  *Fixed:* Validate holds `time` to the signed time, in whole seconds, within `max_skew_seconds`.
- **L51 [FIXED 2027-01-01]** `launch_url` takes values that build a broken URL: `https://`, one ending in `?` (which gives `??`), or
  one with spaces. `python/src/iamsupercb/vendors/sectra/settings.py:73`. The integration ids take `&` and spaces too,
  and every launch then fails (read). Fix: check them as `fallback_url` and identifiers are checked. *Reproduced.*
  *Fixed:* `launch_url` is held to the rule for `fallback_url`, and both integration ids to the rule
  for an identifier. A saved document that breaks one is invalid until it is corrected, and names the field.
- **L52 [FIXED 2027-01-01]** C1 control characters are taken as identifiers, though control characters are said to be refused.
  `python/src/iamsupercb/vendors/sectra/launcher/request.py:10`. *Reproduced.*
  *Fixed:* C1 characters are refused, in identifiers and in both addresses.
- **L53 [FIXED 2027-01-01]** A list or case that an older version writes after the stores moved is ignored without a word.
  `python/src/iamsupercb/informatics/_store.py:29`. It takes a 0.3.2 or earlier process run after the move; the files
  stay on disk. Fix: log a warning. *Read; the reviewer reproduced it.*
  *Fixed:* A warning names both folders, once for each run of the server. The files are still not read.
- **L54 [FIXED 2027-01-01]** A damaged worklist or teaching file answers `422` with the file's name, and worklists log nothing.
  `python/src/iamsupercb/informatics/worklists.py:91`,
  `python/src/iamsupercb/fastapi/api/profiles/informatics/worklists.py:39`. `DECISIONS.md` says a failure of the
  server's own data answers `500` and is logged. *Read; the reviewer reproduced it for worklists.*
  *Fixed:* It answers `500` without detail and the log says which file, for both stores. So do a file that can't be
  read, saved or moved. A damaged teaching file is still counted as `unreadable` in the list.
- **L55 [FIXED 2027-01-01]** One user can take all 100 teaching-file places, and the server's account can't remove any.
  `python/src/iamsupercb/informatics/teaching.py:175`, `:298`. The same holds for a departed user's cases, which hold
  patient IDs. Fix: let the server's account delete any. *Read; the reviewer reproduced it.*
  *Fixed:* The server's account can delete any teaching file, on the page and over the API, and is asked with the
  author's name. It still can't change another's, and a damaged file is still removed by hand.
- **L56 [FIXED 2027-01-01]** Launch fields have no length limit: 5,000,000 characters gave a 7 MB URL.
  `python/src/iamsupercb/vendors/sectra/launcher/request.py:35`. Over the web the 512 KiB body limit of M30 now
  caps them; the command line does not. *Read; the reviewer reproduced it.*
  *Fixed:* Each field of a launch is at most 200 characters, from the command line too.
- **L57 [FIXED 2027-01-01]** `%` and `+` are sealed as typed. `python/src/iamsupercb/vendors/sectra/launcher/request.py:10`. **Not
  confirmed:** if Sectra decodes the text before splitting it, `1%26user_id%3Dboss` as a patient ID would add a second
  user and get round the own-user rule, which would be High. The Sectra SDK or a real system would settle it; refusing
  `%` costs little. *Read.*
  *Fixed:* `%` is refused wherever a launch's values are checked, by Validate as well. `+` is still sealed
  as typed. Whether Sectra decodes the text is still not confirmed.
- **L58 [FIXED 2027-01-01]** A Microsoft user listed by object ID and by principal name still can't launch as themselves.
  `python/src/iamsupercb/fastapi/auth/methods/msal.py:27`. The ID matches first and only a name with `@` names a PACS
  user, so adding the name, as the refusal suggests, changes nothing. Fix: try `upn` first. *Read; the reviewer
  reproduced it.*
  *Fixed:* `upn` is tried first. A sign-in made before this keeps the object ID until it is signed out.
- **L59 [FIXED 2027-01-01]** Status checks of an archive that accepts and never answers can hold every worker thread.
  `python/src/iamsupercb/fastapi/api/profiles/informatics/__init__.py:51`,
  `python/src/iamsupercb/fastapi/api/profiles/vendors/sectra.py:126`. Each waits up to `timeout`, which has no upper
  bound, and anyone signed in may ask. Fix: one C-ECHO at a time per profile, or keep the answer a few seconds. *Read;
  the reviewer reproduced it.*
  *Fixed:* One C-ECHO at a time goes to a system, through `turns.py` (moved from `home/`); a few wait, none long.
- **L60 [FIXED 2027-01-01]** A slow launch can offer "Open the viewer" beside another case, and it opens the earlier patient.
  `react/src/vendors/sectra/useViewerLaunch.ts:28`. It needs blocked pop-ups. Fix: drop answers older than the last
  launch or dismissal. *Read; the reviewer reproduced it.*
  *Fixed:* A link is left only by the last launch, and only while what it was asked from is still shown. An answer
  overtaken by a later launch no longer sends the reused tab back to its study.
- **L61 [FIXED 2027-01-01]** The Code block button throws away link addresses. `react/src/notes/format.ts:204`.
  `See [the spec](https://…)` becomes `See the spec`; pressing it again does not bring the address back, Undo does. Fix:
  grey it out there, or write `text (address)`. *Read; the reviewer reproduced it.*
  *Fixed:* The button is greyed out where a link's text is not its address, and Ctrl+Alt+C does nothing there.
  The shortcut did the same, and also dropped pictures.
- **L62 [FIXED 2027-01-01]** Heading 3 to 6 mangles a block of several lines: a code block becomes `### line one line two`, and a
  wrapped paragraph gets `&#xA;` in the file. `react/src/notes/format.ts:137`. *Read; the reviewer reproduced it.*
  *Fixed:* They are greyed out where a block at the selection is of several lines, and Ctrl+Alt+3 to 6, which did
  the same, do nothing there.
- **L63 [FIXED 2027-01-01]** Searching again during a retrieval disables every Retrieve button with nothing saying why.
  `react/src/pages/core/informatics/Studies.tsx:69`, `:175`. *Read.*
  *Fixed:* The page says that a study is being retrieved, and that the others wait for it.
- **L64 [FIXED 2027-01-01]** The block style box may be unusable from the keyboard: where arrow keys change a closed box at once,
  the first press sends the cursor back to the text. `react/src/notes/FormatBar.tsx:107`. **Not confirmed** in a
  browser. *Read.*
  *Fixed:* Confirmed in headless Chrome: the first arrow applied Heading 1. Keys that step through the closed box
  now only show a style; Enter or leaving the box applies it, Escape drops it, and a pick from the open list applies at
  once. Not tried in a desktop browser.
- **L65 [FIXED 2027-01-01]** A case exported as Markdown keeps markup that is glued to a web address, so
  `https://a.test/![x](https://evil.test/p.png)` shows a remote picture in a plain CommonMark reader.
  `react/src/informatics/caseExport.ts:77`. Fix: end the address at `[` and `]`. *Read; the reviewer reproduced it.*
  *Fixed:* An address with a bracket in it is written as `<address>`, which is read whole, and ends before a `]`
  that closes none of its own. Only ending it there, as proposed, would have left a backslash that GitHub-flavoured
  readers take into the address.
- **L66 [FIXED 2027-01-01]** A fresh clone has no local `main` now that GitHub's default branch is `evolution`, so both releases
  stop, the first with the wrong reason. `.claude/skills/squash-funday-to-evolution/SKILL.md:54`,
  `.claude/skills/squash-evolution-to-main/SKILL.md:44`. Nothing is changed. Fix: create `main` from `origin/main`, as
  is done for `evolution`. *Read; the reviewer reproduced it on a copy.*
  *Fixed:* Both squash skills now run `release.sh from-origin main` before they compare anything with `main`; it makes
  the branch at `origin/main` when there is none and leaves one that is there.
- **L67 [FIXED 2027-01-01]** After a generation is closed, and before `evolution` is force-pushed, a release says to update
  `evolution` first, which would bring the closed history back (not run).
  `.claude/skills/squash-funday-to-evolution/SKILL.md:96`. `evolution-backup` holds those commits. Fix: count backups,
  as `check-remote` does. *Read; the reviewer reproduced the message.*
  *Fixed:* The skills no longer count how far `evolution` is behind. `release.sh check-remote evolution funday` answers,
  and it counts the backups; the report prints its `evolution` line where the push is not a fast-forward.
- **L68 [FIXED 2027-01-01]** The installer's check, and so Workbench Setup, misses an upgrade that only the lockfile records:
  `npm ls --depth=0` passes with the older version installed. `.dotfiles/install-ubuntu.sh:108`. Fix: compare the
  versions in `node_modules/.package-lock.json` with the lockfile. *Read; the reviewer reproduced it.*
  *Fixed:* The check also compares `node_modules/.package-lock.json` with the lockfile, leaving out optional packages
  for other systems and the project's own version. `npm ls` still runs.
- **L69 [FIXED 2027-01-01]** `docs-stale.sh` exits 128 with no message when a generated doc is missing, not 1 with `STALE`.
  `.claude/scripts/docs-stale.sh:48`. *Read; the reviewer reproduced it.*
  *Fixed:* A missing doc is `STALE <doc>: no such file at <tip>`, exit 1, and the other doc is still checked.
- **L70 [FIXED 2027-01-01]** Workbench's "API docs" button is on for a server not on loopback, where `/docs` is off and answers
  `404`. `workbench/src/core/render.ts:107`, `python/src/iamsupercb/fastapi/app.py:70`. *Read; the reviewer reproduced
  the server's side.*
  *Fixed:* The button is greyed out for a server not on loopback, with a line saying why; the rule for loopback is the
  server's.
- **L71 [FIXED 2027-01-01]** The secret scan passes a PGP private key block, an `ASIA…` AWS key, a `ghr_` token and an unquoted
  `ANTHROPIC_API_KEY=sk-ant-…`. `.claude/scripts/scan-secrets.sh:39`. *Read; the reviewer reproduced it.*
  *Fixed:* All four are found, and `sk-` keys and unquoted values with a digit in them. An unquoted value with no digit,
  or written `name = value`, still passes. The committed tree gives the same hits as before.
- **L72 [FIXED 2027-01-01]** A hard reset would commit a file that only `.git/info/exclude` keeps out, and a later push publishes
  it; hooks and local git settings are lost without a word. `.claude/scripts/reset-check.sh:16`. This repository has
  neither today. Fix: stop on such entries, and name hooks and settings. *Read; the reviewer reproduced the staging on
  a copy, without running a reset.*
  *Fixed:* `reset-check.sh` stops on each file that only `.git/info/exclude` keeps out, looking from the top folder, and
  names hooks and local settings, not their values. No reset was run.
- **L73 [FIXED 2027-01-01]** Home page commands are queued per thing, so a queued room brightness is sent after a later light-off
  in that room, and a queued slider value after a scene chosen since. `react/src/home/useHome.ts:106`, `:140`. Fix:
  queue per room, or drop what a later command overrides. *Reproduced in jsdom.*
  *Fixed:* Commands that reach the same lights go one at a time, in the order asked: a room with its lights and
  scenes, and a scene of the whole home with everything of its hub. None is dropped for being overridden.
- **L74 [FIXED 2027-01-01]** On the Archives page, a delete, copy or move that is refused or fails after the user has moved on is
  said nowhere, and leaving the page and coming back before one succeeds leaves the old list on screen.
  `react/src/pages/core/dicom/Archives.tsx:54`, `react/src/dicom/archives/Actions.tsx:55`, `:121`. The fix for M31
  reports only what succeeds while the page stays open. *Reproduced in jsdom.*
  *Fixed:* A failure is said where the user now is, or on their next visit to that profile's archive, and what is
  listed is read again whenever something ends late.
- **L75 [FIXED 2027-01-01]** A case draft kept from earlier overwrites what was changed in the case since, without a word: cases
  carry no revision. `react/src/informatics/CaseForm.tsx:46`, `react/src/pages/core/informatics/Teaching.tsx:199`. It
  takes an edit elsewhere in between. *Reproduced in jsdom.*
  *Fixed:* A draft keeps the case it started from. A case changed since is listed field by field and isn't saved
  until the typing is kept or dropped, and Save reads the case again first. Two saves in the same instant can still
  overwrite.
- **L76 [FIXED 2027-01-01]** A draft of a case removed elsewhere can't be opened or dropped, yet Sign out and closing the tab keep
  asking about it. `react/src/pages/core/informatics/Teaching.tsx:176`. The Add form also has no Cancel
  (`react/src/informatics/CaseForm.tsx:137`), so a draft hidden with its file stays. *Reproduced in jsdom; the Add form
  is read.*
  *Fixed:* A draft of a removed case is dropped as the list is read, and that is said. The Add form has Cancel, and
  a draft left with no file to go into can be dropped.
- **L77 [FIXED 2027-01-01]** A slider that gets a new value while it is held keeps showing the old one after it is let go without
  moving. `react/src/home/Slider.tsx:24`. *Reproduced in jsdom with made-up events; not tried in a browser.*
  *Fixed:* Let go without having been moved, the slider takes what the hub last said. Tried in headless Chrome, which
  sends `change` after the pointer is up, so a moved slider is left to it.
- **L78 [FIXED 2026-12-31]** A home command still waiting in the queue survives Sign out and is sent with the token of
  whoever signs in next. `react/src/home/useHome.ts:105`, `react/src/api.ts:94`. It needs a slow hub and a second
  sign-in in the same tab. Fix: as for M36, drop the queue on sign-out. *Reproduced in jsdom.*
  *Fixed:* With M36: signing out drops all that waits (`react/src/home/useHome.ts`).
- **L79 [FIXED 2027-01-01]** Wrong passwords are counted for everyone together, so anyone who can reach the server can keep its
  owner out with 5 tries a minute. `python/src/iamsupercb/fastapi/auth/methods/os_user.py:31`. Likewise a store of
  half-made sign-ins holds 1,000 and drops the oldest, so a flood of them ends others'.
  `python/src/iamsupercb/fastapi/auth/stores.py:40`. `DECISIONS.md` records neither. *Read.*
  *Fixed:* Wrong passwords and sign-ins under way are counted for each address, with ten times as much in all.
- **L80 [FIXED 2027-01-01]** A notes folder that is a link to something that isn't there, such as an unmounted disk, is now made
  and written to, so the note lands elsewhere than the user expects and mounting the disk hides it.
  `python/src/iamsupercb/notes/store.py:278-279`. Before the fix for M25 the save failed. *Read; the reviewer
  reproduced it.*
  *Fixed:* A notes folder that is a link to something that isn't there is not written through: `500`, and one line on
  the command line. A link straight to a mount point, which stays as an empty folder, still looks present.
- **L81 [FIXED 2027-01-01]** Sharing a note, or making one private, fails when a notes folder is a link to another filesystem:
  `500` over the web, `Invalid cross-device link` on the command line. Nothing is lost.
  `python/src/iamsupercb/notes/store.py:416`, `:418`. Fix: copy, then remove, when the rename says `EXDEV`. *Read; the
  reviewer reproduced it with a stand-in error.*
  *Fixed:* A note and its pictures are copied, and the originals removed once both copies are in place, so a copy that
  fails leaves them where they were. Tried between two real filesystems.
- **L82 [FIXED 2026-12-31]** `--patient-name =` matches every patient, so `dicom archive move` or `copy` takes the
  whole archive. `python/src/iamsupercb/dicom/filter_options.py:39`, `python/src/iamsupercb/dicom/repo/matching.py:42`.
  Only a blank filter is refused; `=` becomes an empty name, which is no condition. A move with `--yes` moved both of
  two patients. Fix: refuse a filter that turns into nothing. *Reproduced for `move`; `copy` and `scu find` are read.*
  *Fixed:* A filter that leaves no condition is refused as empty, by `query_from`, so for every command.
- **L83 [FIXED 2026-12-31]** A date or modality filter with a character outside ASCII, such as an en dash typed in
  `--study-date` or a full-width `ＣＴ`, ends `scu find` in a traceback.
  `python/src/iamsupercb/dicom/scu/association.py:61`, `python/src/iamsupercb/dicom/scu/find.py:39`. The fix for M26
  covers names and IDs. Nothing is sent. Fix: refuse it in one line. *Reproduced.*
  *Fixed:* `query_from` refuses a date, modality or UID that is not ASCII, in one line.
- **L84 [FIXED 2026-12-31]** `scu store` counts a linked folder as failed though what it leads to is sent, when that is
  named separately: `store a b`, where `a/link` leads to `b`, reports `sent=2 failed=1`.
  `python/src/iamsupercb/dicom/scu/cli.py:158`, `:196`. `DECISIONS.md` (M27) counts it as failed only when it is not
  sent anyway. Fix: look in every folder named. *Reproduced.*
  *Fixed:* A link is passed over when what it leads to is in any folder named, not only the one it is in.
- **L85 [FIXED 2027-01-01]** A Hue bridge's `timeout` limits each read, not the request, so a reply that trickles in never ends and
  holds the bridge's lock until the server restarts. `python/src/iamsupercb/vendors/philips/hue/client.py:114`. It
  takes a faulty or compromised bridge. Caséta limits each answer but not a whole look: with `timeout` 1, a survey of
  11 requests, each answered in 0.8 s, took 7.2 s (`python/src/iamsupercb/vendors/lutron/caseta/bridge.py:110`). Fix: a
  deadline for the whole operation. *Reproduced.*
  *Fixed:* A Hue request, retries and all, is over in `timeout` seconds, and a Caséta connection in three times
  that. Tried against stand-ins only.
- **L86 [FIXED 2027-01-01]** Two lights of one name in different rooms can't be switched from the command line: `--room` can't be
  given with `--light`. `python/src/iamsupercb/home/cli.py:177`. `fan`, `shade` and `scene` take `--room` for this.
  Fix: let `--room` narrow `--light`. *Reproduced.*
  *Fixed:* `--room` narrows `--light`.
- **L87 [FIXED 2027-01-01]** One hub's settings document that doesn't fit turns the whole of `GET home` into a `422`, hiding the
  healthy hub. `python/src/iamsupercb/fastapi/api/profiles/home.py:112`. `docs/ARCHITECTURE.md:495` says listing all
  hubs never fails for one. The web UI asks per hub, so only other clients see it. Fix: catch it for each hub.
  *Reproduced.*
  *Fixed:* It is listed with the reason as its `problem`. Asked on its own it still answers `422`.
- **L88 [FIXED 2027-01-01]** What we ask of other systems still offers Deflated, which is inflated without a limit, so a system we
  call can send a little that takes gigabytes here: `scu get`, `find` and `move`, and the Informatics search.
  `python/src/iamsupercb/dicom/transfer_syntaxes.py:55`, `python/src/iamsupercb/dicom/scu/get.py:53`. It takes a system
  you chose to call. M34 closed this for the listener only. Fix: leave it out of what we request. *Read.*
  *Fixed:* Nothing asks for Deflated, and a system that names it unasked is hung up on; `scu store` is unchanged.
- **L89 [FIXED 2027-01-01]** An address in an exported case that a line break, `<`, `>`, `\` or a backtick followed took
  the backslash written there into itself in GitHub-flavoured readers, the app's preview among them: the link led
  elsewhere, and a list of one address to a line lost its line breaks. `react/src/informatics/caseExport.ts`.
  *Reproduced.*
  *Fixed:* Such an address is written as `<address>`.
- **L90 [FIXED 2027-01-01]** Typing `### ` or a code fence at the start of a block that has text does what L61 and L62 did: several
  lines are run into one heading, or a code block loses a link's address or a picture. Ctrl+Z takes it back; Backspace
  does not. `react/src/notes/rich.ts`, by the editor's own input rules. Fix: leave what was typed as text there.
  *Reproduced in headless Chrome.*
  *Fixed:* What was typed stays as text there, whether a space or Enter follows it.
- **L91 [FIXED 2027-01-01]** Inline code over linked text removes the link's address: by the bar's button, by `Ctrl+E` and by the
  button over a selection. `react/src/notes/format.ts:151`, by the library's command, which takes every other mark off.
  Pressing it again does not bring the address back; Undo does. Fix: grey it out there, as for L61. *Reproduced: the
  command in the tests' page, `Ctrl+E` in headless Chrome.*
  *Fixed:* The command is replaced, for all three: a link stays, around the code, so nothing is greyed out. An address
  that is its own text goes into the code as that text.
- **L92 [FIXED 2027-01-01]** Inline code lost a picture in the selection, and wrote runs of backticks where a wrapped
  line broke or inline HTML stood: the same command, and backticks typed around them. `react/src/notes/format.ts`.
  *Reproduced in the tests' page.*
  *Fixed:* Only text is made code; a picture, a line break and HTML stay outside it.

## Architecture/Doc Consistency

- **A1 [FIXED 2026-12-26]** `docs/ARCHITECTURE.md` and `docs/IMPLEMENTATION_PROMPTS.md` are still the earlier generation's,
  stamped with a commit that is not in this repository. `/reverse-engineer-repo` replaces them before release.
  *Fixed:* Both were regenerated before `v0.1.0`.
- **A2 [FIXED 2026-12-26]** `python/src/solitude/README.md:157` calls the UI an empty skeleton.
  *Fixed:* The line was corrected before `v0.1.0`.
- **A3 [FIXED 2026-12-27]** `python/src/iamsupercb/overview.py:63` says it opens no document; it reads two.
  *Fixed:* The description says which documents are read.
- **A4 [FIXED 2026-12-27]** `python/src/iamsupercb/dicom/README.md:58` says files added by hand are seen. One not named
  `<SOPInstanceUID>.dcm` is found by queries but can't be retrieved. *Reproduced.*
  *Fixed:* The README says that a file added by hand needs its instance's name to be retrieved or deleted.
- **A5 [FIXED 2026-12-26]** `react/README.md` says unsaved text is kept and asked about; see M10, L16, L17.
  *Fixed:* True again with L16, L17 and M10.
- **A6 [FIXED 2026-12-26]** `docs/DECISIONS.md:115` says a picture's address is never put into the page; see L18.
  *Fixed:* True again with L18.
- **A7 [FIXED 2026-12-26]** The lock comment at `python/src/iamsupercb/dicom/repo/filesystem.py:20` covers one change, not a
  transfer; see M3.
  *Fixed:* A move now checks under the lock that the file is unchanged, which closes what the comment did not cover.
- **A8 [FIXED 2026-12-26]** `README.md:12`, `.dotfiles/README.md:8` and `.dotfiles/install-ubuntu.sh:6` say `--check` changes
  nothing; see L21.
  *Fixed:* True again with L21.
- **A9 [FIXED 2026-12-27]** `workbench/README.md:14-15` overstates what is stopped and installed; see L19 to L21.
  *Fixed:* The README says what is stopped, the 2 s on close, and that a killed VS Code stops nothing.
- **A10 [FIXED 2026-12-27]** `python/src/solitude/README.md:150` says requests wait while "Stop?" is open. Since L10
  they are answered. *Read; the reviewer reproduced it.*
  *Fixed:* The line says they are still answered.
- **A11 [FIXED 2027-01-01]** `react/README.md:29` says how each list was left is kept until a reload or another profile; it is lost
  on leaving the Archives page. *Read; the reviewer reproduced it.*
  *Fixed:* The README says it is kept while you stay on the page.
- **A12 [FIXED 2027-01-01]** `python/src/multitude/README.md:58` says others get `403` for settings, but everyone signed in reads
  the Informatics, Sectra, Hue and Caséta connection settings. `DECISIONS.md` records neither that nor the open
  `unseal` route. *Read.*
  *Fixed:* The `multitude` README says what everyone signed in reads, and `DECISIONS.md` records both.
- **A13 [FIXED 2027-01-01]** `docs/DECISIONS.md:119` says the Rich editor has no slash menu; it has one
  (`react/src/notes/rich.ts:283`). *Read.*
  *Fixed:* The row no longer says so, and one after it records the handles, the menu and the bar.
- **A14 [FIXED 2027-01-01]** `DECISIONS.md` and `REQUIREMENTS.md` have nothing on the Sectra or Informatics work of `v0.3.0` and
  `v0.4.0`, and `REQUIREMENTS.md` nothing on Home Automation. `pdfmake` is missing from the list of dependencies and
  licences (`docs/DECISIONS.md:256`), and the build ships its Roboto font, which `dist/THIRD-PARTY-LICENSES.md` does
  not mention (`react/README.md:100` now says that list is incomplete). *Read.*
  *Fixed:* Sections for the three in both documents; `pdfmake` and Roboto listed; builds carry the font's licence.
- **A15 [FIXED 2026-12-31]** In the generated documents: `docs/ARCHITECTURE.md:1070` says vendors are set on the
  profile's Config page, which is read-only; `:790` calls every rejection permanent, though the association limit's is
  transient (`python/src/iamsupercb/dicom/scp/server.py:480`); `docs/IMPLEMENTATION_PROMPTS.md:96` makes profile names
  the owner's, and everyone signed in can list them. Fix at the next `/reverse-engineer-repo`. *Read.*
  *Fixed:* The documents were regenerated in `87ccbd6`, and all three claims are right now.
- **A16 [FIXED 2027-01-01]** With `evolution` as the default branch, pull requests and web edits land there, while
  `.claude/skills/squash-evolution-to-main/SKILL.md:56` counts on nothing reaching it but the release, and no skill
  brings such a commit back to `funday`. The guards stop safely. *Read.*
  *Fixed:* Both squash skills give the commands, which tests run. Bringing one in also showed that the docs check
  passed over it, comparing with `evolution` itself once a release had squashed the stamped commit away; it now
  compares with the last release tag, and closing asks that `evolution` be a release.
- **A17 [FIXED 2027-01-01]** `docs/IMPLEMENTATION_PROMPTS.md:135` gives the notes page a download as Markdown, PDF or JSON. Notes
  have none: those are the teaching-case export (`react/src/informatics/caseExport.ts`), which neither generated
  document mentions, nor its rule that an exported file holds no identifiers (`:3`). *Read.*
  *Fixed:* Both documents were regenerated. The export is the teaching cases', says that it leaves out the
  identifiers, and the notes page has no download.
- **A18 [FIXED 2027-01-01]** `docs/ARCHITECTURE.md:334` says a UID is at most 64 digits and dots, which admits `..`. The code is
  stricter, digits separated by single dots (`python/src/iamsupercb/dicom/repo/files.py:17-18`). A rebuild from the
  document could let a sender write above the archive. *Read.*
  *Fixed:* Regenerated: a UID is digits separated by single dots, at most 64 characters.
- **A19 [FIXED 2027-01-01]** Neither generated document says what Workbench's Settings tab does: it copies the workspace's colour
  theme into the user's settings after asking (`workbench/src/vscode/theme.ts:15`). The section at
  `docs/ARCHITECTURE.md:529` also leaves out the web UI, API docs and log buttons, and that a manual Stop allows 5 s.
  *Read.*
  *Fixed:* Regenerated, with the Settings tab and that it asks first, the three buttons, and the 5 s of a manual
  Stop.
- **A20 [FIXED 2027-01-01]** `docs/ARCHITECTURE.md:876` lists `404`, `409` and `422` for worklists; adding a study under another's
  PACS user is `403` (`python/src/iamsupercb/fastapi/api/profiles/informatics/worklists.py:95`). *Read.*
  *Fixed:* Regenerated, with the `403` for adding a study under a PACS user the caller may not name.
- **A21 [FIXED 2027-01-01]** `docs/ARCHITECTURE.md:153` and `docs/REQUIREMENTS.md:55` say `overview` creates nothing. `solitude
  overview` in an empty data folder made the app's, the core's and the default profile's folders, with no documents in
  them. *Reproduced.*
  *Fixed:* The code now creates nothing: `overview` runs inside `paths.looking()`. The documents were right to say so.
- **A22 [FIXED 2027-01-01]** Smaller errors in the generated documents. In `docs/ARCHITECTURE.md`: an unseal refused for age says
  `[expired]`, not `[age]` (`:448`); the command tree omits `dicom scp settings` by itself (`:931`); the Archives
  address also holds instance UIDs (`:517`); it does not say that a cap on waiting connections rises to
  `maximum_associations`, or that the oldest is closed (`:367`); section 8.3 omits that one connection at a time is
  open to a Caséta hub (`:463`). In `docs/IMPLEMENTATION_PROMPTS.md`: `dicom/match` and `dicom/transfer` are files
  under `dicom/repo/` (`:156`), and Caséta is spelled 'Casetta' (`:257`). *Read.*
  *Fixed:* Regenerated, and each of the errors listed checked against the new text.

## Simplification/Efficiency

- **E1 [FIXED 2026-12-27]** `monitor_until_dead`, `monitor_until_dead_or_confirm_exit`, `Watched` and `ServiceDiedError` are
  used only by tests. `python/src/iamsupercb/lifecycle.py:94-115`.
  *Fixed:* Removed, with `ServiceDiedError`.
- **E2 [FIXED 2026-12-27]** `save_fastapi_settings` is used only by a test. `python/src/iamsupercb/fastapi/settings.py:68`.
  *Fixed:* Removed.
- **E3 [FIXED 2026-12-27]** Every store, exists, retrieve and delete lists all series folders.
  `python/src/iamsupercb/dicom/repo/hierarchical.py:27`. Per store: 3 ms with 1 series, 207 ms with 10,000, the
  archive size of `docs/DECISIONS.md:79`, where only queries were measured. *Reproduced.*
  *Fixed:* Each series folder is still looked in, but what it holds is no longer listed, and a delete looks once, not
  twice. A store takes 50 to 100 ms with 10,000 series. There is no record of where instances are.
- **E4 [FIXED 2026-12-26]** The Rich editor blocks the page while it writes out a large note: about 0.5 s at 100 KB after
  each pause. `react/src/notes/rich.ts:94`. *Read; the reviewer measured it.*
  *Fixed:* A note over 20,000 characters is written out after 1 s of quiet instead of 0.2 s, so it is written less often.
  Each write takes as long as before.
- **E5 [FIXED 2026-12-27]** With DICOM TLS on, the Workbench's 5 s port check logs a failed handshake warning each time.
  `workbench/src/vscode/workbench.ts:196`, `python/src/iamsupercb/dicom/scp/server.py:200`. *Read.*
  *Fixed:* A connection that closes before saying anything is dropped without a handshake or a warning. Tried with the
  Workbench's own check against a running listener.
- **E6 [FIXED 2026-12-26]** Two upload paths with different guarantees (`richPicture`, `addPictures`); sending the Rich one through
  `arrivals.ts` too would fix M10.
  *Fixed:* Both paths now keep a picture's link when its editor is gone. They are still two paths.
- **E7 [FIXED 2027-01-01]** Code that serves no vendor takes things from vendor modules: `python/src/iamsupercb/informatics/_store.py:12`
  the Sectra character rule, and the Informatics routes `Who`, `readable_settings` and `pacs_user` from
  `python/src/iamsupercb/fastapi/api/profiles/vendors/common.py`, which the Home Automation routes now do too. `Who`
  is declared again in three route files. *Read.*
  *Fixed:* `Who` is declared once, in `fastapi/auth/dependencies.py`; `readable_settings` is in
  `api/profiles/scope.py` and `pacs_user` in `api/profiles/pacs.py`; the value rule is `iamsupercb/values.py`, which
  the launcher, the Sectra settings and the Informatics stores read. What was moved is unchanged.
- **E8 [FIXED 2027-01-01]** Written twice or more: the sender and remote of a connection
  (`python/src/iamsupercb/dicom/connection.py:44`, `python/src/iamsupercb/informatics/query.py:177`), the seven `scu`
  filters (five times, the reviewer's count), `_value` and `_identifier` in the two Informatics stores, and
  `KEY_BYTE_LENGTH`. *Read.*
  *Fixed:* One `caller` in `dicom/connection.py`, one `command_filters` in `dicom/filter_options.py` for the five
  commands, one `identifier` in `informatics/_store.py`, and `KEY_BYTE_LENGTH` in `keys.py` alone.
- **E9 [FIXED 2027-01-01]** In `react/`: the Informatics, Sectra, Hue and Caséta status pages have the same shape, `useSettled` is
  written twice, and two pages count late answers by hand, as the viewer launch now does. *Read.*
  *Fixed:* The four status pages share `ConnectionStatus`, there is one `useSettled`, and `Launch`, `Validate` and
  the viewer launch drop late answers through `useLateAnswers`. The status pages render as before.
- **E10 [FIXED 2027-01-01]** A web delete or move looks for each instance through every series folder, in one request: with 2,000
  other series, moving 100 took 6.8 s. `python/src/iamsupercb/dicom/repo/transfer.py:47`. E3 rejected a stored record of
  where instances are; the listing already holds the paths. *Read; the reviewer measured it.*
  *Fixed:* A delete, copy or move looks through each archive once for all its instances. With 2,000 other series,
  moving 100 went from 6.46 s to 0.43 s and deleting them from 1.89 s to 0.03 s. Each instance stored still looks for
  itself, so a move into such an archive went only from 7.40 s to 3.11 s.
- **E11 [FIXED 2027-01-01]** Each frame drawn and each download reads the whole file into memory.
  `python/src/iamsupercb/fastapi/api/profiles/dicom.py:242`, `:251`. *Read.*
  *Fixed:* A download is sent 1 MiB at a time. A frame is read alone, except from a deflated file or one whose pixels
  are not as long as its tags say, which are read whole. The old and new drawing agreed on all 476 frames tried, of
  pydicom's test files and made ones.
- **E12 [FIXED 2027-01-01]** A search holds every match before cutting to 1,000, and each teaching list or new file parses all of
  them. `python/src/iamsupercb/dicom/scu/find.py:46`, `python/src/iamsupercb/informatics/teaching.py:265`. *Read.*
  *Fixed:* A search keeps only the newest 1,001 matches as they arrive. *Accepted:* a teaching list still parses every
  file, as it answers with every case anyway, at most 100 files of 500.
- **E13 [FIXED 2026-12-31]** The per-address lock is written twice
  (`python/src/iamsupercb/vendors/philips/hue/client.py:28`,
  `python/src/iamsupercb/vendors/lutron/caseta/client.py:34`), and `python/src/iamsupercb/home/cli.py` gathers from
  every hub in four loops. One helper for each would also carry the fixes for M37 and M38. *Read.*
  *Fixed:* With M37 and M38: the lock is in `home/turns.py`, and `home/cli.py` gathers in one function.
- **E14 [FIXED 2027-01-01]** Each look at a Caséta hub opens a new TLS connection and reads 3 addresses and then one for each zone,
  in turn, under the lock, and every visible page asks every 5 s.
  `python/src/iamsupercb/vendors/lutron/caseta/bridge.py:110`. Views could share one look. Not measured against a real
  hub. *Read.*
  *Fixed:* One look serves all who ask within 2 seconds, those waiting for it included, and any command drops it. So a
  change made at a wall switch can show up to 2 seconds later. Still not tried with a real hub.
- **E15 [FIXED 2027-01-01]** In `react/`, the `Reach` interface is declared four times: `react/src/informatics/types.ts:14` and
  each vendor's `types.ts`. *Read.*
  *Fixed:* One `Reach`, in `ReachNotice.tsx`, beside what shows it.
- **E16 [FIXED 2027-01-01]** The base that refuses unknown fields, `_Body`, is written in three route files, and only the notes one
  limits the number of keys. `python/src/iamsupercb/fastapi/api/notes.py:46`,
  `python/src/iamsupercb/fastapi/api/core/dicom.py:29`,
  `python/src/iamsupercb/fastapi/api/profiles/informatics/worklists.py:42`. *Read.*
  *Fixed:* One `RequestBody` (`fastapi/api/body.py`) for every body that refuses unknown fields, those of the
  listener's callers and destinations too. A body with more than 16 keys, or than twice its model's fields, is one
  problem. A test sends such a body to every route that takes one, but the sign-in ones, which take no note of
  unknown keys.

## Test Coverage Gaps

- **T1 [FIXED 2026-12-26]** Of the `.tsx` files only `NoteView` has a test, and only for the plain editor. Nothing covers Ctrl+S,
  pictures or the clipboard in the Rich editor, or the preview's requests (M9, M10, M12, M13).
  *Fixed:* `NoteView.test.ts` covers all of these. The other `.tsx` files still have no test.
- **T2 [FIXED 2026-12-26]** No test deletes a profile while something is still writing to it. This hid M1.
  *Fixed:* `test_a_deleted_profile_stays_deleted` and `test_a_store_never_brings_a_profile_back`.
- **T3 [FIXED 2026-12-27]** No DICOM test opens silent sockets against the listener (M4).
  *Fixed:* A test opens 300 beside a real caller, and others cover the caps, the association limit and a port check.
- **T4 [FIXED 2026-12-27]** No test reads what a failed Microsoft sign-in logs, or refuses a refresh after a user leaves the
  allowed list; the no-echo test covers only the password route (M6, L9).
  *Fixed:* Tests read what a refused callback logs, refuse a renewal after a user leaves the allowed list, and check
  that a refused transfer syntax is not echoed. Microsoft is a stand-in in all of them.
- **T5 [FIXED 2026-12-27]** No test creates profiles at once, fails a private-file write, or covers the shapes in L6.
  *Fixed:* All three are tested.
- **T6 [FIXED 2026-12-27]** No Workbench test stops during a start, restarts, hides the view, runs the page script or fails a
  task.
  *Fixed:* All five are tested. The page script runs against a stand-in document, not a browser.
- **T7 [FIXED 2026-12-26]** The release scripts are now tested; the rest of the skills' text is not, and nothing checks that
  `--check` leaves the machine unchanged (L21).
  *Fixed:* The stash check and the backups are scripts with tests, and `--check` is tested with stand-ins. The rest of
  the skills' text is instructions a model reads, and stays untested.
- **T8 [FIXED 2026-12-27]** No DICOM test sends part of a message and goes quiet, decompresses a `YBR_FULL_422` JPEG, or disables
  with a handshake pending. This hid C1, H2, H3 and M17. *Read.*
  *Fixed:* Disabling with a handshake pending is tested too.
- **T9 [FIXED 2026-12-27]** No test lets a save end after its note was left and opened again, or has a selection, Share or a drag
  during a Rich upload. This hid H4, M19, M20 and M22. *Read.*
  *Fixed:* A drop during a Rich upload is tested, and tests from the earlier fixes cover a selection, Share and a drag.
- **T10 [FIXED 2026-12-27]** No test signs in again after building the Microsoft client failed, so nothing would catch a lock left
  held (`python/src/iamsupercb/fastapi/auth/methods/msal.py:97`). *Read.*
  *Fixed:* A test signs in again after a failed connection; it fails when the lock is left held.
- **T11 [FIXED 2026-12-30]** No notes test uses a data folder reached through a link. This hid M25.
  *Fixed:* Notes are saved through a linked data folder and a linked notes folder, and shared through one.
- **T12 [FIXED 2026-12-30]** No test sends a non-ASCII `scu` filter, stores from a folder with a linked subfolder, or
  draws an image whose window is in its functional groups. This hid M26 to M28.
  *Fixed:* Each of the three has a test.
- **T13 [FIXED 2027-01-01]** The listener settings components and teaching delete have no component test. (Late deletes, moves and
  note changes, and a changed case form, are tested since 2026-12-30.)
  *Fixed:* `react/src/dicom/scp/pages.test.ts` runs the listener's page. Teaching delete is tested in
  `informatics/pages.test.ts`.
- **T14 [FIXED 2027-01-01]** No test holds which routes are the owner's in one table, so a new profile route could miss its check.
  (A long list and many unknown keys are tested since 2026-12-30, and a user listed by both claims since 2027-01-01.)
  *Fixed:* `python/tests/api/test_read_routes.py` lists every route as the owner's or everyone's. A route in neither
  list fails it.
- **T15 [FIXED 2027-01-01]** Closing a generation with a reset to the skeletons deletes `python/tests/test_release_scripts.py`, which
  the `skeleton` tag lacks: the only test of `.claude/scripts` and `.dotfiles`, both kept.
  *Fixed:* The reset keeps the file, which skips what a skeleton lacks. Rehearsed in a throwaway clone, where it
  passed against the skeleton's `python/`.
- **T16 [FIXED 2027-01-01]** No test runs what `bump-version.sh` writes, or the close of a generation in `release.sh`.
  *Fixed:* Both are run on made-up trees, the first with the real `uv` and `npm`, offline.
- **T17 [FIXED 2026-12-31]** No test sends a deflated message to the listener or bounds what one may inflate to, or
  sends a large body to a note route without signing in. This hid M34 and M35. *Read.*
  *Fixed:* Tests offer Deflated to the listener, and post a note without a good token, asserting that nothing of the
  body is read.
- **T18 [FIXED 2027-01-01]** No home page test overlaps a room with its light, or a slider with a scene. This hid L73. *Read.*
  (Leaving the page and signing out with a command unanswered are tested since 2026-12-31.)
  *Fixed:* Tests overlap a room with its light and a slider with a scene, and check the order the queue sends in.
- **T19 [FIXED 2027-01-01]** No test has an archive change refused after the user has moved on, or changes or removes a case while
  a draft of it is kept. This hid L74 to L76. *Read.*
  *Fixed:* Tests cover each of the three, and fail on the old code.
- **T20 [FIXED 2027-01-01]** No hub test puts a deadline on a Hue reply. This hid L85. *Read.* (A busy hub and commands with one of
  two hubs away are tested since 2026-12-31.)
  *Fixed:* Closed by the fix for L85: `test_a_bridge_that_drips_its_answer_is_given_up_on_in_time`.
- **T21 [FIXED 2027-01-01]** No test saves through a link to a missing folder, or shares across filesystems. This hid L80 and L81.
  *Read.* (Filters that turn into nothing or aren't ASCII, and a link with its target, are tested since 2026-12-31.)
  *Fixed:* Both are tested, the second with a stand-in that refuses every rename between the two folders.
