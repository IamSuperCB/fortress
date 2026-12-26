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
| 5 | In `multitude`, the paths, core config and settings routes answer only the server's own account | They showed server paths, and the SCP document, to every user |
| 5 | The content policy restricts scripts, not only images | Tokens are held in browser storage |
| 6 | Note paths are resolved, so a symlink can't leave its location | A link in an external folder could reach the data folder |
| 6 | The cross-process file lock lives in the core | The SCP settings need it too |
| 7 | A UID is digits separated by single dots, at most 64 characters | "Digits and dots only" allows `..`, which leaves the archive |
| 8 | An AE title may not contain `/` | The web routes could not address it |
| 8 | A C-STORE is refused below a free-space limit | An allowed caller could fill the disk |
| 8 | Keep the standard rejection codes; drop the claim that a refusal says nothing about why | `0x03` and `0x07` do say why |
| 9 | No `SIGUSR1` refresh | Nothing sends the signal; the 3-second check covers it |
| 9 | SCP settings responses say only whether each TLS file is set; paths are set from the command line | DICOM responses hold no server path |
| 10 | The `profile.ts` test moves to the step that creates the file | The test came first |
| 10 | A Python test checks every endpoint in `contract.json` exists | A missing route showed only in the running UI |
| 10 | Notes render without raw HTML, and Mermaid runs in strict mode | Shared notes run in other users' browsers |

## Continuity

A data folder from an earlier generation may exist. New code runs only against a throwaway `XDG_DATA_HOME` until
it has been tried on a copy of the old folder. The inherited docs don't give every on-disk format (the user-key
hash, lock records, `notes_owners.json`), so old private notes may not be found.

## Still open

| Question | Needed by |
| --- | --- |
| Archive size the queries must stay fast for | Step 7 |
| Free-space limit for incoming stores | Step 8 |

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

Python packages planned and not yet added, with the licence PyPI declared on 2026-12-25:

| Package | Licence |
| --- | --- |
| `fastapi`, `pyjwt`, `msal` | MIT |
| `uvicorn` | BSD-3-Clause |
| `cryptography` | Apache-2.0 OR BSD-3-Clause |
| `python-pam` | None declared on PyPI: check its repository before adding |
| `pydicom`, `pynetdicom` | MIT |
| `numpy` | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| `pillow` | MIT-CMU |
| `pylibjpeg`, `pylibjpeg-openjpeg`, `pylibjpeg-rle`, `pyjpegls` | MIT |
| `pylibjpeg-libjpeg` | GPL V3.0 |
