# informatics

The work done around a DICOM archive: **worklists**, **teaching files**, and **finding and retrieving studies**.
Each profile has its own, and names its own archive. Opening a study in a viewer is not part of it: that is
[Sectra's launch](../vendors/README.md#launch-urls).

```bash
uv run solitude config set informatics --json '{"host": "pacs.example", "port": 11112, "remote_ae": "PACS"}'
uv run solitude informatics settings       # as used; creates the document
uv run solitude informatics status         # C-ECHO; exit 1 if it does not answer
uv run solitude informatics find --patient-name 'Doe*'                  # or by ID, accession, date, modality
uv run solitude informatics retrieve --study-instance-uid <uid>        # into this profile's archive
```

`-p NAME` before `informatics` picks the profile. Worklists and teaching files have no commands: they are used over
the web.

## Settings

The profile's `informatics` document, which names the archive that studies are found in.
`IAMSUPERCB_INFORMATICS_<FIELD>` variables fill it when it is first made, and do nothing after that.

| Field | Default | Meaning |
| --- | --- | --- |
| `host`, `port` | `localhost`, `104` | Where the archive's DICOM service is |
| `ae_title` | `SOLITUDE_INFO` or `MULTITUDE_INFO` | This app's title when it calls the archive |
| `remote_ae` | `ARCHIVE` | The title the archive is called by |
| `timeout` | `30` | Seconds to wait for it |
| `move_destination` | empty | The AE title of this server the archive sends a retrieved study to. Empty: the only one serving the profile |
| `issuer_of_patient_id` | empty | The issuer to search with, for a site whose archive has several |

**The connection has no TLS**, and there is no setting for it. What is searched for and what the archive answers,
patient names and IDs among it, cross the network in clear text, so use it only over a network you trust, or through
a tunnel. A retrieved study arrives at the [listener](../dicom/README.md#the-listener), which can use TLS.

## Finding and retrieving studies

The archive is asked with DICOM queries (C-FIND), and retrieves by **C-MOVE**, so it *sends* what you retrieve to
this app's [DICOM listener](../dicom/README.md). This was written against Sectra's
[conformance statement of 27.1](https://medical.sectra.com/conformance-statement-27-1/); another archive or version
may differ.

**Searching** needs only that the archive accepts this app: its `ae_title`, from this host. Give at least one of:

| Search by | As |
| --- | --- |
| Patient ID, accession number | exact, case and all; `*` and `?` are wildcards |
| Patient name | as the archive keeps it, `Family^Given`; Sectra ignores its case |
| Study date | a day, or a range open at either end: `20260101-20260131`, `20260101-` |
| Modality | one code, such as `CT`: studies that have it |

Letters outside plain ASCII are refused: put `*` in their place. **Some archives answer with none at all when more
studies match than their limit** (Sectra's is 750 unless a site changed it), so an empty result may mean a search
that is too wide. At most 1000 are shown.

**Retrieving** fetches one study into the profile's archive, and needs three things:

1. **The listener on, where the archive can reach it.** It listens on `127.0.0.1` unless told otherwise, which
   another machine can't reach. Under WSL2, Windows must pass the port through too (mirrored networking, or a port
   proxy, after which every caller has the proxy's address).
2. **An AE title serving the profile that lets the archive call it**, with the AE title the archive *sends* as,
   which may not be its `remote_ae`:

   ```bash
   uv run solitude dicom scp ae callers add SOLITUDE <the archive's sending title> --host <its address>
   uv run solitude dicom scp settings set --host 0.0.0.0
   uv run solitude dicom scp enable          # then `serve`, or `dicom scp serve`
   ```

3. **In the archive:** this host, which it may have to know by name (Sectra by default accepts only hosts whose name
   resolves), and that AE title with the listener's port as a move destination.

The study lands in the archive of the AE title's profile, so `move_destination` must be a title of the profile you
are in. `timeout` covers each wait for the archive: raise it if it fetches from long-term storage before it starts
sending. A browser or a proxy may give up on a very large study, which still arrives.

The server's log says who searched and how many were found or sent, and nothing of what. What is retrieved is kept
as every archive is, **unencrypted**.

## Worklists and teaching files

`worklists.py` and `teaching.py` keep them in the profile's `ephemeral/informatics/`, one file for each user's lists
and one for each teaching file, readable by the server's account only. Deleting or resetting the profile removes
them; cloning it does not copy them. Versions up to 0.3.2 kept them in `ephemeral/sectra/`; each folder is moved here
the first time it is needed. What such a version writes there afterwards is not read, and the log says so.

- A **worklist** is private to the user who made it. At most 100 lists of 1000 studies.
- A **teaching file** is read by everyone using the profile and changed only by its author. A case has a title, pick
  lists, tags, a plain-text write-up and the study to open. At most 100 files of 500 cases. The server's account may
  also delete another's file, whole, so that one no longer wanted does not take a place or keep identifiers for good
  (in `solitude`, everyone who signs in counts as that account).

Both hold patient identifiers **unencrypted**, and nothing checks a case's text for names or other patient details.
The author is the sign-in identity, so the same person signing in another way cannot change the file.

A study in a list may name the PACS user to launch it as, by the [same rule](../vendors/README.md#who-you-may-launch-as)
as a launch: in `multitude`, only the server's account may name someone else.

## Over the web

Under `/api/profiles/{profile}/informatics`, for everyone signed in, whatever vendors the profile has on:

| Route | What it does |
| --- | --- |
| `GET settings`, `GET status` | the archive's settings; the C-ECHO |
| `GET`, `POST worklists`; `DELETE worklists/{id}` | your worklists |
| `POST worklists/{id}/studies`; `DELETE worklists/{id}/studies/{study_id}` | the studies of one |
| `GET`, `POST teaching`; `GET teaching/options`; `DELETE teaching/{id}` | the teaching files and the pick lists |
| `POST teaching/{id}/cases`; `PUT`, `DELETE teaching/{id}/cases/{case_id}` | their cases |
| `POST studies/search` | what matches `patient_id`, `patient_name`, `accession_number`, `study_date`, `modality` |
| `POST studies/retrieve` | have the archive send `study_uid` here; answers when it is done, with what was sent |

A worklist or teaching file that is damaged, or can't be read or saved, answers `500` and the log says which; a
damaged teaching file is also counted as `unreadable` in the list of them.

The two under `studies/` are for the server's account only, as the DICOM archive is: DICOM has no access control by
user, so a search sees all that the archive lets this app see. They answer `409` when there is nowhere to send a
study (the web server's listener is off, or no AE title fits), and `502` when the archive could not or would not.

## In the web UI

**Informatics** is under Core in the sidebar, and its pages are of the chosen profile. Its own page shows the archive
and whether it answers, and leads to **Worklists**, **Teaching files** and, for the server's account only, **Find
studies**. What is typed there stays in the page: it is not put in the browser's storage or the address, and the
browser is asked not to remember it.

**Find studies** searches, has the archive send a study, and links to it in **DICOM Archives**. The last search and
its results are still there on the way back, until you sign out or reload. One study is retrieved at a time. **Echo**
there sends the archive a C-ECHO and says whether it answered: not that it allows a search, or that a retrieval will
arrive.

**Launch**, from a worklist or a case, is there when the profile has [Sectra](../vendors/README.md) switched on: it
opens the viewer in a tab. With **Reuse the viewer tab** every launch goes to the same tab. A browser allows that
only while the tab stays linked to the app, so the viewer's page could send the app's tab elsewhere, though it can
read nothing of it. Without it, each launch is a new tab with the link cut.

A case is exported as Markdown, PDF or JSON. None of them has its identifiers, but nothing checks what was typed into
its title or text. The PDF's font lacks some symbols, such as arrows, which are spelled out in the PDF only.
