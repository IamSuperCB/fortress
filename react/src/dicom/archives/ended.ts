/** What deletes, copies and moves have to say once the page that asked for them is gone. The user
 * may leave the archive before the server answers. */
import { session } from '../../auth.ts'

export interface Said {
  text: string
  /** It was refused, or could not be done. */
  failed?: boolean
}

const unheard = new Map<string, Said>()
const listeners = new Set<() => void>()
let count = 0

/** One after the other, as neither is to be lost. */
export function joined(before: Said | undefined, next: Said): Said {
  if (!before) return next
  return { text: `${before.text} ${next.text}`, failed: before.failed || next.failed }
}

export const ended = {
  /** Rises with each: what a page opened meanwhile has listed may be old. */
  count: () => count,

  subscribe(listener: () => void): () => void {
    listeners.add(listener)
    return () => listeners.delete(listener)
  },

  /** Keep it for the page of that profile, the one now open or the next. */
  keep(profile: string, said: Said) {
    if (!session.get().tokens) return
    unheard.set(profile, joined(unheard.get(profile), said))
    count += 1
    for (const listener of listeners) listener()
  },

  take(profile: string): Said | undefined {
    const said = unheard.get(profile)
    unheard.delete(profile)
    return said
  },
}

// It is for who asked: it goes with the session.
session.subscribe(() => {
  if (!session.get().tokens) unheard.clear()
})
