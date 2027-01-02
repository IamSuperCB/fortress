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

- **Core:** Health, Settings, OS, Paths, Config, Notes, DICOM, Informatics and Home Automation. DICOM leads to its own
  pages: **SCP**, the listener with its settings and AE titles, and **Archives**.
- **DICOM Archives**, of the profile picked in the sidebar: its studies, their series and instances, an instance's
  image and tags. A study, series or instance can be downloaded or deleted, and a study or series copied or moved to
  another profile. The boxes above the studies (patient name and ID, accession number, modality and date) match part
  of a value in any case, unlike `dicom archive`'s filters, and what is typed in them stays out of the address. A
  download is held in the browser before it is saved, so a study of many gigabytes is too much for it.
- Every table there is sorted by the heading clicked and shown a page at a time, of 25, 50 or 100 rows. The server
  does both, so only one page reaches the browser, though it reads the whole index to find it. Sorted tags keep what a
  sequence holds under it. How each list was left is kept while you stay on that page: leaving it for another,
  reloading or changing the profile starts over.
- **Informatics**, of the profile picked in the sidebar: it shows the archive studies are found in and whether it
  answers, and has **Worklists** (your own lists of studies), **Teaching files** (cases shared by everyone using the
  profile, exported as Markdown, PDF or JSON without their identifiers; the server's account can also delete
  another's teaching file) and **Find studies** (search the archive and
  retrieve a study into the profile's DICOM archive). **Echo** on Find studies sends the archive a C-ECHO and says
  whether it answered, which does not show that a retrieval will arrive. See
  [In the web UI](../python/src/iamsupercb/informatics/README.md#in-the-web-ui).
- A teaching case being written is kept while the app is open, also on another page or profile: its fields are
  there on the way back, and a changed case is marked **unsaved** in the list. It holds identifiers, so it is kept in
  memory only. Cancel, Sign out and closing or reloading the tab ask before dropping it, and the fields are locked
  while it is saved. A case changed since the typing began isn't saved over: the form names the fields, and you keep
  your typing, which goes over the case as it is now, or drop it. Typing into a case removed meanwhile is dropped,
  and the page says so.
- **Home Automation**, of the profile picked in the sidebar, for everyone signed in: an overview of the rooms of its
  home systems, and Hue's zones, each with a switch. **Philips Hue rooms** and **Lutron Caséta rooms** under it dim,
  recall scenes and switch single lights; Caséta's also sets fans and moves shades. See
  [In the web UI](../python/src/iamsupercb/home/README.md#in-the-web-ui).
- What ends after you have moved on, such as a long delete or move, is told where you now are and takes you nowhere,
  whether it worked or not. What fails after you have left the Archives page is told on your next visit there.
- **Profile**, for the one chosen: Paths, Config and Notes.
- **Vendors**, shown when the chosen profile has one switched on. **Sectra** shows what it is set to and whether it
  answers, and has **Launch** (a sealed URL to copy, open or unseal) and **Validate** (every check of a pasted
  launch URL). With Sectra on, worklists and teaching files can launch a study too. See
  [In the web UI](../python/src/iamsupercb/vendors/README.md#in-the-web-ui). **Philips Hue** and **Lutron Caséta**
  show what the bridge or hub is set to and whether it answers.

In `multitude`, only the server's own account sees Settings, Paths, Config, DICOM and Find studies, and the folders
registered for notes.

## Notes

- A note is edited in a plain text box with a preview. A `.md` note can also be edited in the Rich editor, chosen
  above the note and remembered by the browser. The Rich editor keeps the exact text of what you don't change; a part
  you do change may be written in the editor's own Markdown style.
- A bar above the Rich editor shows the Markdown at the cursor and changes it: a list of block styles (paragraph and
  headings) and buttons for marks, lists, tasks, quote, link, table, code block and divider. A button is pressed in
  when it holds there and greyed out when it can't be used there. With no cursor put yet, they change the end of the
  note. A table or a divider goes after the block the cursor is in. A link is made from selected text, and taken off
  with the cursor in it.
- Nothing is lost to a change of block: a code block is greyed out over a picture or a link whose text is not its
  address, and Heading 3 to 6 over a block of several lines. Their shortcuts do nothing there, and `### ` or a code
  fence typed at the start of such a block stays as text. Inline code keeps a link around it, and leaves a picture or a
  line break outside it. In the list of styles the arrow keys only show one: Enter or leaving the list applies it, and
  Escape drops it.
- With the cursor in a code block, a box in the bar names its language (`python`, or `mermaid`, which the preview
  draws): pick one or type any name, and empty it for none. The block shows the name in its corner.
- The block under the pointer has two handles: "+" adds a block below it and the other drags it. A line shows where it
  will land: indented over a list's text, which puts it in that item, and full width from the left margin. On an empty
  line outside a list, "/" opens a menu of blocks.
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
| `pages/`, `notes/`, `dicom/`, `informatics/`, `home/`, `vendors/` | The pages and their parts. A page under DICOM has its own folder in `dicom/`, a vendor in `vendors/` |
| `useApiResource.ts`, `useAction.ts`, `download.ts` | Reading from the server, changing it, and saving a file |
| `useLateAnswers.ts`, `useSettled.ts` | Dropping an answer that is no longer wanted, and waiting for typing to stop |
| `ConnectionStatus.tsx`, `ReachNotice.tsx` | What a connection to another system is set to, and whether it answers |
| `dom.ts` | A stand-in page for the tests that need a browser's |
| `served.ts` | The app against a made-up server, for the tests of the pages of Sectra, Informatics, Home Automation and the DICOM listener |

`node --test` runs `.ts` files as they are, but not `.tsx`. So logic that is tested lives in `.ts` files.

The PDF library and its font (`pdfmake`, with Roboto under the SIL Open Font License) are large, so they are fetched
only when a PDF is asked for. The build's list of licences names `pdfmake`, but not the libraries already packed into
the file it ships, such as PDFKit. The font's licence is `public/THIRD-PARTY-FONTS.txt`, which every build includes.

`public/LICENSE.txt` is a copy of the repository's `LICENSE`, so that each build includes it.
