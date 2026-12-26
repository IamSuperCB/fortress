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

## Continuity

A data folder from an earlier generation may exist. New code runs only against a throwaway `XDG_DATA_HOME` until
it has been tried on a copy of the old folder. The inherited docs don't give every on-disk format (the user-key
hash, lock records, `notes_owners.json`), so old private notes may not be found.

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
