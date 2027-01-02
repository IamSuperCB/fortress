# workbench

A VS Code extension that adds a sidebar to run the apps and the development commands. It shows in a trusted window
that has this repository, the folder with `fortress.code-workspace`, open.

| Tab | What it does |
| --- | --- |
| Solitude, Multitude | Start, stop and restart the web server, open its UI and `/docs` (only for a server on loopback, which alone serves it), read its log; whether the DICOM listener's port answers; the config documents and folders |
| Dev | Each project's checks, one at a time or all; terminals; dev servers and watch builds; Setup |
| Settings | Copy the workspace's colour theme to your own settings |

- It never signs in. It reads what an app holds with `uv run --no-sync <app> overview`, and asks the ports who is
  there.
- It stops only the servers, dev servers and watch builds that it started, also when the window closes: each then
  has 2 seconds to end before it is killed. A server started elsewhere is shown and left alone. If VS Code itself
  is killed or crashes, nothing is stopped.
- Nothing is installed except from Setup, after a dialog.
- It works on your real data folder: the servers it starts read and write your data.

## Build and install

```bash
npm ci              # install
npm test            # node --test
npm run typecheck   # tsc
npm run build       # type check, then build into dist/
npm run package     # build, then make iamsupercb-workbench-<version>.vsix
code --install-extension iamsupercb-workbench-<version>.vsix
```

After that, Dev, then Setup, then **Package and install the extension** does the last two.

## Code

| In `src/` | What |
| --- | --- |
| `core/` | Plain TypeScript with no `vscode` import, so Node tests cover it |
| `vscode/` | The thin layer that touches the editor |
| `testing/` | A stand-in for the `vscode` module, for the tests of that layer |

The icons are Codicons by Microsoft, used under CC BY 4.0.

`LICENSE` is a copy of the repository's `LICENSE`, so that each package includes it.
