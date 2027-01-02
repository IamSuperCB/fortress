/** Teaching cases being written. They hold patient identifiers, so they are kept in memory while
 * the app is open and never in the browser's storage: leaving the page loses nothing, and what
 * would lose them, such as closing the tab, is asked about first. */
import { differing, type CaseValues } from './teaching.ts'

export interface CaseDraft {
  values: CaseValues
  /** The case as it was when typing began: what has changed in it since is not in `values`. */
  from: CaseValues
  /** On its way to the server, so nothing is to be typed meanwhile. */
  saving: boolean
}

/** Whose draft it is, in which profile, and of what: `add`, or the case being changed. A user
 * sees their own only, as one may sign in after another in the same tab. */
export function caseKey(user: string, profile: string, what: string): string {
  return JSON.stringify([user, profile, what])
}

export function createCaseDrafts() {
  const drafts = new Map<string, CaseDraft>()
  const listeners = new Set<() => void>()
  let version = 0
  let saves = 0

  function put(key: string, draft?: CaseDraft) {
    if (draft) drafts.set(key, draft)
    else drafts.delete(key)
    version += 1
    for (const listener of listeners) listener()
  }

  const keysOf = (user: string) => [...drafts.keys()].filter((key) => JSON.parse(key)[0] === user)

  return {
    get: (key: string) => drafts.get(key),

    /** Rises with every change, for what only has to draw again. */
    version: () => version,

    /** Rises with every case the server has taken: what it holds is then to be read anew. */
    saves: () => saves,

    subscribe(listener: () => void): () => void {
      listeners.add(listener)
      return () => listeners.delete(listener)
    },

    /** Keep what is typed, unless it is what was there to begin with, or is there now. */
    type(key: string, values: CaseValues, initial: CaseValues) {
      const from = drafts.get(key)?.from ?? initial
      const same = !differing(values, initial).length || !differing(values, from).length
      put(key, same ? undefined : { values, from, saving: false })
    },

    /** Carry what was typed over to the case as it is now. A field left alone takes the case's. */
    rebase(key: string, current: CaseValues) {
      const draft = drafts.get(key)
      if (!draft) return
      const values = { ...current }
      for (const name of differing(draft.from, draft.values)) values[name] = draft.values[name]
      const same = !differing(values, current).length
      put(key, same ? undefined : { values, from: current, saving: false })
    },

    /** Send what is typed, which is dropped once the server has it, page or no page. */
    async save(key: string, send: () => Promise<unknown>) {
      const draft = drafts.get(key)
      if (draft) put(key, { ...draft, saving: true })
      try {
        await send()
      } catch (error) {
        const still = drafts.get(key)
        if (still) put(key, { ...still, saving: false })
        throw error
      }
      saves += 1
      put(key)
    },

    forget: (key: string) => put(key),

    /** Drop what was typed into cases of a profile that are not among these. Says how many. A
     * case being added is not one of them, and one being saved is left to its answer. */
    forgetGone(user: string, profile: string, cases: Set<string>): number {
      const gone = keysOf(user).filter((key) => {
        const [, of, what] = JSON.parse(key)
        return of === profile && what !== 'add' && !cases.has(what) && !drafts.get(key)!.saving
      })
      for (const key of gone) put(key)
      return gone.length
    },

    /** Whether anyone, or this user, has typed what is not saved. */
    any: (user?: string) => (user === undefined ? drafts.size : keysOf(user).length) > 0,

    forgetUser(user: string) {
      for (const key of keysOf(user)) put(key)
    },

    forgetAll() {
      for (const key of [...drafts.keys()]) put(key)
    },
  }
}

export const caseDrafts = createCaseDrafts()
