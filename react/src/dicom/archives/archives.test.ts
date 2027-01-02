/** The archive page: what it works out, and the page in the app against a made-up server. */
import assert from 'node:assert/strict'
import test, { type TestContext } from 'node:test'
import { fileURLToPath } from 'node:url'

import { createServer } from 'vite'

import { window } from '../../dom.ts'
import { address, pageNumbers, sentText, shownDate, sortedBy, type Study } from './state.ts'

const { createElement } = await import('react')
const { createRoot } = await import('react-dom/client')

// Node reads no JSX, so Vite loads the component.
const vite = await createServer({
  configFile: false,
  root: fileURLToPath(new URL('../../..', import.meta.url)),
  appType: 'custom',
  logLevel: 'silent',
  server: { middlewareMode: true, ws: false, watch: null },
  optimizeDeps: { noDiscovery: true },
})
const { App } = await vite.ssrLoadModule('/src/App.tsx')
const { session } = await vite.ssrLoadModule('/src/auth.ts')
test.after(() => vite.close())

const DOE: Study = {
  study_uid: '1.2',
  patient_name: 'DOE^JANE',
  patient_id: '1234',
  accession_number: 'ACC-1',
  study_date: '20261201',
  description: 'Head',
  modalities: ['CT'],
  series: 2,
  instances: 3,
}
const ROE: Study = {
  study_uid: '3.4',
  patient_name: 'ROE^RICHARD',
  patient_id: '5678',
  accession_number: '',
  study_date: '20261120',
  description: '',
  modalities: ['MR', 'SR'],
  series: 1,
  instances: 1,
}
const SERIES = [
  { series_uid: '1.2.1', number: '1', modality: 'CT', description: 'Axial', instances: 2 },
  { series_uid: '1.2.2', number: '', modality: 'CT', description: '', instances: 1 },
]
const INSTANCES = [
  { instance_uid: '1.2.1.1', number: '1' },
  { instance_uid: '1.2.1.2', number: '2' },
]
const TAGS = [
  { depth: 0, tag: '(0008,2218)', name: 'Anatomic Region Sequence', vr: 'SQ', value: '1 item(s)' },
  { depth: 1, tag: '', name: 'Item 1', vr: '', value: '' },
  { depth: 1, tag: '(0008,0100)', name: 'Code Value', vr: 'SH', value: 'T-D1100' },
  { depth: 0, tag: '(0010,0010)', name: "Patient's Name", vr: 'PN', value: 'DOE^JANE' },
]
/** More studies than a page holds. */
const MANY: Study[] = Array.from({ length: 60 }, (_, index) => ({
  ...ROE,
  study_uid: `9.${index}`,
  patient_name: `P${index}`,
}))

test('a heading sorts, and the other way round the next time', () => {
  const view = { sort: 'study_date', descending: true, page: 3 }
  const byName = sortedBy(view, 'patient_name')
  assert.deepEqual(byName, { sort: 'patient_name', descending: false, page: 1 })
  assert.equal(sortedBy(byName, 'patient_name').descending, true)
  assert.equal(sortedBy(view, 'study_date').descending, false)
})

test('the pages offered are the first, the last and those by the one shown', () => {
  assert.deepEqual(pageNumbers(1, 1), [1])
  assert.deepEqual(pageNumbers(1, 3), [1, 2, 3])
  assert.deepEqual(pageNumbers(1, 13), [1, 2, null, 13])
  assert.deepEqual(pageNumbers(4, 13), [1, 2, 3, 4, 5, null, 13])
  assert.deepEqual(pageNumbers(7, 13), [1, null, 6, 7, 8, null, 13])
  assert.deepEqual(pageNumbers(13, 13), [1, null, 12, 13])
})

test('dates, addresses and results are put into words', () => {
  assert.equal(shownDate('20261201'), '2026-12-01')
  assert.equal(shownDate('2026.12.01'), '2026.12.01')
  assert.equal(
    address({ profile: 'a', study: '1.2', series: '1.2.1' }),
    '#/core/dicom/archives?profile=a&study=1.2&series=1.2.1',
  )
  const done = { copied: 2, skipped: 1, failed: 1, removed: 1 }
  assert.equal(
    sentText(done, false, 'b'),
    'Copied 2 instances to b. 1 already there and left as it was. ' +
      '1 failed: the server’s log says why.',
  )
  assert.match(sentText({ ...done, skipped: 2, failed: 0 }, true, 'b'), /^Moved 1 instance to b\. 2/)
})

interface Sent {
  method: string
  address: string
  body?: unknown
}

/** The app, signed in at an address, with what it asked of the server. */
async function opened(context: TestContext, hash: string, studies = [DOE, ROE]) {
  const sent: Sent[] = []
  // As the server does: a page of so many rows, the last where one past it is asked for.
  const paged = <T,>(rows: T[], name: string, asked: { page?: unknown; size?: unknown }) => {
    const size = Number(asked.size ?? 25)
    const last = Math.max(1, Math.ceil(rows.length / size))
    const page = Math.min(Number(asked.page ?? 1), last)
    return { [name]: rows.slice((page - 1) * size, page * size), total: rows.length, page }
  }
  globalThis.fetch = async (input, init) => {
    const address = String(input)
    const method = init?.method ?? 'GET'
    const body = typeof init?.body === 'string' ? JSON.parse(init.body) : undefined
    sent.push({ method, address, body })
    const [path = '', query = ''] = address.split('?')
    const asked = Object.fromEntries(new URLSearchParams(query))
    const part = path.replace(/^\/api\/profiles\/\w+\/dicom\/archive/, '')
    if (path === '/api/core/auth/principal') return Response.json({ subject: 'os:me' })
    if (path === '/api/core/health') return Response.json({ app: 'solitude', version: '1' })
    if (path === '/api/profiles') return Response.json({ names: ['default', 'research'] })
    if (path.endsWith('/vendors')) return Response.json({ enabled: [], owner: true })
    if (method === 'DELETE') return Response.json({ removed: 3, failed: 0 })
    if (part === '/transfer') {
      return Response.json({ copied: 3, skipped: 0, failed: 0, removed: body.move ? 3 : 0 })
    }
    if (part.endsWith('/image') || part.endsWith('/zip') || part.endsWith('/file')) {
      return new Response(new Blob(['bytes']))
    }
    if (part === '/studies/search') {
      const typed = String(body.patient_name).toLowerCase()
      const found = studies.filter((study) => study.patient_name.toLowerCase().includes(typed))
      const rows = paged(found, 'studies', body)
      return Response.json({ ...rows, all: studies.length, left_out: 1 })
    }
    if (part === '/studies/1.2') {
      return Response.json({ study: DOE, ...paged(SERIES, 'series', asked) })
    }
    if (part === '/studies/1.2/series/1.2.1') {
      const instances = paged(INSTANCES, 'instances', asked)
      return Response.json({ study: DOE, series: SERIES[0], ...instances })
    }
    if (part === '/instances/1.2.1.1') return Response.json({ frames: 2 })
    if (part === '/instances/1.2.1.1/tags') return Response.json(paged(TAGS, 'lines', asked))
    return Response.json({})
  }
  localStorage.clear()
  window.location.hash = hash
  session.set({ access_token: 'access', refresh_token: 'refresh' })
  const host = document.body.appendChild(document.createElement('div'))
  const root = createRoot(host)
  // Also after a failure: the page's timers would keep the test running.
  context.after(() => {
    root.unmount()
    host.remove()
    session.clear()
    window.location.hash = ''
  })
  root.render(createElement(App))

  const texts = (selector: string) =>
    [...host.querySelectorAll(selector)].map((found) => found.textContent ?? '')
  const pause = () => new Promise((resolve) => setTimeout(resolve, 20))
  async function until(done: () => boolean) {
    for (let turn = 0; turn < 150 && !done(); turn += 1) await pause()
    assert.ok(done(), `never happened: ${done}`)
  }
  const button = (name: string) =>
    [...host.querySelectorAll('main button')].find((found) => found.textContent === name) as
      | HTMLButtonElement
      | undefined
  return {
    host,
    sent,
    texts,
    until,
    pause,
    heading: () => texts('main h2')[0],
    rows: () => texts('main tbody tr'),
    said: () => texts('main .notice.info'),
    /** Once the button is there and can be pressed. */
    async press(name: string) {
      await until(() => button(name) !== undefined && !button(name)!.disabled)
      button(name)!.click()
    },
    /** What was asked to change something. */
    changes: () =>
      sent.filter((each) => each.method !== 'GET' && !each.address.endsWith('/search')),
    /** What the list of studies was last asked for. */
    asked: () => sent.filter((each) => each.address.endsWith('/search')).at(-1)?.body,
    /** Once the column's heading is there, click it. */
    async sortBy(column: string) {
      const heading = () =>
        [...host.querySelectorAll<HTMLButtonElement>('main th button')].find(
          (found) => found.textContent?.replace(/ [▲▼]$/, '') === column,
        )
      await until(() => heading() !== undefined)
      heading()!.click()
    },
    /** The column sorted by, and which way. */
    sorted: () =>
      [...host.querySelectorAll('main th[aria-sort]')].map(
        (found) => `${found.textContent} ${found.getAttribute('aria-sort')}`,
      ),
  }
}

/** Fill a field as a person does, which React hears of. */
function fill(field: Element, value: string) {
  const kind = field.tagName === 'SELECT' ? window.HTMLSelectElement : window.HTMLInputElement
  Object.getOwnPropertyDescriptor(kind.prototype, 'value')!.set!.call(field, value)
  const event = field.tagName === 'SELECT' ? 'change' : 'input'
  field.dispatchEvent(new window.Event(event, { bubbles: true }))
}

const HOME = '#/core/dicom/archives?profile=default'
const STUDY = `${HOME}&study=1.2`
const SERIES_AT = `${STUDY}&series=1.2.1`
const BASE = '/api/profiles/default/dicom/archive'

test('the archive of the picked profile is gone through from study to image', async (context) => {
  const page = await opened(context, '#/core/dicom/archives')
  const { host, sent, texts, until } = page

  await until(() => page.rows().length === 2)
  assert.equal(page.heading(), 'DICOM Archives of default')
  const offered = ['SCP', 'Archives', 'Worklists', 'Teaching files', 'Find studies']
  assert.deepEqual(texts('nav li li a').slice(0, offered.length), offered)
  assert.deepEqual(texts('nav [aria-current=page]'), ['Archives'])
  assert.match(texts('main .notice.warning')[0] ?? '', /1 file of the archive can’t be listed/)
  const name = () => host.querySelector('input[aria-label="Patient name"]') as HTMLInputElement
  fill(name(), 'doe')
  await until(() => page.rows().length === 1)

  window.location.hash = host.querySelector('tbody a')!.getAttribute('href')!
  await until(() => page.rows()[0]?.includes('Axial') === true)
  const series = `${BASE}/studies/1.2?sort=number&descending=false&page=1&size=25`
  assert.ok(sent.some((each) => each.address === series))
  assert.match(page.rows()[1]!, /\(no number\)/)

  // What was typed is there still on the way back.
  window.location.hash = HOME
  await until(() => name() !== null)
  assert.equal(name().value, 'doe')

  window.location.hash = SERIES_AT
  await until(() => page.rows()[0]?.includes('1.2.1.1') === true)
  window.location.hash = host.querySelector('tbody a')!.getAttribute('href')!
  await until(() => host.querySelector('.picture img') !== null)
  assert.ok(sent.some((each) => each.address === `${BASE}/instances/1.2.1.1/image?frame=0`))
  await until(() => page.rows().length === 4)
  assert.match(page.rows()[2]!, /Code Value.*T-D1100/)

  // Sorting the tags leaves the picture as it is.
  const images = () => sent.filter((each) => each.address.includes('/image')).length
  const before = images()
  await page.sortBy('Name')
  const tags = `${BASE}/instances/1.2.1.1/tags?sort=name&descending=false&page=1&size=25`
  await until(() => sent.some((each) => each.address === tags))
  await page.pause()
  assert.equal(images(), before)
  await page.press('Next')
  await until(() => sent.some((each) => each.address.endsWith('/image?frame=1')))

  // Another profile: its studies, with nothing carried over.
  fill(host.querySelector('nav select')!, 'research')
  await until(() => page.heading() === 'DICOM Archives of research' && page.rows().length === 2)
  assert.equal(window.location.hash, '#/core/dicom/archives?profile=research')
  assert.equal(name().value, '')
  const search = '/api/profiles/research/dicom/archive/studies/search'
  assert.ok(sent.some((each) => each.address === search))
})

test('the studies are sorted and paged by asking the server', async (context) => {
  const page = await opened(context, HOME, MANY)
  const { host, texts, until } = page
  const current = () => texts('main .pager [aria-current=page]')

  await until(() => page.rows().length === 25)
  assert.deepEqual(page.asked(), {
    patient_name: '',
    patient_id: '',
    accession_number: '',
    modality: '',
    date: '',
    sort: 'study_date',
    descending: true,
    page: 1,
    size: 25,
  })
  assert.deepEqual(page.sorted(), ['Date ▼ descending'])
  assert.deepEqual(texts('main .pager button'), ['‹', '1', '2', '3', '›'])

  await page.press('2')
  await until(() => page.rows()[0]?.includes('P25') === true)
  assert.deepEqual(current(), ['2'])

  // A new order starts at the first page, and a second click turns it round.
  await page.sortBy('Patient')
  await until(() => page.rows()[0]?.includes('P0') === true && current()[0] === '1')
  assert.deepEqual(page.sorted(), ['Patient ▲ ascending'])
  await page.sortBy('Patient')
  await until(() => (page.asked() as { descending: boolean }).descending)
  assert.deepEqual(page.sorted(), ['Patient ▼ descending'])

  await page.press('›')
  await until(() => current()[0] === '2')
  fill(host.querySelector('main .pager select')!, '100')
  await until(() => page.rows().length === 60)
  const { size, page: asked } = page.asked() as { size: number; page: number }
  assert.deepEqual([size, asked], [100, 1])
  // Still there, to go back to fewer.
  assert.deepEqual(texts('main .pager button'), ['‹', '1', '›'])
})

test('the accession number is a column after the ID, and is searched for', async (context) => {
  const page = await opened(context, HOME)
  const { host, sent, texts, until } = page
  await until(() => page.rows().length === 2)
  assert.deepEqual(texts('main th').slice(0, 3), ['Patient', 'ID', 'Accession'])
  assert.match(page.rows()[0]!, /1234ACC-1/)

  await page.sortBy('Accession')
  await until(() => page.sorted()[0] === 'Accession ▲ ascending')
  assert.equal((page.asked() as { sort: string }).sort, 'accession_number')

  fill(host.querySelector('input[aria-label="Accession number"]')!, 'acc-')
  const asked = () => (page.asked() as { accession_number: string }).accession_number
  await until(() => asked() === 'acc-')
  // In the body only.
  assert.ok(!sent.some((each) => each.address.includes('acc-')))
})

test('a short list has no pages to go to', async (context) => {
  const page = await opened(context, HOME)
  await page.until(() => page.rows().length === 2)
  assert.equal(page.texts('main .pager').length, 0)
})

test('what is typed is sent once it stops, and the box keeps the focus', async (context) => {
  const page = await opened(context, HOME)
  const { host, sent, until } = page
  await until(() => page.rows().length === 2)
  const box = host.querySelector('input[aria-label="Patient name"]') as HTMLInputElement
  box.focus()
  for (const typed of ['d', 'do', 'doe']) {
    fill(box, typed)
    await page.pause()
  }
  const names = () =>
    sent
      .filter((each) => each.address.endsWith('/search'))
      .map((each) => (each.body as { patient_name: string }).patient_name)
  await until(() => names().includes('doe'))
  await page.pause()
  assert.deepEqual(names(), ['', 'doe'])
  assert.ok(document.activeElement === box, 'the box lost the focus')
  // And it stays out of every address.
  assert.ok(!sent.some((each) => each.address.includes('doe')))
})

test('a list is as it was left on the way back', async (context) => {
  const page = await opened(context, HOME, MANY)
  const { host, until } = page
  await until(() => page.rows().length === 25)
  await page.sortBy('ID')
  await until(() => page.sorted()[0] === 'ID ▲ ascending')
  await page.press('2')
  await until(() => page.rows()[0]?.includes('P25') === true)

  window.location.hash = STUDY
  await until(() => page.rows()[0]?.includes('Axial') === true)
  // A study's series are sorted by themselves.
  assert.deepEqual(page.sorted(), ['Series ▲ ascending'])

  window.location.hash = HOME
  await until(() => page.rows()[0]?.includes('P25') === true)
  assert.deepEqual(page.sorted(), ['ID ▲ ascending'])
  assert.deepEqual(page.asked(), {
    patient_name: '',
    patient_id: '',
    accession_number: '',
    modality: '',
    date: '',
    sort: 'patient_id',
    descending: false,
    page: 2,
    size: 25,
  })

  // Another search starts at the first page.
  fill(host.querySelector('input[aria-label="Modality"]')!, 'MR')
  await until(() => (page.asked() as { modality: string }).modality === 'MR')
  assert.equal((page.asked() as { page: number }).page, 1)
})

test('a study is downloaded, copied, moved and deleted, asking first', async (context) => {
  const page = await opened(context, STUDY)
  const saved: string[] = []
  context.mock.method(window.HTMLAnchorElement.prototype, 'click', function (this: unknown) {
    saved.push((this as HTMLAnchorElement).download)
  })
  let answer = false
  const asked: string[] = []
  context.mock.method(window, 'confirm', (question: string) => {
    asked.push(question)
    return answer
  })

  await page.press('Download')
  await page.until(() => saved.length === 1)
  assert.deepEqual(saved, ['1.2.zip'])
  assert.ok(page.sent.some((each) => each.address === `${BASE}/studies/1.2/zip`))

  await page.press('Delete')
  await page.press('Move')
  await page.pause()
  assert.deepEqual(page.changes(), [], 'sent though refused')
  assert.deepEqual(asked, [
    'Delete this study? 3 instances will be removed from the archive of default for good.',
    'Move 3 instances to research? They are deleted from default.',
  ])

  // A copy asks nothing and stays here.
  await page.press('Copy')
  await page.until(() => page.said().includes('Copied 3 instances to research.'))
  assert.equal(window.location.hash, STUDY)
  assert.deepEqual(page.changes().at(-1), {
    method: 'POST',
    address: `${BASE}/transfer`,
    body: { destination: 'research', study_uid: '1.2', move: false, overwrite: false },
  })

  answer = true
  await page.press('Move')
  await page.until(() => window.location.hash === HOME && page.rows().length === 2)
  assert.deepEqual(page.said(), ['Moved 3 instances to research.'])
  assert.deepEqual(page.changes().at(-1)?.body, {
    destination: 'research',
    study_uid: '1.2',
    move: true,
    overwrite: false,
  })

  // What was said goes with the next step.
  window.location.hash = STUDY
  await page.until(() => page.said().length === 0)
  await page.press('Delete')
  await page.until(() => window.location.hash === HOME)
  await page.until(() => page.said().includes('Deleted 3 instances.'))
  assert.deepEqual(page.changes().at(-1), {
    method: 'DELETE',
    address: `${BASE}/studies/1.2`,
    body: undefined,
  })
})

test('after a delete the page goes to the nearest place that is left', async (context) => {
  const page = await opened(context, `${SERIES_AT}&instance=1.2.1.1`)
  context.mock.method(window, 'confirm', () => true)

  // The series has another instance.
  await page.until(() => page.texts('main .trail')[0]?.includes('Series 1') === true)
  await page.press('Delete')
  await page.until(() => window.location.hash === SERIES_AT)
  assert.equal(page.changes().at(-1)?.address, `${BASE}/instances/1.2.1.1`)

  // The study has another series.
  await page.until(() => page.rows().length === 2)
  await page.press('Delete')
  await page.until(() => window.location.hash === STUDY)
  assert.equal(page.changes().at(-1)?.address, `${BASE}/studies/1.2/series/1.2.1`)
})

/** Holds back the answer to what changes something, until told, and may then refuse it. */
function held(refusal?: string) {
  const answer = globalThis.fetch
  let release = () => {}
  const gate = new Promise<void>((resolve) => (release = resolve))
  globalThis.fetch = async (input, init) => {
    const made = await answer(input, init)
    if (init?.method !== 'DELETE' && !String(input).endsWith('/transfer')) return made
    await gate
    return refusal ? Response.json({ detail: refusal }, { status: 409 }) : made
  }
  return release
}

// What is deleted, where the user goes before the answer comes, and what is shown there.
const LATE = [
  { what: 'a study', from: STUDY, to: SERIES_AT, shown: '/studies/1.2/series/1.2.1' },
  { what: 'a study', from: STUDY, to: HOME, shown: '/studies/search' },
  { what: 'a series', from: SERIES_AT, to: STUDY, shown: '/studies/1.2?' },
]

for (const { what, from, to, shown } of LATE) {
  test(`deleting ${what}, ending late, leaves ${shown} up and reads it anew`, async (context) => {
    const page = await opened(context, from)
    context.mock.method(window, 'confirm', () => true)
    const release = held()
    await page.press('Delete')
    await page.until(() => page.changes().length === 1)

    const asked = () =>
      page.sent.filter((each) => each.address.startsWith(`${BASE}${shown}`)).length
    const earlier = asked()
    window.location.hash = to
    await page.until(() => asked() > earlier && page.rows().length === 2)
    const before = asked()
    release()
    await page.until(() => page.said().includes('Deleted 3 instances.'))
    assert.equal(window.location.hash, to)
    await page.until(() => asked() > before)
  })
}

test('a move that ends after the archive was left changes no page', async (context) => {
  const page = await opened(context, STUDY)
  context.mock.method(window, 'confirm', () => true)
  const release = held()
  await page.press('Move')
  await page.until(() => page.changes().length === 1)

  window.location.hash = '#/core/health'
  await page.until(() => page.heading()?.startsWith('DICOM') !== true)
  release()
  for (let turn = 0; turn < 5; turn += 1) await page.pause()
  assert.equal(window.location.hash, '#/core/health')
})

/** Leave the archive for another page. */
async function leave(page: Awaited<ReturnType<typeof opened>>) {
  window.location.hash = '#/core/health'
  await page.until(() => page.heading()?.startsWith('DICOM') !== true)
}

// Where the user is when the refusal comes: elsewhere, or back where it was asked from.
for (const [where, via] of [
  [HOME, SERIES_AT],
  [STUDY, SERIES_AT],
]) {
  test(`a delete refused after moving on is said at ${where}`, async (context) => {
    const page = await opened(context, STUDY)
    context.mock.method(window, 'confirm', () => true)
    const release = held('the study is in use')
    await page.press('Delete')
    await page.until(() => page.changes().length === 1)
    window.location.hash = via!
    await page.until(() => page.texts('main .trail')[0]?.includes('Series 1') === true)
    window.location.hash = where!
    await page.until(() => page.rows().length === 2 && window.location.hash === where)
    await page.pause()
    release()
    const alerts = () => page.texts('main [role=alert]')
    await page.until(() => alerts().length > 0)
    assert.deepEqual(alerts(), ['Deleting the study failed: the study is in use'])
    assert.equal(window.location.hash, where)
  })
}

test('a move that ends after the archive was come back to reads it anew', async (context) => {
  const page = await opened(context, STUDY)
  context.mock.method(window, 'confirm', () => true)
  const release = held()
  await page.press('Move')
  await page.until(() => page.changes().length === 1)
  await leave(page)
  window.location.hash = HOME
  const searched = () => page.sent.filter((each) => each.address.endsWith('/search')).length
  await page.until(() => page.rows().length === 2)
  const before = searched()
  release()
  await page.until(() => page.said().includes('Moved 3 instances to research.'))
  await page.until(() => searched() > before)
  assert.equal(window.location.hash, HOME)
})

test('a copy that fails after the archive was left is said on the next visit', async (context) => {
  const page = await opened(context, STUDY)
  const release = held('the other archive is full')
  await page.press('Copy')
  await page.until(() => page.changes().length === 1)
  await leave(page)
  release()
  await page.pause()
  window.location.hash = HOME
  const alerts = () => page.texts('main [role=alert]')
  await page.until(() => alerts().length > 0)
  assert.deepEqual(alerts(), ['Copying the study to research failed: the other archive is full'])
  // Once.
  window.location.hash = STUDY
  await page.until(() => page.rows().length === 2 && alerts().length === 0)
  window.location.hash = HOME
  await page.until(() => page.rows().length === 2)
  assert.deepEqual(alerts(), [])
})
