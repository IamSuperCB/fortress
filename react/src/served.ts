/** The app against a made-up server, for the tests of the pages of Sectra, Informatics, Home
 * Automation and the DICOM listener. */
import assert from 'node:assert/strict'
import test, { type TestContext } from 'node:test'
import { fileURLToPath } from 'node:url'

import { createServer } from 'vite'

import { window } from './dom.ts'
import type { Case, TeachingFile, Worklist } from './informatics/types.ts'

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
  root: fileURLToPath(new URL('..', import.meta.url)),
  appType: 'custom',
  logLevel: 'silent',
  server: { middlewareMode: true, ws: false, watch: null },
  optimizeDeps: { noDiscovery: true },
})
const { App } = await vite.ssrLoadModule('/src/App.tsx')
export const { session } = await vite.ssrLoadModule('/src/auth.ts')
/** The cases being written, which outlive a page and so a test. */
const { caseDrafts } = await vite.ssrLoadModule('/src/informatics/caseDrafts.ts')
test.after(() => vite.close())

export const SEALED = 'https://pacs.test/uniview/#/apiLaunch?sharedSecretEncryptedUrlQuery=ab%2Bc%3D'
export const CASE: Case = {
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
  /** The profiles that switched Philips Hue on. */
  hue?: string[]
  /** The profiles that switched Lutron Caséta on. */
  caseta?: string[]
  /** Answers Home Automation's routes: what is after `home` in the address, and what was sent. */
  home?: (method: string, part: string, body: any) => Response | Promise<Response>
  /** Answers the DICOM listener's routes: what is after `scp` in the address, and what was sent. */
  scp?: (method: string, part: string, body: any, query: string) => Response
  /** Holds back the answer to a launch or a validation until it is called. */
  slow?: Promise<void>
  /** Holds back the answer to a retrieval until it is called. */
  retrieving?: Promise<void>
  /** Holds back the answer to adding a case until it is called. */
  saving?: Promise<void>
  /** Whether the caller may delete the teaching file someone else wrote. */
  deletable?: boolean
  /** Holds back the answer to an unsealing until it is called. */
  unsealing?: Promise<void>
  /** What a check of whether a system answers (any `status` route) is answered with, when a test
   * decides that itself. */
  echo?: () => Promise<Response>
}

/** The app, signed in at an address, with what it asked of the server. */
export async function opened(context: TestContext, hash: string, server: Server = {}) {
  const { owner = true, on = ['default'], hue = [], caseta = [], home, scp } = server
  const { slow, retrieving, saving, unsealing, echo, deletable = false } = server
  const sent: Sent[] = []
  const lists: Worklist[] = []
  const files: TeachingFile[] = [
    {
      id: 'f1',
      name: 'Call',
      author: 'ann',
      mine: false,
      deletable,
      created: CASE.created,
      cases: [CASE],
    },
  ]
  globalThis.fetch = async (input, init) => {
    const [path = '', query = ''] = String(input).split('?')
    const method = init?.method ?? 'GET'
    const body = typeof init?.body === 'string' ? JSON.parse(init.body) : undefined
    sent.push({ method, path, query, body })
    if (path === '/api/core/auth/principal') return Response.json({ subject: 'os:me' })
    if (path === '/api/core/health') return Response.json({ app: 'solitude', version: '1' })
    if (path === '/api/profiles') return Response.json({ names: ['default', 'research'] })
    const listener = /^\/api\/core\/dicom\/scp(.*)$/.exec(path)
    if (listener && scp) return scp(method, listener[1]!, body, query)
    const [, profile = '', area = '', part = ''] =
      /^\/api\/profiles\/(\w+)\/(vendors|informatics|home)(.*)$/.exec(path) ?? []
    if (area === 'vendors' && part === '') {
      const has = (name: string, profiles: string[]) => (profiles.includes(profile) ? [name] : [])
      const enabled = [...has('sectra', on), ...has('philips', hue), ...has('lutron', caseta)]
      return Response.json({ enabled, owner })
    }
    if (area === 'home' && home) return home(method, part, body)
    if (echo && path.endsWith('/status')) return echo()
    if (path.endsWith('/philips/hue/settings')) {
      return Response.json({ host: '192.0.2.7', paired: true })
    }
    if (path.endsWith('/philips/hue/status')) {
      return Response.json({ reachable: true, detail: 'the Hue bridge answered' })
    }
    if (path.endsWith('/lutron/caseta/settings')) {
      return Response.json({ host: '192.0.2.30', paired: true })
    }
    if (path.endsWith('/lutron/caseta/status')) {
      return Response.json({ reachable: true, detail: 'the Caséta hub answered' })
    }
    const route = `${method} ${part.replace('/sectra', '')}`
    if (area === 'vendors') {
      if (route === 'GET /settings') return Response.json({ host: 'pacs.test', port: 104 })
      if (route === 'GET /status') {
        return Response.json({ reachable: false, detail: 'SECTRA did not answer the C-ECHO' })
      }
    }
    if (route === 'GET /settings') return Response.json({ host: 'archive.test', port: 11112 })
    if (route === 'GET /status') {
      return Response.json({ reachable: true, detail: 'ARCHIVE answered the C-ECHO' })
    }
    if (route === 'POST /launch') {
      await slow
      return Response.json({ url: SEALED })
    }
    if (route === 'POST /validate') {
      await slow
      if (body.query === 'no secret') {
        return Response.json({ detail: 'No shared secret: set launch_shared_secret.' }, { status: 422 })
      }
      const old = body.query === 'old'
      const why = 'Sealed 900 seconds ago; at most 300 are accepted.'
      return Response.json({
        valid: !old,
        checks: [
          { name: 'signature', result: 'pass', detail: '' },
          { name: 'age', result: old ? 'fail' : 'pass', detail: old ? why : '' },
        ],
        parameters: old ? null : { pat_id: 'PAT-1' },
        sealed_at: '2026-01-02T12:00:00Z',
        utc_kind: !old,
      })
    }
    if (route === 'POST /studies/search') {
      if (body.patient_id === 'gone') {
        return Response.json({ detail: 'no association with ARCHIVE' }, { status: 502 })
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
    if (route === 'GET /unseal') {
      await unsealing
      return Response.json({ parameters: { pat_id: 'PAT-1' } })
    }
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
      const made = {
        id: 'f2',
        name: body.name,
        author: 'me',
        mine: true,
        deletable: true,
        cases: [],
      }
      files.push({ ...made, created: CASE.created })
      return Response.json(files.at(-1), { status: 201 })
    }
    if (route === 'PUT /teaching/f2/cases/c2') {
      const changed = { ...CASE, ...body, id: 'c2' }
      files.at(-1)!.cases[0] = changed
      return Response.json(changed)
    }
    if (route === 'DELETE /teaching/f2/cases/c2') {
      files.at(-1)!.cases.length = 0
      return new Response(null, { status: 204 })
    }
    if (route === 'DELETE /teaching/f1') {
      files.shift()
      return new Response(null, { status: 204 })
    }
    if (route === 'DELETE /teaching/f2') {
      files.pop()
      return new Response(null, { status: 204 })
    }
    if (route === 'POST /teaching/f2/cases') {
      await saving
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
    caseDrafts.forgetAll()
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
export function fill(field: Element | null, value: string) {
  assert.ok(field, 'no such field')
  const Kind = {
    SELECT: window.HTMLSelectElement,
    TEXTAREA: window.HTMLTextAreaElement,
  }[field.tagName] ?? window.HTMLInputElement
  Object.getOwnPropertyDescriptor(Kind.prototype, 'value')!.set!.call(field, value)
  const event = field.tagName === 'SELECT' ? 'change' : 'input'
  field.dispatchEvent(new window.Event(event, { bubbles: true }))
}

/** A tab as the browser would open one, which shows nothing until sent somewhere. */
export function fakeTab() {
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
