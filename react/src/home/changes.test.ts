import assert from 'node:assert/strict'
import test from 'node:test'

import { enabling } from '../vendors/enabling.ts'
import { inTurn, latest, merged } from './changes.ts'
import type { Change } from './types.ts'

test('what is shown keeps what was asked before, and a brightness switches on', () => {
  assert.deepEqual(merged({}, { on: false }), { on: false })
  assert.deepEqual(merged({ on: false }, { brightness: 40 }), { on: true, brightness: 40 })
  assert.deepEqual(merged({ on: true, brightness: 40 }, { on: false }), {
    on: false,
    brightness: 40,
  })
})

test('what waits to be sent is the latest, and never off with a brightness', () => {
  assert.deepEqual(latest(undefined, { on: true }), { on: true })
  assert.deepEqual(latest({ brightness: 40 }, { brightness: 60 }), { brightness: 60 })
  assert.deepEqual(latest({ brightness: 40 }, { on: false }), { on: false })
  assert.deepEqual(latest({ on: false }, { brightness: 40 }), { brightness: 40 })
  assert.deepEqual(latest({ on: false }, { on: true }), { on: true })
  assert.deepEqual(latest({ brightness: 40 }, { on: true }), { brightness: 40, on: true })
})

/** A server that answers each change when the test says to. */
function held() {
  const got: Change[] = []
  const answers: { done: () => void; refuse: () => void }[] = []
  const ask = (change: Change) => {
    got.push(change)
    return new Promise<void>((done, reject) =>
      answers.push({ done, refuse: () => reject(new Error('no')) }),
    )
  }
  return { got, answers, ask }
}

const turn = () => new Promise((resolve) => setImmediate(resolve))

test('one change at a time goes to each thing, then the latest of what was asked', async () => {
  const send = inTurn()
  const { got, answers, ask } = held()
  const first = send('lamp', { brightness: 10 }, ask)
  const second = send('lamp', { brightness: 20 }, ask)
  const third = send('lamp', { brightness: 30 }, ask)
  // Another thing does not wait for it.
  const other = send('room', { on: true }, ask)
  assert.deepEqual(got, [{ brightness: 10 }, { on: true }])

  answers[0]!.done()
  await turn()
  assert.deepEqual(got.at(-1), { brightness: 30 })
  answers[2]!.done()
  answers[1]!.done()
  assert.deepEqual(await Promise.all([first, second, third, other]), [true, false, false, true])
  assert.equal(got.length, 3)

  // Nothing is left under way.
  const again = send('lamp', { on: false }, ask)
  assert.deepEqual(got.at(-1), { on: false })
  answers[3]!.done()
  assert.equal(await again, true)
})

test('a refused change drops what waited behind it', async () => {
  const send = inTurn()
  const { got, answers, ask } = held()
  const first = send('lamp', { on: true }, ask)
  await send('lamp', { on: false }, ask)
  answers[0]!.refuse()
  await assert.rejects(first, /no/)
  assert.equal(got.length, 1)
  void send('lamp', { brightness: 5 }, ask)
  assert.deepEqual(got.at(-1), { brightness: 5 })
})

test('what waits can be dropped, and what is on its way goes on', async () => {
  const send = inTurn()
  const { got, answers, ask } = held()
  const first = send('shade', { position: 60 }, ask)
  await send('shade', { position: 80 }, ask)
  send.drop('shade')
  send.drop('nothing under way')
  answers[0]!.done()
  assert.equal(await first, true)
  assert.deepEqual(got, [{ position: 60 }])
  // What is asked after the drop is sent as ever.
  const second = send('shade', { position: 10 }, ask)
  await send('shade', { position: 20 }, ask)
  send.drop('shade')
  await send('shade', { position: 30 }, ask)
  answers[1]!.done()
  await turn()
  answers[2]!.done()
  assert.equal(await second, true)
  assert.deepEqual(got.slice(1), [{ position: 10 }, { position: 30 }])
})

test('the command that switches a vendor on keeps the others, and names each once', () => {
  assert.equal(
    enabling('multitude', 'work', ['sectra', 'philips'], 'philips'),
    `multitude -p work config set vendors --json '{"enabled": ["sectra", "philips"]}'`,
  )
})
