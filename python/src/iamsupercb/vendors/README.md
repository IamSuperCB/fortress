# vendors

A **vendor** is a named integration with one DICOM system. Each has its own settings in a profile, so each profile
can talk to a different system, and a check that the system answers (C-ECHO). What else it does is its own.

There is one: **Sectra**, with sealed launch URLs for Uniview. Worklists, teaching files and finding studies are not
a vendor's: they are [informatics](../informatics/README.md).

```bash
uv run solitude config set vendors --json '{"enabled": ["sectra"]}'     # the vendors this profile uses
uv run solitude config set vendor_sectra --json-file sectra.json        # a file keeps the secret out of your history
uv run solitude vendors sectra settings     # as used, secrets hidden; creates the document
uv run solitude vendors sectra status       # C-ECHO; exit 1 if it does not answer
uv run solitude vendors sectra launch --user-id ann --patient-id 12345 --accession A000001
uv run solitude vendors sectra unseal '<url or query>'                  # quote it: it holds ? and #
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

The two limits do not change how a URL is made, nor how long Sectra accepts one. The secret is hidden wherever
settings are shown, and `profile clone` copies it with the other settings.

A document written by 0.2.9 to 0.3.2 also holds `move_destination` and `issuer_of_patient_id`, which have since
moved to [informatics](../informatics/README.md#settings). Empty ones are ignored. A value in either is refused: set
it there, and take it out of this document.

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

### Validating a URL

**Vendors > Sectra > Validate** in the web UI, or `POST sectra/validate` with `{"query": "<url or sealed value>"}`,
tests a URL from this app or any other implementation of the format, against the profile's secret and time limits.
Where `unseal` stops at the first thing wrong, this reports every check as `pass`, `fail` or `skipped` (an earlier one
failed), so an old URL still has the rest of it judged. The checks are the steps above, `expired` being called `age`,
and then whether what was sealed would work as a launch:

| Check | What is wrong |
| --- | --- |
| `format` | a part is not `name=value`, a name appears twice, or there is a second `=`, a `#`, whitespace or a control character |
| `user_id` | no `user_id` |
| `time` | no `time`, or one that is not whole Unix seconds |
| `identifiers` | neither pair (`pat_id` with `mrn_integration_id`, `acc_no` with `acc_no_integration_id`), or half of one |

It answers `{"valid", "checks", "parameters", "sealed_at", "utc_kind"}`. What was sealed (`parameters`) is given only
when the signature and age pass, as `unseal` gives it, and no message repeats a value. It judges the URL by what this
app and the reference format expect; that Sectra accepts it is not something it can tell. There is no command for it.

From Python, after `paths.use_app(...)`:

```python
from iamsupercb.vendors.sectra.launcher import build_launch_url, make_request
from iamsupercb.vendors.sectra.settings import SectraSettings

settings = SectraSettings.load()  # or load("work")
request = make_request(settings, user_id="ann", patient_id="12345")
build_launch_url(settings, request)
```

## Over the web

Under `/api/profiles/{profile}/vendors`, for everyone signed in. `GET` there answers `{"enabled": [...], "owner": bool}`.
The rest is under `sectra/`, and answers `404` until the profile lists it:

| Route | What it does |
| --- | --- |
| `GET settings`, `GET status` | the connection settings (nothing of the launch settings); the C-ECHO |
| `POST launch` | `{"url": ...}` from `user_id`, `patient_id`, `accession_number`, the integration ids and `fallback_url` |
| `POST validate` | [every check](#validating-a-url) of a launch URL or sealed value |
| `GET unseal?sharedSecretEncryptedUrlQuery=...` | what a sealed query holds, **without signing in** |

`fallback_url` is where the sealed query goes when `launch_url` is blank, such as this server's own `unseal` address.

### Who you may launch as

The server's account, and anyone in `solitude`, may name any PACS user. In `multitude` anyone else may only be
themselves, both when launching and in a study they add to a worklist:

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

## In the web UI

A **Vendors** section appears in the sidebar when the chosen profile has a vendor switched on. Sectra's pages are its
status, **Launch** and **Validate**. What is typed there stays in the page: it is not put in the browser's storage or
the address, and the browser is asked not to remember it. Only the server's account is given a PACS user box; anyone
else in `multitude` launches as themselves.

With Sectra on, the [worklists and teaching files](../informatics/README.md#in-the-web-ui) of the profile can launch a
study too, through the same route.

## Adding a vendor

1. A package here with `settings.py`: a `VendorSettings` subclass that sets `vendor`, `document` (`vendor_<name>`),
   `env_prefix`, `ae_title` and `remote_ae`.
2. One entry in `VENDORS` in `registry.py`, and one in `MODELS` in `../documents.py`, so that `config set` checks the
   document and `config show` hides its secrets.
3. A `cli.py` that builds its group with `connection_commands` from `../dicom/connection_cli.py`, which gives
   `settings` and `status`, added in `cli.py` here.
4. Its routes in `../fastapi/api/profiles/vendors/`, behind `only_if_enabled(<name>)`.
5. In `react/src/`: its name in `PAGES.vendors` and its pages in `SUBPAGES` (`route.ts`), their names and the page
   shown for each (`App.tsx`), the pages in `pages/vendors/<name>/`, their parts in `vendors/<name>/`, and its
   endpoints in `contract.json`.
