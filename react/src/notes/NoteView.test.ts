/** The note view as it runs, in a page without a browser, against a server that is made up. */
import assert from 'node:assert/strict'
import test from 'node:test'
import { fileURLToPath } from 'node:url'

import { createServer } from 'vite'

import { window } from '../dom.ts'
import { hasDrafts, LEAVING, writeDraft } from './drafts.ts'
import type { RichHandle } from './RichEditor.tsx'

const { createElement, createRef, useEffect } = await import('react')
const { flushSync } = await import('react-dom')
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
const { NotesBrowser } = await vite.ssrLoadModule('/src/notes/NotesBrowser.tsx')
test.after(() => vite.close())

const notes: Record<string, string> = {}
/** Uploads wait here until the test lets them end. */
let uploads: (() => void)[] = []
/** Set to make an upload fail once it ends. */
let failUploads = false
/** Set to make a save wait until the test lets it end. */
let holdSaves = false
let held: (() => void)[] = []
/** How often each note has been saved, which its revision names. */
const revisions: Record<string, number> = {}
/** The text of each save, and the path of each picture fetched. */
let saves: string[] = []
let fetched: string[] = []
/** The note links followed, each with the number of the render whose `onOpen` took it. */
let followed: [string, number][] = []
/** Where a view asked to be taken after its note was deleted or moved. */
let moved: unknown[] = []

globalThis.fetch = async (address, init = {}) => {
  const asked = new URL(String(address), 'http://localhost/')
  const path = asked.searchParams.get('path') ?? ''
  if (asked.pathname.endsWith('/image')) {
    if (init.method !== 'POST') {
      fetched.push(path)
      return new Response(new Blob(['png']))
    }
    await new Promise<void>((resolve) => uploads.push(resolve))
    if (failUploads) return Response.json({ detail: 'no room' }, { status: 507 })
    const name = asked.searchParams.get('name')
    return Response.json({ link: `![](${path}.assets/${name})` })
  }
  if (asked.pathname.endsWith('/files')) {
    return Response.json({ notes: [], truncated: false, writeable: true, has_visibility: false })
  }
  // Deleting, sharing and making a note wait until the test lets them end.
  const made = init.method === 'POST' && asked.pathname.endsWith('/note')
  if (made || init.method === 'DELETE' || asked.pathname.endsWith('/visibility')) {
    await new Promise<void>((resolve) => held.push(resolve))
    if (made) return Response.json({ path: 'new.md', visibility: null })
    return init.method === 'DELETE' ? new Response(null, { status: 204 }) : Response.json({})
  }
  if (init.method === 'PUT') {
    notes[path] = JSON.parse(String(init.body)).content
    saves.push(notes[path])
    revisions[path] = (revisions[path] ?? 0) + 1
    if (holdSaves) await new Promise<void>((resolve) => held.push(resolve))
  }
  const lock = { user: 'me', expires: 2e9, mine: true }
  const revision = `r${revisions[path] ?? 0}`
  const note = { path, visibility: null, content: notes[path], revision, modified: 0, lock }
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

const pause = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))

const picture = (name: string) => new window.File(['png'], name, { type: 'image/png' })

/** A view of one note, as choosing it in the list makes. */
async function view(path: string, visibility: string | null = null) {
  const host = document.body.appendChild(document.createElement('div'))
  const root = createRoot(host)
  const nothing = () => {}
  let renders = 0
  let closed = false
  // As the list does: it draws again when a draft changes, with a new `onOpen` each time.
  const render = () => {
    if (closed) return
    const drawn = (renders += 1)
    root.render(
      createElement(NoteView, {
        scope: { kind: 'core', location: 'core' },
        user: 'os:me',
        note: { path, visibility },
        writeable: true,
        hasVisibility: visibility !== null,
        onListChanged: nothing,
        onDraftsChanged: render,
        onMoved: (to: unknown) => moved.push(to),
        onOpen: (linked: string) => followed.push([linked, drawn]),
      }),
    )
  }
  render()
  return {
    host,
    renders: () => renders,
    close() {
      closed = true
      root.unmount()
      host.remove()
    },
  }
}

/** A view of one note in the plain editor. */
async function open(path: string) {
  const shown = await view(path)
  const { host } = shown
  const box = await until(() => host.querySelector('textarea'))
  return {
    ...shown,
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
      const clipboardData = { files, getData: () => '' }
      Object.defineProperty(event, 'clipboardData', { value: clipboardData })
      box.dispatchEvent(event)
    },
    /** Paste what the clipboard holds. Whether the text box was left to paste its text. */
    pasteAll(held: { text?: string; html?: string; files: File[] }) {
      const data: Record<string, string> = {
        'text/plain': held.text ?? '',
        'text/html': held.html ?? '',
      }
      const event = new window.Event('paste', { bubbles: true, cancelable: true })
      const clipboardData = { files: held.files, getData: (type: string) => data[type] ?? '' }
      Object.defineProperty(event, 'clipboardData', { value: clipboardData })
      box.dispatchEvent(event)
      return !event.defaultPrevented
    },
  }
}

/** A view of one note in the Rich editor. */
async function openRich(path: string, visibility: string | null = null) {
  localStorage.setItem('iamsupercb.editor', 'rich')
  const shown = await view(path, visibility)
  const { host } = shown
  const editor = () => host.querySelector<HTMLElement>('.ProseMirror')
  await until(editor)
  // The editor is there a moment before it is ready.
  await pause(30)
  return {
    ...shown,
    editor: () => editor() as HTMLElement,
    paste(held: { text?: string; html?: string; files?: File[] }) {
      const data: Record<string, string> = {
        'text/plain': held.text ?? '',
        'text/html': held.html ?? '',
      }
      const clipboardData = { files: held.files ?? [], getData: (type: string) => data[type] ?? '' }
      const init = { bubbles: true, cancelable: true, clipboardData }
      editor()?.dispatchEvent(new ClipboardEvent('paste', init as unknown as ClipboardEventInit))
    },
    /** Choose a file with "Add picture". */
    add(name: string) {
      const input = host.querySelector('input[type=file]') as HTMLInputElement
      Object.defineProperty(input, 'files', { configurable: true, value: [picture(name)] })
      input.dispatchEvent(new window.Event('change', { bubbles: true }))
    },
    /** Press Ctrl+S with the cursor in the editor, and give what was saved. */
    async save() {
      const before = saves.length
      const init = { key: 's', ctrlKey: true, bubbles: true, cancelable: true }
      editor()?.dispatchEvent(new window.KeyboardEvent('keydown', init))
      await until(() => saves.length > before)
      return saves.at(-1) as string
    },
    /** Once the editor shows a picture. */
    pictured: () => until(() => editor()?.querySelector('img[src]:not(.ProseMirror-separator)')),
  }
}

async function upload() {
  const end = await until(() => uploads.shift())
  end()
}

test.beforeEach(() => {
  uploads = []
  failUploads = false
  holdSaves = false
  held = []
  saves = []
  fetched = []
  followed = []
  localStorage.clear()
  sessionStorage.clear()
})

test('a .txt note opens in the plain editor, whatever was chosen', async () => {
  localStorage.setItem('iamsupercb.editor', 'rich')
  notes['a.TXT'] = 'Hello\n'
  const view = await open('a.TXT')
  assert.ok(!view.host.querySelector('select[aria-label="Editor"]'))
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

test('Ctrl+S in the Rich editor saves without starting the editor over', async () => {
  notes['save.md'] = 'Hello\n'
  const view = await openRich('save.md')
  const editor = view.editor()
  view.paste({ text: 'typed' })
  // At once, before the editor has reported what was typed.
  assert.equal(await view.save(), 'typedHello\n')
  await pause(300)
  // Not `equal`: a failure would print the whole page, which takes all the memory there is.
  assert.ok(view.editor() === editor, 'the editor was started over')
  view.close()
})

test('the formatting bar comes with the Rich editor, and waits out a save', async () => {
  notes['bar.md'] = 'Hello\n'
  const plain = await open('bar.md')
  assert.ok(!plain.host.querySelector('[aria-label="Formatting"]'))
  plain.close()

  const view = await openRich('bar.md')
  const bar = () => view.host.querySelector('[aria-label="Formatting"]') as HTMLElement
  const controls = () => [...bar().querySelectorAll<HTMLButtonElement>('button, select')]
  assert.ok(controls().every((control) => control.getAttribute('aria-label')))
  const button = (name: string) =>
    bar().querySelector<HTMLButtonElement>(`[aria-label="${name}"]`) as HTMLButtonElement

  button('Bullet list').click()
  await until(() => button('Bullet list').getAttribute('aria-pressed') === 'true')
  button('Bullet list').click()
  await until(() => button('Bullet list').getAttribute('aria-pressed') === 'false')
  const style = bar().querySelector('select') as HTMLSelectElement
  const value = Object.getOwnPropertyDescriptor(window.HTMLSelectElement.prototype, 'value')
  value?.set?.call(style, 'h2')
  style.dispatchEvent(new window.Event('change', { bubbles: true }))
  await until(() => style.value === 'h2')

  holdSaves = true
  assert.equal(await view.save(), '## Hello\n')
  await until(() => controls().every((control) => control.disabled))
  held.shift()?.()
  holdSaves = false
  await until(() => !button('Bold').disabled)
  view.close()
})

/** A note in the Rich editor, and what a keyboard and a mouse do to its block style box. */
async function styleBox(path: string) {
  notes[path] = 'Hello\n'
  const view = await openRich(path)
  const box = view.host.querySelector('select[aria-label="Block style"]') as HTMLSelectElement
  const set = Object.getOwnPropertyDescriptor(window.HTMLSelectElement.prototype, 'value')?.set
  const key = (type: string, name: string, more: KeyboardEventInit = {}) => {
    const init = { key: name, bubbles: true, cancelable: true, ...more }
    box.dispatchEvent(new window.KeyboardEvent(type, init))
  }
  const choose = (value: string) => {
    set?.call(box, value)
    box.dispatchEvent(new window.Event('change', { bubbles: true }))
  }
  return {
    ...view,
    box,
    /** A key that steps the closed box on to `value`, which a page without a browser can't. */
    step(value: string) {
      key('keydown', 'ArrowDown')
      choose(value)
      key('keyup', 'ArrowDown')
    },
    press: (name: string, more?: KeyboardEventInit) => key('keydown', name, more),
    pick(value: string) {
      box.dispatchEvent(new window.MouseEvent('mousedown', { bubbles: true }))
      choose(value)
    },
    heading: () => view.editor().querySelector('h1, h2, h3, h4, h5, h6')?.tagName ?? 'none',
    inEditor: () => view.editor().contains(document.activeElement),
  }
}

test('keys that step the block style box only show a style, until Enter', async () => {
  const view = await styleBox('keys.md')
  view.box.focus()
  view.step('h1')
  view.step('h2')
  // The window being left, which takes no focus from the box.
  view.box.dispatchEvent(new window.FocusEvent('focusout', { bubbles: true }))
  await pause(30)
  assert.equal(view.heading(), 'none')
  assert.equal(view.box.value, 'h2')
  assert.ok(document.activeElement === view.box, 'the focus left the box')
  view.press('Enter')
  await until(() => view.heading() === 'H2')
  assert.ok(view.inEditor())

  // Escape drops what was stepped to.
  view.box.focus()
  view.step('h3')
  view.press('Escape')
  await pause(30)
  assert.equal(view.heading(), 'H2')
  assert.equal(view.box.value, 'h2')
  assert.ok(view.inEditor())
  view.close()
})

test('going on from the box takes its style, and leaves the focus where it went', async () => {
  const view = await styleBox('on.md')
  const next = document.body.appendChild(document.createElement('button'))
  view.box.focus()
  view.step('h3')
  next.focus()
  await until(() => view.heading() === 'H3')
  assert.ok(document.activeElement === next, 'the focus was taken back')
  next.remove()

  // And saving from the box saves what it shows.
  view.box.focus()
  view.step('h4')
  const before = saves.length
  view.press('s', { ctrlKey: true })
  await until(() => saves.length > before)
  assert.equal(saves.at(-1), '#### Hello\n')
  view.close()
})

test('a style picked with the mouse is asked for at once', async () => {
  const view = await styleBox('mouse.md')
  view.box.focus()
  view.step('h1')
  view.pick('h2')
  await until(() => view.heading() === 'H2')
  assert.ok(view.inEditor())
  view.close()
})

test('in a code block the bar names its language, which is saved', async () => {
  notes['code.md'] = '```\nx = 1\n```\n\ntext\n'
  const view = await openRich('code.md')
  const bar = () => view.host.querySelector('[aria-label="Formatting"]') as HTMLElement
  const box = () => bar().querySelector<HTMLInputElement>('[aria-label="Code language"]')
  assert.ok(!box())

  // The cursor goes into the code, as a click would put it.
  const editor = view.editor()
  editor.focus()
  const text = editor.querySelector('pre code')?.firstChild as Text
  window.getSelection()?.collapse(text, 1)
  document.dispatchEvent(new window.Event('selectionchange'))
  const input = await until(box)
  // Over the marks, which code takes none of, and which keep their room hidden.
  assert.ok(input.parentElement?.matches('.format-covered:has([aria-label="Bold"])'))
  assert.ok(view.host.querySelector(`datalist[id="${input.getAttribute('list')}"] option`))

  const value = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value')
  input.focus()
  value?.set?.call(input, 'mermaid')
  input.dispatchEvent(new window.Event('input', { bubbles: true }))
  await until(() => view.editor().querySelector('pre[data-language="mermaid"]'))

  // Saved from the box, which holds on to the focus meanwhile.
  holdSaves = true
  const before = saves.length
  const init = { key: 's', ctrlKey: true, bubbles: true, cancelable: true }
  input.dispatchEvent(new window.KeyboardEvent('keydown', init))
  await until(() => saves.length > before)
  assert.equal(saves.at(-1), '```mermaid\nx = 1\n```\n\ntext\n')
  await until(() => input.readOnly)
  assert.ok(!input.disabled)
  assert.ok(document.activeElement === input, 'the box lost the focus')
  held.shift()?.()
  holdSaves = false
  // The editor takes edits again a moment after the box does.
  await until(() => view.editor().getAttribute('contenteditable') === 'true')

  const enter = new window.KeyboardEvent('keydown', {
    key: 'Enter',
    bubbles: true,
    cancelable: true,
  })
  input.dispatchEvent(enter)
  assert.ok(view.editor().contains(document.activeElement), 'Enter did not go back to the text')
  view.close()
})

test('a picture added in the Rich editor gets into its note, though it was left', async () => {
  notes['left.md'] = 'Hello\n'
  const first = await openRich('left.md')
  first.add('added.png')
  await until(() => uploads.length)
  first.close()
  await upload()
  await pause(20)
  const again = await openRich('left.md')
  await again.pictured()
  assert.equal(await again.save(), 'Hello\n![](left.md.assets/added.png)')
  again.close()
})

test('so does one pasted into it, beside what was typed in the meantime', async () => {
  notes['typing.md'] = 'Hello\n'
  const first = await openRich('typing.md')
  first.paste({ files: [picture('a.png')] })
  await until(() => uploads.length)
  first.close()
  const again = await openRich('typing.md')
  again.paste({ text: 'TYPED' })
  // The upload ends before the editor has reported what was typed.
  await upload()
  await again.pictured()
  const saved = await again.save()
  assert.match(saved, /TYPEDHello/)
  assert.match(saved, /!\[\]\(typing\.md\.assets\/a\.png\)/)
  again.close()
})

test('two pasted together are both kept, in order', async () => {
  notes['pair.md'] = 'Hello\n'
  const first = await openRich('pair.md')
  first.paste({ files: [picture('a.png'), picture('b.png')] })
  await until(() => uploads.length)
  first.close()
  const again = await openRich('pair.md')
  // The links arrive one after the other, the second perhaps as the editor is being replaced.
  await upload()
  await upload()
  await until(() => {
    const editors = again.host.querySelectorAll('.ProseMirror')
    const shown = editors[0]?.querySelectorAll('img[src]:not(.ProseMirror-separator)')
    return editors.length === 1 && shown?.length === 2
  })
  const wanted = 'Hello\n![](pair.md.assets/a.png)![](pair.md.assets/b.png)'
  assert.equal(await again.save(), wanted)
  again.close()
})

test('an editor that is about to be replaced is neither heard nor read', async () => {
  const { default: RichEditor } = await vite.ssrLoadModule('/src/notes/RichEditor.tsx')
  const ref = createRef<RichHandle>()
  const heard: string[] = []
  let during = () => {}
  // A parent's effect runs after the editor's own, and before the next editor is made.
  function Beside({ content }: { content: string }) {
    useEffect(() => during(), [content])
    return createElement(RichEditor, {
      ref,
      content,
      from: 'a.md',
      readOnly: false,
      loadImage: async () => new Blob(),
      upload: async () => null,
      onLate: () => {},
      onChange: (markdown: string) => heard.push(markdown),
    })
  }
  const host = document.body.appendChild(document.createElement('div'))
  const root = createRoot(host)
  const draw = (content: string) => flushSync(() => root.render(createElement(Beside, { content })))
  const editor = () => host.querySelector('.ProseMirror')
  draw('Hello\n')
  await until(editor)
  await pause(30)

  // Typed, and not yet reported as other text arrives. Leaving the page asks for it then.
  const clipboardData = { files: [], getData: (type: string) => (type === 'text/plain' ? 'x' : '') }
  const init = { bubbles: true, cancelable: true, clipboardData }
  editor()?.dispatchEvent(new ClipboardEvent('paste', init as unknown as ClipboardEventInit))
  during = () => void window.dispatchEvent(new window.Event(LEAVING))
  draw('Bye\n')
  assert.deepEqual(heard, [], 'the text that was replaced came back')

  await until(() => editor()?.textContent === 'Bye')
  await pause(30)
  const read: string[] = []
  during = () => void read.push(ref.current!.markdown('Again\n'))
  draw('Again\n')
  assert.deepEqual(read, ['Again\n'])
  root.unmount()
  host.remove()
})

test('and one still on its way when the plain editor is chosen', async () => {
  notes['switch.md'] = 'Hello\n'
  const view = await openRich('switch.md')
  view.add('added.png')
  await until(() => uploads.length)
  const select = view.host.querySelector('select') as HTMLSelectElement
  Object.getOwnPropertyDescriptor(window.HTMLSelectElement.prototype, 'value')?.set?.call(
    select,
    'plain',
  )
  select.dispatchEvent(new window.Event('change', { bubbles: true }))
  const box = await until(() => view.host.querySelector('textarea'))
  await upload()
  await until(() => box.value === 'Hello\n![](switch.md.assets/added.png)')
  view.close()
})

test('and one that arrives while a save is on its way', async () => {
  notes['busy.md'] = 'Hello\n'
  const view = await openRich('busy.md')
  view.add('added.png')
  await until(() => uploads.length)
  view.paste({ text: 'typed' })
  holdSaves = true
  assert.equal(await view.save(), 'typedHello\n')
  await upload()
  await view.pictured()
  // Long enough for the editor to report it.
  await pause(300)
  held.shift()?.()
  await pause(300)
  holdSaves = false
  assert.ok(view.editor().querySelector('img[src]:not(.ProseMirror-separator)'), 'it was dropped')
  assert.match(await view.save(), /added\.png/)
  view.close()
})

/** Type into a note, press Ctrl+S, and leave while the save is still on its way. */
async function saveAndLeave(path: string, text: string) {
  const first = await open(path)
  first.type(text)
  holdSaves = true
  const init = { key: 's', ctrlKey: true, bubbles: true, cancelable: true }
  first.box.dispatchEvent(new window.KeyboardEvent('keydown', init))
  await until(() => held.length)
  first.close()
}

async function endSave() {
  held.shift()?.()
  await pause(30)
}

/** What the tab keeps of unsaved text. */
const tab = () => Object.values(sessionStorage).join()

/** Whether a view claims that someone else changed the note, which holds back its Save button. */
const claimsAChange = (host: HTMLElement) => host.textContent?.includes('has changed since') ?? false

test('a save that ends after the note was opened again keeps what was typed since', async () => {
  notes['again.md'] = 'Hello\n'
  await saveAndLeave('again.md', 'Hello\nfirst\n')
  const again = await open('again.md')
  again.type('Hello\nfirst\nSINCE\n')
  await endSave()
  assert.match(tab(), /SINCE/)
  assert.equal(again.box.value, 'Hello\nfirst\nSINCE\n')
  assert.ok(!claimsAChange(again.host))
  again.close()
  const once = await open('again.md')
  assert.equal(once.box.value, 'Hello\nfirst\nSINCE\n')
  once.close()
})

test('and one that ends with nothing typed since leaves nothing unsaved', async () => {
  notes['quiet.md'] = 'Hello\n'
  await saveAndLeave('quiet.md', 'Hello\nfirst\n')
  const again = await open('quiet.md')
  await endSave()
  assert.equal(again.box.value, 'Hello\nfirst\n')
  assert.equal(tab(), '')
  again.close()
})

test('a save that ends with the note closed forgets only what it saved', async () => {
  notes['gone.md'] = 'Hello\n'
  await saveAndLeave('gone.md', 'Hello\nfirst\n')
  await endSave()
  assert.equal(tab(), '')

  holdSaves = false
  await saveAndLeave('gone.md', 'Hello\nsecond\n')
  const between = await open('gone.md')
  between.type('Hello\nsecond\nSINCE\n')
  between.close()
  await endSave()
  assert.match(tab(), /SINCE/)
  const after = await open('gone.md')
  assert.equal(after.box.value, 'Hello\nsecond\nSINCE\n')
  assert.ok(!claimsAChange(after.host))
  after.close()
})

test('a copied picture pasted into the Rich editor is attached, not linked', async () => {
  notes['copied.md'] = 'Hello\n'
  const view = await openRich('copied.md')
  // What a browser's "Copy image" puts on the clipboard.
  const html = '<meta charset="utf-8"><img src="https://elsewhere.invalid/p.png" alt="there">'
  view.paste({ html, files: [picture('image.png')] })
  await upload()
  await view.pictured()
  const saved = await view.save()
  assert.match(saved, /\(copied\.md\.assets\/image\.png\)/)
  assert.doesNotMatch(saved, /elsewhere/)
  view.close()
})

test('a copied table that brings a picture of itself is pasted as a table', async () => {
  notes['table.md'] = 'Hello\n'
  const view = await openRich('table.md')
  const html = '<table><tr><th>head</th></tr><tr><td>cell</td></tr></table>'
  view.paste({ html, text: 'head\ncell', files: [picture('image.png')] })
  await pause(50)
  assert.equal(uploads.length, 0)
  assert.match(await view.save(), /\| *cell *\|/)
  view.close()
})

test('typing beside a picture does not fetch it again, and links still follow', async () => {
  notes['pics.md'] = '![a](pics.md.assets/a.png)\n\n[on](other.md)\n'
  const view = await open('pics.md')
  await until(() => view.host.querySelector('.preview img'))
  const before = fetched.length
  for (let count = 1; count <= 10; count += 1) {
    view.type(`${notes['pics.md']}${'x'.repeat(count)}`)
    await pause(5)
  }
  await pause(400)
  assert.equal(fetched.length, before)
  view.host.querySelector<HTMLButtonElement>('.preview button.link')?.click()
  // By the newest function, which knows the list as it now is.
  assert.deepEqual(followed, [['other.md', view.renders()]])
  view.close()
})

test('what was just typed is kept when the page is about to be left', async () => {
  notes['leave.md'] = 'Hello\n'
  const view = await openRich('leave.md')
  view.paste({ text: 'typed' })
  window.dispatchEvent(new window.Event(LEAVING))
  assert.match(Object.values(sessionStorage).join(), /typedHello/)
  view.close()
})

test('and when the cursor leaves the editor, as for a button beside it', async () => {
  notes['blur.md'] = 'Hello\n'
  const view = await openRich('blur.md')
  view.editor().focus()
  view.paste({ text: 'typed' })
  view.editor().blur()
  assert.match(Object.values(sessionStorage).join(), /typedHello/)
  view.close()
})

/** The button that makes a private note shared. */
const share = (host: HTMLElement) =>
  [...host.querySelectorAll('button')].find((each) => each.textContent === 'Share')

test('a note can’t be shared while a picture is on its way into it', async () => {
  notes['send.md'] = 'Hello\n'
  const view = await openRich('send.md', 'private')
  assert.equal(share(view.host)?.disabled, false)
  view.paste({ files: [picture('a.png')] })
  await until(() => uploads.length)
  await pause(20)
  assert.equal(share(view.host)?.disabled, true)
  await upload()
  // At once, before the pause the editor waits for.
  await pause(20)
  assert.equal(share(view.host)?.disabled, true)
  view.close()
})

test('nor after it was left and opened again meanwhile', async () => {
  notes['back.md'] = 'Hello\n'
  const first = await openRich('back.md', 'private')
  first.add('a.png')
  await until(() => uploads.length)
  first.close()
  const again = await openRich('back.md', 'private')
  assert.equal(share(again.host)?.disabled, true)
  await upload()
  await again.pictured()
  again.close()
})

test('and it can be again after an upload that failed', async () => {
  notes['full.md'] = 'Hello\n'
  const view = await openRich('full.md', 'private')
  view.add('a.png')
  await until(() => uploads.length)
  await pause(20)
  assert.equal(share(view.host)?.disabled, true)
  failUploads = true
  await upload()
  await until(() => share(view.host)?.disabled === false)
  assert.match(view.host.textContent ?? '', /no room/)
  view.close()
})

test('a kept copy that is what the note now holds is forgotten', async () => {
  // As after a save whose answer was lost: nothing would offer to discard it.
  notes['lost.md'] = 'Saved.\n'
  const place = { user: 'os:me', scope: 'core', visibility: null, path: 'lost.md' }
  writeDraft(sessionStorage, place, { content: 'Saved.\n', revision: 'r-before' })
  const view = await open('lost.md')
  await until(() => !hasDrafts(sessionStorage))
  assert.equal(view.box.value, 'Saved.\n')
  view.close()
})

test('an empty line the Rich editor wrote shows as one, not as a tag', async () => {
  notes['gap.md'] = 'one\n\n<br />\n\ntwo\n\n|a|\n|-|\n|<br>|\n\nthen<br />this\n'
  const view = await open('gap.md')
  const preview = () => view.host.querySelector('.preview') as HTMLElement
  await until(() => preview()?.textContent?.includes('two'))
  // The one amid text is something the writer put there, and stays as written.
  assert.equal(preview().textContent?.match(/<br/g)?.length, 1)
  assert.equal(preview().querySelectorAll('br').length, 2)
  assert.equal(view.box.value, notes['gap.md'])
  view.close()
})

test('the plain editor leaves the text of copied cells to be pasted', async () => {
  notes['cells.md'] = 'Hello\n'
  const view = await open('cells.md')
  const html = '<table><tr><td>cell</td></tr></table>'
  assert.ok(view.pasteAll({ html, text: 'cell', files: [picture('image.png')] }))
  await pause(30)
  assert.equal(uploads.length, 0)
  view.close()
})

test('and attaches a copied picture, though its address came as text too', async () => {
  notes['address.md'] = 'Hello\n'
  const view = await open('address.md')
  const html = '<meta charset="utf-8"><img src="https://elsewhere.invalid/p.png">'
  const text = 'https://elsewhere.invalid/p.png'
  assert.ok(!view.pasteAll({ html, text, files: [picture('image.png')] }))
  await upload()
  await until(() => view.box.value.includes('pasted.png'))
  view.close()
})

/** The view's button of this name, once it can be pressed. */
async function press(host: Element, name: string) {
  const button = () =>
    [...host.querySelectorAll('button')].find(
      (each) => each.textContent === name && !each.disabled,
    )
  ;(await until(button)).click()
}

/** Let what is held end, and give its answer time to be acted on. */
async function end() {
  ;(await until(() => held.shift()))()
  await pause(30)
}

test('a delete or a share moves the view that is still up, and no other', async (context) => {
  context.mock.method(window, 'confirm', () => true)
  notes['gone.md'] = 'text'
  const cases = [
    { button: 'Delete', visibility: null, to: null },
    { button: 'Share', visibility: 'private', to: { path: 'gone.md', visibility: 'shared' } },
  ]
  for (const { button, visibility, to } of cases) {
    for (const left of [false, true]) {
      moved = []
      const shown = await view('gone.md', visibility)
      await press(shown.host, button)
      if (left) shown.close()
      await end()
      assert.deepEqual(moved, left ? [] : [to], `${button}, left: ${left}`)
      if (!left) shown.close()
    }
  }
})

test('a new note is opened only for a user who is still where they made it', async (context) => {
  const host = document.body.appendChild(document.createElement('div'))
  const root = createRoot(host)
  context.after(() => {
    root.unmount()
    host.remove()
    window.location.hash = ''
  })
  const HERE = '#/core/notes?location=core'
  window.location.hash = HERE
  root.render(
    createElement(NotesBrowser, {
      scope: { kind: 'core', location: 'core' },
      user: 'os:me',
      route: { section: 'core', page: 'notes', params: { location: 'core' } },
    }),
  )
  async function make() {
    const box = await until(() => host.querySelector<HTMLInputElement>('.new-note input'))
    const value = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value')
    value?.set?.call(box, 'new')
    box.dispatchEvent(new window.Event('input', { bubbles: true }))
    await press(host, 'New note')
  }

  await make()
  window.location.hash = '#/core/health'
  await end()
  assert.equal(window.location.hash, '#/core/health')

  window.location.hash = HERE
  await make()
  await end()
  assert.equal(window.location.hash, `${HERE}&path=new.md`)
})
