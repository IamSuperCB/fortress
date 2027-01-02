/** The teaching files: shared by everyone using the profile, and changed by their authors. A
 * case is what a launch needs and what makes it worth teaching from. */
import { EMPTY_LAUNCH, type LaunchForm } from '../vendors/sectra/launch.ts'
import type { Case, CaseBody, TeachingFile } from './types.ts'

/** The inputs of a case, all as text; tags have commas between them. */
export const EMPTY_CASE = {
  title: '',
  diagnosis: '',
  modality: '',
  body_region: '',
  subspecialty: '',
  difficulty: '',
  tags: '',
  clinical_history: '',
  findings: '',
  differential: '',
  teaching_points: '',
  confirmed_by: '',
  references: '',
  patient_id: '',
  mrn_integration_id: '',
  accession_number: '',
  acc_no_integration_id: '',
}

export type CaseValues = typeof EMPTY_CASE

/** The fields two states of a case differ in, in the order the form has them. */
export function differing(before: CaseValues, after: CaseValues): (keyof CaseValues)[] {
  const names = Object.keys(EMPTY_CASE) as (keyof CaseValues)[]
  return names.filter((name) => before[name] !== after[name])
}

/** The fields picked from a list, whose choices the server says, in the order they are asked. */
export const PICK_LISTS = [
  ['modality', 'Modality'],
  ['body_region', 'Body region'],
  ['subspecialty', 'Subspecialty'],
  ['difficulty', 'Difficulty'],
  ['confirmed_by', 'Confirmed by'],
] as const

/** The write-up's parts, in the order they are asked and shown. */
export const WRITE_UP = [
  ['clinical_history', 'Clinical history'],
  ['findings', 'Imaging findings'],
  ['differential', 'Differential diagnosis'],
  ['teaching_points', 'Teaching points'],
  ['references', 'References'],
] as const

export const IDENTIFIERS = [
  ['patient_id', 'Patient ID'],
  ['accession_number', 'Accession number'],
  ['mrn_integration_id', 'Patient integration ID'],
  ['acc_no_integration_id', 'Accession integration ID'],
] as const

export function caseValues(stored: Case): CaseValues {
  const values = { ...EMPTY_CASE }
  for (const name of Object.keys(values) as (keyof CaseValues)[]) {
    values[name] = name === 'tags' ? stored.tags.join(', ') : (stored[name] ?? '')
  }
  return values
}

/** `ring, DWI, Ring` is `ring` and `DWI`: each once, as first written. */
export function parseTags(text: string): string[] {
  const tags = new Map<string, string>()
  for (const part of text.split(',')) {
    const tag = part.trim()
    if (tag && !tags.has(tag.toLowerCase())) tags.set(tag.toLowerCase(), tag)
  }
  return [...tags.values()]
}

/** The body that adds or replaces a case: the filled fields, trimmed; a blank one is left out. */
export function caseBody(values: CaseValues): CaseBody {
  const filled = Object.entries(values)
    .map(([name, value]) => [name, value.trim()] as const)
    .filter(([, value]) => value)
  return { ...Object.fromEntries(filled), title: values.title.trim(), tags: parseTags(values.tags) }
}

/** Enough to ask: a title, and a patient or an accession. */
export function canSaveCase(values: CaseValues): boolean {
  const identified = values.patient_id.trim() !== '' || values.accession_number.trim() !== ''
  return values.title.trim() !== '' && identified
}

/** A case as the launch form. It holds no PACS user, so each reader launches as themselves. */
export function caseLaunch(stored: Case): LaunchForm {
  return {
    ...EMPTY_LAUNCH,
    patient_id: stored.patient_id ?? '',
    mrn_integration_id: stored.mrn_integration_id ?? '',
    accession_number: stored.accession_number ?? '',
    acc_no_integration_id: stored.acc_no_integration_id ?? '',
  }
}

export interface CaseRow {
  file: TeachingFile
  entry: Case
}

/** The chosen teaching file, or null for all of them, also when the chosen one is gone. */
export function shownFile(files: TeachingFile[], chosen: string): TeachingFile | null {
  return files.find((file) => file.id === chosen) ?? null
}

export function caseRows(files: TeachingFile[], chosen: string): CaseRow[] {
  const file = shownFile(files, chosen)
  return (file ? [file] : files).flatMap((each) =>
    each.cases.map((entry) => ({ file: each, entry })),
  )
}

/** Every tag of the rows, once whatever its case, in order. */
export function tagsIn(rows: CaseRow[]): string[] {
  return parseTags(rows.flatMap((row) => row.entry.tags).join(',')).sort((a, b) =>
    a.localeCompare(b),
  )
}

/** What narrows the cases shown. An empty choice is any. */
export const NO_FILTERS = { text: '', modality: '', body_region: '', subspecialty: '', tag: '' }

export type Filters = typeof NO_FILTERS

/** What the search box looks through: what a case teaches, never its identifiers. */
function searched(entry: Case): string {
  return [entry.title, entry.diagnosis, ...entry.tags, ...WRITE_UP.map(([name]) => entry[name])]
    .filter(Boolean)
    .join('\n')
    .toLowerCase()
}

/** The rows that match every filter; every word of the search has to be somewhere in the case. */
export function filterRows(rows: CaseRow[], filters: Filters): CaseRow[] {
  const words = filters.text.toLowerCase().split(/\s+/).filter(Boolean)
  const tag = filters.tag.toLowerCase()
  return rows.filter(({ entry }) => {
    if (filters.modality && entry.modality !== filters.modality) return false
    if (filters.body_region && entry.body_region !== filters.body_region) return false
    if (filters.subspecialty && entry.subspecialty !== filters.subspecialty) return false
    if (tag && !entry.tags.some((each) => each.toLowerCase() === tag)) return false
    const text = searched(entry)
    return words.every((word) => text.includes(word))
  })
}

/** Asked before Cancel drops what was typed. */
export const DISCARD_CASE = 'Discard what you have typed into this case?'

export const CHANGED_SINCE =
  'Not saved: the case has been changed elsewhere in the meantime. Look at it again, then save.'

export function droppedCases(count: number): string {
  return count === 1
    ? 'A case you were changing has been removed, so what you had typed into it was dropped.'
    : `${count} cases you were changing have been removed, so what you had typed into them was ` +
        'dropped.'
}

/** Asked once a case is added: OK keeps the fields open for the next one, Cancel closes them. */
export const ASK_ANOTHER_CASE = 'Case added. Do you want to add another one?'

export function confirmDeleteFile(file: TeachingFile): string {
  const count = file.cases.length
  const cases = count === 0 ? '' : ` and its ${count} ${count === 1 ? 'case' : 'cases'}`
  const whose = file.mine ? '' : ` by ${file.author}`
  return `Delete the teaching file “${file.name}”${whose}${cases}? This can’t be undone.`
}

export function confirmRemoveCase({ file, entry }: CaseRow): string {
  return `Remove the case “${entry.title}” from “${file.name}”? This can’t be undone.`
}
