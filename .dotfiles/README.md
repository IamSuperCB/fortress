# .dotfiles

`install-ubuntu.sh` prepares an Ubuntu or Debian machine for every workspace in this repo. It
checks first and installs only what is missing.

```bash
.dotfiles/install-ubuntu.sh                 # install what is missing
.dotfiles/install-ubuntu.sh --check         # change nothing; exit 1 and name what is missing
.dotfiles/install-ubuntu.sh --no-project    # tools only
```

| Requirement | Needed by | Installed with |
| --- | --- | --- |
| git, curl | the repo and the installers below | `apt` (uses `sudo`) |
| uv | `python/` | the Astral installer |
| Python 3.12+ | `python/` | `uv python install` |
| Node 22.18+ | `react/`, `chromium/`, `workbench/` | NodeSource (an existing new-enough Node is left alone) |
| Project dependencies | each project | `uv sync --locked`, `npm ci` |

A Node project's dependencies are present when `npm ls` passes and what `node_modules` records is
what `package-lock.json` asks for, so an upgrade that only the lockfile holds is installed too.

There are no macOS or Windows scripts yet.
