import assert from 'node:assert/strict'
import test from 'node:test'

import { launchBody } from '../vendors/sectra/launch.ts'
import {
  canSaveCase,
  caseBody,
  caseValues,
  caseRows,
  confirmDeleteFile,
  confirmRemoveCase,
  EMPTY_CASE,
  filterRows,
  caseLaunch,
  NO_FILTERS,
  parseTags,
  shownFile,
  tagsIn,
} from './teaching.ts'
import type { Case, TeachingFile } from './types.ts'

const entry = (values: Partial<Case> = {}): Case => ({
  id: 'c1',
  title: 'Ring lesion',
  diagnosis: null,
  modality: null,
  body_region: null,
  subspecialty: null,
  difficulty: null,
  tags: [],
  clinical_history: null,
  findings: null,
  differential: null,
  teaching_points: null,
  confirmed_by: null,
  references: null,
  patient_id: 'P1',
  mrn_integration_id: null,
  accession_number: null,
  acc_no_integration_id: null,
  created: '2026-01-02T03:04:05Z',
  updated: '2026-01-02T03:04:05Z',
  ...values,
})

const file = (id: string, cases: Case[]): TeachingFile => ({
  id,
  name: `File ${id}`,
  author: 'ann',
  mine: true,
  deletable: true,
  created: '2026-01-02T03:04:05Z',
  cases,
})

test('a stored case fills the form and goes back as it was', () => {
  const stored = entry({ diagnosis: 'Abscess', modality: 'MR', tags: ['ring', 'DWI'] })
  const form = caseValues(stored)
  assert.deepEqual(form, {
    ...EMPTY_CASE,
    title: 'Ring lesion',
    diagnosis: 'Abscess',
    modality: 'MR',
    tags: 'ring, DWI',
    patient_id: 'P1',
  })
  assert.deepEqual(caseBody(form), {
    title: 'Ring lesion',
    diagnosis: 'Abscess',
    modality: 'MR',
    tags: ['ring', 'DWI'],
    patient_id: 'P1',
  })
})

test('blank fields are left out of what is sent, the others trimmed', () => {
  const body = caseBody({ ...EMPTY_CASE, title: ' T ', findings: '  ', patient_id: ' P1 ' })
  assert.deepEqual(body, { title: 'T', tags: [], patient_id: 'P1' })
})

test('tags are the words between commas, each once as first written', () => {
  assert.deepEqual(parseTags(' ring , DWI,, Ring ,'), ['ring', 'DWI'])
  assert.deepEqual(parseTags('   '), [])
})

test('a case needs a title, and a patient or an accession', () => {
  assert.ok(canSaveCase({ ...EMPTY_CASE, title: 'T', patient_id: 'P1' }))
  assert.ok(canSaveCase({ ...EMPTY_CASE, title: 'T', accession_number: 'A1' }))
  assert.ok(!canSaveCase({ ...EMPTY_CASE, title: 'T' }))
  assert.ok(!canSaveCase({ ...EMPTY_CASE, patient_id: 'P1' }))
})

test('a case is launched as the reader: no PACS user is sent', () => {
  const stored = entry({ mrn_integration_id: 'MRN', accession_number: 'A1' })
  assert.deepEqual(launchBody(caseLaunch(stored), 'https://here.example/unseal'), {
    patient_id: 'P1',
    mrn_integration_id: 'MRN',
    accession_number: 'A1',
    fallback_url: 'https://here.example/unseal',
  })
})

test("the rows are the chosen file's, or every file's when none is chosen or it is gone", () => {
  const files = [file('a', [entry({ id: '1' })]), file('b', [entry({ id: '2' })])]
  const ids = (chosen: string) => caseRows(files, chosen).map((row) => row.entry.id)
  assert.deepEqual(ids(''), ['1', '2'])
  assert.deepEqual(ids('b'), ['2'])
  assert.deepEqual(ids('gone'), ['1', '2'])
  assert.equal(shownFile(files, ''), null)
  assert.equal(shownFile(files, 'a')?.name, 'File a')
})

test('search and filters narrow the rows, and identifiers are not searched', () => {
  const rows = caseRows(
    [
      file('a', [
        entry({ id: '1', modality: 'MR', body_region: 'Head', tags: ['Ring'] }),
        entry({
          id: '2',
          title: 'Target sign',
          modality: 'CT',
          subspecialty: 'Abdominal',
          findings: 'Bowel wall layers',
          patient_id: 'SECRET-9',
        }),
      ]),
    ],
    '',
  )
  const found = (filters: Partial<typeof NO_FILTERS>) =>
    filterRows(rows, { ...NO_FILTERS, ...filters }).map((row) => row.entry.id)
  assert.deepEqual(found({}), ['1', '2'])
  assert.deepEqual(found({ text: '  LAYERS target ' }), ['2'])
  assert.deepEqual(found({ text: 'ring lesion' }), ['1'])
  assert.deepEqual(found({ text: 'secret-9' }), [])
  assert.deepEqual(found({ modality: 'MR' }), ['1'])
  assert.deepEqual(found({ body_region: 'Head', modality: 'CT' }), [])
  assert.deepEqual(found({ subspecialty: 'Abdominal' }), ['2'])
  assert.deepEqual(found({ tag: 'ring' }), ['1'])
})

test('the tags offered are those of the rows, once each, in order', () => {
  const rows = caseRows([file('a', [entry({ tags: ['b', 'A'] }), entry({ tags: ['a', 'c'] })])], '')
  assert.deepEqual(tagsIn(rows), ['A', 'b', 'c'])
})

test('the questions before deleting and removing name what goes', () => {
  assert.equal(
    confirmDeleteFile(file('a', [])),
    'Delete the teaching file “File a”? This can’t be undone.',
  )
  assert.match(confirmDeleteFile(file('a', [entry()])), /and its 1 case\?/)
  assert.match(confirmDeleteFile(file('a', [entry(), entry()])), /and its 2 cases\?/)
  // Another's is said to be.
  assert.equal(
    confirmDeleteFile({ ...file('a', [entry()]), mine: false }),
    'Delete the teaching file “File a” by ann and its 1 case? This can’t be undone.',
  )
  assert.equal(
    confirmRemoveCase({ file: file('a', []), entry: entry() }),
    'Remove the case “Ring lesion” from “File a”? This can’t be undone.',
  )
})
