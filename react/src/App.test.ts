/** The app as it runs, in a page without a browser, against a server that is made up. */
import assert from 'node:assert/strict'
import test from 'node:test'
import { fileURLToPath } from 'node:url'

import { createServer } from 'vite'

import { window } from './dom.ts'
import { draftKey, LEAVING } from './notes/drafts.ts'

const { createElement } = await import('react')
const { createRoot } = await import('react-dom/client')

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
const { session } = await vite.ssrLoadModule('/src/auth.ts')
test.after(() => vite.close())

// The sign-in page asks how one may sign in.
globalThis.fetch = async () => Response.json([])

const pause = () => new Promise((resolve) => setTimeout(resolve, 30))

/** What a signed-in page is answered, as far as these tests ask. */
const ANSWERS: Record<string, unknown> = {
  '/api/core/auth/principal': { subject: 'os:me', method: 'os', display: 'me' },
  '/api/core/health': { app: 'solitude', version: '1.0.0' },
  '/api/profiles': { names: ['default'] },
  '/api/profiles/default/vendors': { enabled: [], owner: true },
  '/api/core/dicom/scp': {
    state: 'disabled',
    enabled: false,
    detail: null,
    host: null,
    port: null,
    tls: false,
    started_at: null,
    active_associations: 0,
    outdated_associations: 0,
    ae_titles: [],
  },
  '/api/core/dicom/scp/settings': {
    enabled: false,
    host: '127.0.0.1',
    port: 11112,
    timeout: 30,
    max_pdu_length: 16382,
    maximum_associations: 10,
    transfer_syntaxes: [],
    repo_type: 'hierarchical',
    tls_require_client_cert: true,
    min_free_mb: 1024,
    tls_certfile_set: false,
    tls_keyfile_set: false,
    tls_cafile_set: false,
  },
  '/api/core/dicom/scp/ae-titles': { ae_titles: [] },
}

/** Wait for what is fetched to reach the page. */
async function until(done: () => boolean) {
  for (let turn = 0; turn < 100 && !done(); turn += 1) await pause()
  assert.ok(done(), `never happened: ${done}`)
}

/** Whether closing the tab now would be asked about first. */
function asks(): boolean {
  const event = new window.Event('beforeunload', { cancelable: true })
  window.dispatchEvent(event)
  return event.defaultPrevented
}

test('closing the tab asks while it holds unsaved text, though nobody is signed in', async (context) => {
  const host = document.body.appendChild(document.createElement('div'))
  const root = createRoot(host)
  const place = { user: 'os:me', scope: 'core', path: 'a.md', visibility: null }
  const write = () => sessionStorage.setItem(draftKey(place), '{"content":"late","revision":"r1"}')
  // Also after a failure: this page would ask the next test's server how one may sign in.
  context.after(() => {
    window.removeEventListener(LEAVING, write)
    sessionStorage.clear()
    root.unmount()
    host.remove()
  })
  // What a session that ended leaves in the tab.
  sessionStorage.setItem(draftKey(place), '{"content":"typed","revision":"r1"}')
  root.render(createElement(App))
  // The page starts to listen a moment after it is first drawn.
  await until(asks)
  assert.ok(host.querySelector('.login'), 'the sign-in page')
  sessionStorage.clear()
  assert.ok(!asks(), 'asked with nothing to lose')

  // An editor that reports after a pause writes out when told, before the page decides.
  window.addEventListener(LEAVING, write)
  assert.ok(asks(), 'did not wait for the editor')
})

test('DICOM is an overview of its pages, and SCP holds the listener', async (context) => {
  globalThis.fetch = async (input) => Response.json(ANSWERS[String(input)] ?? {})
  window.location.hash = '#/core/dicom'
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
    [...host.querySelectorAll(selector)].map((found) => found.textContent)
  const headings = () => texts('main h2, main h3')
  const current = () => texts('nav [aria-current=page]')

  await until(() => headings().includes('DICOM'))
  // Then those of Informatics, but for the search, which this caller is not offered, and those
  // of Home Automation.
  assert.deepEqual(texts('nav li li a'), [
    'SCP',
    'Archives',
    'Worklists',
    'Teaching files',
    'Philips Hue rooms',
    'Lutron Caséta rooms',
  ])
  assert.deepEqual(headings(), ['DICOM', 'SCP', 'Archives'])
  assert.deepEqual(current(), ['DICOM'])
  assert.equal(document.title, 'DICOM · iamsupercb')
  const link = host.querySelector('main a')?.getAttribute('href')
  assert.equal(link, '#/core/dicom/scp')

  window.location.hash = link
  await until(() => headings().includes('AE titles'))
  assert.deepEqual(headings(), ['DICOM SCP', 'Listener', 'Settings', 'AE titles'])
  assert.deepEqual(current(), ['SCP'])
  assert.equal(document.title, 'DICOM SCP · iamsupercb')
})
