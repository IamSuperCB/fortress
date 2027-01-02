# Decisions

Decisions for this generation, with the alternatives and reasons. Where this file and [`inherited/`](inherited/)
disagree, this file wins.

## Generation decisions

Made on 2026-12-25.

| ID | Decision | Alternative | Reason |
| --- | --- | --- | --- |
| D1 | Start at `0.0.0`; the first release is `v0.1.0` | Start at `1.0.0` | Matches the first build prompt, and this repository has no earlier release |
| D2 | Packages, data folder, environment variables and token issuer stay `iamsupercb`. The workspace file is `fortress.code-workspace`, and the Workbench activates on it | Rename everything to `fortress` | Keeps the inherited docs usable and old data readable |
| D3 | Linux and WSL2 only | Also macOS and Windows | The inherited code for them never ran on those systems |
| D4 | `multitude` sign-in as inherited: the server account's password, Ed25519 keys (for programs) and Microsoft | Add local user accounts | Known limit: several people can use the web UI only through Microsoft Entra ID. Revisit after `v0.1.0` |
| D5 | `v0.1.0` includes the Rich editor and the Workbench | Ship them later | Build everything, then release |
| D6 | Apply the spec changes below | Build the inherited spec unchanged | Each closes a gap or a contradiction found in review |
| D7 | Licence `GPL-3.0-only` | MIT (inherited); `GPL-3.0-or-later` | Allows GPL-3.0 dependencies such as `pylibjpeg-libjpeg`. Copies already published under MIT stay available under MIT |
| D8 | The project skeletons are the commit tagged `skeleton` | The root commit (inherited) | The root commit of this repository has no project folders |

## Spec changes (D6)

| Step | Change | Why |
| --- | --- | --- |
| 1 | Each project holds a copy of `LICENSE`, and a test checks the copies match | A build made from a subfolder would otherwise ship without it |
| 1 | Each skeleton has one smoke test | `pytest` fails when there are no tests |
| 2 | No config document is written when owner-only permissions can't be set, since any may hold a secret. A data folder on a Windows drive under WSL can't be used without the `metadata` mount option | A secret could stay readable by others |
| 2, 3 | Secret fields are marked by type as well as recognised by name. `config show` must redact through the document's model where one exists | Name matching alone misses new fields |
| 2 | `osinfo.current()` looks at the system on first use, in place of `CURRENT` set at import | Reading the distribution file at import breaks the rule that nothing happens on import |
| 2 | The log level applies to this library's loggers; other packages log warnings and up | Their debug lines can hold secrets or patient data |
| 2 | A `StorageError` for a file or folder that can't be written or kept private | Every user-facing failure is a `CoreError` |
| 2 | Writing a document never creates a profile | A mistyped name would otherwise make one |
| 2 | `delete` and `reset` refuse a profile folder that is a link | They would act on a folder outside the data folder |
| 2, 8 | A profile that an SCP AE title serves can't be deleted | The listener would be left pointing at nothing |
| 3 | `config set` validates the documents the app knows, and `show` refuses one that no longer fits its model. Each model is entered in `documents.MODELS` by the step that adds it | It could write an invalid settings document, and without the model a secret can't be told apart |
| 3 | `overview` lists profiles as objects with a `name`, and omits `server` and `dicom_scp` until they exist | The inherited text gives no shape for the list |
| 3 | `redact_sensitive_values` scans URL parameters in a loop | Recursion failed on a very long run of them |
| 3 | Server paths may appear in local command output, including `overview`. See the rule in [`REQUIREMENTS.md`](REQUIREMENTS.md#every-step) | The inherited rule banned what `overview` is defined to return |
| 4 | `MAX_IMAGE_BYTES` is defined with the request body limit | The server needs it before notes exist |
| 4 | Add a logout route; keep used refresh-token ids on disk | A token lasted 7 days after sign-out and could be reused after a restart |
| 4 | Bind a Microsoft sign-in to the browser that started it with a short-lived cookie | Otherwise someone can be signed in as another person |
| 4 | `/docs` and `/redoc` only on loopback; `/openapi.json` stays | The pages need no sign-in and load scripts from a CDN; the UI needs the schema |
| 4 | `SIGTERM` stops the server without asking | A service manager can't answer a question |
| 4 | The one-time code a Microsoft sign-in ends with also needs a cookie of the same browser | A `/?code=` link sent to someone would sign them in as the sender |
| 4 | A refused request (`422`) names the field and never repeats what was sent | The framework's default echoes it, password included |
| 4 | Starlette's `max_body_size` limits request bodies, in place of a `LimitBody` middleware | It does the same job |
| 4 | FastAPI's built-in telemetry is off | It records request addresses, which can hold sign-in codes and patient details |
| 4 | The access log drops query strings, and uvicorn's `trace` runs as `debug` | Same |
| 4 | A failure of the server's own data answers `500` without detail | The detail holds file names; it goes to the log |
| 4 | The signing secret is 64 random bytes | `HS512` needs that much |
| 4 | Sign-out ends the refresh token. An access token already given out lasts until it expires (30 minutes) | Access tokens are checked without a lookup |
| 4 | Used token ids are in the core's `ephemeral/spent_tokens.json`; if it can't be read, renewal is refused | Forgetting would let a used token work again |
| 4 | No Microsoft token is kept, and `offline_access` isn't asked for | Only the identity is used |
| 4 | `msal_tenant_id` is the directory's ID, not its domain name | A token's `tid` must equal it |
| 4 | A Microsoft sign-in started at `127.0.0.1` moves to `localhost` first | Microsoft allows plain HTTP for `localhost` only, and the cookie must be on that name |
| 4 | Password sign-in asks PAM's `login` service without resetting credentials, on Linux only | The process keeps its own credentials; see D3 |
| 4 | Sign-in answers are `Cache-Control: no-store`, and a method that is off doesn't publish the account name | Neither is needed outside the moment |
| 5 | In `multitude`, the settings, paths and config routes, core and profile, answer only the server's own account, proved by its password. A key or a Microsoft sign-in gets `403` | They showed server paths, and the SCP document, to every user. Profile documents can hold paths too, such as TLS files |
| 5 | The content policy allows only the app's own scripts and forbids framing, besides limiting pictures | Tokens are held in browser storage |
| 5 | `/docs` and `/redoc` are never answered with the UI's page | On an open server they would look present |
| 5 | `GET /api/core/settings` answers `{fastapi, fastapi_auth}`, and a list of documents or profiles answers `{names}` | The inherited text gives no shape |
| 2, 5 | A document with a number too long to read, or half a Unicode character, counts as not JSON | It ended `config show` in a traceback |
| 6 | Note paths are resolved, so a symlink can't leave its location | A link in an external folder could reach the data folder |
| 6 | `notes write` makes or replaces a note. It, `edit`, `delete`, `visibility` and `image` check the note out for the one command, and keep a check-out you already held | The inherited text only says so for `edit` |
| 6 | The `notes` commands take `--location` (`core` unless given); `-p` doesn't choose it | `notes` is a core command, and a location may be no profile |
| 6 | An edit that can't be saved leaves the edited copy and says where it is | What was typed would be lost |
| 6 | A picture is uploaded as the request body, named by `?name=` | A form upload needs another dependency |
| 6 | A note that is a link can't change visibility | Moving a link changes what it points at |
| 6 | In `multitude`, only the server's own account can list, read or change registered folders over the web, where the inherited text asks only for a session | They are the owner's folders and have no private notes, so anyone let in could read and change them |
| 4, 6 | The cross-process file lock lives in the core, from step 4 | The keys, the used token ids and later the SCP settings need it |
| 7 | A UID is digits separated by single dots, at most 64 characters | "Digits and dots only" allows `..`, which leaves the archive |
| 7 | Conversion is refused rather than lose any bit that isn't padding. For the JPEG codecs, bits above `BitsStored` must be padding, and what they made is decoded and compared | Tried: JPEG-LS and JPEG 2000 dropped overlay bits without an error |
| 7 | Decompressing keeps colours as stored; YBR is not turned into RGB | The library's default changes pixel values |
| 7 | An instance that can't be converted is left untouched | A caller could otherwise send altered pixels |
| 7 | Colour planes are stored pixel by pixel after conversion | What the codecs expect |
| 7 | The `pydicom` logger is silenced and its value warnings dropped | They quote what was in a file, and reached the log |
| 7 | An archive whose layout record is lost takes the layout its files show | The default layout would hide them |
| 7 | `move` leaves in the source what the destination already had, unless `--overwrite` | The two copies may differ |
| 7 | The archive size to stay fast for is 10,000 instances: under 1 s for a query naming a patient or study, under 10 s reading every file. Measured 0.2 s and 2.4 s | No size was given |
| 8 | An AE title may not contain `/` | The web routes could not address it |
| 8 | A C-STORE is refused below a free-space limit | An allowed caller could fill the disk |
| 8 | Keep the standard rejection codes; drop the claim that a refusal says nothing about why | `0x03` and `0x07` do say why |
| 8 | The free-space limit is the setting `min_free_mb`, 1024 by default, `0` for none. A store refused for it answers `0xA700` | No limit was given |
| 8 | `pynetdicom`'s logging is switched off, errors included, not kept to warnings | Tried: its errors quoted a handler's exception and the values of a data set that would not encode |
| 8 | The listener shakes hands on each connection's own thread, with a timeout | Tried: the library does it while accepting, so one silent connection kept every caller out |
| 8 | A received instance is written with the bytes of its data set as they arrived; its file header names the data set's own UIDs | Re-encoding can change bytes |
| 8 | The key that names a C-GET or C-MOVE must be one the matching applies | Tried: declared as a sequence it passed as exact and matched the whole archive |
| 8 | A C-MOVE that is not exact, or fails before it starts, is answered `0xC514` without calling the destination. `0xA801` means only an unlisted or unreachable destination | Otherwise a bad request looks like a bad destination |
| 8 | `dicom scu get` stores into the profile's own archive; `store` takes folders too | The inherited text doesn't say where, and a study is a folder |
| 8 | A document of the listener that can't be read stops it | What was meant may have been to let fewer in |
| 8 | A restart for a new port or TLS file leaves open associations to finish; disabling ends them | An open connection keeps its terms |
| 8 | A value that can't be decoded is left out of a C-FIND: the listener answers it empty, and `scu find` says so and exits 1 | One damaged element must not lose every match |
| 8 | An AE title's `transfer_syntaxes` may be `null`, meaning those of the listener; a change writes it as `[]` | An earlier generation wrote it so. Found on a copy of its data |
| 8, 12 | Any field of `dicom_scp` and `dicom_scu` that the inherited text calls optional or empty may be `null`, meaning left unset | The earlier generation may have written them so, as it did `transfer_syntaxes` |
| 7, 12 | A move keeps in the source an instance stored there again while it moved, and counts it as failed | Deleting it would lose a version the destination does not hold |
| 8, 12 | A store never makes a deleted profile's folder again | An association open since before the delete brought it back, with patient data |
| 9 | No `SIGUSR1` refresh | Nothing sends the signal; the 3-second check covers it |
| 9 | SCP settings responses say only whether each TLS file is set; paths are set from the command line | DICOM responses hold no server path |
| 9 | A change made over the web applies before it is answered; one made by a command within 3 seconds | The status shown after a change should be true |
| 9 | `dicom scp serve` won't start while the listener is off or has no AE title; while it runs it follows the document as the server does | "Off by default" holds for it too, and `disable` means off everywhere |
| 9 | `PUT .../ae-titles/{ae_title}` changes only the profile; `PUT .../allow-any-caller` takes `{allow}`; callers and destinations are removed by query parameter | The inherited text gives no shapes |
| 9 | In `overview`, `dicom_scp.ae_titles` is a list of `{ae_title, profile}` | The inherited text gives no shape |
| 9 | An AE title can't be `.` or `..` | A browser takes them for steps in an address |
| 9 | The listener's `host` is letters, digits and `. _ : % -` | It is logged, and can now be set over the web |
| 10 | The `profile.ts` test moves to the step that creates the file | The test came first |
| 10 | A Python test checks every endpoint in `contract.json` exists | A missing route showed only in the running UI |
| 10 | Notes render without raw HTML, and Mermaid runs in strict mode | Shared notes run in other users' browsers |
| 10 | A diagram is shown as a picture, not put into the page. Links inside it can't be clicked | Its source may be another user's; a picture can run and load nothing |
| 10 | A diagram's own directives can't change `themeCSS` | Tried: in strict mode a diagram could still add CSS of its own |
| 10 | Pictures from other sites in a note are not fetched. Links to other sites open in a new tab without a referrer | Fetching would tell that server who opened the note |
| 10 | The page shown is named after `#` in the address | A reload keeps it, with no router dependency |
| 10 | The browser asks before a tab with unsaved text is closed | The tab's storage lasts through a reload, not past the tab |
| 10 | A session ends when the server refuses to renew it, not when the server can't be reached | A restart would otherwise sign out every open tab |
| 10 | Sign-out also calls the logout route of step 4 | Clearing the tab alone would leave the refresh token valid |
| 10 | The plain editor keeps a note's line endings | A text box turns them all into `\n`, so saving one change would rewrite every line |
| 11 | The Rich editor is off until chosen | The plain editor changes only what is typed; the Rich one may write an edited part another way |
| 11, 12 | The Rich editor is offered for `.md` notes only | It put Markdown's escapes into typed plain text |
| 12 | The docs check and the branch-changing steps of the squash skills are scripts, `docs-stale.sh` and `release.sh` | As commands in the skills' text they could not be tested, skipped whole version files and carried on after a failure |
| 11 | The Rich editor is assembled from Crepe's parts: formatting bar, link pop-up, lists and tables. No picture block, equations or code editor | Tried: the picture block writes its zoom into the picture's description. The rest add weight |
| 11 | Since `v0.4.0` it also has handles beside each block, a `/` menu of blocks, and a bar that shows and changes the Markdown at the cursor | The owner asked to see what can be selected and edited |
| 11 | It shows pictures through a view of its own, which never puts a note's picture address into the page | Tried: the library's view made the browser ask other servers for them |
| 11 | `@milkdown/crepe` and `@milkdown/kit` are pinned at 7.25.0 | 7.27.0 had been out for 2 days |
| 11 | The Workbench takes `PATH` from a login shell | Node installed with nvm is otherwise not found |
| 11 | Packaging and installing the extension asks first, as the installer does, and copying the theme lists what will change | Both change things outside the repository |
| 11 | Dev servers and watch builds are processes of the window with an output channel; checks and Setup are VS Code tasks | What runs until stopped has to be stoppable from the sidebar; the installer may need a terminal for `sudo` |
| 11 | **Run all** goes one check at a time and past one that can't run | Each has its own terminal to read |
| 11 | In a remote window, such as WSL, a folder opens in a terminal | There is no file manager to show it in |

## Fixes after `v0.1.0`

| Finding | Decision | Why |
| --- | --- | --- |
| L21 | The installer's dependency check ignores the project's own version | After a version bump nothing has to be installed. The installed package keeps the number it had; the code reads `__version__` |
| M12 | The Rich editor takes a pasted picture file over HTML only when that HTML is one picture and no text | Office apps put a picture of what they copy beside its HTML |
| L17 | The browser asks before the tab is closed while it holds anyone's unsaved text | The text is in the tab whoever is signed in, also after a session has ended |
| L18 | The elements the editor library makes from pasted Markdown are made in a document apart | A picture element of the page asks for its address as soon as it has one |
| E1, E2 | `monitor_until_dead`, its variant and `save_fastapi_settings` are gone, though the inherited prompts ask for them | Only their tests used them |
| L3 | A config document may nest 100 deep | Far deeper, showing or checking one fails |
| L5 | Names of notes locations and AE titles are shown whatever they are; in your own documents every name is still tested | Only the app's documents tell which names you chose |
| L6 | A user name with no password in an `http`, `https`, `ws` or `wss` address is hidden | It is how a token is written there, and can't be told from a name |
| L7 | The data folders are made when first used, not when an app is chosen | Asking for help makes none |
| L13 | `notes edit` keeps the editor's copy only when it differs from the note | A copy with nothing new in it is private text left in a temporary folder |
| L15 | A study or series folder that is a link is not part of the archive: nothing in it is found or deleted, and a store into it is refused | Queries already passed it over, and moving an instance deleted files through it |
| E4 | A note over 20,000 characters is written out after 1 s of quiet, not 0.2 s | Writing out takes about 0.1 s at 30 KiB and 0.35 s at 100 KiB |
| M16 | A hard reset stops on stashes and other worktrees, and only names tags | A remote may hold the tags; it never holds the others |
| L26 | An older backup is kept under a second name, and the new one takes its usual name | `release.sh reset` needs `<branch>-backup` to hold the branch |
| L20 | As the window closes, what the Workbench started has 2 s to end and is then killed; Stop still gives 5 s | VS Code allows 5 s in all. A server's files are moved into place whole and its index is a database, so a kill leaves no half file. It can leave a hidden `.tmp` file, or a change of several files half done |
| M4 | The listener keeps the association limit itself and counts only callers that asked. At most 32 connections that have not asked may wait from one address and 128 in all, or `maximum_associations` if that is more; one past either closes the one that has waited longest | The library counts every connection. Refusing the newest instead would keep callers out for as long as silent connections are held |
| M4 | Connections that are held waiting still take processor time | The library looks at each every millisecond. Looking less often made every association slower to set up: 79 ms became 172 ms at the longest pause tried |
| E3 | No record of where each instance is; the series folders are only searched more cheaply | The command line and the server both change an archive, so a record could go stale |
| M8 | A used refresh token that comes back ends its sign-in, and so does signing out with any token of it. A sign-in can be renewed for 30 days (`session_expire_minutes`) | Whoever renewed first with a stolen token kept it for good. A duplicated browser tab shares its token, so both tabs are signed out: the cost of catching a stolen one |
| M8 | Tokens made before this are refused, so everyone signs in once more | They name no sign-in |
| M7 | While the Microsoft client is being built, other sign-ins are refused, not queued | Each waiting request holds one of the server's threads |
| L8 | Only the object ID (`oid`) or `upn` of a sign-in puts someone on the allowed list, not `email` or `preferred_username`. A refusal logs the object ID | Entra does not verify those two, and they can change. Not tried against a real tenant |
| L27 | Who created a shared note is recorded under the note's real path, so a folder that is a link stays usable | A link gave a note a second name, under which it had no creator |
| L33 | A server in the background is not asked: `kill -INT` stops it | It can't read the answer, and trying to stops the process |
| L35 | A renewal whose answer is lost, or a reload during it, ends the sign-in. No short time in which a used token still works | A stolen token could be used in that time. Signing in again costs less, and unsaved text stays |
| L36 | `index.html` carries the rule for pictures that the servers send | Mermaid loads a picture a diagram names while it draws, and `npm run dev` sends no rule |
| L37 | The Rich editor takes pasted and dropped picture files itself, not through the library's upload | The library's place for a picture goes with the text around it |
| L41 | A settings change over the web refuses `null` | It would put a list of accepted transfer syntaxes back to all of them |
| L44 | The preview shows a `<br />` that stands alone as an empty line; the Rich editor still writes it | The library says empty lines are lost on reload without it |
| L10 | The server reads the answer to "Stop?" through its event loop, not on a thread | A second signal could not interrupt a thread that waits at `input()` |
| C1 | A decompressed colour JPEG that said `YBR_FULL_422` says `YBR_FULL` | Every pixel then has its own colour values, which the old label denies |
| H3 | A connection is dropped after `timeout` without a byte in the middle of a message, read or written | Without a limit it was held for ever. A caller that is only slow is not dropped |
| H3 | As the listener stops, an association has 2 s to end and then its socket is shut | One halfway through a message can't be told to go |
| H4 | A save that ends after its view was left is taken in by the view of the note that is then open; with none open, only the tab's copy is tidied | The old view would delete what had been typed since |
| M19 | In the Rich editor a picture goes after what was selected when it was asked for, and replaces nothing; with no cursor put yet, at the end of the note | The cursor first stands at the start, where front matter is |
| M20 | Share and Make private are off while a picture is on its way; its link is not carried across | The upload itself can reach the server after the note has moved, and fail |
| M21 | A paste that has its own text, as HTML and plain text, is pasted as text in both editors, whatever picture comes with it | Office apps send both |
| M22 | The files are taken off a drag that starts in the Rich editor | The library uploads any file a drag carries. Dragging a picture out of the browser to save it may no longer work; not tried |
| M27 | `scu store` does not follow a folder that is a link; it counts it as failed unless what it leads to is sent anyway | It may lead anywhere, so following it could send another patient's files |
| M29 | A patient ID or accession number without its integration id is refused, also beside a complete pair | Left out, the PACS can't check the one against the other. A site with one group set can't launch an entry that holds both |
| M30 | A request body is at most 512 KiB, except a note's or a picture's, and a refusal lists at most 20 problems. One with more keys than 16, or than twice its model's fields, is one problem, on every route that refuses unknown keys | A refused body costs many times its size in memory |
| M31 | What ends after the user moved on is told where they now are | A page that changes under someone drops what they typed |
| M32 | A teaching case being written is kept in memory rather than asked about as its page is left; Cancel, sign-out and closing the tab ask | Leaving then loses nothing, and identifiers stay out of the browser's storage |
| M34 | The listener accepts no Deflated syntax | The network library inflates what arrives in it without a limit. A cap would mean measuring every message before it is decoded, and one under it would still cost several times its size. A caller that offers nothing else is refused |
| M37 | At most 8 requests wait for a hub, none longer than its `timeout`; one more is told it is busy | Each that waits holds one of the server's threads. A household's screens should ask far less at once; not tried with a real hub |
| M38 | A `home` command acts on the hubs that answer, and says which it left out | The owner's choice. A room of the same name in the hub that is away is then not switched |
| L45 | At most 40 million values of a frame are drawn (rows by columns by samples) | Drawing takes up to some 30 bytes for each. A mammogram holds about 30 million |
| L48 | `scu get` and `move` refuse `--patient-name`, `--modality` and `--study-date` | A system may ignore what is not a patient ID or a UID, and send more than was asked. Not tried against another PACS |
| L73 | A command waits for those before it that reach the same lights, and none is dropped for being overridden | A room's scene may not set every light, so dropping could lose a change |
| L74 | What fails after the Archives page was left is said on the next visit to that profile's archive | A delete that failed would be taken for done |
| L75 | A case draft keeps the case it started from and Save reads it again; cases carry no revision | A revision would change the stored format and the API. Two saves in the same instant can still overwrite |
| L61, L62, L90 | Where the Rich editor's change would lose something, it is greyed out, its shortcut does nothing and typed Markdown stays as text; an address that its link's text already shows goes into a code block | Rewriting a link as `text (address)` would change what was typed, and a command with an address in it is common |
| L64 | Keys that step through the closed block style box only show a style; Enter or leaving the box asks for it | Applying at each key sent the cursor back to the text at the first arrow |
| L65, L89 | An exported address with a bracket in it, or before what is escaped, is written `<address>` | A bare address takes a backslash after it into itself in GitHub-flavoured readers |
| L91, L92 | Inline code keeps a link around it and leaves a picture or a line break outside it, rather than being greyed out | Unlike a code block, inline code can be inside a link, so nothing need be refused |
| L55 | The server's account may delete any teaching file, whole, and still change only its own | One who left, or one user filling all 100 places, could not be undone. The owner's choice |
| L80 | A notes folder that is a link to something that is not there is an error, not a folder to make | What is made there is hidden when the disk is mounted |
| L81 | Across filesystems a note and its pictures are copied, and removed once both copies are in place | A rename can't cross, and a copy that fails must leave them together where they were |
| L50 | Validate holds `time` to the signed time, in whole seconds, within `max_skew_seconds` | It is the allowance already made for another implementation's clock |
| L51 | A saved `launch_url` or integration id that no launch could use makes the document invalid | Said where it is set, not as every launch failing |
| L57 | `%` is refused wherever a launch's values are checked, in validate too; `+` is not | Not confirmed that Sectra decodes the text, and refusing costs little |
| L58 | Microsoft's `upn` claim is tried before `oid` | Someone listed by both is then admitted by a name a PACS can be told |
| L67 | A release asks `release.sh check-remote` whether `origin/evolution` holds new work, not whether `evolution` is behind it | After a generation closes, `origin` holds what `evolution-backup` does until it is force-pushed |
| L68 | The installer compares `package-lock.json` with what npm records as installed, and still runs `npm ls` | `npm ls` takes any version `package.json` allows; the record doesn't show a package deleted since |
| L71 | An unquoted value is taken for a key only with a digit in it and no space before `=` | Names in code would match. A key with no digit, or an unquoted `name = value`, passes |
| L72 | A hard reset stops on files only `.git/info/exclude` keeps out, and names hooks and local settings without their values | The files would be published by a later push. A value can be a token |
| L85 | A Hue request, retries and all, has `timeout` seconds; a Caséta connection has three times its `timeout` | A timeout alone starts anew with each byte and each answer. A Caséta look asks many things, so one would cut a large home off; not tried with a real hub |
| L88 | Nothing asks for a Deflated syntax, and a system that names one unasked is hung up on; `scu store` still offers a deflated file its own | The library inflates what arrives without a limit, and takes whatever syntax the answer names, offered or not |
| A16 | The squash skills give the commands that bring a GitHub commit to `funday`, and the user runs them; closing asks that `evolution` be a release, and the docs check compares with the last release tag | The merge can make a commit, which no skill makes unasked. Nothing had checked the docs against such a commit |
| T15 | A reset to the skeletons keeps `python/tests/test_release_scripts.py` from the closed generation | It is the only test of `.claude/scripts` and `.dotfiles`, which are kept |
| L59 | One status check at a time goes to a system (`turns.py`, as the hubs use); a few wait, none for long | Each holds a worker thread for `timeout`, which has no upper bound |
| L79 | Wrong passwords, and sign-ins under way, are counted for each address, and all addresses together get ten times one's share. A wrong password is forgotten after `login_lockout_seconds` | One count for everyone let a guesser keep the owner out. The ceiling still bounds guessing from many addresses |
| L49 | A profile's connections (Informatics, Sectra) have no TLS, which the READMEs say | Documented, not built: one person uses the apps, on one machine. `dicom scu` and the listener have TLS |
| E10 | A delete, copy or move looks through each archive once; a store still looks for itself | Storing must find the old copy, which may have arrived since. There is still no record of where instances are (E3) |
| E11 | A frame is read alone only where the file's pixels are as long as its tags say, and is otherwise read whole | pydicom does not check the length when it reads from a file, and would draw a short one from what follows |
| E12 | A teaching list still reads every teaching file | It answers with every case anyway, and a profile has at most 100 files of 500 |
| E14 | A look at a Caséta hub is shared for 2 seconds, and dropped by a command made here | A look is a new connection and a request for each zone, and each open page asks every 5 s. Not tried with a real hub |

## Sectra

Made on 2026-12-28, for the first vendor.

| Decision | Alternative | Why |
| --- | --- | --- |
| A vendor is switched on for each profile, in its `vendors` document | One switch for the whole install | The owner's choice |
| Vendors have a section of their own in the web UI | Put their pages among the core's | The owner's choice |
| A launch URL is sealed as the Sectra .NET reference SDK seals it | A format of our own | Uniview has to open it |
| Everyone signed in may launch, as themselves; the server's account may name any PACS user | The server's account only | The owner's choice |
| `unseal` needs no sign-in | Sign-in, as every other route of a profile asks | The owner's choice, as in the code this was ported from: a query that opens is its own proof |
| A launch URL can be validated, each check on its own, by a page and a route | Only `unseal`, which stops at the first fault | It tests an implementation of the format |

## Informatics

Made on 2026-12-30, when worklists, teaching files and the study search moved out of Sectra.

| Decision | Alternative | Why |
| --- | --- | --- |
| They are a core area, `informatics`; only launching stays Sectra's | Leave them with Sectra | The owner's choice |
| Their data is kept for each profile | One store for the install | The owner's choice |
| The search has its own archive settings, in the `informatics` document | Use those of `vendor_sectra` | The owner's choice |
| Stores kept under `sectra/` are moved when first needed, and a failed move is an error | Read both places | An empty list would look like lost data |
| Searching and retrieving are for the server's account; lists and cases for everyone signed in | One rule for all | DICOM has no access control by user, so a search sees all the archive lets this app see |
| Everyone signed in reads how the archive and the vendors are connected to, never a key or a secret | The server's account only | Their pages say what is asked and whether it answers |

## Home Automation

Made on 2026-12-31, for a core section with Philips Hue as its first vendor.

| Decision | Alternative | Why |
| --- | --- | --- |
| A vendor is any company's system, not only a DICOM one; Hue is `vendors/philips/hue` | A second kind of plug-in beside vendors | The opt-in, settings and commands are the same |
| The bridge is set up per profile | One for the whole install | As every vendor is |
| Everyone signed in may see and switch in a profile that has the vendor on; settings, key and pairing stay with the server's account | The server's account only | The owner's choice |
| The certificate the bridge shows at pairing is pinned by its SHA-256 | Check it against Signify's root certificate | Needs no file from Signify's developer site. A changed certificate means pairing again, and the pairing itself is trusted |
| The bridge's address is given, not discovered | Signify's discovery service, or mDNS | The service would be told the public address, and mDNS does not cross WSL2's default networking |
| The standard library speaks to the bridge | `httpx`, `aiohue` | No new dependency, and the certificate is checked before anything is sent |
| Rooms, lights and scenes are the core's (`home/`); a vendor is asked through a `Hub` | Hue's own commands and routes | A second home system adds a `Hub`, and no new commands or pages |
| `GET home` lists a hub that can't be asked, with why, and answers `200`; a change answers `409` or `502` | Fail the whole answer | One hub that is off should not hide the others |
| Giving a brightness switches on; off with a brightness is refused | Remember a brightness for later | It is what moving a slider means |
| The log of a change holds IDs and who, never names | Log names | A room's name can tell who lives there |
| The page asks again every 5 seconds while seen, once the last answer is in | The bridge's event stream | The stream is left out for now. An unreachable bridge takes the whole timeout to answer |
| A slider asks when let go, and changes that could undo each other go one at a time, in the order asked (L73) | Ask all along the drag | A bridge takes few changes a second, and two on their way at once can arrive in the other order |
| The command that switches a vendor on lists those already on | Name the one wanted | `config set` replaces the list, so the shorter command would switch the others off |

Added the same day, when Home Automation got an overview and a page for each system:

| Decision | Alternative | Why |
| --- | --- | --- |
| Home Automation is an overview, with a page for each system under it | One page with every system in full | The owner's choice |
| The overview has each room's switch and no more | A summary for each system, or links only | The owner's choice |
| A page asks each system it shows on its own, by `GET home/{vendor}` | Ask `GET home` and show one hub of it | A hub that is slow or away holds up no other, and a page asks nothing of a hub it doesn't show |
| Both pages are always in the sidebar, and say what to do while off | Show only the systems switched on | That page is where setting one up is explained |

Added the same day, for Lutron Caséta:

| Decision | Alternative | Why |
| --- | --- | --- |
| `pylutron-caseta` pairs; this app's own client does the rest | The library for everything, or our own pairing | The owner's choice. A hub pairs only with the certificate of Lutron's app, which the library holds; the rest is a few JSON messages, with no event loop to run |
| The hub is trusted by the authority it gave at pairing, with no name checked | Check a name, or pin the certificate | Its certificate names no address, and the authority is what the hub gives |
| The key is kept in the profile's document, and written to a private temporary file only to be loaded | A key file beside the data | It is copied, hidden and removed with the other settings; `ssl` loads keys from files only |
| Contact closures and keypad lights are not lights, though the library counts them as switches | As the library has it | A closure may open a garage door, and a room switch would press it |
| Blinds that only tilt, or only open and close, are not shown | A shade with fewer controls | They have no position to set |
| `devices` says what the hub tells of each zone, and `--raw` gives its answers | List the devices only | The answers are known from the library's test files, not yet from a real hub |

Added the same day, when Home Automation got Caséta's lights and scenes:

| Decision | Alternative | Why |
| --- | --- | --- |
| A room is switched one light at a time, and a refused light stops no other | Ask for the room at once | Lutron has no command for a room |
| Switching a room on turns on its dimmers and wall switches that are off, and leaves plug-in switches alone; off is for every light | Every light, both ways | A plug may have an appliance in it |
| A room's brightness moves its dimmers alone | Also switch its other lights on | Sliding a room down should not switch a full light on |
| A light or a scene is looked up on the hub before it is commanded | Command the ID as given | A light command can't reach a shade, a fan or a contact closure, and only a scene's button is pressed |
| A room with no light isn't listed | As the hub has them | Lutron has rooms that hold only a remote or a sensor |
| A light whose level the hub doesn't tell is shown as off | Leave it out, or fail the hub | It can still be switched |
| `home set` and `home scene` take `--vendor` | Names of their own in every system | Two systems are likely to have a Kitchen each |
| A connection for each look and each change | Keep one open | Simpler. How soon a real hub takes a new one is untried |

Added the same day, when Home Automation got fans and shades. A room with a fan or a shade and no light is now
listed, without a switch; one with only a remote or a sensor still isn't:

| Decision | Alternative | Why |
| --- | --- | --- |
| A room's switch and slider never move its fans or shades | A room off stops the fan and closes the blind | They are not lights, and moving them unasked can surprise |
| A fan or a shade is looked up on the hub before it is commanded, as a light is | Command the ID as given | A speed or a position reaches only the kind it is meant for |
| A shade is 0 closed to 100 open | Lutron's own word, level | It reads the same for any system. That 100 is fully open is as `pylutron-caseta` has it; no real shade has been tried |
| Stop is its own request, and drops a position the page has not sent yet | A position that means stop | A stopped shade must not be moved again by what waited |
| Stop takes its turn at the hub like any command | Let it pass the request under way | Passing could get Stop to the hub before the move it is to stop |
| `home fan` and `home shade` take `--room` | Names of their own for every one | Rooms tend to name theirs alike, such as a Blind in each |
| `home set --room` means the room with lights, of those that share a name | Refuse the name | A room of another system with only a blind can't be what is meant |

Added on 2027-01-01, when Home Automation got Hue's zones:

| Decision | Alternative | Why |
| --- | --- | --- |
| A hub's zones are a list of their own, beside its rooms | A room of another kind | A light is in one room and may be in several zones, so it would be counted twice among the rooms |
| A zone places no light: one in a zone and no room is still in no room | Count it as placed | "In no room" keeps its meaning |
| A scene name that a room and a zone share is refused until `--room` or `--zone` says which | Take the room's | The Hue app gives rooms and zones the same names, and a guess could set the wrong lights |
| A zone's card lists every light with its own controls, as a room's does, so a light is on the page twice | The lights folded away, or only their names | The owner's choice |
| The overview has a switch for each zone, under a heading of its own | Rooms only | The owner's choice |

## Continuity

A data folder from an earlier generation may exist. New code runs only against a throwaway `XDG_DATA_HOME` until it
has been tried on a copy of the old folder. The inherited docs don't give every on-disk format (the user-key hash,
lock records, `notes_owners.json`).

Tried on a copy on 2026-12-26: the settings, the shared, private and external notes, and the listener work, after
the `null` change above. That data had no `notes_owners.json`, registered keys or DICOM archive, so those are still
untried. Its settings register note folders outside the data folder, so a trial must point its copy at copies of
them.

## Dependencies and licences

Each dependency is listed here with its licence when it is added, and checked against `GPL-3.0-only`. Permissive
licences and GPL-3.0 are fine. GPL-2.0-only is not. AGPL-3.0 would also oblige offering the source to network users,
so it needs its own decision.

Added in step 1 (2026-12-25):

| Where | Packages | Licence |
| --- | --- | --- |
| `python/` development | `pytest`, `pytest-cov`, `ruff`, and `hatchling` to build | MIT |
| `react/`, `chromium/` | `react`, `react-dom` (shipped in the builds) | MIT |
| `react/`, `chromium/` development | `vite`, `@vitejs/plugin-react`, `@types/react`, `@types/react-dom`, `@types/node` | MIT |
| `workbench/` development | `vite`, `@types/node`, `@types/vscode` | MIT |
| Node development | `typescript` | Apache-2.0 |

Their indirect dependencies are MIT, Apache-2.0, BSD, ISC and, for `lightningcss` (a Vite build tool that is not
shipped), MPL-2.0. All are compatible with `GPL-3.0-only`. The web builds list what they bundle in
`dist/THIRD-PARTY-LICENSES.md`.

Added in step 2 (2026-12-25), the first runtime packages:

| Where | Packages | Licence |
| --- | --- | --- |
| `python/` | `typer` (command lines) and `pydantic` (secret field types; the library first imports it with its first model) | MIT |
| Indirect | `annotated-doc`, `annotated-types`, `markdown-it-py`, `mdurl`, `pydantic-core`, `rich`, `typing-inspection` | MIT |
| Indirect | `shellingham` | ISC |
| Indirect | `typing-extensions` | PSF-2.0 |

All are compatible with `GPL-3.0-only`.

Added in step 4 (2026-12-25), for the server and sign-in:

| Where | Packages | Licence |
| --- | --- | --- |
| `python/` | `fastapi`, `msal`, `pyjwt` | MIT |
| `python/` | `uvicorn` | BSD-3-Clause |
| `python/` | `cryptography` | Apache-2.0 OR BSD-3-Clause |
| `python/` | `python-pam` (PyPI declares none; its `LICENSE` file is MIT) | MIT |
| Indirect | `anyio`, `charset-normalizer`, `h11`, `urllib3` | MIT |
| Indirect | `cffi` | MIT-0 |
| Indirect | `click`, `idna`, `pycparser`, `starlette` | BSD-3-Clause |
| Indirect | `opentelemetry-api`, `requests` | Apache-2.0 |
| Indirect | `certifi` | MPL-2.0 |
| `python/` development | `httpx2` (the test client), with `httpcore2` and, for browser builds of Python only, `httpx2-jsfetch` | BSD-3-Clause |
| `python/` development, indirect | `truststore` | MIT |

All are compatible with `GPL-3.0-only`.

Added in step 7 (2026-12-25), for DICOM. The `imaging` extra is optional, and the development group installs it.

| Where | Packages | Licence |
| --- | --- | --- |
| `python/` | `pydicom`, `pynetdicom` | MIT |
| `imaging` extra | `numpy` | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| `imaging` extra | `pillow` | MIT-CMU |
| `imaging` extra | `pylibjpeg`, `pylibjpeg-rle` | MIT |
| `imaging` extra | `pylibjpeg-openjpeg` (builds in OpenJPEG, BSD) | MIT |
| `imaging` extra | `pyjpegls` (builds in CharLS, BSD-3-Clause; the package carries no licence file) | MIT |
| `imaging` extra | `pylibjpeg-libjpeg`, with the libjpeg it builds in | GPL-3.0 |

All are compatible with `GPL-3.0-only`.

Added for Lutron Caséta (2026-12-31), used only to pair with a hub:

| Where | Packages | Licence |
| --- | --- | --- |
| `python/` | `pylutron-caseta` | Apache-2.0 |
| Indirect | `orjson` (compiled) | MPL-2.0 AND (Apache-2.0 OR MIT) |

All are compatible with `GPL-3.0-only`.

Added in step 10 (2026-12-26), shipped in the web build:

| Where | Packages | Licence |
| --- | --- | --- |
| `react/` | `react-markdown`, `remark-gfm`, `mermaid` | MIT |
| Indirect | `dompurify` | MPL-2.0 OR Apache-2.0 |
| Indirect | `elkjs` (taken as GPL-3.0-or-later) | EPL-2.0 OR GPL-3.0-or-later |
| Indirect | `khroma` (its manifest declares none; its licence file is MIT) | MIT |
| Indirect | `robust-predicates` | Unlicense |
| Indirect | the rest | MIT, ISC, Apache-2.0, BSD-3-Clause |

All are compatible with `GPL-3.0-only`. `mermaid` is 12.4.1: 13.0.0 had been out for only 10 days.

Added in step 11 (2026-12-26), for the Rich editor and the Workbench:

| Where | Packages | Licence |
| --- | --- | --- |
| `react/` | `@milkdown/crepe`, `@milkdown/kit` | MIT |
| Indirect, in the web build | ProseMirror, remark, Vue and the rest | MIT, ISC, Apache-2.0, BSD-3-Clause |
| `react/` development | `jsdom`, `@types/jsdom` | MIT |
| `workbench/`, copied into `icons.ts` | 15 Codicons from `@vscode/codicons` | CC-BY-4.0 |
| `workbench/` development | `@vscode/vsce` | MIT |
| Indirect | `binaryextensions`, `editions`, `istextorbinary`, `textextensions`, `version-range` | Artistic-2.0 |
| Indirect | `@vscode/vsce-sign` and its platform packages (Microsoft's signing tool) | Microsoft's own terms |

What is distributed is compatible with `GPL-3.0-only`. `vsce-sign` is not free software: it comes with `vsce`, is no
part of the `.vsix`, and packaging worked without its install script having run.

Added for the teaching-case export (`v0.3.0`), shipped in the web build:

| Where | Packages | Licence |
| --- | --- | --- |
| `react/` | `pdfmake` | MIT |
| Indirect, packed into its build | `pdfkit`, `fontkit` and the rest | MIT, and BlueOak-1.0.0 for `sax` |
| The font it ships | Roboto | SIL OFL 1.1, a font licence the FSF counts as free; its text is `react/public/THIRD-PARTY-FONTS.txt` |

All are compatible with `GPL-3.0-only`.
