/** The worklists: each user's own, kept by the server. A study holds what a launch asks for. */
import { EMPTY_LAUNCH, type LaunchForm } from '../vendors/sectra/launch.ts'
import type { Study, Worklist } from './types.ts'

/** A stored study as the launch form, so it is launched as one typed there would be. */
export function studyForm(study: Study): LaunchForm {
  const form = { ...EMPTY_LAUNCH }
  for (const name of Object.keys(form) as (keyof LaunchForm)[]) form[name] = study[name] ?? ''
  return form
}

/** The list to show: the chosen one while it is there, else the first. */
export function shownWorklist(worklists: Worklist[], chosen: string): Worklist | null {
  return worklists.find((worklist) => worklist.id === chosen) ?? worklists[0] ?? null
}

export function confirmDeleteWorklist(worklist: Worklist): string {
  const count = worklist.studies.length
  const studies = count === 0 ? '' : ` and its ${count} ${count === 1 ? 'study' : 'studies'}`
  return `Delete the worklist “${worklist.name}”${studies}? This can’t be undone.`
}

export function confirmRemoveStudy(listName: string, study: Study): string {
  const named = [
    study.patient_id && `patient ${study.patient_id}`,
    study.accession_number && `accession ${study.accession_number}`,
  ]
    .filter(Boolean)
    .join(', ')
  return `Remove the study (${named}) from “${listName}”?`
}
