# react

The web UI for the server: Vite, React 19 and TypeScript. After a build, `solitude serve` and `multitude serve`
serve it at `/`.

```bash
npm ci                  # install
npm run dev             # development server, talking to solitude on port 8000
npm run dev:multitude   # the same, talking to multitude on port 8001
npm test                # node --test
npm run typecheck       # tsc
npm run build           # type check, then build into dist/
```

The development server needs its app running (`uv run solitude serve` in `python/`).

## What it shows

- **Core:** Health, Settings, OS, Paths, Config, Notes and DICOM.
- **Profile**, for the one chosen: Paths, Config and Notes.

In `multitude`, only the server's own account sees Settings, Paths, Config and DICOM, and the folders registered
for notes.

## Notes

- A note is edited in a plain text box with a preview. A `.md` note can also be edited in the Rich editor, chosen
  above the note and remembered by the browser. The Rich editor keeps the exact text of what you don't change; a part
  you do change may be written in the editor's own Markdown style.
- A picture goes into the note's text as it is when the upload ends, and replaces nothing. In the plain editor it goes
  where you asked for it, or at the end if you have since changed what comes before it. In the Rich editor it goes
  where the cursor or the drop was when you asked, or at the end of the note if you had not yet put the cursor in it or
  have left that editor meanwhile.
- Pasting a copied picture attaches it. What has text of its own, such as cells from a spreadsheet, is pasted as
  text, though the clipboard may hold a picture of it too.
- A note can't be shared or made private while a picture is on its way into it.
- In the Rich editor, dragging a picture moves it.
- What is typed and not saved is kept in the tab until it is saved or discarded. It survives a reload but not
  closing the tab, so the browser asks first, also after a session has ended.
- Writing out a large note holds the page up. For one over 20,000 characters the Rich editor waits for a second of
  quiet, not a fifth of one, before the text counts as changed and Save lights up. Ctrl+S saves at once.
- HTML written in a note is not turned into elements, and pictures from other sites are not fetched.
- A Mermaid diagram is shown as a picture, so a link inside it can't be clicked.

## Code

| In `src/` | What |
| --- | --- |
| `contract.json`, `contract.ts` | Every endpoint the UI calls. Add it here first; `python/tests/api/test_contract.py` checks that the server has it |
| `auth.ts`, `api.ts` | The session, and calls with its token, renewed when it runs out |
| `sync.ts` and `Sync*.tsx` | Telling a tab that it has fallen behind the server |
| `route.ts` | The page shown, named after `#` in the address |
| `pages/`, `notes/`, `dicom/` | The pages and their parts |
| `dom.ts` | A stand-in page for the tests that need a browser's |

`node --test` runs `.ts` files as they are, but not `.tsx`. So logic that is tested lives in `.ts` files.

`public/LICENSE.txt` is a copy of the repository's `LICENSE`, so that each build includes it.
