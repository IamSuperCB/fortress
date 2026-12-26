/** What the server says of notes, and what may be done with one. */

export interface Lock {
  user: string
  /** Seconds since 1970. */
  expires: number
  mine: boolean
}

export interface NoteRef {
  path: string
  visibility: string | null
}

export interface NoteInfo extends NoteRef {
  size: number
  modified: number
  lock: Lock | null
}

export interface Note extends NoteRef {
  content: string
  /** What a save must name, to show what it started from. */
  revision: string
  modified: number
  lock: Lock | null
}

export interface Listing {
  notes: NoteInfo[]
  truncated: boolean
  writeable: boolean
  has_visibility: boolean
}

export interface NoteActions {
  canCheckOut: boolean
  canEdit: boolean
  /** Who else has it, if someone does. */
  lockedBy: string | null
}

export function noteActions(note: Note, writeable: boolean): NoteActions {
  return {
    canCheckOut: writeable && note.lock === null,
    canEdit: writeable && note.lock?.mine === true,
    lockedBy: note.lock && !note.lock.mine ? note.lock.user : null,
  }
}

export function sameNote(one: NoteRef, other: NoteRef): boolean {
  return one.path === other.path && one.visibility === other.visibility
}

/** A name typed for a new note, as `.md` unless it says it is a `.md` or `.txt` file. */
export function notePath(typed: string): string {
  const path = typed.trim().replace(/^\/+/, '')
  if (!path || path.endsWith('/')) return ''
  return /\.(md|txt)$/i.test(path) ? path : `${path}.md`
}
