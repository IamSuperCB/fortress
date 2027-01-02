# solitude

The single-user app. It has the same commands as `multitude` and keeps its own data.

Run these from `python/`:

```bash
uv run solitude status                 # the operating system and account
uv run solitude paths                  # where the data is
uv run solitude overview               # folders and document names, as JSON
uv run solitude profile list           # also: current, create, clone, delete, reset
uv run solitude config list            # the profile's documents; also: show NAME, set NAME
uv run solitude core config list       # the documents shared by every profile
uv run solitude notes list             # see Notes below
uv run solitude dicom syntaxes         # see DICOM below
uv run solitude informatics status     # see Informatics below
uv run solitude home show              # see Home Automation below
uv run solitude vendors sectra status  # see Vendors below
```

`--profile NAME` (`-p`) goes before the command and picks the profile; `IAMSUPERCB_PROFILE` does the same.

```bash
uv run solitude profile create work
uv run solitude -p work config set example --json '{"host": "localhost"}'
uv run solitude -p work config show example
```

`config set` replaces the whole document. Use `--json-file FILE` for anything secret, since `--json` text stays in
your shell history. `show` hides secrets.

`profile delete` and `profile reset` ask first (`--yes` skips the question) and remove the profile's settings,
notes and DICOM archive. Neither acts on the profile in use.

`python -m solitude` works too.

## Notes

Markdown (`.md`) and text (`.txt`) files of up to 1 MiB, kept where `--location` (`-l`) says: `core` (the default),
`profile:NAME` or `external:NAME`, a folder of yours. `-p` doesn't choose the location.

```bash
uv run solitude notes write ideas/today.md --text "# Today"   # make or replace; --file FILE reads one
uv run solitude notes show ideas/today.md
uv run solitude notes edit ideas/today.md                     # opens VISUAL or EDITOR
uv run solitude notes image ideas/today.md shot.png           # copies it in and prints the Markdown
uv run solitude notes export ideas/today.md --format png      # its Mermaid diagrams; --out FOLDER
uv run solitude notes delete ideas/today.md                   # asks first; --yes doesn't
uv run solitude notes list -l profile:default
uv run solitude notes locations add docs ~/Documents/notes    # read-only unless --writeable
uv run solitude notes locations list                          # also: remove NAME
```

A note is changed only by whoever has it checked out, so that two of you don't write over each other. The commands
above take the check-out and let it go again. `notes checkout` holds it until `notes checkin`, or for 8 hours;
`checkin --force` takes back someone else's. When `edit` ends without saving what you typed, as when the editor
fails or you press Ctrl+C, it keeps the editor's copy and says where it is. To change the time, set `checkout_hours`:

```bash
uv run solitude core config set notes --json '{"checkout_hours": 2}'   # replaces the registered folders too
```

A registered folder can't hold, or be inside, the data folder, and links in it that lead outside it are refused.
`locations remove` leaves the folder and its notes. Export needs
[`mermaid-cli`](https://github.com/mermaid-js/mermaid-cli), which the installer doesn't install:
`npm install -g @mermaid-js/mermaid-cli`.

## DICOM

Each profile has an archive of DICOM instances. These commands work on files and archives:

```bash
uv run solitude dicom syntaxes                  # every transfer syntax, and which this install converts
uv run solitude dicom render scan.dcm           # frame 0 to scan.png; --out, --frame, --center with --width
uv run solitude dicom archive copy default work --patient-id 'TEST*'
uv run solitude dicom archive move default work --study-date 20260101
```

`copy` and `move` take `--patient-id`, `--patient-name`, `--study-instance-uid`, `--series-instance-uid`,
`--sop-instance-uid`, `--modality` and `--study-date` (one day; there are no ranges). An instance must match all
that are given, with `*` and `?` as wildcards; **with none, every instance matches**. A filter that is empty, such
as from an unset variable in a script, is refused, and so is a date, modality or UID that is not plain ASCII.

`--dry-run` only counts. An instance the destination already has is skipped, and `move` then leaves it in the
source; `--overwrite` replaces it. `move` deletes an instance only once the destination has it, and asks first
(`--yes` doesn't). Both print `copied= skipped= failed= removed=` and exit 1 if anything failed.

Drawing and the JPEG codecs come with the `imaging` extra, which `uv sync` installs here; with `--no-dev`, add
`--extra imaging`. See the [dicom README](../iamsupercb/dicom/README.md) for what conversion keeps.

### Asking other systems

`dicom scu` calls another DICOM system. It uses the profile's settings, and `get` fills the profile's archive, so
`-p` matters here.

```bash
uv run solitude dicom scu echo --host pacs.example --port 11112 --remote-ae-title PACS
uv run solitude dicom scu store scan.dcm exports/                     # files, and folders of them
uv run solitude dicom scu find --patient-id 'TEST*'
uv run solitude dicom scu get --study-instance-uid 1.2.3              # into this profile's archive
uv run solitude dicom scu move --study-instance-uid 1.2.3 --destination WORKSTATION
```

The remote's defaults are in the profile's `dicom_scu` document, so the options can be left out once it is set:

```bash
uv run solitude config set dicom_scu --json '{"default_remote_host": "pacs.example", "default_remote_ae": "PACS"}'
```

`store` prints `sent= failed= total=`, `find` a line for each match and then `found=`, and `get` and `move`
`completed= failed= warning=`. Each exits 1, with a `[FAIL]` line saying why, unless it succeeded. `get` and `move`
need what they fetch named exactly (a study, series or instance UID, or a patient ID), without `*` or `?`. They take
no `--patient-name`, `--modality` or `--study-date`: a system may ignore those and send more than was asked.

`store` does not go into a folder that is a link: it names it and counts it as failed, unless what it leads to is
sent anyway. Name the link itself to send it. A filter beyond ASCII goes with its character set, Latin-1 where that
will do and else UTF-8.

### Being called

The listener is off until you turn it on, and then refuses everyone until you list who may call. `solitude serve`
runs it beside the web server; `dicom scp serve` runs it alone.

```bash
uv run solitude dicom scp enable
uv run solitude dicom scp ae callers add SOLITUDE CT1 --host 10.0.0.0/24    # who may call
uv run solitude dicom scp ae add RESEARCH work                              # another AE title, for a profile
uv run solitude dicom scp ae destinations add SOLITUDE WS 10.0.0.7 11112    # where C-MOVE may send
uv run solitude dicom scp settings                                          # everything, as it is stored
uv run solitude dicom scp settings set --host 0.0.0.0 --port 11120
uv run solitude dicom scp serve                                             # Ctrl+C asks before stopping
```

It starts as the AE title `SOLITUDE`, serving the `default` profile on `127.0.0.1:11112`, so only this machine
reaches it until you change the host. A running server takes a change within 3 seconds. Don't run `dicom scp serve`
while `solitude serve` runs with the listener on: they want the same port. The
[dicom README](../iamsupercb/dicom/README.md#the-listener) says what the listener does.

## Informatics

`informatics` finds studies in an archive and retrieves them, from the profile's `informatics` document. The web
server offers this, with worklists and teaching files, to every profile. See the
[informatics README](../iamsupercb/informatics/README.md).

## Home Automation

`home` switches and moves what a profile's Philips Hue bridge and Lutron Caséta hub have, once each is paired and the
profile has its vendor on:

```bash
uv run solitude vendors philips hue pair --host 192.168.1.20    # then press the button on the bridge
uv run solitude vendors lutron caseta pair --host 192.168.1.30  # then press the button on the back of the hub
uv run solitude config set vendors --json '{"enabled": ["philips", "lutron"]}'  # keep any other vendor listed
uv run solitude home show                                       # rooms and what is in them, and Hue's zones
uv run solitude home set --room Kitchen --off                   # or --zone, --light; --on, --brightness 1..100
uv run solitude home scene Relax                                # --room or --zone where several have one
uv run solitude home fan "Ceiling fan" low                      # off, low, medium, medium-high or high
uv run solitude home shade Blind 40                             # open, close, stop, or 0 (closed) to 100 (open)
```

The web server offers the same to everyone signed in, under `/api/profiles/{profile}/home` and on the web UI's **Home
Automation** pages. See the [home README](../iamsupercb/home/README.md).

## Vendors

A profile's `vendors` document says which of the three it has on.

- `vendors sectra` checks the connection to a Sectra system and makes its Uniview launch URLs, from the profile's
  settings. The web server offers these to a profile that has Sectra on, which also lets its worklists and teaching
  files launch studies.
- `vendors philips hue` and `vendors lutron caseta` pair with a home's bridge or hub, for Home Automation.

See the [vendors README](../iamsupercb/vendors/README.md).

## Web server

```bash
uv run solitude serve             # http://127.0.0.1:8000; Ctrl+C asks before stopping
uv run solitude fastapi settings  # show the server's settings, creating them the first time
uv run solitude core config set fastapi --json '{"port": 9000}'
```

| Setting | Default | Meaning |
| --- | --- | --- |
| `host`, `port` | `127.0.0.1`, `8000` | Where the server listens |
| `log_level` | `info` | `critical`, `error`, `warning`, `info`, `debug` or `trace` |
| `tls_certfile`, `tls_keyfile` | empty | Set both to serve HTTPS |
| `spa_dist_dir` | empty | The web UI build to serve; empty means `react/dist` in this repository |

Before the document exists, `IAMSUPERCB_FASTAPI_<SETTING>` chooses a value; after that only the document counts.
`set` replaces the whole document, so give every setting that should differ from its default. To let other
machines in, set `host` and both TLS files: without TLS, passwords and tokens travel in clear text.

A request body is at most 512 KiB, except one that holds a note (about 6 MiB) or a picture (11 MiB).

While the `Stop the solitude server?` question is open, requests are still answered. `SIGTERM` stops the server
without asking, and so does `kill -INT` on a server in the background. On loopback, the API is described at `/docs`.

## Web UI

The server serves the build of [`react/`](../../../react/README.md) at `/`, if there is one when it starts:

```bash
(cd ../react && npm ci && npm run build)
```

An installed package has no `react/dist` beside it, so set `spa_dist_dir`. Only the build's own scripts run in the
page, and it can't be framed by another site.

## Reading over the web

All of these need a signed-in user, and none of them changes anything. Secrets are replaced with `<redacted>`,
recognised by their field's name, and by type in the documents the app knows. In those, the names you chose for notes
locations and AE titles are shown whatever they are.

| `GET` | Answers with |
| --- | --- |
| `/api/core/settings` | What the server loaded when it started |
| `/api/core/osinfo` | The system and account |
| `/api/core/paths` | The app's folders |
| `/api/core/config`, `/api/core/config/{name}` | The core documents |
| `/api/profiles` | The profiles' names |
| `/api/profiles/{profile}/paths` | A profile's folders |
| `/api/profiles/{profile}/config`, `.../config/{name}` | A profile's documents |

## Notes over the web

A signed-in user can read and change the core's notes and registered folders under
`/api/core/notes/{location}`, and a profile's under `/api/profiles/{profile}/notes`. The routes are listed in the
[notes README](../iamsupercb/notes/README.md#routes).

## DICOM over the web

A signed-in user can run the listener under `/api/core/dicom`, and look through, download, copy, move and delete a
profile's archive under `/api/profiles/{profile}/dicom/archive`. The routes are listed in the
[dicom README](../iamsupercb/dicom/README.md#over-the-web).

## Signing in

There are three ways, listed by `GET /api/core/auth/methods`:

| Way | What it needs |
| --- | --- |
| Password | The password of the account the server runs as, checked by PAM |
| Key | An Ed25519 key registered here. For programs, not the web UI |
| Microsoft | A Microsoft Entra ID app registration. Off until set up |

```bash
uv run solitude fastapi auth settings                             # show them, secrets hidden
uv run solitude fastapi auth keys generate --out KEY.pem --label laptop
uv run solitude fastapi auth keys add KEY.pub --label ci          # a key made elsewhere
uv run solitude fastapi auth keys list
uv run solitude fastapi auth keys remove KEY_ID
```

`core config set` refuses the sign-in settings and the keys. Choose sign-in settings before first use with
`IAMSUPERCB_FASTAPI_AUTH_<SETTING>`, or edit `fastapi_auth.json` in the core `config/` folder that
`uv run solitude paths` shows, then restart the server. Keys take effect at once.

**Keys.** `POST .../methods/ed25519/challenge` with `{"key_id": ...}` returns a `challenge_id`, `issuer` and
`nonce`. Sign these four lines, joined by newlines with none at the end, and post `challenge_id` and the base64
`signature` to `.../methods/ed25519/token`:

```text
iamsupercb-ed25519-challenge
<issuer>
<key_id>
<nonce>
```

**Microsoft.** Set `msal_enabled`, `msal_client_id`, `msal_tenant_id` (the directory's ID, not its domain name),
`msal_client_secret` and `msal_allowed_users` (object IDs, or user principal names where the app registration sends
the `upn` claim; an empty list lets nobody in). A refused sign-in logs the object ID to add. In the app registration,
add the web redirect URI `http://localhost:8000/api/core/auth/methods/msal/callback`, or set `msal_redirect_uri` to
the one you registered.

One address may try 5 wrong passwords in 60 seconds (`login_max_attempts`, `login_lockout_seconds`), and all
addresses together ten times as many, so one who guesses does not shut the others out. Challenges waiting to be
signed and Microsoft sign-ins under way are held for each address apart in the same way. The address is the caller's,
or the one a proxy on this machine names in `X-Forwarded-For`. Without that header everyone behind the proxy counts
as one, and a program on this machine can name any address in it, so only the limit on all together holds it.

A sign-in gives an access token (30 minutes) and a refresh token (7 days, used once). It can be renewed for 30 days
(`session_expire_minutes`), and then you sign in again.

Signing out ends the sign-in, and so does a refresh token that comes back after it was used, as someone else may hold
what it was traded for. A duplicated browser tab shares its token, so using both tabs signs both out. A tab that was
reloaded while renewing, or never got the answer, sends the used token again and is signed out too. An access token
already given out works until it expires. Changing the password ends nothing.
