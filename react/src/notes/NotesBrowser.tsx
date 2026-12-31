import { useState, type FormEvent } from 'react'

import { api, messageOf } from '../api.ts'
import { Loadable } from '../Loadable.tsx'
import { Notice } from '../Notice.tsx'
import type { Route } from '../route.ts'
import { useApiResource } from '../useApiResource.ts'
import { useUp } from '../useUp.ts'
import { goTo } from '../useRoute.ts'
import { userDrafts } from './drafts.ts'
import { NoteView } from './NoteView.tsx'
import { outline, type Entry } from './outline.ts'
import { notePath, sameNote, type Listing, type Note, type NoteRef } from './state.ts'
import { noteEndpoint, scopeId, type NoteScope } from './urls.ts'

interface Item extends NoteRef {
  lockedBy: string
  unsaved: boolean
}

export function NotesBrowser({
  scope,
  user,
  route,
}: {
  scope: NoteScope
  user: string
  route: Route
}) {
  const id = scopeId(scope)
  const files = useApiResource(`files:${id}`, () => {
    const { name, params } = noteEndpoint(scope, 'Files')
    return api<Listing>(name, { params })
  })
  const [closed, setClosed] = useState<ReadonlySet<string>>(new Set())
  const [, setDraftsChanged] = useState(0)
  const [problem, setProblem] = useState('')

  const { path, visibility = null, ...rest } = route.params
  const selected: NoteRef | null = path ? { path, visibility } : null

  function open(note: NoteRef | null) {
    setProblem('')
    const params: Record<string, string> = { ...rest }
    if (note) {
      params.path = note.path
      if (note.visibility) params.visibility = note.visibility
    }
    goTo({ ...route, params })
  }

  function toggle(folder: string) {
    const next = new Set(closed)
    if (!next.delete(folder)) next.add(folder)
    setClosed(next)
  }

  return (
    <Loadable resource={files}>
      {(listing) => {
        const drafts = userDrafts(sessionStorage, user).filter((draft) => draft.scope === id)
        const items: Item[] = listing.notes.map((note) => ({
          path: note.path,
          visibility: note.visibility,
          lockedBy: note.lock && !note.lock.mine ? note.lock.user : '',
          unsaved: drafts.some((draft) => sameNote(draft, note)),
        }))
        // Text typed for a note that is no longer listed stays within reach.
        for (const draft of drafts) {
          if (!listing.notes.some((note) => sameNote(draft, note))) {
            items.push({ ...draft, lockedBy: '', unsaved: true })
          }
        }

        /** Follow a link of a note to another, of the same visibility if there is one. */
        function follow(linked: string) {
          const found = listing.notes.filter((note) => note.path === linked)
          const best = found.find((note) => note.visibility === visibility) ?? found[0]
          if (best) open(best)
          else setProblem(`There is no note ${linked}.`)
        }

        return (
          <div className="notes">
            <aside>
              {listing.writeable && (
                <NewNote
                  scope={scope}
                  hasVisibility={listing.has_visibility}
                  onMade={(note, there) => {
                    files.reload()
                    if (there) open(note)
                  }}
                />
              )}
              {!listing.writeable && <p className="muted">These notes are read-only.</p>}
              {items.length === 0 && <p className="muted">There are no notes.</p>}
              <Entries
                entries={outline(items)}
                closed={closed}
                toggle={toggle}
                selected={selected}
                open={open}
              />
              {listing.truncated && <p className="muted">There are more notes than are listed.</p>}
              <button onClick={files.reload}>Refresh list</button>
            </aside>
            <div>
              {problem && <Notice kind="error">{problem}</Notice>}
              {selected ? (
                <NoteView
                  key={`${selected.visibility}:${selected.path}`}
                  scope={scope}
                  user={user}
                  note={selected}
                  writeable={listing.writeable}
                  hasVisibility={listing.has_visibility}
                  onListChanged={files.reload}
                  onDraftsChanged={() => setDraftsChanged((count) => count + 1)}
                  onMoved={open}
                  onOpen={follow}
                />
              ) : (
                <p className="muted">Choose a note.</p>
              )}
            </div>
          </div>
        )
      }}
    </Loadable>
  )
}

function Entries({
  entries,
  closed,
  toggle,
  selected,
  open,
}: {
  entries: Entry<Item>[]
  closed: ReadonlySet<string>
  toggle: (folder: string) => void
  selected: NoteRef | null
  open: (note: NoteRef) => void
}) {
  return (
    <ul className="outline">
      {entries.map((entry) =>
        entry.kind === 'folder' ? (
          <li key={`folder:${entry.path}`}>
            <button
              className="folder"
              aria-expanded={!closed.has(entry.path)}
              onClick={() => toggle(entry.path)}
            >
              {closed.has(entry.path) ? '▸' : '▾'} {entry.name}
            </button>
            {!closed.has(entry.path) && (
              <Entries
                entries={entry.entries}
                closed={closed}
                toggle={toggle}
                selected={selected}
                open={open}
              />
            )}
          </li>
        ) : (
          <li key={`${entry.item.visibility}:${entry.item.path}`}>
            <button
              aria-current={selected && sameNote(selected, entry.item) ? 'true' : undefined}
              onClick={() => open(entry.item)}
            >
              <span>{entry.name}</span>
              {entry.item.visibility && <span className="badge">{entry.item.visibility}</span>}
              {entry.item.lockedBy && (
                <span className="badge" title={`Checked out by ${entry.item.lockedBy}`}>
                  in use
                </span>
              )}
              {entry.item.unsaved && <span className="badge warning">unsaved</span>}
            </button>
          </li>
        ),
      )}
    </ul>
  )
}

function NewNote({
  scope,
  hasVisibility,
  onMade,
}: {
  scope: NoteScope
  hasVisibility: boolean
  /** `there` says whether the user is still where they asked for it. */
  onMade: (note: NoteRef, there: boolean) => void
}) {
  const [typed, setTyped] = useState('')
  const [visibility, setVisibility] = useState('private')
  const [problem, setProblem] = useState('')
  const [busy, setBusy] = useState(false)
  const up = useUp()

  async function make(event: FormEvent) {
    event.preventDefault()
    const path = notePath(typed)
    if (!path) return
    setBusy(true)
    setProblem('')
    try {
      const { name, params } = noteEndpoint(scope, 'Create')
      const body = { path, visibility: hasVisibility ? visibility : null }
      const from = window.location.hash
      const made = await api<Note>(name, { params, body })
      setTyped('')
      onMade(made, up.current && window.location.hash === from)
    } catch (error) {
      setProblem(messageOf(error))
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="new-note" onSubmit={make}>
      <input
        aria-label="New note's name"
        placeholder="folder/name.md"
        value={typed}
        onChange={(event) => setTyped(event.target.value)}
      />
      {hasVisibility && (
        <select
          aria-label="Who sees it"
          value={visibility}
          onChange={(event) => setVisibility(event.target.value)}
        >
          <option value="private">private</option>
          <option value="shared">shared</option>
        </select>
      )}
      <button type="submit" disabled={busy || !notePath(typed)}>
        New note
      </button>
      {problem && <Notice kind="error">{problem}</Notice>}
    </form>
  )
}
