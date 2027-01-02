# iamsupercb

The library the `solitude` and `multitude` apps share.

| Module | What it does |
| --- | --- |
| `errors` | The errors a user can be shown, all `CoreError` |
| `log` | `configure_logging(level)` and `get_logger(name)` |
| `osinfo` | `current()`: the operating system and the account the process runs as |
| `permissions` | Owner-only files and folders, and atomic writes through `staged` |
| `paths` | Where data lives: the app, its core scope and its profiles |
| `config` | JSON config documents, first-write-wins seeding and redaction |
| `profiles` | Create, clone, delete and reset profiles |
| `profile_settings` | Settings kept in a document of a profile, seeded from the environment |
| `documents` | The documents that have a model: checking them, and showing them without secrets |
| `values` | What a value that ends up in a launch query may not be |
| `commands` | `register(app, name)`: the command line both apps share |
| `overview` | `overview()`: the app's folders, document names and where it listens, for the Workbench |
| [`notes`](notes/README.md) | Markdown and text notes kept as files, with their commands |
| [`dicom`](dicom/README.md) | DICOM archives, lossless conversion, drawing and TLS, with their commands |
| [`informatics`](informatics/README.md) | Worklists, teaching files, and finding studies in an archive, with their commands |
| [`home`](home/README.md) | Home Automation: rooms, lights, fans, shades and scenes of a profile's hubs, with its commands |
| [`vendors`](vendors/README.md) | Integrations with one company's system each: Sectra, Philips Hue and Lutron Caséta |
| `lifecycle` | Port checks, and running a service until it is told to stop |
| `locks` | A lock that other processes and threads respect |
| `turns` | One request at a time to each hub or archive that is called, with a few waiting and none for long |
| `fastapi` | The web server: `create_app`, sign-in and tokens, the routes under `api/`, and serving the web UI |
| `clikit` | For command lines: `fail`, `cli_errors`, `echo_json`, and `printable` for text made elsewhere |

Importing a module creates nothing and reads nothing.

## Data

Each app keeps its data under `$XDG_DATA_HOME/iamsupercb/<app>/`, or `~/.local/share/...` when the variable is
unset or relative:

```text
core/{config,ephemeral}                  once per app
profiles/<profile>/{config,ephemeral}    once per profile
```

The folders are made when first used, not when an app is chosen, so asking for help makes none.
`config/` holds settings documents and `ephemeral/` holds working data. Cloning a profile copies the settings only.
Profile names ignore case, and `default` always exists.

Files are readable by their owner only (0600, folders 0700). Where the filesystem can't keep them that way, such
as a Windows drive mounted in WSL without `metadata`, settings are not written.

## Use

```python
from iamsupercb import config, paths

paths.use_app("solitude")
config.save_config("example", {"host": "localhost", "password": "hunter2"})
print(config.redact_sensitive_values(config.load_config("example")))
# {'host': 'localhost', 'password': '<redacted>'}
```
