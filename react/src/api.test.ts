import assert from 'node:assert/strict'
import test from 'node:test'

import { createApi } from './api.ts'
import { createSessionStore, SESSION_KEY } from './auth.ts'
import { FakeStorage } from './fakes.ts'

const answer = (status: number, body?: unknown) =>
  new Response(body === undefined ? null : JSON.stringify(body), { status })

const pair = (turn: number) => ({ access_token: `a${turn}`, refresh_token: `r${turn}` })

/** A server that takes one access token, and renews with the matching refresh token once. */
function server() {
  const seen: string[] = []
  const state = { turn: 2, refuseRefresh: false, wait: Promise.resolve() }
  const send = (async (address: string, init: RequestInit) => {
    const token = (init.headers as Record<string, string>).Authorization
    seen.push(`${init.method} ${address} ${token ?? '-'}`)
    if (address === '/api/core/auth/tokens/refresh') {
      await state.wait
      return state.refuseRefresh ? answer(401, {}) : answer(200, pair(state.turn))
    }
    if (token !== `Bearer a${state.turn}`) return answer(401, { detail: 'Sign in required.' })
    return answer(200, { ok: true })
  }) as typeof fetch
  return { send, seen, state }
}

function signedIn(turn: number) {
  const storage = new FakeStorage()
  const store = createSessionStore(() => storage)
  store.set(pair(turn))
  return { storage, store }
}

test('a session is kept in the tab and read back', () => {
  const { storage, store } = signedIn(1)
  assert.deepEqual(createSessionStore(() => storage).get().tokens, pair(1))
  store.clear(true)
  assert.equal(storage.getItem(SESSION_KEY), null)
  assert.deepEqual(store.get(), { tokens: null, ended: true })
  storage.setItem(SESSION_KEY, 'not json')
  assert.equal(createSessionStore(() => storage).get().tokens, null)
})

test('requests that find the token old renew it once between them', async () => {
  const { send, seen } = server()
  const { store } = signedIn(1)
  const api = createApi(send, store)
  await Promise.all([api('health'), api('osInfo'), api('paths')])
  assert.equal(seen.filter((line) => line.includes('refresh')).length, 1)
  assert.deepEqual(store.get().tokens, pair(2))
})

test('a refused renewal ends the session', async () => {
  const { send, state } = server()
  state.refuseRefresh = true
  const { store } = signedIn(1)
  await assert.rejects(createApi(send, store)('health'), { status: 401 })
  assert.deepEqual(store.get(), { tokens: null, ended: true })
})

test('a renewal that comes back after signing out is dropped', async () => {
  const { send, state } = server()
  let release = () => {}
  state.wait = new Promise<void>((resolve) => (release = resolve))
  const { store } = signedIn(1)
  const call = createApi(send, store)('health')
  await new Promise((resolve) => setImmediate(resolve))
  store.clear()
  release()
  await assert.rejects(call, { status: 401 })
  assert.deepEqual(store.get(), { tokens: null, ended: false })
})

test('a server that cannot be reached does not end the session', async () => {
  const { store } = signedIn(1)
  const send = (async () => {
    throw new TypeError('failed to fetch')
  }) as typeof fetch
  await assert.rejects(createApi(send, store)('health'), { status: 0, message: "The server can't be reached." })
  assert.deepEqual(store.get().tokens, pair(1))
})

test('a refusal says what the server said', async () => {
  const { store } = signedIn(1)
  const replies = [
    answer(403, { detail: 'Only the server’s own account can see this.' }),
    answer(422, { detail: [{ loc: ['body', 'host'], msg: 'no address', type: 'x' }] }),
    new Response('<html>', { status: 502 }),
    answer(204),
  ]
  const api = createApi((async () => replies.shift() as Response) as typeof fetch, store)
  await assert.rejects(api('paths'), { message: 'Only the server’s own account can see this.' })
  await assert.rejects(api('paths'), { message: 'host: no address' })
  await assert.rejects(api('paths'), { message: 'The server answered 502.' })
  assert.equal(await api('paths'), undefined)
})
