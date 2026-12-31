import { useEffect, useRef, useState } from 'react'

import { api } from '../../../api.ts'
import { InstanceView } from '../../../dicom/archives/InstanceView.tsx'
import { SeriesView } from '../../../dicom/archives/SeriesView.tsx'
import {
  address,
  NO_SEARCH,
  ROWS,
  sortedBy,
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
  const [said, setSaid] = useState<{ text: string; at: string }>()
  useEffect(() => setSaid((was) => (was?.at === here ? was : undefined)), [here])
  const profiles = useApiResource('profiles', () => api<{ names: string[] }>('profiles'))
  const others = (profiles.data?.names ?? []).filter((name) => name !== profile)

  // Where the user now is, for what ends after they have moved on.
  const shown = useRef(here)
  shown.current = here
  const up = useUp()
  const [late, setLate] = useState(0)

  /** How the view at `from` says what it did and where that leads. Only a user still there is
   * taken on: what ends later takes nobody back, and is said where they now are. */
  const tellFrom = (from: string): Tell => (text, at: Place) => {
    if (!up.current) return
    if (shown.current !== from) {
      setSaid({ text, at: shown.current })
      setLate((was) => was + 1)
      return
    }
    setSaid({ text, at: address(at) })
    window.location.hash = address(at)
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
      const shown = { profile, study, series, uid: instance, tell, table: list }
      return <InstanceView key={here} {...shown} />
    }
    if (study && series) {
      const shown = { profile, study, uid: series, others, tell, table: table(here, 'number') }
      return <SeriesView key={here} {...shown} />
    }
    if (study) {
      const shown = { profile, uid: study, others, tell, table: table(here, 'number') }
      return <StudyView key={here} {...shown} />
    }
    const studies = table(here, 'study_date', true)
    return <Studies profile={profile} search={search} onSearch={searchFor} table={studies} />
  }

  // In `multitude` anyone but the server's own account is refused, and the view says so.
  return (
    <section>
      <h2>DICOM Archives of {profile}</h2>
      {said?.at === here && <Notice>{said.text}</Notice>}
      {view()}
    </section>
  )
}
