import assert from 'node:assert/strict'
import test from 'node:test'

import type { Api } from '../../api.ts'
import { canSearch, createFinder, EMPTY_SEARCH, searchBody, studyDate, type SearchForm } from './find.ts'
import type { Found, Retrieved } from './types.ts'

const form = (changes: Partial<SearchForm>): SearchForm => ({ ...EMPTY_SEARCH, ...changes })
const found = (uid: string): Found => ({
  studies: [
    {
      study_uid: uid,
      patient_id: 'P1',
      issuer_of_patient_id: '',
      patient_name: 'Doe^Jane',
      accession_number: '',
      study_date: '20260102',
      study_time: '',
      description: '',
      modalities: [],
      instances: null,
    },
  ],
  more: false,
  unreadable: false,
})
const DONE: Retrieved = { destination: 'APP', sent: 2, failed: 0, warning: 0, problem: '' }

/** A server whose answers are given one by one, when the test says. */
function server() {
  const calls: { name: string; body: any; answer(value: unknown): void; refuse(why: string): void }[] =
    []
  const call = ((name: string, options: { body: unknown }) =>
    new Promise((answer, reject) => {
      const refuse = (why: string) => reject(new Error(why))
      calls.push({ name, body: options.body, answer, refuse })
    })) as Api
  return { calls, call }
}

const settled = () => new Promise((resolve) => setTimeout(resolve, 0))

test('a study date is a day, or a range open at one end or neither', () => {
  assert.equal(studyDate('', ''), '')
  assert.equal(studyDate('2026-01-02', '2026-01-02'), '20260102')
  assert.equal(studyDate('2026-01-02', '2026-02-03'), '20260102-20260203')
  assert.equal(studyDate('2026-01-02', ''), '20260102-')
  assert.equal(studyDate('', '2026-02-03'), '-20260203')
})

test('what is searched for is trimmed, without what asks for nothing', () => {
  const given = form({ patient_id: ' P1 ', patient_name: '**', modality: '  ', to: '2026-02-03' })
  assert.deepEqual(searchBody(given), { patient_id: 'P1', study_date: '-20260203' })
  assert.equal(canSearch(EMPTY_SEARCH), false)
  assert.equal(canSearch(form({ patient_name: '*' })), false)
  assert.equal(canSearch(form({ patient_name: 'Doe*' })), true)
  assert.equal(canSearch(form({ from: '2026-01-02' })), true)
})

test('only the last search is answered, and each profile has its own', async () => {
  const { calls, call } = server()
  const finder = createFinder(call)
  finder.fill('default', { patient_id: 'P1' })
  finder.fill('default', { modality: 'CT' })
  assert.deepEqual(finder.get('default').form, form({ patient_id: 'P1', modality: 'CT' }))
  finder.fill('default', { modality: '' })
  void finder.search('default')
  finder.fill('default', { patient_id: 'P2' })
  void finder.search('default')
  assert.equal(finder.get('default').searching, true)
  assert.deepEqual(calls.map((each) => each.body), [{ patient_id: 'P1' }, { patient_id: 'P2' }])

  calls[1]!.answer(found('2.2'))
  await settled()
  calls[0]!.answer(found('1.1'))
  await settled()
  const now = finder.get('default')
  assert.equal(now.found!.studies[0]!.study_uid, '2.2')
  assert.equal(now.searching, false)
  assert.equal(finder.get('research').found, undefined)
  assert.equal(finder.get('research').form, EMPTY_SEARCH)
})

test('a refused search says why, and drops what was found before', async () => {
  const { calls, call } = server()
  const finder = createFinder(call)
  finder.fill('default', form({ patient_id: 'P1' }))
  void finder.search('default')
  calls[0]!.answer(found('1.1'))
  await settled()
  void finder.search('default')
  assert.equal(finder.get('default').found, undefined)
  calls[1]!.refuse('no association with SECTRA')
  await settled()
  assert.equal(finder.get('default').problem, 'no association with SECTRA')
  assert.equal(finder.get('default').searching, false)
})

test('a retrieval is told of by its study, and outlives a new search', async () => {
  const { calls, call } = server()
  const finder = createFinder(call)
  let told = 0
  const stop = finder.subscribe(() => (told += 1))
  void finder.retrieve('default', '1.1')
  assert.deepEqual(finder.get('default').retrievals, { '1.1': { busy: true } })
  assert.deepEqual(calls[0]!.body, { study_uid: '1.1' })

  finder.fill('default', form({ patient_id: 'P2' }))
  void finder.search('default')
  calls[0]!.answer(DONE)
  await settled()
  assert.deepEqual(finder.get('default').retrievals['1.1'], { busy: false, done: DONE })

  void finder.retrieve('default', '2.2')
  calls[2]!.refuse('The listener is not running.')
  await settled()
  const failed = { busy: false, problem: 'The listener is not running.' }
  assert.deepEqual(finder.get('default').retrievals['2.2'], failed)
  assert.ok(told > 4)
  stop()
  const before = told
  finder.fill('default', EMPTY_SEARCH)
  assert.equal(told, before)
})

test('what is forgotten stays so, whatever answers afterwards', async () => {
  const { calls, call } = server()
  const finder = createFinder(call)
  finder.fill('default', form({ patient_id: 'P1' }))
  void finder.search('default')
  void finder.retrieve('default', '1.1')
  finder.forget()
  calls[0]!.answer(found('1.1'))
  calls[1]!.answer(DONE)
  await settled()
  assert.equal(finder.get('default').found, undefined)
  assert.deepEqual(finder.get('default').retrievals, {})
  assert.equal(finder.get('default').form, EMPTY_SEARCH)
})
