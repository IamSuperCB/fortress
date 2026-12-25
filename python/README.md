# python

One uv project, `iamsupercb`, with three packages under `src/`:

| Package | What it is for |
| --- | --- |
| `iamsupercb` | The library the two apps share |
| `solitude` | The single-user app |
| `multitude` | The multi-user app |

The library's core is built (see [its README](src/iamsupercb/README.md)). The apps are still empty: there are no
commands or server yet.

## Commands

Run these from `python/`:

```bash
uv sync                      # create .venv and install
uv run pytest                # tests with coverage
uv run ruff check .          # lint
uv run ruff format --check . # formatting
uv lock --check              # the lock file is current
```

The tests also check the repository: every copy of the version agrees (`tests/test_versions.py`) and each project
carries the licence (`tests/test_licenses.py`). They need `react/`, `chromium/` and `workbench/` beside this folder.
