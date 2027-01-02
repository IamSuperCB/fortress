# vendors

A **vendor** is a named integration with one company's system. Each has its own settings in a profile, so each
profile can have its own system, and a check that the system answers. What else it does is its own.

There are three:

- [**Sectra**](#sectra): a DICOM system, with sealed launch URLs for Uniview. Worklists, teaching files and finding
  studies are not a vendor's: they are [informatics](../informatics/README.md).
- [**Philips**](#philips-hue): a Hue bridge on your network. Switching its rooms and lights is
  [Home Automation](../home/README.md), not the vendor's.
- [**Lutron**](#lutron-caséta): a Caséta Smart Hub on your network. Switching and moving what it has is Home
  Automation too.

## Sectra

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

### Settings

The profile's `vendor_sectra` document. `IAMSUPERCB_VENDORS_SECTRA_<FIELD>` variables fill it when it is first made,
and do nothing after that.

| Field | Default | Meaning |
| --- | --- | --- |
| `host`, `port` | `localhost`, `104` | Where Sectra's DICOM service is |
| `ae_title` | `SOLITUDE_SECTRA` or `MULTITUDE_SECTRA` | This app's title when it calls Sectra |
| `remote_ae` | `SECTRA` | The title Sectra is called by |
| `timeout` | `30` | Seconds to wait for it |
| `launch_shared_secret` | empty | The URL launch secret: an AES-256 key in base64 (32 bytes) |
| `launch_url` | empty | The launch address without its `?`, such as `https://<host>/uniview/#/apiLaunch`: no `?`, space or control character |
| `mrn_integration_id`, `acc_no_integration_id` | empty | Your site's integration group names, used when a launch names none |
| `max_age_seconds` | `300` | How old a sealed query may be when **this app** opens it |
| `max_skew_seconds` | `60` | How far ahead its clock may be, and, when validating, how far its `time` may be from the signed time |

The DICOM connection has no TLS. Only the status check uses it here, which carries no patient data.

The two limits do not change how a URL is made, nor how long Sectra accepts one. The secret is hidden wherever
settings are shown, and `profile clone` copies it with the other settings.

An integration id is held to the rule for any identifier, under [Launch URLs](#launch-urls). A saved `launch_url` or
id that breaks its rule makes the whole document invalid, and the error names the field. Correct it in the file, or
replace the document with `config set`.

A document written by 0.2.9 to 0.3.2 also holds `move_destination` and `issuer_of_patient_id`, which have since
moved to [informatics](../informatics/README.md#settings). Empty ones are ignored. A value in either is refused: set
it there, and take it out of this document.

### Launch URLs

`sectra/launcher/` seals a query the way the Sectra .NET reference SDK does, so Uniview can open a patient or an
accession for a user:

1. The query holds `pat_id` with `mrn_integration_id`, `acc_no` with `acc_no_integration_id` (at least one pair),
   `user_id` and `time`. A value over 200 characters, or with `&`, `=`, `#`, `%`, whitespace or a control character,
   is refused (`%` in case Sectra decodes the text before splitting it; `+` is sealed as typed). So is a patient ID
   or accession number with no integration id, from the launch or the settings: it is never left out of the URL.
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

#### Validating a URL

**Vendors > Sectra > Validate** in the web UI, or `POST sectra/validate` with `{"query": "<url or sealed value>"}`,
tests a URL from this app or any other implementation of the format, against the profile's secret and time limits.
Where `unseal` stops at the first thing wrong, this reports every check as `pass`, `fail` or `skipped` (an earlier one
failed), so an old URL still has the rest of it judged. The checks are the steps above, `expired` being called `age`,
and then whether what was sealed would work as a launch:

| Check | What is wrong |
| --- | --- |
| `format` | a part is not `name=value`, a name appears twice, or there is a second `=`, a `#`, a `%`, whitespace or a control character |
| `user_id` | no `user_id` |
| `time` | no `time`, one that is not whole Unix seconds, or one more than `max_skew_seconds` from the signed time |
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

### Over the web

Under `/api/profiles/{profile}/vendors`, for everyone signed in. `GET` there answers
`{"enabled": [...], "owner": bool}`. Sectra's routes are under `sectra/`, and answer `404` until the profile lists it:

| Route | What it does |
| --- | --- |
| `GET settings`, `GET status` | the connection settings (nothing of the launch settings); the C-ECHO |
| `POST launch` | `{"url": ...}` from `user_id`, `patient_id`, `accession_number`, the integration ids and `fallback_url` |
| `POST validate` | [every check](#validating-a-url) of a launch URL or sealed value |
| `GET unseal?sharedSecretEncryptedUrlQuery=...` | what a sealed query holds, **without signing in** |

`fallback_url` is where the sealed query goes when `launch_url` is blank, such as this server's own `unseal` address.

#### Who you may launch as

The server's account, and anyone in `solitude`, may name any PACS user. In `multitude` anyone else may only be
themselves, both when launching and in a study they add to a worklist:

| Signed in with | Their PACS user |
| --- | --- |
| Password | the account name |
| Key | the key's label; a key without one can't launch |
| Microsoft | the user principal name they are allowed by, also when their object ID is listed; someone allowed by object ID alone can't launch |

A blank `user_id` is your own. The name Microsoft shows for you is never used.

#### The route without sign-in

A sealed query can't be made without the shared secret, so one that opens is its own proof, and a link to `unseal`
works. That also means **anyone who can reach the server with a URL younger than `max_age_seconds` can read the
patient ID and accession number in it**, so keep that short. It reads only, writes no settings, and answers the same
`404` for a profile that is missing or has Sectra off. Queries are left out of the access log.

### In the web UI

A **Vendors** section appears in the sidebar when the chosen profile has a vendor switched on. Sectra's pages are its
status, **Launch** and **Validate**. What is typed there stays in the page: it is not put in the browser's storage or
the address, and the browser is asked not to remember it. Only the server's account is given a PACS user box; anyone
else in `multitude` launches as themselves.

With Sectra on, the [worklists and teaching files](../informatics/README.md#in-the-web-ui) of the profile can launch a
study too, through the same route.

## Philips Hue

A Hue bridge on your network. The app pairs with it, and its rooms, zones, lights and scenes are then seen and
switched through [Home Automation](../home/README.md). **This is not a Philips or Signify product.**

```bash
uv run solitude vendors philips hue pair --host 192.168.1.20   # then press the round button on the bridge
uv run solitude vendors philips hue status                     # asks the bridge; exit 1 if it does not answer
uv run solitude vendors philips hue settings                   # as used, the key hidden
uv run solitude config set vendors --json '{"enabled": ["philips"]}'   # for `home` and the web; keep others listed
```

Give the bridge's address, which the Hue app and your router show. Nothing is searched for on the network or asked of
Signify's services.

The bridge is asked over HTTPS. Its certificate names the bridge and not its address, so the one it shows at pairing
is kept, and every later connection must show the same one before the key is sent. If the bridge is reset or
replaced, or its certificate changes, pair again. Pairing itself trusts what answers at the address you give.

The settings are the profile's `vendor_philips_hue` document. `IAMSUPERCB_VENDORS_PHILIPS_HUE_<FIELD>` variables fill
it when it is first made.

| Field | Default | Meaning |
| --- | --- | --- |
| `host`, `port` | empty, `443` | Where the bridge is |
| `timeout` | `10` | Seconds a request may take in all, retries included |
| `application_key` | empty | The key the bridge gave: written by `pair`, hidden wherever settings are shown |
| `bridge_id`, `certificate_sha256` | empty | The bridge's ID and the certificate it showed: written by `pair` |

Whoever has the key and can reach the bridge can control it. `profile clone` copies it with the other settings.

Over the web, under `/api/profiles/{profile}/vendors/philips/hue`, for everyone signed in, once the profile lists
`philips` (`404` until then): `GET settings` gives `vendor`, `host`, `port`, `timeout`, `bridge_id` and `paired`,
nothing of the key, and `GET status` asks the bridge. Pairing and changing the settings are not offered there.

In the web UI, **Vendors > Philips Hue** shows those settings and whether the bridge answers, when the profile has
`philips` on. Its rooms, zones and lights are under [Home Automation](../home/README.md#in-the-web-ui).

The requests follow the open-source clients [aiohue](https://github.com/home-assistant-libs/aiohue) and
[openhue-api](https://github.com/openhue/openhue-api): Signify's own API documents need a developer account.

## Lutron Caséta

A Caséta Smart Hub on your network. The app pairs with it; its lights, fans, shades and scenes are then seen, switched
and moved through [Home Automation](../home/README.md). **This is not a Lutron product, and Lutron does not document the
protocol it uses (LEAP), so a hub update could break it.**

```bash
uv run solitude vendors lutron caseta pair --host 192.168.1.30   # then press the small black button on the hub's back
uv run solitude vendors lutron caseta status                     # asks the hub; exit 1 if it does not answer
uv run solitude vendors lutron caseta devices                    # every device by room, and the scenes
uv run solitude vendors lutron caseta settings                   # as used, the key hidden
uv run solitude config set vendors --json '{"enabled": ["lutron"]}'   # for `home` and the web; keep others listed
```

Give the hub's address, which your router shows. Nothing is searched for on the network or asked of Lutron's services.

Pairing is done by [pylutron-caseta](https://github.com/gurumitts/pylutron-caseta), which holds the certificate and key
of Lutron's own app that a hub asks for, and refuses what is not a Lutron hub. It waits 3 minutes for the button.
Everything after that is this app's own client: TLS on port 8081 that trusts only the authority the hub gave at
pairing, and shows the certificate the hub signed then. If the hub is reset or replaced, pair again.

The settings are the profile's `vendor_lutron_caseta` document. `IAMSUPERCB_VENDORS_LUTRON_CASETA_<FIELD>` variables
fill it when it is first made.

| Field | Default | Meaning |
| --- | --- | --- |
| `host`, `port` | empty, `8081` | Where the hub is |
| `timeout` | `10` | Seconds to wait for an answer; a whole look or change has three times this |
| `private_key` | empty | The key made for this app: written by `pair`, hidden wherever settings are shown |
| `certificate`, `hub_ca` | empty | The certificate the hub signed for it, and the hub's own authority: written by `pair` |

Whoever has the key and can reach the hub can control it. `profile clone` copies it with the other settings. To be
loaded, the key is written to a private temporary file, which is removed at once.

`devices` shows what Home Automation makes of each device, with what the hub says of it, such as `Level 50`:

| Lutron | As |
| --- | --- |
| Dimmers | a light that dims |
| Wall and in-line switches | a light |
| Plug-in switches | a light that switching a room on leaves alone |
| Fan speed controls | a fan |
| Shades, and blinds that raise and lower | a shade |
| Remotes, keypads, sensors, tilt-only and open/close-only blinds, contact closures | not shown |

A scene is a programmed virtual button of the hub, and is the whole home's, not a room's. If a device is missing or
looks wrong, `devices --raw` prints the hub's answers as they came.

Over the web, under `/api/profiles/{profile}/vendors/lutron/caseta`, for everyone signed in, once the profile lists
`lutron` (`404` until then): `GET settings` gives `vendor`, `host`, `port`, `timeout` and `paired`, nothing of the key
or the certificates, and `GET status` asks the hub. Pairing and changing the settings are not offered there.

In the web UI, **Vendors > Lutron Caséta** shows those settings and whether the hub answers, when the profile has
`lutron` on. Its rooms, lights, fans, shades and scenes are under [Home Automation](../home/README.md#in-the-web-ui).

## Adding a vendor

1. A package here, or `<company>/<product>` as `philips/hue` and `lutron/caseta` are, with `settings.py`: a
   `ProfileSettings` subclass that sets `vendor`, `document` (`vendor_<name>`) and `env_prefix`. A DICOM system's is a
   `VendorSettings`, which also needs `ae_title` and `remote_ae`.
2. One entry in `VENDORS` in `registry.py`, and one in `MODELS` in `../documents.py`, so that `config set` checks the
   document and `config show` hides its secrets.
3. A `cli.py` with its commands, added in `cli.py` here; a company's own `cli.py` adds its products'. A DICOM system's
   builds its group with `connection_commands` from `../dicom/connection_cli.py`, which gives `settings` and `status`.
4. Its routes in `../fastapi/api/profiles/vendors/`, behind `only_if_enabled(<name>)`. A home system is also a
   [`Hub`](../home/README.md#another-home-system).
5. In `react/src/`: its name in `PAGES.vendors` and its pages in `SUBPAGES` (`route.ts`), their names and the page
   shown for each (`App.tsx`), its name in `vendors/VendorOff.tsx`, the pages in `pages/vendors/<name>/`, their parts
   in `vendors/<name>/`, and its endpoints in `contract.json`.
