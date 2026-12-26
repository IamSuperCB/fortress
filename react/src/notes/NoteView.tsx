import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react'
import type { ClipboardEvent, KeyboardEvent } from 'react'

import { api, ApiError, messageOf } from '../api.ts'
import { Notice } from '../Notice.tsx'
import { arrived, placed, receive, type Arrival } from './arrivals.ts'
import { chooseEditor, editorChoice, offersRich } from './choice.ts'
import {
  draftKey,
  readDraft,
  removeDraft,
  writeDraft,
  type Draft,
  type DraftPlace,
} from './drafts.ts'
import { boxText, withEndings } from './endings.ts'
import { Preview } from './Preview.tsx'
import type { Picture } from './rich.ts'
import { RichBoundary } from './RichBoundary.tsx'
import type { RichHandle } from './RichEditor.tsx'
import { noteActions, type Note, type NoteRef } from './state.ts'
import { noteEndpoint, scopeId, type NoteAction, type NoteScope } from './urls.ts'

// Large, so loaded only when it is chosen.
const RichEditor = lazy(() => import('./RichEditor.tsx'))

/** The text once it has stopped changing for a moment. */
function useSettled(text: string): string {
  const [settled, setSettled] = useState(text)
  useEffect(() => {
    const timer = setTimeout(() => setSettled(text), 300)
    return () => clearTimeout(timer)
  }, [text])
  return settled
}

export function NoteView({
  scope,
  user,
  note: asked,
  writeable,
  hasVisibility,
  onListChanged,
  onDraftsChanged,
  onMoved,
  onOpen,
}: {
  scope: NoteScope
  user: string
  note: NoteRef
  writeable: boolean
  hasVisibility: boolean
  onListChanged: () => void
  onDraftsChanged: () => void
  onMoved: (note: NoteRef | null) => void
  onOpen: (path: string) => void
}) {
  const { path, visibility } = asked
  const place: DraftPlace = { user, scope: scopeId(scope), path, visibility }
  const [note, setNote] = useState<Note | null>(null)
  const [draft, setDraft] = useState<Draft | null>(() => readDraft(sessionStorage, place))
  const [missing, setMissing] = useState(false)
  const [problem, setProblem] = useState('')
  const [unkept, setUnkept] = useState(false)
  const [busy, setBusy] = useState(false)
  const area = useRef<HTMLTextAreaElement>(null)
  /** The Rich editor, while it is up. */
  const rich = useRef<RichHandle>(null)
  const [editor, setEditor] = useState(editorChoice)
  const richOffered = offersRich(path)
  /** Pictures still to be added, the one on its way first. */
  const waiting = useRef<{ file: File; name: string }[]>([])

  // A note's view is made anew for each note, so these don't change while it is up.
  const endpoint = (action: NoteAction) => noteEndpoint(scope, action)
  const call = <T,>(action: NoteAction, options: Parameters<typeof api>[1] = {}) => {
    const { name, params } = endpoint(action)
    return api<T>(name, { params, ...options })
  }
  const query = { path, visibility }

  async function read() {
    try {
      const found = await call<Note>('Read', { query })
      setNote(found)
      setMissing(false)
    } catch (error) {
      if (error instanceof ApiError && error.status === 404) setMissing(true)
      else setProblem(messageOf(error))
    }
  }

  useEffect(() => {
    void read()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const loadImage = useCallback(
    (image: string) => call<Blob>('Image', { query: { path: image, visibility }, as: 'blob' }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [],
  )

  const content = draft?.content ?? note?.content ?? ''
  const unsaved = draft !== null && draft.content !== note?.content
  /** Someone changed the note after the typing started. */
  const outdated = unsaved && note !== null && draft.revision !== note.revision
  const settled = useSettled(content)

  function forget() {
    removeDraft(sessionStorage, place)
    setDraft(null)
    setUnkept(false)
    onDraftsChanged()
  }

  function keep(next: Draft) {
    setUnkept(!writeDraft(sessionStorage, place, next))
    setDraft(next)
    onDraftsChanged()
  }

  /** Take what an editor now holds, and give the draft that leaves. */
  function type(text: string): Draft | null {
    if (!note) return draft
    const whole = withEndings(note.content, text)
    if (whole === note.content) {
      forget()
      return null
    }
    const next = { content: whole, revision: draft?.revision ?? note.revision }
    keep(next)
    return next
  }

  // A link can arrive before the next render, so the text is followed as it changes.
  const held = useRef('')
  held.current = boxText(content)
  const takeIn = useRef<(arrivals: Arrival[]) => void>(() => {})
  takeIn.current = (arrivals) => {
    held.current = arrivals.reduce(placed, held.current)
    type(held.current)
  }
  // Only a note that has been read has a text to put them into.
  const loaded = note !== null
  const key = draftKey(place)
  useEffect(() => {
    if (loaded) return receive(key, (arrivals) => takeIn.current(arrivals))
  }, [key, loaded])

  async function run(action: () => Promise<void>) {
    setBusy(true)
    setProblem('')
    try {
      await action()
      onListChanged()
    } catch (error) {
      setProblem(messageOf(error))
      // Someone else has it, or changed it: show how things are now.
      if (error instanceof ApiError && [404, 409, 423].includes(error.status)) await read()
    } finally {
      setBusy(false)
    }
  }

  const checkOut = () =>
    run(async () => setNote(await call<Note>('Checkout', { body: asked })))
  const checkIn = () => run(async () => setNote(await call<Note>('Checkin', { body: asked })))

  function save() {
    if (!note || outdated || busy) return
    // The Rich editor reports after a pause, so what it holds is asked for.
    const held = rich.current ? type(rich.current.markdown()) : draft
    if (!held || held.content === note.content) return
    void run(async () => {
      const body = { content: held.content, revision: held.revision }
      setNote(await call<Note>('Save', { query, body }))
      forget()
    })
  }

  function discard() {
    if (window.confirm('Discard the text you have not saved?')) forget()
  }

  function remove() {
    if (!window.confirm(`Delete ${path} and its pictures?`)) return
    void run(async () => {
      await call('Delete', { query })
      forget()
      onMoved(null)
    })
  }

  function changeVisibility() {
    const next = visibility === 'private' ? 'shared' : 'private'
    void run(async () => {
      await call('Visibility', { body: { path, visibility: next } })
      onMoved({ path, visibility: next })
    })
  }

  function upload(file: File, name: string) {
    return call<{ link: string }>('ImageAdd', { query: { path, name, visibility }, file })
  }

  /** A picture for the Rich editor, which puts it in itself. */
  async function richPicture(file: File): Promise<Picture | null> {
    setProblem('')
    try {
      const { link } = await upload(file, file.name)
      const [, alt = '', src = ''] = /^!\[(.*)\]\((.*)\)$/.exec(link) ?? []
      return { alt: alt.replace(/\\(.)/g, '$1'), src }
    } catch (error) {
      setProblem(messageOf(error))
      return null
    }
  }

  // One upload at a time, each link after the last, so that none is written over another.
  function addPictures(pictures: { file: File; name: string }[]) {
    const idle = waiting.current.length === 0
    waiting.current.push(...pictures)
    if (!idle) return
    void run(async () => {
      const text = boxText(content)
      let before = text.slice(0, area.current?.selectionStart ?? text.length)
      try {
        for (let next = waiting.current[0]; next; next = waiting.current[0]) {
          const { link } = await upload(next.file, next.name)
          arrived(key, { link, before })
          before += link
          waiting.current.shift()
        }
      } finally {
        waiting.current = []
      }
    })
  }

  function pasted(event: ClipboardEvent) {
    const files = [...event.clipboardData.files].filter((each) => each.type.startsWith('image/'))
    if (!files.length) return
    event.preventDefault()
    // While something else is under way, the text is not to change.
    if (busy && !waiting.current.length) return
    addPictures(files.map((file) => ({ file, name: `pasted.${file.type.split('/')[1]}` })))
  }

  function pressed(event: KeyboardEvent) {
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 's') {
      event.preventDefault()
      save()
    }
  }

  if (missing) {
    return (
      <article>
        <Notice kind="warning">There is no note {path} any more.</Notice>
        {draft && (
          <>
            <p>This is the text you had not saved. Copy what you want to keep.</p>
            <textarea className="alone" readOnly value={boxText(draft.content)} />
            <button onClick={discard}>Discard it</button>
          </>
        )}
      </article>
    )
  }
  if (!note) {
    return problem ? <Notice kind="error">{problem}</Notice> : <p className="muted">Loading…</p>
  }

  const can = noteActions(note, writeable)
  const plain = () => (
    <div className="plain-editor">
      <textarea
        ref={area}
        aria-label="The note's text"
        value={boxText(content)}
        readOnly={busy}
        onChange={(event) => type(event.target.value)}
        onPaste={pasted}
      />
      <Preview content={settled} from={path} loadImage={loadImage} onOpen={onOpen} />
    </div>
  )
  return (
    // Ctrl+S saves, whichever editor has the cursor.
    <article onKeyDown={can.canEdit ? pressed : undefined}>
      <header className="note-head">
        <h3>{path}</h3>
        {hasVisibility && <span className="badge">{note.visibility}</span>}
        <span className="muted">
          {can.lockedBy && `Checked out by ${can.lockedBy}`}
          {can.canEdit &&
            note.lock &&
            `Checked out to you until ${new Date(note.lock.expires * 1000).toLocaleTimeString()}`}
        </span>
      </header>

      <div className="actions">
        {can.canCheckOut && (
          <button disabled={busy} onClick={checkOut}>
            Edit
          </button>
        )}
        {can.canEdit && (
          <>
            <button className="primary" disabled={busy || !unsaved || outdated} onClick={save}>
              Save
            </button>
            {richOffered && (
              <select
                aria-label="Editor"
                value={editor}
                onChange={(event) => {
                  const next = event.target.value === 'rich' ? 'rich' : 'plain'
                  chooseEditor(next)
                  setEditor(next)
                }}
              >
                <option value="plain">Plain</option>
                <option value="rich">Rich</option>
              </select>
            )}
            <button
              disabled={busy || unsaved}
              title={unsaved ? 'Save or discard first' : 'Let others change it'}
              onClick={checkIn}
            >
              Done
            </button>
            <label className="button">
              Add picture
              <input
                type="file"
                accept="image/png,image/jpeg,image/gif,image/webp"
                disabled={busy}
                hidden
                onChange={(event) => {
                  const file = event.target.files?.[0]
                  event.target.value = ''
                  if (!file) return
                  if (rich.current) void rich.current.add(file)
                  else addPictures([{ file, name: file.name }])
                }}
              />
            </label>
            {hasVisibility && (
              <button disabled={busy || unsaved} onClick={changeVisibility}>
                {visibility === 'private' ? 'Share' : 'Make private'}
              </button>
            )}
            <button className="danger" disabled={busy} onClick={remove}>
              Delete
            </button>
          </>
        )}
        {unsaved && (
          <button disabled={busy} onClick={discard}>
            Discard changes
          </button>
        )}
        <button disabled={busy} onClick={() => void read()}>
          Refresh
        </button>
      </div>

      {problem && <Notice kind="error">{problem}</Notice>}
      {unkept && (
        <Notice kind="error">
          This tab has no room to keep your unsaved text, so a reload would lose it. Save it.
        </Notice>
      )}
      {outdated && (
        <Notice kind="warning">
          The note has changed since you started typing. Saving your text would replace what is
          there now.{' '}
          <button onClick={() => keep({ content: draft.content, revision: note.revision })}>
            Keep mine, to save over it
          </button>{' '}
          <button onClick={discard}>Discard mine</button>
          <details>
            <summary>What is there now</summary>
            <pre>{note.content}</pre>
          </details>
        </Notice>
      )}
      {unsaved && !can.canEdit && (
        <Notice kind="warning">
          You have unsaved text for this note, shown below. Press Edit to go on with it.
        </Notice>
      )}

      {!can.canEdit ? (
        <Preview content={content} from={path} loadImage={loadImage} onOpen={onOpen} />
      ) : editor === 'rich' && richOffered ? (
        <RichBoundary fallback={plain()}>
          <Suspense fallback={<p className="muted">Loading the editor…</p>}>
            <RichEditor
              ref={rich}
              content={boxText(content)}
              from={path}
              readOnly={busy}
              loadImage={loadImage}
              upload={richPicture}
              onChange={type}
            />
          </Suspense>
        </RichBoundary>
      ) : (
        plain()
      )}
    </article>
  )
}
