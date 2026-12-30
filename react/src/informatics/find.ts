/** Searching the archive and retrieving from it. What was searched for and found is patient data: it
 * is held in memory while the app is open, so that the way back from the archive finds it, and
 * never in the browser's storage or an address. */
import { messageOf, type Api } from '../api.ts'
import type { Found, Retrieved } from './types.ts'

export const EMPTY_SEARCH = {
  patient_id: '',
  patient_name: '',
  accession_number: '',
  /** Days as a date input gives them, `2026-01-31`. */
  from: '',
  to: '',
  modality: '',
}

export type SearchForm = typeof EMPTY_SEARCH

/** The study date the archive is asked for: a day, or a range open at one end or neither. */
export function studyDate(from: string, to: string): string {
  const first = from.replaceAll('-', '')
  const last = to.replaceAll('-', '')
  if (!first && !last) return ''
  return first === last ? first : `${first}-${last}`
}

/** What is searched for, trimmed, without what asks for nothing: a blank, or only `*`. */
export function searchBody(form: SearchForm): Record<string, string> {
  const { from, to, ...typed } = form
  return Object.fromEntries(
    Object.entries({ ...typed, study_date: studyDate(from, to) })
      .map(([name, value]) => [name, value.trim()] as const)
      .filter(([, value]) => value.replaceAll('*', '')),
  )
}

export function canSearch(form: SearchForm): boolean {
  return Object.keys(searchBody(form)).length > 0
}

export interface Retrieval {
  busy: boolean
  done?: Retrieved
  problem?: string
}

/** Where one profile's search stands. */
export interface Finding {
  form: SearchForm
  found?: Found
  searching: boolean
  problem: string
  /** What became of each study that was asked for, by its UID. */
  retrievals: Record<string, Retrieval>
}

const NOTHING: Finding = { form: EMPTY_SEARCH, searching: false, problem: '', retrievals: {} }

/** The searches of the profiles, which outlive the page: a retrieval takes a while, and is told
 * of though the page was left meanwhile. */
export function createFinder(call: Api) {
  const states = new Map<string, Finding>()
  const asked = new Map<string, number>()
  const listeners = new Set<() => void>()
  /** Raised when everything is forgotten, so that a late answer brings none of it back. */
  let life = 0

  const get = (profile: string): Finding => states.get(profile) ?? NOTHING

  function change(profile: string, changes: (was: Finding) => Partial<Finding>) {
    states.set(profile, { ...get(profile), ...changes(get(profile)) })
    for (const listener of listeners) listener()
  }

  function retrieved(profile: string, uid: string, retrieval: Retrieval) {
    change(profile, (was) => ({ retrievals: { ...was.retrievals, [uid]: retrieval } }))
  }

  return {
    get,

    subscribe(listener: () => void): () => void {
      listeners.add(listener)
      return () => listeners.delete(listener)
    },

    /** Put what was typed into the form as it is now, which may be newer than what is drawn. */
    fill(profile: string, typed: Partial<SearchForm>) {
      change(profile, (was) => ({ form: { ...was.form, ...typed } }))
    },

    /** Search for what is filled in. Only the last search asked for is answered. */
    async search(profile: string) {
      const turn = (asked.get(profile) ?? 0) + 1
      asked.set(profile, turn)
      const then = life
      const latest = () => then === life && asked.get(profile) === turn
      const body = searchBody(get(profile).form)
      // What was found answers another question, so it goes.
      change(profile, () => ({ searching: true, problem: '', found: undefined }))
      try {
        const found = await call<Found>('informaticsStudySearch', { params: { profile }, body })
        if (latest()) change(profile, () => ({ searching: false, found }))
      } catch (error) {
        if (latest()) change(profile, () => ({ searching: false, problem: messageOf(error) }))
      }
    },

    async retrieve(profile: string, uid: string) {
      const then = life
      retrieved(profile, uid, { busy: true })
      const body = { study_uid: uid }
      try {
        const done = await call<Retrieved>('informaticsStudyRetrieve', { params: { profile }, body })
        if (then === life) retrieved(profile, uid, { busy: false, done })
      } catch (error) {
        if (then === life) retrieved(profile, uid, { busy: false, problem: messageOf(error) })
      }
    },

    forget() {
      life += 1
      states.clear()
      for (const listener of listeners) listener()
    },
  }
}
