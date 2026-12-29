/** The Sectra pages in the app, against a made-up server. */
import assert from 'node:assert/strict'
import test, { type TestContext } from 'node:test'
import { fileURLToPath } from 'node:url'

import { createServer } from 'vite'

import { window } from '../../dom.ts'
import type { Case, TeachingFile, Worklist } from './types.ts'

const { createElement } = await import('react')
const { createRoot } = await import('react-dom/client')

// The test page has no dialogs of its own.
Object.assign(window.HTMLDialogElement.prototype, {
  showModal(this: HTMLDialogElement) {
    this.setAttribute('open', '')
  },
  close(this: HTMLDialogElement) {
    this.removeAttribute('open')
    this.dispatchEvent(new window.Event('close'))
  },
})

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

const SEALED = 'https://pacs.test/uniview/#/apiLaunch?sharedSecretEncryptedUrlQuery=ab%2Bc%3D'
const CASE: Case = {
  id: 'c1',
  title: 'Ring lesion',
  diagnosis: 'Abscess',
  modality: 'MR',
  body_region: 'Head',
  subspecialty: null,
  difficulty: null,
  tags: ['ring'],
  clinical_history: 'Fever.',
  findings: null,
  differential: null,
  teaching_points: null,
  confirmed_by: null,
  references: null,
  patient_id: 'PAT-1',
  mrn_integration_id: null,
  accession_number: null,
  acc_no_integration_id: null,
  created: '2026-01-02T12:00:00Z',
  updated: '2026-01-02T12:00:00Z',
}

const FOUND = [
  {
    study_uid: '2.1',
    patient_id: 'PAT-1',
    issuer_of_patient_id: 'SITE',
    patient_name: 'Doe^Jane',
    accession_number: 'ACC-1',
    study_date: '20260102',
    study_time: '090000',
    description: 'Chest',
    modalities: ['CT', 'SR'],
    instances: 12,
  },
  {
    study_uid: '2.2',
    patient_id: 'PAT-2',
    issuer_of_patient_id: '',
    patient_name: '',
    accession_number: '',
    study_date: '',
    study_time: '',
    description: '',
    modalities: [],
    instances: null,
  },
]

interface Sent {
  method: string
  path: string
  query: string
  body?: any
}

interface Server {
  owner?: boolean
  /** The profiles that switched Sectra on. */
  on?: string[]
  /** Holds back the answer to a launch until it is called. */
  slow?: Promise<void>
  /** Holds back the answer to a retrieval until it is called. */
  retrieving?: Promise<void>
}

/** The app, signed in at an address, with what it asked of the server. */
async function opened(context: TestContext, hash: string, server: Server = {}) {
  const { owner = true, on = ['default'], slow, retrieving } = server
  const sent: Sent[] = []
  const lists: Worklist[] = []
  const files: TeachingFile[] = [
    { id: 'f1', name: 'Call', author: 'ann', mine: false, created: CASE.created, cases: [CASE] },
  ]
  globalThis.fetch = async (input, init) => {
    const [path = '', query = ''] = String(input).split('?')
    const method = init?.method ?? 'GET'
    const body = typeof init?.body === 'string' ? JSON.parse(init.body) : undefined
    sent.push({ method, path, query, body })
    if (path === '/api/core/auth/principal') return Response.json({ subject: 'os:me' })
    if (path === '/api/core/health') return Response.json({ app: 'solitude', version: '1' })
    if (path === '/api/profiles') return Response.json({ names: ['default', 'research'] })
    const [, profile = '', part = ''] =
      /^\/api\/profiles\/(\w+)\/vendors(.*)$/.exec(path) ?? []
    if (part === '') {
      return Response.json({ enabled: on.includes(profile) ? ['sectra'] : [], owner })
    }
    const route = `${method} ${part.replace('/sectra', '')}`
    if (route === 'GET /settings') return Response.json({ host: 'pacs.test', port: 104 })
    if (route === 'GET /status') {
      return Response.json({ reachable: false, detail: 'SECTRA did not answer the C-ECHO' })
    }
    if (route === 'POST /launch') {
      await slow
      return Response.json({ url: SEALED })
    }
    if (route === 'POST /studies/search') {
      if (body.patient_id === 'gone') {
        return Response.json({ detail: 'no association with SECTRA' }, { status: 502 })
      }
      const studies = body.patient_id === 'nobody' ? [] : FOUND
      return Response.json({ studies, more: false, unreadable: false })
    }
    if (route === 'POST /studies/retrieve') {
      await retrieving
      if (body.study_uid === '2.2') {
        return Response.json({ detail: 'This server’s DICOM listener is not running.' }, { status: 409 })
      }
      return Response.json({ destination: 'APP', sent: 2, failed: 0, warning: 0, problem: '' })
    }
    if (route === 'GET /unseal') return Response.json({ parameters: { pat_id: 'PAT-1' } })
    if (route === 'GET /worklists') return Response.json(lists)
    if (route === 'POST /worklists') {
      const made = { id: `w${lists.length + 1}`, name: body.name, studies: [] }
      lists.push(made)
      return Response.json(made, { status: 201 })
    }
    if (route === 'POST /worklists/w1/studies') {
      const study = {
        id: 's1',
        patient_id: null,
        mrn_integration_id: null,
        accession_number: null,
        acc_no_integration_id: null,
        user_id: null,
        ...body,
      }
      lists[0]!.studies.push(study)
      return Response.json(study, { status: 201 })
    }
    if (route === 'DELETE /worklists/w1/studies/s1') {
      lists[0]!.studies.length = 0
      return new Response(null, { status: 204 })
    }
    if (route === 'DELETE /worklists/w1') {
      lists.length = 0
      return new Response(null, { status: 204 })
    }
    if (route === 'GET /teaching') return Response.json({ files, unreadable: 0 })
    if (route === 'GET /teaching/options') {
      const lists = { modality: ['CT', 'MR'], body_region: ['Head'], subspecialty: ['Neuro'] }
      return Response.json({ ...lists, difficulty: ['Basic'], confirmed_by: ['Surgery'] })
    }
    if (route === 'POST /teaching') {
      const made = { id: 'f2', name: body.name, author: 'me', mine: true, cases: [] }
      files.push({ ...made, created: CASE.created })
      return Response.json(files.at(-1), { status: 201 })
    }
    if (route === 'POST /teaching/f2/cases') {
      if (body.title === 'Twice') {
        return Response.json({ detail: 'title: already there.' }, { status: 422 })
      }
      const made = { ...CASE, ...body, id: 'c2' }
      files.at(-1)!.cases.push(made)
      return Response.json(made, { status: 201 })
    }
    return Response.json({ detail: `no ${route}` }, { status: 404 })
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

  const all = <T extends Element = Element>(selector: string) =>
    [...host.querySelectorAll<T>(selector)]
  const texts = (selector: string) => all(selector).map((found) => found.textContent ?? '')
  const pause = () => new Promise((resolve) => setTimeout(resolve, 20))
  async function until(done: () => boolean) {
    for (let turn = 0; turn < 150 && !done(); turn += 1) await pause()
    assert.ok(done(), `never happened: ${done}`)
  }
  const button = (name: string, within = 'main') =>
    all<HTMLButtonElement>(`${within} button`).find(
      // What is hidden can't be pressed.
      (found) => found.textContent === name && !found.closest('[hidden]'),
    )
  return {
    host,
    sent,
    all,
    texts,
    until,
    pause,
    button,
    heading: () => texts('main h2')[0],
    rows: () => texts('main tbody tr'),
    alerts: () => texts('main [role=alert]'),
    /** The field with this label. */
    field(label: string, within = 'main') {
      const found = all(`${within} label`).find(
        (each) => !each.closest('[hidden]') && each.firstChild?.textContent?.trim() === label,
      )
      return found?.querySelector<HTMLInputElement>('input, select, textarea') ?? null
    },
    async press(name: string, within = 'main') {
      await until(() => button(name, within) !== undefined && !button(name, within)!.disabled)
      button(name, within)!.click()
    },
    /** What was asked to change something. */
    changes: () => sent.filter((each) => each.method !== 'GET'),
  }
}

/** Fill a field as a person does, which React hears of. */
function fill(field: Element | null, value: string) {
  assert.ok(field, 'no such field')
  const Kind = {
    SELECT: window.HTMLSelectElement,
    TEXTAREA: window.HTMLTextAreaElement,
  }[field.tagName] ?? window.HTMLInputElement
  Object.getOwnPropertyDescriptor(Kind.prototype, 'value')!.set!.call(field, value)
  const event = field.tagName === 'SELECT' ? 'change' : 'input'
  field.dispatchEvent(new window.Event(event, { bubbles: true }))
}

const BASE = '/api/profiles/default/vendors/sectra'
const at = (page: string) => `#/vendors/sectra${page}?profile=default`

/** A tab as the browser would open one, which shows nothing until sent somewhere. */
function fakeTab() {
  const tab = {
    closed: false,
    opener: 'the app' as unknown,
    visited: [] as string[],
    location: {
      href: 'about:blank',
      replace(url: string) {
        tab.visited.push(url)
        tab.location.href = url
      },
    },
    focus() {},
    close() {
      tab.closed = true
    },
  }
  return tab
}

test('Vendors are offered for a profile that has one on, and only then', async (context) => {
  const page = await opened(context, '#/core/health')
  const headings = () => page.texts('nav h2')
  await page.until(() => headings().includes('Vendors'))
  const link = page.all('nav a').find((found) => found.textContent === 'Sectra')!
  assert.equal(link.getAttribute('href'), '#/vendors/sectra?profile=default')

  window.location.hash = link.getAttribute('href')!
  await page.until(() => page.texts('main [role=status]').length === 1)
  assert.equal(page.heading(), 'Sectra of default')
  assert.match(page.texts('main [role=status]')[0]!, /Not reachable: SECTRA did not answer/)
  assert.deepEqual(page.texts('nav li li a'), [
    'SCP',
    'Archives',
    'Launch',
    'Study list',
    'Teaching files',
    'Find studies',
  ])

  // The other profile has none on: the page says so and asks Sectra of nothing.
  fill(page.all('nav select')[0]!, 'research')
  await page.until(() => page.texts('main').join().includes('research has not switched'))
  assert.equal(
    page.texts('main code')[0],
    `solitude -p research config set vendors --json '{"enabled": ["sectra"]}'`,
  )
  assert.ok(!headings().includes('Vendors'))
  assert.equal(window.location.hash, '#/vendors/sectra?profile=research')
  assert.ok(!page.sent.some((each) => each.path.includes('research/vendors/sectra')))
})

test('a launch URL is made, unsealed by this server, and dropped on a change', async (context) => {
  const page = await opened(context, at('/launch'))
  await page.until(() => page.field('Patient ID') !== null)
  assert.equal(document.title, 'Sectra Launch · iamsupercb')
  assert.ok(page.field('PACS user'), 'the owner may name one')
  assert.ok(page.button('Make launch URL')!.disabled)

  fill(page.field('Patient ID'), ' PAT-1 ')
  await page.press('Make launch URL')
  await page.until(() => page.all('main .launch-url').length === 1)
  assert.deepEqual(page.changes().at(-1), {
    method: 'POST',
    path: `${BASE}/launch`,
    query: '',
    body: {
      patient_id: 'PAT-1',
      fallback_url: `http://localhost${BASE}/unseal`,
    },
  })
  const open = page.all('main a.button')[0]!
  assert.deepEqual([open.getAttribute('href'), open.getAttribute('rel')], [SEALED, 'noreferrer'])

  // Only the sealed value goes anywhere, and to this server.
  await page.press('Unseal')
  await page.until(() => page.texts('main pre').join().includes('PAT-1'))
  const unsealed = page.sent.at(-1)!
  assert.deepEqual(
    [unsealed.path, new URLSearchParams(unsealed.query).get('sharedSecretEncryptedUrlQuery')],
    [`${BASE}/unseal`, 'ab+c='],
  )
  await page.press('Copy')
  await page.until(() => page.texts('main [role=status]').join().includes('Could not copy'))

  fill(page.field('Patient ID'), 'PAT-2')
  await page.pause()
  assert.equal(page.all('main .launch-url').length, 0)
  assert.equal(page.all('main pre').length, 0)
  // Nothing of it is kept in the browser, or put in the address.
  assert.equal(localStorage.length, 0)
  assert.ok(!JSON.stringify({ ...sessionStorage }).includes('PAT'))
  assert.equal(window.location.hash, at('/launch'))
})

test('an answer to what was asked before a change is dropped', async (context) => {
  let answer = () => {}
  const slow = new Promise<void>((resolve) => (answer = resolve))
  const page = await opened(context, at('/launch'), { slow, owner: false })
  await page.until(() => page.field('Patient ID') !== null)
  // Anyone else is only themselves, so there is nothing to name.
  assert.ok(page.field('PACS user') === null)

  fill(page.field('Patient ID'), 'PAT-1')
  await page.press('Make launch URL')
  fill(page.field('Patient ID'), 'PAT-2')
  answer()
  await page.until(() => !page.button('Make launch URL')!.disabled)
  assert.equal(page.all('main .launch-url').length, 0)
  assert.equal(page.alerts().length, 0)
})

test('a study list is made, launched into the viewer tab and taken away', async (context) => {
  const page = await opened(context, at('/studies'))
  const tabs: ReturnType<typeof fakeTab>[] = []
  const targets: string[] = []
  context.mock.method(window, 'open', (_url: string, target: string) => {
    targets.push(target)
    tabs.push(fakeTab())
    return tabs.at(-1)
  })
  let answer = false
  const asked: string[] = []
  context.mock.method(window, 'confirm', (question: string) => {
    asked.push(question)
    return answer
  })

  await page.press('Manage lists')
  fill(page.field('New worklist'), 'Monday')
  await page.press('Create list')
  await page.until(() => page.texts('main h3').includes('Monday'))
  await page.press('Add a study')
  fill(page.field('Accession number'), 'ACC-1')
  await page.press('Add study')
  await page.until(() => page.rows().length === 1)
  assert.deepEqual(page.changes().at(-1)?.body, { accession_number: 'ACC-1' })
  assert.equal(page.field('Accession number')!.value, '')

  // The tab is opened in the click, and reused.
  await page.press('Launch')
  assert.equal(targets.length, 1)
  await page.until(() => tabs[0]!.visited.length === 1)
  assert.deepEqual(tabs[0]!.visited, [SEALED])
  assert.equal(tabs[0]!.opener, 'the app')
  assert.equal(page.changes().at(-1)?.body.accession_number, 'ACC-1')

  // Without reuse, a new tab with its link cut.
  page.all<HTMLInputElement>('main input[type=checkbox]')[0]!.click()
  await page.press('Launch')
  await page.until(() => tabs.length === 2 && tabs[1]!.visited.length === 1)
  assert.equal(targets[1], '_blank')
  assert.ok(tabs[1]!.opener === null)
  page.all<HTMLInputElement>('main input[type=checkbox]')[0]!.click()

  const made = page.changes().length
  await page.press('Remove')
  await page.press('Delete list')
  await page.pause()
  assert.equal(page.changes().length, made, 'sent though refused')
  answer = true
  await page.press('Remove')
  await page.until(() => page.rows().length === 0)
  await page.press('Delete list')
  await page.until(() => page.texts('main option').includes('No worklists yet'))
  assert.equal(asked.length, 4)
  // The reused tab outlives the page: closed, so the next test starts with none kept.
  for (const tab of tabs) tab.close()
})

test('a tab the browser would not open leaves a link', async (context) => {
  const page = await opened(context, at('/teaching'))
  context.mock.method(window, 'open', () => null)
  await page.until(() => page.rows().length === 1)
  await page.press('Launch')
  await page.until(() => page.texts('main a').includes('Open the viewer'))
})

test('a case shows its identifiers only when asked, and exports without them', async (context) => {
  const page = await opened(context, at('/teaching'))
  const saved: string[] = []
  context.mock.method(window.HTMLAnchorElement.prototype, 'click', function (this: unknown) {
    saved.push((this as HTMLAnchorElement).download)
  })
  await page.until(() => page.rows().length === 1)
  const shown = () => page.texts('main').join()
  assert.ok(!shown().includes('PAT-1'))

  await page.press('Open')
  await page.until(() => page.texts('main h3').includes('Ring lesion'))
  assert.ok(!shown().includes('PAT-1'), 'shown before asked')
  // Someone else's file can't be changed.
  assert.ok(page.button('Edit') === undefined && page.button('Remove') === undefined)
  await page.press('Show identifiers')
  await page.until(() => shown().includes('PAT-1'))

  await page.press('Export')
  await page.until(() => page.all('main dialog[open]').length === 1)
  await page.press('Markdown', 'dialog')
  await page.until(() => page.all('main dialog').length === 0)
  assert.deepEqual(saved, ['Ring lesion.md'])
})

test('a case is added to a file of one’s own, and a refusal is said there', async (context) => {
  const page = await opened(context, at('/teaching'))
  const asked: string[] = []
  context.mock.method(window, 'confirm', (question: string) => {
    asked.push(question)
    return false
  })
  await page.press('Manage files')
  fill(page.field('New teaching file'), 'Mine')
  await page.press('Create file')
  await page.press('Add a case')
  const form = 'form[aria-label="Add case"]'
  fill(page.field('Title', form), 'Twice')
  fill(page.field('Patient ID', form), 'PAT-2')
  fill(page.field('Modality', form), 'CT')
  fill(page.field('Teaching points', form), 'Look again.')

  await page.press('Add case', form)
  await page.until(() => page.texts(`${form} [role=alert]`).length === 1)
  assert.deepEqual(page.alerts(), ['title: already there.'])
  assert.equal(page.field('Title', form)!.value, 'Twice', 'what was typed is lost')

  fill(page.field('Title', form), 'Once')
  await page.press('Add case', form)
  await page.until(() => asked.length === 1)
  assert.deepEqual(asked, ['Case added. Do you want to add another one?'])
  assert.deepEqual(page.changes().at(-1)?.body, {
    title: 'Once',
    modality: 'CT',
    teaching_points: 'Look again.',
    patient_id: 'PAT-2',
    tags: [],
  })
  await page.until(() => page.button('Add case', form) === undefined)
  assert.equal(page.alerts().length, 0)
})

test('studies are searched for, retrieved, and linked to in the archive', async (context) => {
  let answer = () => {}
  const retrieving = new Promise<void>((resolve) => (answer = resolve))
  const page = await opened(context, at('/find'), { retrieving })
  await page.until(() => page.field('Patient ID') !== null)
  assert.equal(page.heading(), 'Find studies in Sectra')
  assert.equal(document.title, 'Sectra Find studies · iamsupercb')
  assert.ok(page.button('Search')!.disabled)

  fill(page.field('Patient ID'), ' PAT-1 ')
  fill(page.field('Study date from'), '2026-01-01')
  await page.press('Search')
  await page.until(() => page.rows().length === 2)
  assert.deepEqual(page.changes().at(-1), {
    method: 'POST',
    path: `${BASE}/studies/search`,
    query: '',
    body: { patient_id: 'PAT-1', study_date: '20260101-' },
  })
  const cells = () => page.texts('main tbody tr:first-child td')
  assert.deepEqual(cells().slice(0, 7), [
    'Doe^Jane',
    'PAT-1 (SITE)',
    'ACC-1',
    '2026-01-02',
    'Chest',
    'CT, SR',
    '12',
  ])
  assert.match(page.rows()[1]!, /\(no name\)/)
  // What is searched for goes in a body and stays in memory: no address, no storage.
  assert.equal(window.location.hash, at('/find'))
  assert.ok(!JSON.stringify({ ...sessionStorage }).includes('PAT'))

  page.button('Retrieve')!.click()
  await page.until(() => page.texts('main tbody').join().includes('Retrieving…'))
  assert.equal(page.all('main tbody button:disabled').length, 2, 'one at a time')

  // Away and back while it runs: the search, its results and what became of them are there.
  window.location.hash = at('/teaching')
  await page.until(() => page.heading() !== 'Find studies in Sectra')
  answer()
  await page.pause()
  window.location.hash = at('/find')
  await page.until(() => page.texts('main tbody').join().includes('Received 2 instances.'))
  assert.equal(page.field('Patient ID')!.value, ' PAT-1 ')
  const link = page.all('main tbody a')[0]!
  assert.equal(link.textContent, 'Open in the archive')
  assert.equal(link.getAttribute('href'), '#/core/dicom/archives?profile=default&study=2.1')

  // A refusal is told of beside the study it was about.
  page.all<HTMLButtonElement>('main tbody button')[1]!.click()
  await page.until(() => page.alerts().length === 1)
  assert.match(page.alerts()[0]!, /listener is not running/)

  fill(page.field('Patient ID'), 'nobody')
  await page.press('Search')
  await page.until(() => page.texts('main').join().includes('No study found.'))
  assert.match(page.texts('main').join(), /more studies match than its limit/)

  fill(page.field('Patient ID'), 'gone')
  await page.press('Search')
  await page.until(() => page.alerts().join().includes('no association with SECTRA'))
  assert.equal(page.rows().length, 0)

  // Another's session finds nothing of it.
  session.clear()
  session.set({ access_token: 'access', refresh_token: 'refresh' })
  await page.until(() => page.field('Patient ID')?.value === '')
})

test('only the server’s account is offered the search', async (context) => {
  const page = await opened(context, at('/find'), { owner: false })
  await page.until(() => page.texts('main [role=status]').length === 1)
  assert.match(page.texts('main [role=status]')[0]!, /Only the server’s own account/)
  assert.ok(page.field('Patient ID') === null)
  assert.ok(!page.texts('nav a').includes('Find studies'))
  assert.ok(!page.sent.some((each) => each.path.includes('/studies/')))
})
