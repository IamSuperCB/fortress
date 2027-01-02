import { useEffect, useRef, useState, useSyncExternalStore } from 'react'

import { api } from '../../../api.ts'
import { ended, joined, type Said } from '../../../dicom/archives/ended.ts'
import { InstanceView } from '../../../dicom/archives/InstanceView.tsx'
import { SeriesView } from '../../../dicom/archives/SeriesView.tsx'
import {
  address,
  NO_SEARCH,
  ROWS,
  sortedBy,
  type Fail,
  type Place,
  type Search,
  type Table,
  type Tell,
  type View,
} from '../../../dicom/archives/state.ts'
import { Studies } from '../../../dicom/archives/Studies.tsx'
import { StudyView } from '../../../dicom/archives/StudyView.tsx'
import { Notice } from '../../../Notice.tsx'
import { useApiResource } from '../../../useApiResource.ts'
import { useUp } from '../../../useUp.ts'

/** What a profile's DICOM archive holds: its studies, their series and their instances. Made
 * anew for another profile, so nothing typed or said carries over. */
export function Archives({
  profile,
  params,
}: {
  profile: string
  params: Record<string, string>
}) {
  const { study, series, instance } = params
  const here = address({ profile, study, series, instance })
  // Here and not with the tables, to be there still on the way back from a study: what is
  // searched for, how each list is sorted and which of its pages is shown.
  const [search, setSearch] = useState(NO_SEARCH)
  const [views, setViews] = useState<Record<string, View>>({})
  const [size, setSize] = useState(ROWS[0]!)
  // What was done, shown where it led to and gone on the way elsewhere.
  const [said, setSaid] = useState<Said & { at: string }>()
  useEffect(() => setSaid((was) => (was?.at === here ? was : undefined)), [here])
  const profiles = useApiResource('profiles', () => api<{ names: string[] }>('profiles'))
  const others = (profiles.data?.names ?? []).filter((name) => name !== profile)

  // Where the user now is, for what ends after they have moved on.
  const shown = useRef(here)
  shown.current = here
  const up = useUp()
  // Rises when what is listed may be old, here or because of what was asked before the page was.
  const [anew, setAnew] = useState(0)
  const away = useSyncExternalStore(ended.subscribe, ended.count)
  const late = anew + away

  // What ended while no page of this profile was there to hear it.
  useEffect(() => {
    const kept = ended.take(profile)
    if (kept) setSaid({ ...kept, at: shown.current })
  }, [profile, away])

  /** What ends after the user has moved on takes nobody back: it is said where they now are, or
   * on their next visit, and what is listed is read anew. */
  function tellLate(next: Said) {
    if (!up.current) return ended.keep(profile, next)
    const at = shown.current
    setSaid((was) => ({ ...joined(was?.at === at ? was : undefined, next), at }))
    setAnew((was) => was + 1)
  }

  const fail: Fail = (text) => tellLate({ text, failed: true })

  /** How the view at `from` says what it did and where that leads. */
  const tellFrom = (from: string): Tell => (text, at: Place) => {
    if (!up.current || shown.current !== from) return tellLate({ text })
    const next = address(at)
    setSaid({ text, at: next })
    // A view that stays reads again, also one made anew since it was asked from.
    if (next === from) setAnew((was) => was + 1)
    else window.location.hash = next
  }

  /** The list at an address: as it was left, else by this column. */
  function table(at: string, sort: string, descending = false): Table {
    const view = views[at] ?? { sort, descending, page: 1 }
    const keep = (next: View) => setViews((was) => ({ ...was, [at]: next }))
    return {
      ...view,
      size,
      late,
      onSort: (column) => keep(sortedBy(view, column)),
      onPage: (page) => keep({ ...view, page }),
      // Every list starts over: its pages are others now.
      onSize: (rows) => {
        setSize(rows)
        setViews((was) =>
          Object.fromEntries(
            Object.entries(was).map(([each, view]) => [each, { ...view, page: 1 }]),
          ),
        )
      },
    }
  }

  function searchFor(next: Search) {
    setSearch(next)
    const at = address({ profile })
    setViews((was) => (was[at] ? { ...was, [at]: { ...was[at], page: 1 } } : was))
  }

  function view() {
    const tell = tellFrom(here)
    if (study && series && instance) {
      const list = table(here, 'tag')
      const shown = { profile, study, series, uid: instance, tell, fail, table: list }
      return <InstanceView key={here} {...shown} />
    }
    if (study && series) {
      const list = table(here, 'number')
      const shown = { profile, study, uid: series, others, tell, fail, table: list }
      return <SeriesView key={here} {...shown} />
    }
    if (study) {
      const list = table(here, 'number')
      const shown = { profile, uid: study, others, tell, fail, table: list }
      return <StudyView key={here} {...shown} />
    }
    const studies = table(here, 'study_date', true)
    return <Studies profile={profile} search={search} onSearch={searchFor} table={studies} />
  }

  // In `multitude` anyone but the server's own account is refused, and the view says so.
  return (
    <section>
      <h2>DICOM Archives of {profile}</h2>
      {said?.at === here && <Notice kind={said.failed ? 'error' : 'info'}>{said.text}</Notice>}
      {view()}
    </section>
  )
}
