/** Text that is not saved yet, kept in the tab's storage for the user who typed it. */
import type { NoteRef } from './state.ts'

const PREFIX = 'iamsupercb.draft:'

/**
 * Sent on the window before the page asks whether it may be left: an editor that holds typed text
 * it has not reported writes it out then.
 */
export const LEAVING = 'iamsupercb:leaving'

export interface Draft {
  content: string
  /** The revision the typing started from. */
  revision: string
}

export interface DraftPlace extends NoteRef {
  user: string
  /** The location, as `scopeId` names it. */
  scope: string
}

export function draftKey({ user, scope, visibility, path }: DraftPlace): string {
  return PREFIX + JSON.stringify([user, scope, visibility ?? '', path])
}

export function readDraft(storage: Storage, place: DraftPlace): Draft | null {
  try {
    const found = JSON.parse(storage.getItem(draftKey(place)) ?? 'null')
    return typeof found?.content === 'string' && typeof found?.revision === 'string' ? found : null
  } catch {
    return null
  }
}

/** Whether it was kept: a tab's storage holds only a few MiB. */
export function writeDraft(storage: Storage, place: DraftPlace, draft: Draft): boolean {
  try {
    storage.setItem(draftKey(place), JSON.stringify(draft))
    return true
  } catch {
    // An older copy would pass for the newest one after a reload.
    storage.removeItem(draftKey(place))
    return false
  }
}

export function removeDraft(storage: Storage, place: DraftPlace): void {
  storage.removeItem(draftKey(place))
}

/** Whether the tab keeps text that is not saved, whoever typed it: closing the tab loses all of it. */
export function hasDrafts(storage: Storage): boolean {
  for (let index = 0; index < storage.length; index += 1) {
    if (storage.key(index)?.startsWith(PREFIX)) return true
  }
  return false
}

/** Every draft of a user. */
export function userDrafts(storage: Storage, user: string): DraftPlace[] {
  const found: DraftPlace[] = []
  for (let index = 0; index < storage.length; index += 1) {
    const key = storage.key(index)
    if (!key?.startsWith(PREFIX)) continue
    try {
      const [who, scope, visibility, path] = JSON.parse(key.slice(PREFIX.length))
      if (who === user) found.push({ user, scope, visibility: visibility || null, path })
    } catch {
      continue
    }
  }
  return found
}

export function clearDrafts(storage: Storage, user: string): void {
  for (const place of userDrafts(storage, user)) removeDraft(storage, place)
}
