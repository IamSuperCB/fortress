import assert from 'node:assert/strict'
import { readdirSync, readFileSync } from 'node:fs'
import test from 'node:test'

import { endpoints, methodOf, url } from './contract.ts'

test('an address fills in its names and escapes them', () => {
  assert.equal(url('health'), '/api/core/health')
  assert.equal(
    url('noteRead', { location: 'external:docs' }, { path: 'a b/c?.md', visibility: null }),
    '/api/core/notes/external%3Adocs/note?path=a+b%2Fc%3F.md',
  )
  assert.equal(
    url('aeTitleRemove', { ae_title: 'CT #1 %' }),
    '/api/core/dicom/scp/ae-titles/CT%20%231%20%25',
  )
  assert.equal(methodOf('aeTitleRemove'), 'DELETE')
})

test('a list in the query is repeated', () => {
  assert.equal(
    url('callerRemove', { ae_title: 'A' }, { caller: ['X', 'Y'], host: '' }),
    '/api/core/dicom/scp/ae-titles/A/callers?caller=X&caller=Y&host=',
  )
})

test('a name left out is a fault', () => {
  assert.throws(() => url('config'), /config needs name/)
})

test('every endpoint is used, and no path is written outside the contract', () => {
  // The made-up server of the tests answers at paths, so it is not one of the app's sources.
  const sources = readdirSync(import.meta.dirname, { recursive: true, encoding: 'utf8' })
    .filter((name) => /\.tsx?$/.test(name) && !name.endsWith('.test.ts') && name !== 'served.ts')
    .map((name) => readFileSync(`${import.meta.dirname}/${name}`, 'utf8'))
    .join('\n')
  // Those of the notes are named from their parts.
  const fromParts =
    /^(note|profileNote)(Files|Read|Create|Save|Delete|Visibility|Checkout|Checkin|Image|ImageAdd)$/
  const unused = Object.keys(endpoints).filter(
    (name) => !fromParts.test(name) && !new RegExp(`['"]${name}['"]`).test(sources),
  )
  assert.deepEqual(unused, [])
  assert.equal(/['"`]\/api\//.test(sources), false)
})
