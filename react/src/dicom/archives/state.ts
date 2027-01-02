/** What a profile's archive holds, as the server tells it, and where each part of it is. */
import { formatRoute } from '../../route.ts'

export interface Study {
  study_uid: string
  patient_name: string
  patient_id: string
  accession_number: string
  study_date: string
  description: string
  modalities: string[]
  series: number
  instances: number
}

export interface Series {
  series_uid: string
  number: string
  modality: string
  description: string
  instances: number
}

export interface Instance {
  instance_uid: string
  number: string
}

/** An element of an instance, or a heading of an item of a sequence, set in as deep as it is. */
export interface Line {
  depth: number
  tag: string
  name: string
  vr: string
  value: string
}

export interface Removed {
  removed: number
  failed: number
}

export interface Sent {
  copied: number
  skipped: number
  failed: number
  removed: number
}

/** A part of an archive: the whole of it, a study, a series or an instance. */
export interface Place {
  profile: string
  study?: string
  series?: string
  instance?: string
}

export function address({ profile, study, series, instance }: Place): string {
  const params: Record<string, string> = { profile }
  if (study) params.study = study
  if (series) params.series = series
  if (instance) params.instance = instance
  return formatRoute({ section: 'core', page: 'dicom', sub: 'archives', params })
}

/** A page of a list: how many rows the whole of it has, and which page this is. */
export interface Paged {
  total: number
  page: number
}

export type Studies = Paged & {
  studies: Study[]
  /** How many studies there are, whatever is searched for. */
  all: number
  /** Files that can't be listed. */
  left_out: number
}

export type StudyDetail = Paged & { study: Study; series: Series[] }

export type SeriesDetail = Paged & { study: Study; series: Series; instances: Instance[] }

export type Tags = Paged & { lines: Line[] }

export function seriesName(series: Series | undefined): string {
  return series?.number ? `Series ${series.number}` : 'Series'
}

/** Say what was done, and go to where there is still something to see. */
export type Tell = (text: string, at: Place) => void

/** Say that something asked for could not be done, wherever the user now is. */
export type Fail = (text: string) => void

/** What is typed above the studies. */
export interface Search {
  patient_name: string
  patient_id: string
  accession_number: string
  modality: string
  date: string
}

export const NO_SEARCH: Search = {
  patient_name: '',
  patient_id: '',
  accession_number: '',
  modality: '',
  date: '',
}

/** A DICOM date, `20260102`, as `2026-01-02`, and anything else as it is. */
export function shownDate(date: string): string {
  return /^\d{8}$/.test(date) ? `${date.slice(0, 4)}-${date.slice(4, 6)}-${date.slice(6)}` : date
}

/** How many rows a page of a list can have. */
export const ROWS = [25, 50, 100]

/** What a list is sorted by, which way round, and which page of it is shown. */
export interface View {
  sort: string
  descending: boolean
  page: number
}

/** A view of a list, how many rows its page has, and how to change them. */
export interface Table extends View {
  size: number
  onSort: (column: string) => void
  /** Rises when something ends after the user moved on: the list is then asked for anew. */
  late: number
  onPage: (page: number) => void
  onSize: (size: number) => void
}

/** A click on a column's heading: the other way round if it is the one sorted by. */
export function sortedBy(view: View, column: string): View {
  return { sort: column, descending: view.sort === column && !view.descending, page: 1 }
}

/** The pages to offer: the first, the last, and those by the one shown, `null` where some are
 * left out. */
export function pageNumbers(page: number, pages: number): (number | null)[] {
  const numbers = [...new Set([1, page - 1, page, page + 1, pages])]
    .filter((number) => number >= 1 && number <= pages)
    .sort((a, b) => a - b)
  return numbers.flatMap((number, index) => {
    const skipped = number - (numbers[index - 1] ?? 0) - 1
    if (skipped === 0) return [number]
    // One page left out is shown: a gap would take as much room.
    return [skipped === 1 ? number - 1 : null, number]
  })
}

export function counted(count: number, thing: string): string {
  return `${count} ${thing}${count === 1 ? '' : 's'}`
}

/** What a copy or a move did. */
export function sentText(done: Sent, move: boolean, destination: string): string {
  const count = counted(move ? done.removed : done.copied, 'instance')
  const parts = [`${move ? 'Moved' : 'Copied'} ${count} to ${destination}.`]
  if (done.skipped) {
    const left = done.skipped === 1 ? 'it was' : 'they were'
    parts.push(`${done.skipped} already there and left as ${left}.`)
  }
  if (done.failed) parts.push(`${done.failed} failed: the server’s log says why.`)
  return parts.join(' ')
}
