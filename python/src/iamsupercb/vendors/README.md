# vendors

A **vendor** is a named integration with one DICOM system. Each has its own settings in a profile, so each profile
can talk to a different system, and a check that the system answers (C-ECHO). What else it does is its own.

There is one: **Sectra**, with sealed launch URLs for Uniview, study lists and teaching files, and search and
retrieval of its studies.

```bash
uv run solitude config set vendors --json '{"enabled": ["sectra"]}'     # the vendors this profile uses
uv run solitude config set vendor_sectra --json-file sectra.json        # a file keeps the secret out of your history
uv run solitude vendors sectra settings     # as used, secrets hidden; creates the document
uv run solitude vendors sectra status       # C-ECHO; exit 1 if it does not answer
uv run solitude vendors sectra launch --user-id ann --patient-id 12345 --accession A000001
uv run solitude vendors sectra unseal '<url or query>'                  # quote it: it holds ? and #
uv run solitude vendors sectra find --patient-name 'Doe*'                # or by ID, accession, date, modality
uv run solitude vendors sectra retrieve --study-instance-uid <uid>      # into this profile's archive
```

`-p NAME` before `vendors` picks the profile. The commands work whether or not the profile lists the vendor; the web
server offers it only to a profile that does.

## Settings

The profile's `vendor_sectra` document. `IAMSUPERCB_VENDORS_SECTRA_<FIELD>` variables fill it when it is first made,
and do nothing after that.

| Field | Default | Meaning |
| --- | --- | --- |
| `host`, `port` | `localhost`, `104` | Where Sectra's DICOM service is |
| `ae_title` | `SOLITUDE_SECTRA` or `MULTITUDE_SECTRA` | This app's title when it calls Sectra |
| `remote_ae` | `SECTRA` | The title Sectra is called by |
| `timeout` | `30` | Seconds to wait for it |
| `launch_shared_secret` | empty | The URL launch secret: an AES-256 key in base64 (32 bytes) |
| `launch_url` | empty | The launch address without its `?`, such as `https://<host>/uniview/#/apiLaunch` |
| `mrn_integration_id`, `acc_no_integration_id` | empty | Your site's integration group names, used when a launch names none |
| `max_age_seconds` | `300` | How old a sealed query may be when **this app** opens it |
| `max_skew_seconds` | `60` | How far ahead its clock may be |
| `move_destination` | empty | The AE title of this server Sectra sends a retrieved study to. Empty: the only one serving the profile |
| `issuer_of_patient_id` | empty | The issuer to search with, for a site whose Sectra has several |

The two limits do not change how a URL is made, nor how long Sectra accepts one. The secret is hidden wherever
settings are shown, and `profile clone` copies it with the other settings.

## Launch URLs

`sectra/launcher/` seals a query the way the Sectra .NET reference SDK does, so Uniview can open a patient or an
accession for a user:

1. The query holds `pat_id` with `mrn_integration_id`, `acc_no` with `acc_no_integration_id` (at least one pair),
   `user_id` and `time`. A value with `&`, `=`, `#`, whitespace or a control character is refused.
2. A random 12-byte nonce and the secret give two keys (HKDF-SHA256).
3. The query is encrypted with AES-256-GCM, laid out as `version(2) | nonce(12) | tag(16) | ciphertext`.
4. It is signed with HMAC-SHA256 over `timestamp | nonce(32) | data`, the timestamp in .NET ticks.
5. The URL is `launch_url` + `?sharedSecretEncryptedUrlQuery=` + the URL-encoded base64 of `nonce | signed`.

A URL holds the identifiers, encrypted. It is not single-use: it can be used again while it is young enough.

`unseal` does the reverse, to see what a URL holds or to test another implementation of the format. It checks the
signature first, then the age, and only then decrypts. `--max-age` overrides `max_age_seconds`; `--any-age` skips
both time checks. What it prints has patient identifiers in it. A failure names its step:

| Step | What is wrong |
| --- | --- |
| `input` | no value, or a URL without `sharedSecretEncryptedUrlQuery` |
| `encoding` | not standard base64 after URL-decoding (the URL-safe alphabet and missing padding are not accepted) |
| `length` | too short to hold the fixed fields |
| `signature` | the wrong secret or key derivation, or altered bytes |
| `expired` | outside the time window |
| `version` | the encrypted part does not start with version 2 |
| `decrypt` | the signature is good but decryption fails: the wrong cipher key, or tag and ciphertext swapped |
| `text` | the decrypted bytes are not UTF-8 |

From Python, after `paths.use_app(...)`:

```python
from iamsupercb.vendors.sectra.launcher import build_launch_url, make_request
from iamsupercb.vendors.sectra.settings import SectraSettings

settings = SectraSettings.load()  # or load("work")
request = make_request(settings, user_id="ann", patient_id="12345")
build_launch_url(settings, request)
```

## Finding and retrieving studies

Sectra answers DICOM queries (C-FIND) and retrieves by **C-MOVE only**, so it *sends* what you retrieve to this app's
[DICOM listener](../dicom/README.md). This follows the
[conformance statement of 27.1](https://medical.sectra.com/conformance-statement-27-1/); your version may differ.

**Searching** needs only that Sectra accepts this app: its `ae_title`, from this host. Give at least one of:

| Search by | As |
| --- | --- |
| Patient ID, accession number | exact, case and all; `*` and `?` are wildcards |
| Patient name | as Sectra keeps it, `Family^Given`; case does not matter |
| Study date | a day, or a range open at either end: `20260101-20260131`, `20260101-` |
| Modality | one code, such as `CT`: studies that have it |

Sectra does not search by letters outside plain ASCII, so they are refused: put `*` in their place. **When more
studies match than its limit (750 unless a site changed it), Sectra answers with none at all**, so an empty result
may mean a search that is too wide. At most 1000 are shown.

**Retrieving** fetches one study into the profile's archive, and needs three things:

1. **The listener on, where Sectra can reach it.** It listens on `127.0.0.1` unless told otherwise, which Sectra
   can't reach. Under WSL2, Windows must pass the port through too (mirrored networking, or a port proxy, after
   which every caller has the proxy's address).
2. **An AE title serving the profile that lets Sectra call it**, with the AE title Sectra *sends* as, which may not
   be its `remote_ae`:

   ```bash
   uv run solitude dicom scp ae callers add SOLITUDE <Sectra's sending title> --host <Sectra's address>
   uv run solitude dicom scp settings set --host 0.0.0.0
   uv run solitude dicom scp enable          # then `serve`, or `dicom scp serve`
   ```

3. **In Sectra:** this host, which it must know by name (by default it accepts only hosts whose name resolves), and
   that AE title with the listener's port as a move destination.

The study lands in the archive of the AE title's profile, so `move_destination` must be a title of the profile you
are in. `timeout` covers each wait for Sectra: raise it if Sectra fetches from a long-term archive before it starts
sending. A browser or a proxy may give up on a very large study, which still arrives.

The server's log says who searched and how many were found or sent, and nothing of what. What is retrieved is kept
as every archive is, **unencrypted**.

## Over the web

Under `/api/profiles/{profile}/vendors`, for everyone signed in. `GET` there answers `{"enabled": [...], "owner": bool}`.
The rest is under `sectra/`, and answers `404` until the profile lists it:

| Route | What it does |
| --- | --- |
| `GET settings`, `GET status` | the connection settings (nothing of the launch settings); the C-ECHO |
| `POST launch` | `{"url": ...}` from `user_id`, `patient_id`, `accession_number`, the integration ids and `fallback_url` |
| `GET`, `POST worklists`; `DELETE worklists/{id}` | your study lists |
| `POST worklists/{id}/studies`; `DELETE worklists/{id}/studies/{study_id}` | the studies of one |
| `GET`, `POST teaching`; `GET teaching/options`; `DELETE teaching/{id}` | the teaching files and the pick lists |
| `POST teaching/{id}/cases`; `PUT`, `DELETE teaching/{id}/cases/{case_id}` | their cases |
| `POST studies/search` | what matches `patient_id`, `patient_name`, `accession_number`, `study_date`, `modality` |
| `POST studies/retrieve` | have Sectra send `study_uid` here; answers when it is done, with what was sent |
| `GET unseal?sharedSecretEncryptedUrlQuery=...` | what a sealed query holds, **without signing in** |

The two under `studies/` are for the server's account only, as the archive is: DICOM has no access control by user,
so a search sees all that Sectra lets this app see. They answer `409` when there is nowhere to send a study (the
web server's listener is off, or no AE title fits), and `502` when Sectra could not or would not.

`fallback_url` is where the sealed query goes when `launch_url` is blank, such as this server's own `unseal` address.

### Who you may launch as

The server's account, and anyone in `solitude`, may name any PACS user. In `multitude` anyone else may only be
themselves, both when launching and in a study they add to a list:

| Signed in with | Their PACS user |
| --- | --- |
| Password | the account name |
| Key | the key's label; a key without one can't launch |
| Microsoft | the user principal name they are allowed by; someone allowed by object ID can't launch |

A blank `user_id` is your own. The name Microsoft shows for you is never used.

### The route without sign-in

A sealed query can't be made without the shared secret, so one that opens is its own proof, and a link to `unseal`
works. That also means **anyone who can reach the server with a URL younger than `max_age_seconds` can read the
patient ID and accession number in it**, so keep that short. It reads only, writes no settings, and answers the same
`404` for a profile that is missing or has Sectra off. Queries are left out of the access log.

## Study lists and teaching files

`sectra/worklists.py` and `sectra/teaching.py` keep them in the profile's `ephemeral/sectra/`, one file for each user's
lists and one for each teaching file, readable by the server's account only. Deleting or resetting the profile removes
them; cloning it does not copy them. There are no commands for them: they are used over the web.

- A **study list** is private to the user who made it. At most 100 lists of 1000 studies.
- A **teaching file** is read by everyone using the profile and changed only by its author. A case has a title, pick
  lists, tags, a plain-text write-up and the study to open. At most 100 files of 500 cases.

Both hold patient identifiers **unencrypted**, and nothing checks a case's text for names or other patient details.
The author is the sign-in identity, so the same person signing in another way cannot change the file.

## In the web UI

A **Vendors** section appears in the sidebar when the chosen profile has a vendor switched on. Sectra's pages are its
status, **Launch**, **Study list**, **Teaching files** and, for the server's account only, **Find studies**. What is
typed there stays in the page: it is not put in the browser's storage or the address, and the browser is asked not to
remember it. Only the server's account is given a PACS user box; anyone else in `multitude` launches as themselves.

**Find studies** searches, has Sectra send a study, and links to it in **DICOM Archives**. The last search and its
results are still there on the way back, until you sign out or reload. One study is retrieved at a time.

**Launch** from a study list or a case opens the viewer in a tab. With **Reuse the viewer tab** every launch goes to
the same tab. A browser allows that only while the tab stays linked to the app, so the viewer's page could send the
app's tab elsewhere, though it can read nothing of it. Without it, each launch is a new tab with the link cut.

A case is exported as Markdown, PDF or JSON. None of them has its identifiers, but nothing checks what was typed into
its title or text. The PDF's font lacks some symbols, such as arrows, which are spelled out in the PDF only.

## Adding a vendor

1. A package here with `settings.py`: a `VendorSettings` subclass that sets `vendor`, `document` (`vendor_<name>`),
   `env_prefix`, `ae_title` and `remote_ae`.
2. One entry in `VENDORS` in `registry.py`, and one in `MODELS` in `../documents.py`, so that `config set` checks the
   document and `config show` hides its secrets.
3. A `cli.py` that builds its group with `common_cli.vendor_commands`, which gives `settings` and `status`, added in
   `cli.py` here.
4. Its routes in `../fastapi/api/profiles/vendors/`, behind `only_if_enabled(<name>)`.
5. In `react/src/`: its name in `PAGES.vendors` and its pages in `SUBPAGES` (`route.ts`), their names and the page
   shown for each (`App.tsx`), the pages in `pages/vendors/<name>/`, their parts in `vendors/<name>/`, and its
   endpoints in `contract.json`.
