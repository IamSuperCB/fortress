import assert from 'node:assert/strict'
import test from 'node:test'

import { enabling } from '../vendors/enabling.ts'
import { inTurn, latest, merged, type Target } from './changes.ts'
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

/** A thing of the one hub, which changes itself and what else is named. */
const on = (thing: string, ...also: string[]): Target => ({
  hub: 'hue',
  thing,
  reaches: [thing, ...also],
})

test('one change at a time goes to each thing, then the latest of what was asked', async () => {
  const send = inTurn()
  const { got, answers, ask } = held()
  const first = send(on('lamp'), { brightness: 10 }, ask)
  const second = send(on('lamp'), { brightness: 20 }, ask)
  const third = send(on('lamp'), { brightness: 30 }, ask)
  // Another thing does not wait for it.
  const other = send(on('room'), { on: true }, ask)
  assert.deepEqual(got, [{ brightness: 10 }, { on: true }])

  answers[0]!.done()
  await turn()
  assert.deepEqual(got.at(-1), { brightness: 30 })
  // Who asked while one was under way waits for what was sent after it, too.
  let through = 0
  for (const each of [first, second, third]) void each.then(() => (through += 1))
  await turn()
  assert.equal(through, 0)
  answers[2]!.done()
  answers[1]!.done()
  await Promise.all([first, second, third, other])
  assert.equal(through, 3)
  assert.equal(got.length, 3)

  // Nothing is left under way.
  const again = send(on('lamp'), { on: false }, ask)
  assert.deepEqual(got.at(-1), { on: false })
  answers[3]!.done()
  await again
})

test('a refused change drops what waited behind it', async () => {
  const send = inTurn()
  const { got, answers, ask } = held()
  const first = send(on('lamp'), { on: true }, ask)
  const second = send(on('lamp'), { on: false }, ask)
  const refused = [assert.rejects(first, /no/), assert.rejects(second, /no/)]
  answers[0]!.refuse()
  await Promise.all(refused)
  assert.equal(got.length, 1)
  void send(on('lamp'), { brightness: 5 }, ask)
  assert.deepEqual(got.at(-1), { brightness: 5 })
})

test('what waits can be dropped, and what is on its way goes on', async () => {
  const send = inTurn()
  const { got, answers, ask } = held()
  const first = send(on('shade'), { position: 60 }, ask)
  void send(on('shade'), { position: 80 }, ask)
  send.drop(on('shade'))
  send.drop(on('nothing under way'))
  answers[0]!.done()
  await first
  assert.deepEqual(got, [{ position: 60 }])
  // What is asked after the drop is sent as ever.
  const second = send(on('shade'), { position: 10 }, ask)
  void send(on('shade'), { position: 20 }, ask)
  send.drop(on('shade'))
  void send(on('shade'), { position: 30 }, ask)
  answers[1]!.done()
  await turn()
  answers[2]!.done()
  await second
  assert.deepEqual(got.slice(1), [{ position: 10 }, { position: 30 }])
})

test('forgetting drops all that waits, and what is asked next waits for nothing', async () => {
  const send = inTurn()
  const { got, answers, ask } = held()
  const lamp = send(on('lamp'), { brightness: 10 }, ask)
  void send(on('lamp'), { brightness: 20 }, ask)
  void send(on('shade'), { position: 30 }, ask)
  void send(on('shade'), { position: 40 }, ask)
  send.forget()
  const next = send(on('lamp'), { brightness: 50 }, ask)
  assert.deepEqual(got, [{ brightness: 10 }, { position: 30 }, { brightness: 50 }])
  // The one from before ends without taking the place of the one after.
  answers[0]!.done()
  await lamp
  void send(on('lamp'), { brightness: 60 }, ask)
  assert.equal(got.length, 3)
  answers[2]!.done()
  await turn()
  assert.deepEqual(got.at(-1), { brightness: 60 })
  answers[3]!.done()
  answers[1]!.done()
  await next
})

test('what reaches the same things goes one at a time, in the order asked', async () => {
  const send = inTurn()
  const { got, answers, ask } = held()
  const room = on('rooms/1', 'lights/a', 'lights/b')
  const all = [
    send(room, { brightness: 30 }, ask),
    send(on('lights/a'), { on: false }, ask),
    // A light of another room does not wait.
    send(on('lights/c'), { on: true }, ask),
    send(room, { brightness: 80 }, ask),
    // Not taken into what waits for the light: the room was asked for in between.
    send(on('lights/a'), { on: true }, ask),
  ]
  assert.deepEqual(got, [{ brightness: 30 }, { on: true }])
  for (const answered of [0, 2, 3, 4]) {
    answers[answered]!.done()
    await turn()
  }
  answers[1]!.done()
  await Promise.all(all)
  assert.deepEqual(got.slice(2), [{ on: false }, { brightness: 80 }, { on: true }])
})

test('what reaches the whole hub waits for all of it, and holds up no other hub', async () => {
  const send = inTurn()
  const { got, answers, ask } = held()
  void send(on('lights/a'), { brightness: 10 }, ask)
  void send({ hub: 'hue', thing: 'scenes/s', reaches: null }, {}, ask)
  void send(on('fans/f'), { speed: 'low' }, ask)
  void send({ ...on('lights/a'), hub: 'caseta' }, { brightness: 20 }, ask)
  assert.deepEqual(got, [{ brightness: 10 }, { brightness: 20 }])
  answers[0]!.done()
  await turn()
  assert.deepEqual(got.at(-1), {})
  answers[2]!.done()
  await turn()
  assert.deepEqual(got.at(-1), { speed: 'low' })
})

test('what is dropped or forgotten is over, and lets what waited behind it go', async () => {
  const send = inTurn()
  const { got, answers, ask } = held()
  const room = on('rooms/1', 'lights/a', 'lights/b')
  void send(on('lights/a'), { brightness: 10 }, ask)
  const dropped = send(room, { brightness: 20 }, ask)
  void send(on('lights/b'), { brightness: 30 }, ask)
  assert.equal(got.length, 1)
  send.drop(room)
  await dropped
  assert.deepEqual(got.at(-1), { brightness: 30 })

  const forgotten = send(room, { brightness: 40 }, ask)
  send.forget()
  await forgotten
  answers[0]!.done()
  answers[1]!.done()
  await turn()
  assert.equal(got.length, 2)
})

test('the command that switches a vendor on keeps the others, and names each once', () => {
  assert.equal(
    enabling('multitude', 'work', ['sectra', 'philips'], 'philips'),
    `multitude -p work config set vendors --json '{"enabled": ["sectra", "philips"]}'`,
  )
})
