/** The note view as it runs, in a page without a browser, against a server that is made up. */
import assert from 'node:assert/strict'
import test from 'node:test'
import { fileURLToPath } from 'node:url'

import { createServer } from 'vite'

import { window } from '../dom.ts'

const { createElement } = await import('react')
const { createRoot } = await import('react-dom/client')

// Node reads no JSX, so Vite loads the component.
const vite = await createServer({
  configFile: false,
  root: fileURLToPath(new URL('../..', import.meta.url)),
  appType: 'custom',
  logLevel: 'silent',
  server: { middlewareMode: true, ws: false, watch: null },
  optimizeDeps: { noDiscovery: true },
})
const { NoteView } = await vite.ssrLoadModule('/src/notes/NoteView.tsx')
test.after(() => vite.close())

const notes: Record<string, string> = {}
/** Uploads wait here until the test lets them end. */
let uploads: (() => void)[] = []

globalThis.fetch = async (address, init = {}) => {
  const asked = new URL(String(address), 'http://localhost/')
  const path = asked.searchParams.get('path') ?? ''
  if (asked.pathname.endsWith('/image')) {
    if (init.method !== 'POST') return new Response(new Blob(['png']))
    await new Promise<void>((resolve) => uploads.push(resolve))
    const name = asked.searchParams.get('name')
    return Response.json({ link: `![](${path}.assets/${name})` })
  }
  const lock = { user: 'me', expires: 2e9, mine: true }
  const note = { path, visibility: null, content: notes[path], revision: 'r1', modified: 0, lock }
  return Response.json(note)
}

async function until<T>(found: () => T | null | undefined | false): Promise<T> {
  for (let tries = 0; tries < 200; tries += 1) {
    const result = found()
    if (result) return result
    await new Promise((resolve) => setTimeout(resolve, 5))
  }
  assert.fail(`never happened: ${found}`)
}

/** A view of one note, as choosing it in the list makes. */
async function open(path: string) {
  const host = document.body.appendChild(document.createElement('div'))
  const root = createRoot(host)
  const nothing = () => {}
  root.render(
    createElement(NoteView, {
      scope: { kind: 'core', location: 'core' },
      user: 'os:me',
      note: { path, visibility: null },
      writeable: true,
      hasVisibility: false,
      onListChanged: nothing,
      onDraftsChanged: nothing,
      onMoved: nothing,
      onOpen: nothing,
    }),
  )
  const box = await until(() => host.querySelector('textarea'))
  return {
    host,
    box,
    type(text: string) {
      const value = Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, 'value')
      value?.set?.call(box, text)
      box.dispatchEvent(new window.Event('input', { bubbles: true }))
    },
    /** Paste pictures with the cursor at `at`. */
    paste(at: number, ...names: string[]) {
      box.setSelectionRange(at, at)
      const files = names.map((name) => new window.File(['png'], name, { type: `image/${name}` }))
      const event = new window.Event('paste', { bubbles: true, cancelable: true })
      Object.defineProperty(event, 'clipboardData', { value: { files } })
      box.dispatchEvent(event)
    },
    close() {
      root.unmount()
      host.remove()
    },
  }
}

async function upload() {
  const end = await until(() => uploads.shift())
  end()
}

test.beforeEach(() => {
  uploads = []
  localStorage.clear()
  sessionStorage.clear()
})

test('a .txt note opens in the plain editor, whatever was chosen', async () => {
  localStorage.setItem('iamsupercb.editor', 'rich')
  notes['a.TXT'] = 'Hello\n'
  const view = await open('a.TXT')
  assert.equal(view.host.querySelector('select[aria-label="Editor"]'), null)
  view.type('Hello\n2*3 [x]\n')
  assert.equal(view.box.value, 'Hello\n2*3 [x]\n')
  view.close()
})

test('a .md note offers both editors', async () => {
  notes['both.md'] = 'Hello\n'
  const view = await open('both.md')
  assert.ok(view.host.querySelector('select[aria-label="Editor"]'))
  view.close()
})

test('pictures pasted together go in where the cursor was, in order', async () => {
  notes['two.md'] = 'before after\n'
  const view = await open('two.md')
  view.paste(7, 'png', 'gif')
  await upload()
  await upload()
  const wanted = 'before ![](two.md.assets/pasted.png)![](two.md.assets/pasted.gif)after\n'
  await until(() => view.box.value === wanted)
  view.close()
})

test('an upload that ends after the note was left and opened again keeps what was typed', async () => {
  notes['late.md'] = 'Hello\n'
  const first = await open('late.md')
  first.paste(0, 'png')
  first.close()
  const again = await open('late.md')
  again.type('Hello\nTYPED AFTER COMING BACK\n')
  await upload()
  await until(() => again.box.value.includes('pasted.png'))
  assert.equal(again.box.value, '![](late.md.assets/pasted.png)Hello\nTYPED AFTER COMING BACK\n')
  // And it is what the tab keeps.
  assert.match(Object.values(sessionStorage).join(), /TYPED AFTER COMING BACK/)
  again.close()
})

test('a picture that arrives while the note is closed is put in when it is opened', async () => {
  notes['away.md'] = 'Hello\n'
  const first = await open('away.md')
  first.paste(6, 'png')
  first.close()
  await upload()
  await new Promise((resolve) => setTimeout(resolve, 20))
  const again = await open('away.md')
  await until(() => again.box.value === 'Hello\n![](away.md.assets/pasted.png)')
  again.close()
})
