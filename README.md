# IamSuperCB/Fortress
![Fortress of Solitude](media/FOS.jpg)

Personal monorepo workspace for Generational Software Engineering: Claude Code skills, release workflow, and
architecture docs for regenerating each major version from accumulated knowledge.

## Getting started

On Ubuntu or Debian:

```bash
.dotfiles/install-ubuntu.sh            # install what is missing, then the project dependencies
.dotfiles/install-ubuntu.sh --check    # change nothing; exit 1 and name what is missing
```

Then open `fortress.code-workspace` in VS Code.

## Workspaces

| Folder | What is in it |
| --- | --- |
| [`.claude/`](.claude/) | Claude Code instructions and skills |
| [`.dotfiles/`](.dotfiles/) | Installer for the development tools |
| [`chromium/`](chromium/) | Browser extension (Manifest V3), a skeleton for now |
| [`docker/`](docker/) | Nothing yet |
| [`docs/`](docs/) | Documentation |
| [`python/`](python/) | The `iamsupercb` library and the `solitude` and `multitude` apps: profiles, settings, Markdown notes, DICOM archives, worklists, teaching files, study search, Sectra launch URLs, Home Automation with Philips Hue and Lutron Caséta (lights, fans and shades), and a web server with sign-in |
| [`react/`](react/) | Web UI (Vite, React, TypeScript): sign-in, settings, notes, DICOM, Informatics, Home Automation and vendors, served by either app |
| [`workbench/`](workbench/) | VS Code extension: a sidebar that runs the apps and the development commands |


## License

Copyright (C) 2026 I am Super CB

This program is free software: you can redistribute it and/or modify it under the terms of version 3 of the GNU
General Public License as published by the Free Software Foundation (`GPL-3.0-only`). It is distributed without any
warranty. The full text is in [`LICENSE`](LICENSE).
