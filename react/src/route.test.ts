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

test('a page under a page survives a round trip', () => {
  const route = { section: 'core' as const, page: 'dicom', sub: 'scp', params: {} }
  assert.equal(formatRoute(route), '#/core/dicom/scp')
  assert.deepEqual(parseRoute(formatRoute(route)), route)
})

test('the archive page keeps its profile and place in the address', () => {
  const params = { profile: 'research', study: '1.2', series: '1.2.1' }
  const route = { section: 'core' as const, page: 'dicom', sub: 'archives', params }
  assert.equal(
    formatRoute(route),
    '#/core/dicom/archives?profile=research&study=1.2&series=1.2.1',
  )
  assert.deepEqual(parseRoute(formatRoute(route)), route)
})

test('a vendor’s page keeps its profile in the address', () => {
  const params = { profile: 'research' }
  const route = { section: 'vendors' as const, page: 'sectra', sub: 'launch', params }
  assert.equal(formatRoute(route), '#/vendors/sectra/launch?profile=research')
  assert.deepEqual(parseRoute(formatRoute(route)), route)
})

test('a page under a page is shown only where there is one of that name', () => {
  for (const hash of ['#/core/dicom', '#/core/dicom/nothing', '#/core/notes/scp']) {
    const page = hash.split('/')[2]
    assert.deepEqual(parseRoute(hash), { section: 'core', page, params: {} })
  }
})

test('an address that names no page shows the first', () => {
  const hashes = ['', '#', '#/core/nothing', '#/other/paths', '#/profile/health']
  for (const hash of [...hashes, '#/vendors/nothing', '#/toString/x', '#/constructor']) {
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
