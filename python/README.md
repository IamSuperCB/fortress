# python

One uv project, `iamsupercb`, with three packages under `src/`:

| Package | What it is for |
| --- | --- |
| [`iamsupercb`](src/iamsupercb/README.md) | The library the two apps share |
| [`solitude`](src/solitude/README.md) | The single-user app |
| [`multitude`](src/multitude/README.md) | The multi-user app |

Both apps manage settings, profiles, notes and DICOM archives from the command line, find and retrieve studies
([informatics](src/iamsupercb/informatics/README.md)), make Sectra launch URLs
([vendors](src/iamsupercb/vendors/README.md)), switch and move a home's lights, fans and shades
([home](src/iamsupercb/home/README.md)) and run a web server with sign-in, which also serves the web UI once it is
built (`npm run build` in [`../react/`](../react/README.md)).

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

The tests also check the repository: every copy of the version agrees (`tests/test_versions.py`), each project
carries the licence (`tests/test_licenses.py`), and the release scripts and the installer do what they should
(`tests/test_release_scripts.py`). They need `react/`, `chromium/`, `workbench/`, `.claude/` and `.dotfiles/` beside
this folder.
