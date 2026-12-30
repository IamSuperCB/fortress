import assert from 'node:assert/strict'
import test from 'node:test'

import { launchBody } from '../vendors/sectra/launch.ts'
import type { Study, Worklist } from './types.ts'
import {
  confirmDeleteWorklist,
  confirmRemoveStudy,
  shownWorklist,
  studyForm,
} from './worklists.ts'

const study = (values: Partial<Study> = {}): Study => ({
  id: 's1',
  patient_id: null,
  mrn_integration_id: null,
  accession_number: null,
  acc_no_integration_id: null,
  user_id: null,
  ...values,
})
const worklist = (id: string, studies: Study[] = []): Worklist => ({
  id,
  name: `List ${id}`,
  studies,
})

test('a stored study launches as a typed one would, blanks left to the server', () => {
  const stored = study({ patient_id: 'P1', mrn_integration_id: 'MRN' })
  assert.deepEqual(launchBody(studyForm(stored), 'http://here.test/unseal'), {
    patient_id: 'P1',
    mrn_integration_id: 'MRN',
    fallback_url: 'http://here.test/unseal',
  })
})

test('the chosen list is shown while it is there, else the first', () => {
  const lists = [worklist('a'), worklist('b')]
  assert.equal(shownWorklist(lists, 'b')?.id, 'b')
  assert.equal(shownWorklist(lists, 'deleted')?.id, 'a')
  assert.equal(shownWorklist([], 'a'), null)
})

test('deleting and removing ask with what goes', () => {
  assert.equal(
    confirmDeleteWorklist(worklist('a')),
    'Delete the worklist “List a”? This can’t be undone.',
  )
  assert.match(confirmDeleteWorklist(worklist('a', [study()])), /and its 1 study\?/)
  assert.match(confirmDeleteWorklist(worklist('a', [study(), study()])), /and its 2 studies\?/)
  assert.equal(
    confirmRemoveStudy('Monday', study({ patient_id: 'P1', accession_number: 'A1' })),
    'Remove the study (patient P1, accession A1) from “Monday”?',
  )
})
