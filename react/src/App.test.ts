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
test.after(() => vite.close())

// The sign-in page asks how one may sign in.
globalThis.fetch = async () => Response.json([])

const pause = () => new Promise((resolve) => setTimeout(resolve, 30))

/** Whether closing the tab now would be asked about first. */
function asks(): boolean {
  const event = new window.Event('beforeunload', { cancelable: true })
  window.dispatchEvent(event)
  return event.defaultPrevented
}

test('closing the tab asks while it holds unsaved text, though nobody is signed in', async () => {
  const host = document.body.appendChild(document.createElement('div'))
  const root = createRoot(host)
  root.render(createElement(App))
  await pause()
  assert.ok(host.querySelector('.login'), 'the sign-in page')
  assert.ok(!asks(), 'asked with nothing to lose')
  // What a session that ended leaves in the tab.
  const place = { user: 'os:me', scope: 'core', path: 'a.md', visibility: null }
  sessionStorage.setItem(draftKey(place), '{"content":"typed","revision":"r1"}')
  assert.ok(asks(), 'did not ask')
  sessionStorage.clear()

  // An editor that reports after a pause writes out when told, before the page decides.
  const write = () => sessionStorage.setItem(draftKey(place), '{"content":"late","revision":"r1"}')
  window.addEventListener(LEAVING, write)
  assert.ok(asks(), 'did not wait for the editor')
  window.removeEventListener(LEAVING, write)
  sessionStorage.clear()
  root.unmount()
  host.remove()
})
