import assert from 'node:assert/strict'
import test from 'node:test'

import { pickProfile } from './profile.ts'

test('the remembered profile is chosen while it exists', () => {
  assert.equal(pickProfile('lab', ['default', 'lab']), 'lab')
  assert.equal(pickProfile('gone', ['default', 'lab']), 'default')
  assert.equal(pickProfile(null, ['a', 'b']), 'a')
  assert.equal(pickProfile(null, []), null)
})
