import assert from 'node:assert/strict'
import test from 'node:test'

import { pageTitle } from './title.ts'

test('the title names the page when there is one', () => {
  assert.equal(pageTitle(), 'iamsupercb')
  assert.equal(pageTitle('Health'), 'Health · iamsupercb')
})
