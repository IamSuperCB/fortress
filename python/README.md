# python

One uv project, `iamsupercb`, with three packages under `src/`:

| Package | What it is for |
| --- | --- |
| [`iamsupercb`](src/iamsupercb/README.md) | The library the two apps share |
| [`solitude`](src/solitude/README.md) | The single-user app |
| [`multitude`](src/multitude/README.md) | The multi-user app |

Both apps manage settings, profiles, notes and DICOM archives from the command line and run a web server with
sign-in, which also serves the web UI once it is built (`npm run build` in [`../react/`](../react/README.md)).

## Commands

Run these from `python/`:

```bash
uv sync                      # create .venv and install
uv run pytest                # tests with coverage
uv run ruff check .          # lint
uv run ruff format --check . # formatting
uv lock --check              # the lock file is current
uv run solitude --help       # the single-user app; multitude likewise
```

The tests also check the repository: every copy of the version agrees (`tests/test_versions.py`) and each project
carries the licence (`tests/test_licenses.py`). They need `react/`, `chromium/` and `workbench/` beside this folder.
