# notes

Markdown and text notes, kept as files.

| Module | What it does |
| --- | --- |
| `safepath` | What a path may be, and that nothing leaves its location |
| `locations` | The core, a profile or a registered folder, and the core `notes` document |
| `locks` | One record for each checked-out note |
| `store` | `Notes(location, user)`: list, read, create, save, delete, share, pictures, check-outs |
| `export` | A note's Mermaid diagrams, drawn by `mermaid-cli` |
| `cli` | The `notes` commands, described in the [app's README](../../solitude/README.md#notes) |

## Use

```python
from iamsupercb import paths
from iamsupercb.notes.locations import core_location
from iamsupercb.notes.store import Notes, local_user

paths.use_app("solitude")
notes = Notes(core_location(), local_user())
notes.create("today.md", "# Today")
note = notes.check_out("today.md")
notes.save("today.md", "# Tomorrow", note.revision)
notes.check_in("today.md")
```

`revision` is the SHA-256 of the file. `save` fails with `NoteConflictError` if the file changed after it.

## Rules

- A path is relative and `/`-separated: up to 1024 characters, each part up to 255 bytes. No part starts with a
  dot, is a device name such as `con`, or holds a character some filesystem can't. A link must end inside the
  location, at a file of the same kind.
- A note is `.md` or `.txt`, UTF-8, up to 1 MiB. At most 2000 are listed, and the list says when it was cut.
- A picture is `.png`, `.jpg`, `.jpeg`, `.gif` or `.webp`, up to 10 MiB, and begins as its type does. It lives in
  a folder named after its note plus `.assets`, and is deleted with the note.
- Changing, deleting, sharing a note or adding a picture needs it checked out to you.

## On disk

Under the core's or a profile's `ephemeral/` folder:

```text
notes/                  the notes; in multitude, the shared ones
notes_private/<user>/   multitude: each user's own
notes_owners.json       multitude: who created each shared note
notes_locks/            a record per checked-out note (registered folders use the core's)
```

`notes/` and `notes_private/` may be links, as to another disk. Sharing a note across two filesystems copies it and
its pictures, and removes the originals once both are copied. A link to something that is not there, such as a disk
that is not mounted, is not written through: that is an error until it is back. A link straight to a mount point
looks present when nothing is mounted on it, so link to a folder on the disk instead.

The core document `notes` holds `checkout_hours` (above 0, at most 720) and `external`, a name to
`{path, writeable}` for each registered folder. Deleting or resetting a profile deletes its notes; cloning one
doesn't copy them.

## Routes

The same under `/api/core/notes/{location}` (`core` or `external:NAME`) and `/api/profiles/{profile}/notes`, all
needing sign-in. `GET /api/core/notes` lists the core and the registered folders, which in `multitude` only the
server's own account can see or use. `visibility` is optional; without it your private note is found before a
shared one.

| Route | Sends | Answers with |
| --- | --- | --- |
| `GET /files` | | `notes`, `truncated`, `writeable`, `has_visibility` |
| `GET /note?path=&visibility=` | | the note: `path`, `visibility`, `content`, `revision`, `modified`, `lock` |
| `POST /note` | `path`, `content`, `visibility` | the new note (201) |
| `PUT /note?path=&visibility=` | `content`, `revision` | the saved note |
| `DELETE /note?path=&visibility=` | | nothing (204) |
| `POST /visibility` | `path`, `visibility` | the note |
| `POST /checkout`, `POST /checkin` | `path`, `visibility` | the note |
| `GET /image?path=&visibility=` | | the picture; `path` is from the top of the location |
| `POST /image?path=&name=&visibility=` | the picture as the body; `path` is its note | `link`, `path` (201) |

| Status | When |
| --- | --- |
| 403 | The location is read-only, or only the note's creator may do that |
| 404 | No such note, picture, location or profile |
| 409 | The note exists already, or changed since it was read |
| 413 | Too large |
| 415 | Not a note or picture type |
| 422 | Anything else wrong with the request |
| 423 | The note is not checked out to you |
| 500 | The server can't use its data, as with a notes folder on a disk that is not mounted; its log says why |

The web can't force a check-in.
