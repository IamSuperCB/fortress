import assert from 'node:assert/strict'
import test from 'node:test'

import { assetFingerprint, contractStatus, isStale, missingEndpoints } from './sync.ts'

const contract = {
  health: { method: 'GET', path: '/api/core/health' },
  save: { method: 'PUT', path: '/api/note' },
}

test('an endpoint is missing when its path or its method is', () => {
  const openapi = { paths: { '/api/core/health': { get: {} }, '/api/note': { get: {} } } }
  assert.deepEqual(missingEndpoints(contract, openapi), ['PUT /api/note'])
  assert.deepEqual(missingEndpoints(contract, {}), ['GET /api/core/health', 'PUT /api/note'])
})

test('the status says what is known', () => {
  assert.equal(contractStatus(null, true), 'unchecked')
  assert.equal(contractStatus([], true), 'in-step')
  assert.equal(contractStatus(['GET /x'], true), 'drifted')
  assert.equal(contractStatus([], false), 'unreachable')
})

test('a build is told by the names of its files', () => {
  const page = '<script src="/assets/index-a1.js"></script><link href="/assets/index-b2.css">'
  assert.equal(assetFingerprint(page), '/assets/index-a1.js /assets/index-b2.css')
  assert.equal(isStale(assetFingerprint(page), assetFingerprint(page)), false)
  assert.equal(isStale(assetFingerprint(page), '/assets/index-c3.js'), true)
  // A development server names no assets.
  assert.equal(isStale('', '/assets/index-c3.js'), false)
  assert.equal(isStale(assetFingerprint(page), ''), false)
})
