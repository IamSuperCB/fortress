import assert from 'node:assert/strict'
import test from 'node:test'

import { formatRoute, parseRoute } from './route.ts'
import { parsePreference, resolveTheme } from './theme.ts'

test('a page and what it shows survive a round trip', () => {
  const route = {
    section: 'core' as const,
    page: 'notes',
    params: { location: 'external:docs', path: 'a b/c&d=#.md' },
  }
  assert.deepEqual(parseRoute(formatRoute(route)), route)
})

test('an address that names no page shows the first', () => {
  for (const hash of ['', '#', '#/core/nothing', '#/other/paths', '#/profile/health']) {
    assert.deepEqual(parseRoute(hash), { section: 'core', page: 'health', params: {} })
  }
})

test('the theme is dark unless another is chosen', () => {
  assert.equal(parsePreference(null), 'dark')
  assert.equal(parsePreference('purple'), 'dark')
  assert.equal(resolveTheme('system', true), 'light')
  assert.equal(resolveTheme('system', false), 'dark')
  assert.equal(resolveTheme('dark', true), 'dark')
})
