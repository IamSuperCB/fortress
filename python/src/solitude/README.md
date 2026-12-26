# solitude

The single-user app. It has the same commands as `multitude` and keeps its own data.

Run these from `python/`:

```bash
uv run solitude status            # the operating system and account
uv run solitude paths             # where the data is
uv run solitude overview          # folders and document names, as JSON
uv run solitude profile list      # also: current, create, clone, delete, reset
uv run solitude config list       # the profile's documents; also: show NAME, set NAME
uv run solitude core config list  # the documents shared by every profile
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

While the `Stop the solitude server?` question is open, requests wait for the answer. `SIGTERM` stops the server
without asking. On loopback, the API is described at `/docs`.

## Web UI

The server serves the build of [`react/`](../../../react/README.md) at `/`, if there is one when it starts:

```bash
(cd ../react && npm ci && npm run build)   # the UI is an empty skeleton so far
```

An installed package has no `react/dist` beside it, so set `spa_dist_dir`. Only the build's own scripts run in the
page, and it can't be framed by another site.

## Reading over the web

All of these need a signed-in user, and none of them changes anything. Secrets are replaced with `<redacted>`,
recognised by their field's name, and by type in the documents the app knows.

| `GET` | Answers with |
| --- | --- |
| `/api/core/settings` | What the server loaded when it started |
| `/api/core/osinfo` | The system and account |
| `/api/core/paths` | The app's folders |
| `/api/core/config`, `/api/core/config/{name}` | The core documents |
| `/api/profiles` | The profiles' names |
| `/api/profiles/{profile}/paths` | A profile's folders |
| `/api/profiles/{profile}/config`, `.../config/{name}` | A profile's documents |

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
`msal_client_secret` and `msal_allowed_users` (user names or object ids; an empty list lets nobody in). In the app
registration, add the web redirect URI `http://localhost:8000/api/core/auth/methods/msal/callback`, or set
`msal_redirect_uri` to the one you registered.

A sign-in gives an access token (30 minutes) and a refresh token (7 days, used once). Signing out ends the refresh
token.
