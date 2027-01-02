/** Home Automation, Philips Hue and Lutron Caséta in the app, against a made-up server. */
import assert from 'node:assert/strict'
import test from 'node:test'

import { fill, opened } from '../served.ts'
import { window } from '../dom.ts'
import type { Change, Hub } from './types.ts'

const OVERVIEW = '#/core/home?profile=default'
const HUE_ROOMS = '#/core/home/hue?profile=default'
const BASE = '/api/profiles/default/home'
/** Where the Hue bridge of the profile is asked. */
const HUE = `${BASE}/philips`
const CASETA_ROOMS = '#/core/home/caseta?profile=default'
const CASETA = `${BASE}/lutron`

const house = (): Hub => ({
  vendor: 'philips',
  name: 'Philips Hue',
  problem: null,
  rooms: [
    {
      id: 'r1',
      name: 'Kitchen',
      on: true,
      brightness: 80,
      lights: [
        { id: 'l1', name: 'Ceiling', on: true, brightness: 80 },
        { id: 'l2', name: 'Counter', on: false, brightness: null },
      ],
      scenes: [{ id: 's1', name: 'Relax' }],
      fans: [],
      shades: [],
    },
  ],
  other_lights: [{ id: 'l3', name: 'Desk', on: false, brightness: 40 }],
  scenes: [],
  other_fans: [],
  other_shades: [],
  zones: [],
})

/** The house with zones: one across the kitchen and the desk, one of the desk alone, and one with
 * no light. */
const zoned = (): Hub => ({
  ...house(),
  zones: [
    {
      id: 'z1',
      name: 'Downstairs',
      on: true,
      brightness: 60,
      lights: [
        { id: 'l1', name: 'Ceiling', on: true, brightness: 80 },
        { id: 'l3', name: 'Desk', on: false, brightness: 40 },
      ],
      scenes: [{ id: 's9', name: 'Evening' }],
    },
    {
      id: 'z2',
      name: 'Nook',
      on: false,
      brightness: 40,
      lights: [{ id: 'l3', name: 'Desk', on: false, brightness: 40 }],
      scenes: [{ id: 's8', name: 'Night' }],
    },
    { id: 'z3', name: 'Spare', on: false, brightness: null, lights: [], scenes: [] },
  ],
})

/** What the Caséta hub has: its scenes are the whole home's. */
const flat = (): Hub => ({
  vendor: 'lutron',
  name: 'Lutron Caséta',
  problem: null,
  rooms: [
    {
      id: '2',
      name: 'Study',
      on: false,
      brightness: 0,
      lights: [{ id: '5', name: 'Lamp', on: false, brightness: 0 }],
      scenes: [],
      fans: [],
      shades: [],
    },
  ],
  other_lights: [],
  scenes: [
    { id: '1', name: 'Arriving' },
    { id: '4', name: 'Leaving' },
  ],
  other_fans: [],
  other_shades: [],
  zones: [],
})

/** A Caséta home of fans and shades, in a room that has no light and in none. */
const windows = (): Hub => ({
  vendor: 'lutron',
  name: 'Lutron Caséta',
  problem: null,
  rooms: [
    {
      id: '3',
      name: 'Bedroom',
      on: false,
      brightness: null,
      lights: [],
      scenes: [],
      fans: [{ id: '7', name: 'Ceiling fan', speed: 'medium' }],
      shades: [{ id: '8', name: 'Blind', position: 30 }],
    },
  ],
  other_lights: [],
  scenes: [],
  other_fans: [{ id: '9', name: 'Attic fan', speed: null }],
  other_shades: [{ id: '10', name: 'Skylight', position: null }],
  zones: [],
})

/** A hub that does what it is asked, when the test lets it. */
function bridge(has = house()) {
  const state = { house: has, refusal: '', held: null as Promise<void> | null }
  let release = () => {}
  const home = async (method: string, part: string, body: Change | undefined) => {
    if (method === 'GET') return Response.json(state.house)
    await state.held
    if (state.refusal) return Response.json({ detail: state.refusal }, { status: 502 })
    const [, , kind, id, action] = part.split('/')
    const hub = state.house
    const things = [
      ...hub.rooms,
      ...hub.zones,
      ...hub.other_lights,
      ...hub.other_fans,
      ...hub.other_shades,
      ...hub.rooms.flatMap((each) => [...each.lights, ...each.fans, ...each.shades]),
      ...hub.zones.flatMap((each) => each.lights),
    ]
    // A light in a zone is told of twice, and is one light.
    for (const thing of things.filter((each) => each.id === id)) {
      // A shade that is stopped is found where it got to.
      if (action === 'stop') Object.assign(thing, { position: 52 })
      else if (kind !== 'scenes') {
        Object.assign(thing, body, body?.brightness !== undefined && { on: true })
      }
    }
    return new Response(null, { status: 204 })
  }
  return {
    state,
    home,
    hold() {
      state.held = new Promise<void>((resolve) => (release = resolve))
    },
    release() {
      state.held = null
      release()
    },
  }
}

type Page = Awaited<ReturnType<typeof opened>>

const lamp = (page: Page, name: string) =>
  page.all<HTMLButtonElement>(`main [role=switch][aria-label="${name}"]`)[0]!
const slider = (page: Page, name: string) =>
  page.all<HTMLInputElement>(`main input[aria-label="Brightness of ${name}"]`)[0]!
const isOn = (page: Page, name: string) => lamp(page, name).getAttribute('aria-checked') === 'true'

/** Let the slider go at a value, as a person does after dragging it there. */
function letGo(field: HTMLInputElement, value: number) {
  fill(field, String(value))
  field.dispatchEvent(new window.Event('change', { bubbles: true }))
}

/** A page of a profile with Hue on, once the bridge has been heard from. */
async function at(context: Parameters<typeof opened>[0], made = bridge(), address = HUE_ROOMS) {
  const page = await opened(context, address, { on: [], hue: ['default'], home: made.home })
  await page.until(() => page.texts('main [role=switch]').length > 0)
  return { page, made, asked: () => page.sent.filter((each) => each.path === HUE).length }
}

test('the rooms of a profile are shown with their lights and scenes', async (context) => {
  const { page } = await at(context)
  assert.equal(page.heading(), 'Philips Hue rooms of default')
  assert.equal(document.title, 'Home Automation Philips Hue rooms · iamsupercb')
  assert.deepEqual(page.texts('main h3'), ['Philips Hue'])
  assert.equal(
    page.all('main h3 a')[0]!.getAttribute('href'),
    '#/vendors/philips?profile=default',
  )
  assert.deepEqual(page.texts('main h4'), ['Kitchen', 'In no room'])
  assert.deepEqual(
    ['Kitchen', 'Ceiling', 'Counter', 'Desk'].map((name) => isOn(page, name)),
    [true, true, false, false],
  )
  assert.deepEqual(
    page.all<HTMLInputElement>('main input[type=range]').map((field) => field.value),
    ['80', '80', '40'],
  )
  // A light that can't be dimmed has no slider.
  assert.ok(!slider(page, 'Counter'))
  assert.deepEqual(page.texts('main [role=group] button'), ['Relax'])
  assert.deepEqual(page.alerts(), [])
})

test('a switch, a slider and a scene each ask for just that', async (context) => {
  const { page, asked } = await at(context)
  lamp(page, 'Kitchen').click()
  await page.until(() => page.changes().length === 1 && asked() === 2)
  assert.deepEqual(page.changes().at(-1), {
    method: 'PUT',
    path: `${HUE}/rooms/r1`,
    query: '',
    body: { on: false },
  })

  // Dragging asks nothing; letting go asks once.
  fill(slider(page, 'Desk'), '55')
  fill(slider(page, 'Desk'), '70')
  await page.pause()
  assert.equal(page.changes().length, 1)
  letGo(slider(page, 'Desk'), 70)
  await page.until(() => page.changes().length === 2 && asked() === 3)
  assert.deepEqual(
    [page.changes().at(-1)!.path, page.changes().at(-1)!.body],
    [`${HUE}/lights/l3`, { brightness: 70 }],
  )
  assert.ok(isOn(page, 'Desk'), 'a brightness switches on')
  assert.equal(slider(page, 'Desk').value, '70')

  await page.press('Relax')
  await page.until(() => page.changes().length === 3 && asked() === 4)
  assert.deepEqual(
    [page.changes().at(-1)!.method, page.changes().at(-1)!.path],
    ['POST', `${HUE}/scenes/s1/recall`],
  )
})

test('what was asked stays shown until the hub has told of it', async (context) => {
  context.mock.timers.enable({ apis: ['setInterval'] })
  const { page, made, asked } = await at(context)
  made.hold()
  lamp(page, 'Ceiling').click()
  await page.until(() => !isOn(page, 'Ceiling'))

  // The hub has not done it yet, and says so: that is not shown.
  context.mock.timers.tick(5000)
  await page.until(() => asked() === 2)
  await page.pause()
  assert.ok(!isOn(page, 'Ceiling'))

  made.release()
  await page.until(() => asked() === 3)
  await page.pause()
  assert.ok(!isOn(page, 'Ceiling'))

  // Switched back elsewhere: what the hub says counts again.
  made.state.house.rooms[0]!.lights[0]!.on = true
  context.mock.timers.tick(5000)
  await page.until(() => isOn(page, 'Ceiling'))
})

test('changes to one thing are sent one after another, the latest last', async (context) => {
  const { page, made } = await at(context)
  made.hold()
  letGo(slider(page, 'Ceiling'), 30)
  letGo(slider(page, 'Ceiling'), 31)
  letGo(slider(page, 'Ceiling'), 32)
  await page.pause()
  assert.deepEqual(
    page.changes().map((each) => each.body),
    [{ brightness: 30 }],
  )
  assert.equal(slider(page, 'Ceiling').value, '32')

  made.release()
  await page.until(() => page.changes().length === 2)
  await page.pause()
  assert.deepEqual(page.changes().at(-1)!.body, { brightness: 32 })
  assert.equal(page.changes().length, 2)
  assert.equal(slider(page, 'Ceiling').value, '32')
})

/** Go to the overview, which has no light's own slider, and back to the rooms. */
async function leaveAndReturn(page: Page, to: string, shown: () => boolean) {
  window.location.hash = OVERVIEW
  await page.until(() => !shown())
  window.location.hash = to
  await page.until(shown)
}

test('a page left and come back to does not get ahead of what it asked', async (context) => {
  const { page, made } = await at(context)
  made.hold()
  letGo(slider(page, 'Ceiling'), 30)
  letGo(slider(page, 'Ceiling'), 31)
  await page.pause()
  await leaveAndReturn(page, HUE_ROOMS, () => Boolean(slider(page, 'Ceiling')))

  letGo(slider(page, 'Ceiling'), 32)
  await page.pause()
  assert.deepEqual(
    page.changes().map((each) => each.body),
    [{ brightness: 30 }],
  )
  made.release()
  await page.until(() => page.changes().length === 2)
  await page.pause()
  assert.deepEqual(page.changes().at(-1)!.body, { brightness: 32 })
  assert.equal(page.changes().length, 2)
  // What was asked is let go of once it is through: the hub's word counts again.
  made.state.house.rooms[0]!.lights[0]!.brightness = 55
  await leaveAndReturn(page, HUE_ROOMS, () => Boolean(slider(page, 'Ceiling')))
  await page.until(() => slider(page, 'Ceiling').value === '55')
})

test('what waits to be sent is not sent after signing out', async (context) => {
  const { page, made } = await at(context)
  made.hold()
  letGo(slider(page, 'Ceiling'), 30)
  letGo(slider(page, 'Ceiling'), 31)
  await page.pause()
  page
    .all<HTMLButtonElement>('button')
    .find((each) => each.textContent === 'Sign out')!
    .click()
  await page.pause()
  made.release()
  await page.pause()
  await page.pause()
  assert.equal(page.changes().filter((each) => each.path.startsWith(BASE)).length, 1)
})

test('a change that is refused says why in its room, and is taken back', async (context) => {
  const { page, made } = await at(context)
  made.state.refusal = 'the Hue bridge can’t be reached'
  lamp(page, 'Kitchen').click()
  letGo(slider(page, 'Desk'), 90)
  await page.until(() => page.alerts().length === 2)
  assert.deepEqual(page.alerts(), [made.state.refusal, made.state.refusal])
  assert.equal(page.all('main .card [role=alert]').length, 2)
  assert.ok(isOn(page, 'Kitchen'))
  assert.ok(!isOn(page, 'Desk'))
  assert.equal(slider(page, 'Desk').value, '40')

  made.state.refusal = ''
  lamp(page, 'Kitchen').click()
  await page.until(() => page.alerts().length === 1)
  assert.ok(!isOn(page, 'Kitchen'))
})

test('a slider under a finger is not moved by what the hub says', async (context) => {
  context.mock.timers.enable({ apis: ['setInterval'] })
  const { page, made, asked } = await at(context)
  const field = slider(page, 'Desk')
  field.dispatchEvent(new window.Event('pointerdown', { bubbles: true }))
  fill(field, '66')
  made.state.house.other_lights[0]!.brightness = 10
  context.mock.timers.tick(5000)
  await page.until(() => asked() === 2)
  await page.pause()
  assert.equal(slider(page, 'Desk').value, '66')

  field.dispatchEvent(new window.Event('pointerup', { bubbles: true }))
  made.state.house.other_lights[0]!.brightness = 20
  context.mock.timers.tick(5000)
  await page.until(() => slider(page, 'Desk').value === '20')
})

test('the hubs are asked again every 5 seconds while the page is seen, one at a time', async (context) => {
  context.mock.timers.enable({ apis: ['setInterval'] })
  const made = bridge()
  let release = () => {}
  let slow: Promise<void> | null = null
  const home = async (method: string, part: string, body: Change | undefined) => {
    await slow
    return made.home(method, part, body)
  }
  const { page, asked } = await at(context, { ...made, home })
  assert.equal(asked(), 1)
  context.mock.timers.tick(4999)
  await page.pause()
  assert.equal(asked(), 1)
  context.mock.timers.tick(1)
  await page.until(() => asked() === 2)
  await page.pause()

  // A hub slow to answer is waited for, not asked over and over and never heard.
  slow = new Promise<void>((resolve) => (release = resolve))
  context.mock.timers.tick(5000)
  await page.until(() => asked() === 3)
  context.mock.timers.tick(5000)
  context.mock.timers.tick(5000)
  await page.pause()
  assert.equal(asked(), 3)
  made.state.house.rooms[0]!.name = 'Galley'
  slow = null
  release()
  await page.until(() => page.texts('main h4')[0] === 'Galley')

  Object.defineProperty(document, 'visibilityState', { configurable: true, value: 'hidden' })
  context.after(() => Reflect.deleteProperty(document, 'visibilityState'))
  context.mock.timers.tick(20_000)
  await page.pause()
  assert.equal(asked(), 3)
})

test('a hub that can’t be asked says why', async (context) => {
  const made = bridge()
  Object.assign(made.state.house, {
    problem: 'no Hue bridge is paired',
    rooms: [],
    other_lights: [],
  })
  for (const address of [HUE_ROOMS, OVERVIEW]) {
    const page = await opened(context, address, { on: [], hue: ['default'], home: made.home })
    await page.until(() => page.texts('main [role=status]').length === 1)
    assert.equal(page.texts('main [role=status]')[0], 'no Hue bridge is paired')
    assert.ok(!page.texts('main').join().includes('no rooms or lights'))
  }
})

test('the overview has every room with a switch, and no more', async (context) => {
  const { page, asked } = await at(context, bridge(), OVERVIEW)
  assert.equal(page.heading(), 'Home Automation of default')
  assert.equal(document.title, 'Home Automation · iamsupercb')
  assert.deepEqual(page.texts('main h3'), ['Philips Hue rooms'])
  assert.deepEqual(page.texts('main [role=switch]'), ['On'])
  assert.ok(isOn(page, 'Kitchen'))
  assert.equal(page.all('main input, main [role=group]').length, 0)
  assert.ok(!page.texts('main').join().includes('Ceiling'))
  // The lights in no room are counted, and both they and the heading lead to the rest.
  assert.deepEqual(page.texts('main a'), ['Philips Hue rooms', '1 light in no room'])
  assert.deepEqual(
    page.all('main a').map((link) => link.getAttribute('href')),
    [HUE_ROOMS, HUE_ROOMS],
  )
  assert.equal(asked(), 1)
  assert.ok(!page.sent.some((each) => each.path === BASE))
})

test('a switch on the overview switches that room, and says why when it can’t', async (context) => {
  const { page, made, asked } = await at(context, bridge(), OVERVIEW)
  lamp(page, 'Kitchen').click()
  await page.until(() => page.changes().length === 1 && asked() === 2)
  assert.deepEqual(page.changes().at(-1), {
    method: 'PUT',
    path: `${HUE}/rooms/r1`,
    query: '',
    body: { on: false },
  })
  assert.ok(!isOn(page, 'Kitchen'))

  made.state.refusal = 'the Hue bridge can’t be reached'
  lamp(page, 'Kitchen').click()
  await page.until(() => page.alerts().length === 1)
  assert.deepEqual(page.alerts(), ['Kitchen: the Hue bridge can’t be reached'])
  assert.ok(!isOn(page, 'Kitchen'))
})

test('with no home system on, the overview points at the page of each', async (context) => {
  const page = await opened(context, OVERVIEW)
  await page.until(() => page.texts('main [role=status]').length === 1)
  assert.match(page.texts('main [role=status]')[0]!, /has no home system switched on/)
  assert.deepEqual(
    page.all('main a').map((link) => [link.textContent, link.getAttribute('href')]),
    [
      ['Philips Hue rooms', HUE_ROOMS],
      ['Lutron Caséta rooms', '#/core/home/caseta?profile=default'],
    ],
  )
  assert.ok(!page.sent.some((each) => each.path.startsWith(BASE)))
})

test('each home system is listed under Home Automation, with a page of its own', async (context) => {
  const page = await opened(context, OVERVIEW)
  const link = (name: string) => page.all('nav a').find((found) => found.textContent === name)!
  // The links name the profile once the profiles are here.
  await page.until(() => link('Philips Hue rooms')?.getAttribute('href') === HUE_ROOMS)

  // Off for this profile: its page gives the commands, keeping what else is on.
  window.location.hash = HUE_ROOMS
  await page.until(() => page.all('main pre').length === 1)
  assert.equal(page.heading(), 'Philips Hue rooms of default')
  assert.equal(
    page.texts('main pre')[0],
    'solitude -p default vendors philips hue pair --host <bridge IP>\n' +
      `solitude -p default config set vendors --json '{"enabled": ["sectra", "philips"]}'`,
  )
  assert.equal(link('Philips Hue rooms').getAttribute('aria-current'), 'page')

  window.location.hash = link('Lutron Caséta rooms').getAttribute('href')!
  await page.until(() => page.heading() === 'Lutron Caséta rooms of default')
  assert.equal(
    page.texts('main pre')[0],
    'solitude -p default vendors lutron caseta pair --host <hub IP>\n' +
      `solitude -p default config set vendors --json '{"enabled": ["sectra", "lutron"]}'`,
  )
  assert.ok(!page.sent.some((each) => each.path.startsWith(BASE)))
})

test('Philips Hue has a page of its own under Vendors, for a profile that has it on', async (context) => {
  const page = await opened(context, '#/core/health', { on: ['research'], hue: ['default'] })
  await page.until(() => page.texts('nav h2').includes('Vendors'))
  const link = page.all('nav a').find((found) => found.textContent === 'Philips Hue')!
  assert.equal(link.getAttribute('href'), '#/vendors/philips?profile=default')

  window.location.hash = link.getAttribute('href')!
  await page.until(() => page.texts('main [role=status]').length === 1)
  assert.equal(page.heading(), 'Philips Hue of default')
  assert.match(page.texts('main [role=status]')[0]!, /Reachable: the Hue bridge answered/)
  await page.until(() => page.rows().length === 2)
  assert.ok(page.texts('main').join().includes('not a Philips or Signify product'))
  assert.equal(page.all(`main a[href="${HUE_ROOMS}"]`).length, 1)

  // The other profile has Sectra only: the command to add Hue keeps it.
  fill(page.all('nav select')[0]!, 'research')
  await page.until(() => page.texts('main').join().includes('has not switched Philips Hue on'))
  assert.equal(
    page.texts('main code')[0],
    `solitude -p research config set vendors --json '{"enabled": ["sectra", "philips"]}'`,
  )
  assert.ok(!page.sent.some((each) => each.path.includes('research/vendors/philips')))

  // And the other way about, on Sectra's page.
  window.location.hash = '#/vendors/sectra?profile=default'
  await page.until(() => page.texts('main').join().includes('has not switched Sectra on'))
  assert.equal(
    page.texts('main code')[0],
    `solitude -p default config set vendors --json '{"enabled": ["philips", "sectra"]}'`,
  )
})

test('a Caséta home has the scenes of the whole home above its rooms', async (context) => {
  const made = bridge(flat())
  const server = { on: [], caseta: ['default'], home: made.home }
  const page = await opened(context, CASETA_ROOMS, server)
  await page.until(() => page.texts('main [role=switch]').length > 0)
  assert.equal(page.heading(), 'Lutron Caséta rooms of default')
  assert.equal(document.title, 'Home Automation Lutron Caséta rooms · iamsupercb')
  assert.equal(page.all('main h3 a')[0]!.getAttribute('href'), '#/vendors/lutron?profile=default')
  assert.deepEqual(page.texts('main h4'), ['Scenes', 'Study'])
  assert.deepEqual(page.texts('main [role=group] button'), ['Arriving', 'Leaving'])

  await page.press('Leaving')
  await page.until(() => page.changes().length === 1)
  assert.deepEqual(
    [page.changes()[0]!.method, page.changes()[0]!.path],
    ['POST', `${CASETA}/scenes/4/recall`],
  )

  // A refusal is said under the scenes, not in a room.
  made.state.refusal = 'the Caséta hub can’t be reached'
  await page.press('Arriving')
  await page.until(() => page.alerts().length === 1)
  assert.deepEqual(page.alerts(), [made.state.refusal])
  assert.equal(page.all('main [role=group] ~ [role=alert]').length, 1)
})

test('the overview has the rooms of both systems, and switches each through its own', async (context) => {
  const hue = bridge()
  const caseta = bridge(flat())
  const home = (method: string, part: string, body: Change | undefined) =>
    (part.startsWith('/lutron') ? caseta : hue).home(method, part, body)
  const server = { on: [], hue: ['default'], caseta: ['default'], home }
  const page = await opened(context, OVERVIEW, server)
  await page.until(() => page.texts('main [role=switch]').length === 2)
  assert.deepEqual(page.texts('main h3'), ['Philips Hue rooms', 'Lutron Caséta rooms'])
  assert.ok(!page.texts('main').join().includes('Arriving'))

  lamp(page, 'Study').click()
  await page.until(() => page.changes().length === 1)
  assert.deepEqual(
    [page.changes()[0]!.path, page.changes()[0]!.body],
    [`${CASETA}/rooms/2`, { on: true }],
  )
})

test('Lutron Caséta has a page of its own under Vendors, for a profile that has it on', async (context) => {
  const page = await opened(context, '#/core/health', { on: [], caseta: ['default'] })
  await page.until(() => page.texts('nav h2').includes('Vendors'))
  const link = page.all('nav a').find((found) => found.textContent === 'Lutron Caséta')!
  assert.equal(link.getAttribute('href'), '#/vendors/lutron?profile=default')

  window.location.hash = link.getAttribute('href')!
  await page.until(() => page.texts('main [role=status]').length === 1)
  assert.equal(page.heading(), 'Lutron Caséta of default')
  assert.match(page.texts('main [role=status]')[0]!, /Reachable: the Caséta hub answered/)
  await page.until(() => page.rows().length === 2)
  assert.ok(page.texts('main').join().includes('not a Lutron product'))
  assert.equal(page.all(`main a[href="${CASETA_ROOMS}"]`).length, 1)

  fill(page.all('nav select')[0]!, 'research')
  await page.until(() => page.texts('main').join().includes('has not switched Lutron Caséta on'))
  assert.ok(!page.sent.some((each) => each.path.includes('research/vendors/lutron')))
})

const speed = (page: Page, name: string) =>
  page.all<HTMLSelectElement>(`main select[aria-label="Speed of ${name}"]`)[0]!
const position = (page: Page, name: string) =>
  page.all<HTMLInputElement>(`main input[aria-label="Position of ${name}"]`)[0]!
const shadeButton = (page: Page, shade: string, name: string) =>
  page.button(name, `main [role=group][aria-label="${shade}"]`)!
/** What was asked to change, short. */
const asked = (page: Page) =>
  page.changes().map((each) => [each.method, each.path.slice(CASETA.length), each.body])

/** The Caséta rooms page of a home with fans and shades. */
async function shading(context: Parameters<typeof opened>[0]) {
  const made = bridge(windows())
  const server = { on: [], caseta: ['default'], home: made.home }
  const page = await opened(context, CASETA_ROOMS, server)
  await page.until(() => page.texts('main h4').length > 0)
  return { page, made }
}

test('fans and shades are listed, and a room with no light has no switch', async (context) => {
  const { page } = await shading(context)
  assert.deepEqual(page.texts('main h4'), ['Bedroom', 'In no room'])
  assert.equal(page.all('main [role=switch]').length, 0)
  assert.equal(speed(page, 'Ceiling fan').value, 'medium')
  assert.equal(position(page, 'Blind').value, '30')
  // What the hub did not tell: said of a fan, and a shade has no slider, only its buttons.
  assert.equal(speed(page, 'Attic fan').value, '')
  assert.ok(speed(page, 'Attic fan').textContent!.startsWith('Speed not told'))
  assert.ok(!position(page, 'Skylight'))
  assert.equal(page.all('main [role=group][aria-label="Skylight"] button').length, 3)
})

test('a fan’s speed, and a shade’s buttons and slider, each ask for just that', async (context) => {
  const { page } = await shading(context)
  const after = (count: number) => page.until(() => page.changes().length === count)
  fill(speed(page, 'Ceiling fan'), 'high')
  await after(1)
  shadeButton(page, 'Blind', 'Open').click()
  await after(2)
  letGo(position(page, 'Blind'), 40)
  await after(3)
  shadeButton(page, 'Blind', 'Close').click()
  await after(4)
  shadeButton(page, 'Blind', 'Stop').click()
  await after(5)
  assert.deepEqual(asked(page), [
    ['PUT', '/fans/7', { speed: 'high' }],
    ['PUT', '/shades/8', { position: 100 }],
    ['PUT', '/shades/8', { position: 40 }],
    ['PUT', '/shades/8', { position: 0 }],
    ['POST', '/shades/8/stop', undefined],
  ])
  await page.until(() => position(page, 'Blind').value === '52')
  assert.equal(speed(page, 'Ceiling fan').value, 'high')
})

test('Stop is sent at once, and a position still waiting is not sent', async (context) => {
  const { page, made } = await shading(context)
  made.hold()
  letGo(position(page, 'Blind'), 60)
  await page.pause()
  letGo(position(page, 'Blind'), 80)
  await page.pause()
  assert.equal(page.changes().length, 1)
  assert.equal(position(page, 'Blind').value, '80')

  shadeButton(page, 'Blind', 'Stop').click()
  await page.until(() => page.changes().length === 2)
  made.release()
  await page.until(() => position(page, 'Blind').value === '52')
  await page.pause()
  assert.deepEqual(asked(page), [
    ['PUT', '/shades/8', { position: 60 }],
    ['POST', '/shades/8/stop', undefined],
  ])
  assert.equal(position(page, 'Blind').value, '52')
  assert.deepEqual(page.alerts(), [])
})

test('Stop after coming back drops a position that still waits', async (context) => {
  const { page, made } = await shading(context)
  made.hold()
  letGo(position(page, 'Blind'), 60)
  await page.pause()
  letGo(position(page, 'Blind'), 80)
  await page.pause()
  await leaveAndReturn(page, CASETA_ROOMS, () => Boolean(position(page, 'Blind')))

  shadeButton(page, 'Blind', 'Stop').click()
  await page.until(() => page.changes().length === 2)
  made.release()
  await page.pause()
  await page.pause()
  assert.deepEqual(asked(page), [
    ['PUT', '/shades/8', { position: 60 }],
    ['POST', '/shades/8/stop', undefined],
  ])
})

test('a fan or a shade that is refused says why in its room, and is taken back', async (context) => {
  const { page, made } = await shading(context)
  made.state.refusal = 'the Caséta hub can’t be reached'
  fill(speed(page, 'Ceiling fan'), 'low')
  await page.until(() => page.alerts().length === 1)
  assert.equal(speed(page, 'Ceiling fan').value, 'medium')
  shadeButton(page, 'Blind', 'Stop').click()
  await page.until(() => page.changes().length === 2)
  await page.pause()
  assert.deepEqual(page.alerts(), [made.state.refusal])
  assert.equal(page.all('main .card [role=alert]').length, 1)
})

test('the overview lists a room with no light without a switch', async (context) => {
  const server = { on: [], caseta: ['default'], home: bridge(windows()).home }
  const page = await opened(context, OVERVIEW, server)
  await page.until(() => page.texts('main li').length > 0)
  assert.deepEqual(page.texts('main li'), ['Bedroom'])
  assert.equal(page.all('main [role=switch], main select, main input').length, 0)
  assert.deepEqual(page.texts('main a'), ['Lutron Caséta rooms', '2 devices in no room'])
})

test('a room and its lights are switched in the order asked', async (context) => {
  const { page, made } = await at(context)
  made.hold()
  letGo(slider(page, 'Kitchen'), 30)
  await page.pause()
  letGo(slider(page, 'Kitchen'), 31)
  await page.pause()
  lamp(page, 'Ceiling').click()
  await page.pause()
  made.release()
  await page.until(() => page.changes().length === 3)
  assert.deepEqual(
    page.changes().map((each) => [each.path.slice(HUE.length), each.body]),
    [
      ['/rooms/r1', { brightness: 30 }],
      ['/rooms/r1', { brightness: 31 }],
      ['/lights/l1', { on: false }],
    ],
  )
})

test('a scene is recalled after what was asked of its lights before it', async (context) => {
  const { page, made } = await at(context)
  made.hold()
  letGo(slider(page, 'Ceiling'), 30)
  await page.pause()
  letGo(slider(page, 'Ceiling'), 31)
  await page.pause()
  await page.press('Relax')
  await page.pause()
  made.release()
  await page.until(() => page.changes().length === 3)
  assert.deepEqual(
    page.changes().map((each) => each.path.slice(HUE.length)),
    ['/lights/l1', '/lights/l1', '/scenes/s1/recall'],
  )
})

test('a slider let go shows what the hub said meanwhile, unless it was moved', async (context) => {
  context.mock.timers.enable({ apis: ['setInterval'] })
  const { page, made, asked } = await at(context)
  const field = slider(page, 'Desk')
  const pointer = (type: string) => field.dispatchEvent(new window.Event(type, { bubbles: true }))
  /** The hub says this while the slider is held. */
  async function told(brightness: number) {
    pointer('pointerdown')
    made.state.house.other_lights[0]!.brightness = brightness
    const before = asked()
    context.mock.timers.tick(5000)
    await page.until(() => asked() === before + 1)
    await page.pause()
  }

  await told(10)
  assert.equal(field.value, '40')
  pointer('pointerup')
  await page.until(() => field.value === '10' && field.parentElement!.textContent!.includes('10%'))

  // Moved, it is asked for, also where the page's `change` comes after the pointer is up.
  await told(20)
  fill(field, '66')
  pointer('pointerup')
  assert.equal(field.value, '66')
  field.dispatchEvent(new window.Event('change', { bubbles: true }))
  await page.until(() => page.changes().length === 1)
  assert.deepEqual(page.changes()[0]!.body, { brightness: 66 })
})

/** The card with a heading, and what is in it. */
function card(page: Page, title: string) {
  const found = page
    .all<HTMLElement>('main .card')
    .find((each) => each.querySelector('h4')?.textContent === title)!
  const one = <T extends Element>(selector: string) => found.querySelector<T>(selector)!
  return {
    lamp: (name: string) => one<HTMLButtonElement>(`[role=switch][aria-label="${name}"]`),
    slider: (name: string) => one<HTMLInputElement>(`input[aria-label="Brightness of ${name}"]`),
    isOn: (name: string) =>
      one(`[role=switch][aria-label="${name}"]`).getAttribute('aria-checked') === 'true',
    switches: () =>
      [...found.querySelectorAll('[role=switch]')].map((each) => each.getAttribute('aria-label')),
    scenes: () =>
      [...found.querySelectorAll('[role=group] button')].map((each) => each.textContent),
  }
}

const told = (page: Page) => page.changes().map((each) => [each.path.slice(HUE.length), each.body])

test('zones are shown after the rooms, each with its scenes and lights', async (context) => {
  const { page } = await at(context, bridge(zoned()))
  assert.deepEqual(page.texts('main h3'), ['Philips Hue', 'Zones'])
  assert.deepEqual(page.texts('main h4'), ['Kitchen', 'In no room', 'Downstairs', 'Nook', 'Spare'])
  assert.deepEqual(card(page, 'Downstairs').switches(), ['Downstairs', 'Ceiling', 'Desk'])
  assert.deepEqual(card(page, 'Downstairs').scenes(), ['Evening'])
  assert.equal(card(page, 'Downstairs').slider('Downstairs').value, '60')
  // With no light there is nothing to switch.
  assert.deepEqual(card(page, 'Spare').switches(), [])
  assert.deepEqual(page.alerts(), [])
})

test('a zone, its light and its scene each ask for just that', async (context) => {
  const { page, asked } = await at(context, bridge(zoned()))
  card(page, 'Downstairs').lamp('Downstairs').click()
  await page.until(() => page.changes().length === 1 && asked() === 2)
  assert.deepEqual(page.changes()[0], {
    method: 'PUT',
    path: `${HUE}/zones/z1`,
    query: '',
    body: { on: false },
  })

  // A light switched on its zone's card shows so wherever it is.
  card(page, 'Downstairs').lamp('Ceiling').click()
  await page.until(() => page.changes().length === 2 && asked() === 3)
  assert.deepEqual(told(page)[1], ['/lights/l1', { on: false }])
  await page.until(() => !card(page, 'Kitchen').isOn('Ceiling'))
  assert.ok(!card(page, 'Downstairs').isOn('Ceiling'))

  await page.press('Evening')
  await page.until(() => page.changes().length === 3)
  assert.equal(page.changes()[2]!.path, `${HUE}/scenes/s9/recall`)
})

test('a light asked of on one card shows so on the other before the hub says', async (context) => {
  const { page, made } = await at(context, bridge(zoned()))
  made.hold()
  card(page, 'Kitchen').lamp('Ceiling').click()
  await page.until(() => !card(page, 'Downstairs').isOn('Ceiling'))
  assert.ok(!card(page, 'Kitchen').isOn('Ceiling'))
  made.release()
})

test('a zone and a room with a light of both are switched in the order asked', async (context) => {
  const { page, made } = await at(context, bridge(zoned()))
  made.hold()
  card(page, 'Kitchen').lamp('Kitchen').click()
  await page.pause()
  // The Nook has no light of the kitchen's, and does not wait. Downstairs has one of each.
  card(page, 'Nook').lamp('Nook').click()
  card(page, 'Downstairs').lamp('Downstairs').click()
  await page.pause()
  assert.deepEqual(told(page), [
    ['/rooms/r1', { on: false }],
    ['/zones/z2', { on: true }],
  ])
  made.release()
  await page.until(() => page.changes().length === 3)
  assert.deepEqual(told(page)[2], ['/zones/z1', { on: false }])
})

test('a zone’s scene waits for what was asked of its own lights alone', async (context) => {
  const { page, made } = await at(context, bridge(zoned()))
  made.hold()
  card(page, 'Kitchen').lamp('Ceiling').click()
  await page.pause()
  // The Nook has the desk alone: its scene goes at once. Downstairs has the ceiling light.
  await page.press('Night')
  await page.press('Evening')
  await page.pause()
  assert.deepEqual(
    page.changes().map((each) => each.path.slice(HUE.length)),
    ['/lights/l1', '/scenes/s8/recall'],
  )
  made.release()
  await page.until(() => page.changes().length === 3)
  assert.equal(page.changes()[2]!.path, `${HUE}/scenes/s9/recall`)
})

test('the overview has a switch for each zone, under a heading of its own', async (context) => {
  const { page, made } = await at(context, bridge(zoned()), OVERVIEW)
  assert.deepEqual(page.texts('main h4'), ['Zones'])
  assert.deepEqual(page.texts('main li'), [
    'KitchenOn',
    'DownstairsOn',
    'NookOff',
    'Spare',
  ])
  assert.equal(page.all('main input, main [role=group]').length, 0)

  lamp(page, 'Downstairs').click()
  await page.until(() => page.changes().length === 1)
  assert.deepEqual(told(page), [['/zones/z1', { on: false }]])

  made.state.refusal = 'the Hue bridge can’t be reached'
  lamp(page, 'Nook').click()
  await page.until(() => page.alerts().length === 1)
  assert.deepEqual(page.alerts(), ['Nook: the Hue bridge can’t be reached'])
})
