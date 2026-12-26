import assert from 'node:assert/strict'
import test from 'node:test'

import { createSyncStore, type SyncSources } from './createSyncStore.ts'

const contract = { health: { method: 'GET', path: '/api/core/health' } }
const offered = { paths: { '/api/core/health': { get: {} } } }

function sources(changes: Partial<SyncSources> = {}) {
  const repeats: (() => void)[] = []
  const stopped: boolean[] = []
  const made: SyncSources = {
    contract,
    loaded: '/assets/a.js',
    openapi: async () => offered,
    page: async () => '<script src="/assets/a.js">',
    now: () => 1000,
    repeat: (check) => {
      repeats.push(check)
      return () => stopped.push(true)
    },
    ...changes,
  }
  return { made, repeats, stopped }
}

test('a check says whether the tab is in step', async () => {
  const store = createSyncStore(sources().made)
  await store.check()
  assert.deepEqual(store.get(), {
    status: 'in-step',
    missing: [],
    stale: false,
    checkedAt: 1000,
  })
})

test('a server that changed is noticed', async () => {
  const store = createSyncStore(
    sources({ openapi: async () => ({}), page: async () => '<script src="/assets/b.js">' }).made,
  )
  await store.check()
  assert.equal(store.get().status, 'drifted')
  assert.equal(store.get().stale, true)
})

test('what was known stays known while the server is away', async () => {
  let away = false
  const store = createSyncStore(
    sources({
      openapi: async () => {
        if (away) throw new Error('away')
        return {}
      },
    }).made,
  )
  await store.check()
  away = true
  await store.check()
  assert.equal(store.get().status, 'unreachable')
  assert.deepEqual(store.get().missing, ['GET /api/core/health'])
})

test('it asks while someone listens, and once at a time', async () => {
  let asked = 0
  const { made, stopped, repeats } = sources({
    openapi: async () => {
      asked += 1
      return offered
    },
  })
  const store = createSyncStore(made)
  const first = store.subscribe(() => {})
  const second = store.subscribe(() => {})
  await Promise.all([store.check(), store.check()])
  assert.equal(asked, 1)
  assert.equal(repeats.length, 1)
  first()
  assert.equal(stopped.length, 0)
  second()
  assert.equal(stopped.length, 1)
})
