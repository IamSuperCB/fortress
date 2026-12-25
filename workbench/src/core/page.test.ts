import assert from 'node:assert/strict'
import test from 'node:test'

import { placeholderPage } from './page.ts'

test('the placeholder page loads nothing', () => {
  assert.match(placeholderPage(), /default-src 'none'/)
})
