import assert from 'node:assert/strict'
import test from 'node:test'

import '../dom.ts'

const { createRich } = await import('./rich.ts')

/** Markdown that a serializer left to itself would write differently. */
const DOCUMENTS = {
  lists: '- one\n- two\n\n+ three\n\n1) four\n2) five\n\n- [x] done\n- [ ] not\n',
  table: '|a|b|\n|-|-|\n|1|2|\n',
  'reference links': '[one][r] and [r]\n\n[r]: https://example.com/x "title"\n',
  footnotes: 'A claim.[^1]\n\n[^1]: Its source.\n',
  html: '<b>bold</b> and <!-- a comment -->\n\n<div>\n  <p>block</p>\n</div>\n',
  code: '```js\nconst a = 1\n```\n\n~~~\ntilde\n~~~\n\n    indented\n',
  headings: 'Setext\n======\n\n## Closed ##\n',
  'line breaks': 'two spaces  \nand a backslash\\\nthen the end\n',
  emphasis: '_one_ __two__ *three* **four** ~~five~~\n',
  characters: 'It costs $5 to $10, a_b_c, 2 * 3, <https://example.com> and \\# not a heading\n',
  pictures: '![a picture](a.md.assets/p%201.png "Title") and ![](x.png)\n',
  'front matter': '---\ntitle: x\ntags: [a, b]\n---\n\nText.\n',
  quotes: '> one\n> > two\n\n***\n\n___\n',
  'blank lines': '\n\nfirst\n\n\n\nsecond\n\n\n',
  'no final newline': 'last line',
  'byte order mark': '\uFEFF# Title\n\nText.\n',
  empty: '',
}

async function opened(
  content: string,
  show: (src: string) => Promise<string> | string = String,
  onChange: (markdown: string) => void = () => {},
  upload = async (_: File) => ({
    src: 'a.md.assets/new.png',
    alt: 'new',
    link: '![new](a.md.assets/new.png)',
  }),
) {
  const root = document.body.appendChild(document.createElement('div'))
  const rich = createRich(root, {
    content,
    show,
    upload,
    late: () => {},
    onChange,
  })
  await rich.ready
  return rich
}

const editorOf = () =>
  document.body.lastElementChild?.querySelector<HTMLElement>('.ProseMirror') as HTMLElement

/** Put text in where the cursor is. */
function typeIn(text: string) {
  const clipboardData = { files: [], getData: (type: string) => (type === 'text/plain' ? text : '') }
  const init = { bubbles: true, cancelable: true, clipboardData }
  editorOf().dispatchEvent(new ClipboardEvent('paste', init as unknown as ClipboardEventInit))
}

for (const [name, content] of Object.entries(DOCUMENTS)) {
  test(`a document that was not edited keeps its exact text: ${name}`, async () => {
    const rich = await opened(content)
    assert.equal(rich.markdown(), content)
    await rich.destroy()
  })
}

test('an edit leaves the text of the other blocks as it was', async () => {
  const rest = Object.values(DOCUMENTS).slice(0, 6).join('\n')
  const rich = await opened(`Start.\n\n${rest}`)
  // A picture at the cursor, which is at the start.
  editorOf().focus()
  await rich.add(new window.File(['x'], 'new.png', { type: 'image/png' }))
  assert.equal(rich.markdown(), `![new](a.md.assets/new.png)Start.\n\n${rest}`)
  await rich.destroy()
})

test('a picture’s address in the note never reaches the page', async () => {
  let answer = (_: string) => {}
  const rich = await opened('![t](https://tracker.invalid/p.png)\n', () => {
    return new Promise<string>((resolve) => (answer = resolve))
  })
  const picture = document.body.lastElementChild?.querySelector('img[alt=t]')
  assert.equal(picture?.getAttribute('src'), null)
  answer('data:image/png;base64,AA==')
  await new Promise((resolve) => setTimeout(resolve, 0))
  assert.equal(picture?.getAttribute('src'), 'data:image/png;base64,AA==')
  await rich.destroy()
})

test('the cursor is put back once the editor takes edits again, unless it moved on', async () => {
  const rich = await opened('Text.\n')
  const editor = document.body.lastElementChild?.querySelector<HTMLElement>('.ProseMirror')
  assert.ok(editor)
  const elsewhere = document.body.appendChild(document.createElement('input'))
  /** Stop edits and start them again. A browser drops the cursor between the two. */
  const save = (meanwhile: () => void) => {
    editor.focus()
    rich.setReadOnly(true)
    editor.blur()
    meanwhile()
    rich.setReadOnly(false)
  }
  save(() => {})
  assert.ok(document.activeElement === editor, 'the cursor was not put back')
  save(() => elsewhere.focus())
  assert.ok(document.activeElement === elsewhere, 'the cursor was taken back')
  elsewhere.remove()
  await rich.destroy()
})

const pause = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))
const file = () => new window.File(['x'], 'new.png', { type: 'image/png' })

test('a pasted picture’s address never reaches an element of the page', async () => {
  const asked: string[] = []
  const set = window.Element.prototype.setAttribute
  window.Element.prototype.setAttribute = function (name: string, value: string) {
    // Only a picture element of the page's own document asks for its address.
    if (this.tagName === 'IMG' && name === 'src' && this.ownerDocument === document) {
      asked.push(value)
    }
    set.call(this, name, value)
  }
  const rich = await opened('Start.\n', () => 'data:,')
  const data = 'see ![x](https://elsewhere.invalid/p.png) here'
  const clipboardData = {
    files: [],
    getData: (type: string) => (type === 'text/plain' ? data : ''),
  }
  const init = { bubbles: true, cancelable: true, clipboardData }
  document.body.lastElementChild
    ?.querySelector('.ProseMirror')
    ?.dispatchEvent(new ClipboardEvent('paste', init as unknown as ClipboardEventInit))
  window.Element.prototype.setAttribute = set
  assert.deepEqual(asked, [])
  assert.match(rich.markdown(), /see !\[x\]\(https:\/\/elsewhere\.invalid\/p\.png/)
  await rich.destroy()
})

test('what was typed can be had before the pause is over, and is told once', async () => {
  const told: string[] = []
  const rich = await opened('Text.\n', String, (markdown) => told.push(markdown))
  rich.flush()
  assert.deepEqual(told, [])
  typeIn('new ')
  rich.flush()
  assert.deepEqual(told, ['newText.\n'])
  await pause(300)
  assert.equal(told.length, 1)
  await rich.destroy()
})

test('a large note is written out after a longer pause than a small one', async () => {
  for (const [content, soon] of [
    ['Short.\n', 1],
    [`${'Long. '.repeat(5000)}\n`, 0],
  ] as const) {
    let told = 0
    const rich = await opened(content, String, () => (told += 1))
    typeIn('x')
    await pause(500)
    assert.equal(told, soon)
    await pause(1000)
    assert.equal(told, 1)
    await rich.destroy()
  }
})

test('a picture put in is told at once, without waiting for a pause', async () => {
  const told: string[] = []
  const rich = await opened('Text.\n', String, (markdown) => told.push(markdown))
  await rich.add(file())
  assert.equal(told.length, 1)
  await rich.destroy()
})

const named = (name: string) => new window.File(['x'], name, { type: 'image/png' })

/** A note whose uploads end when the test says so, in whichever order. */
async function uploading(content: string, cursor = true) {
  const ends: (() => void)[] = []
  const rich = await opened(content, String, () => {}, (picked) => {
    const src = `a.md.assets/${picked.name}`
    return new Promise((resolve) => ends.push(() => resolve({ src, alt: '', link: '' })))
  })
  if (cursor) editorOf().focus()
  return { rich, end: (which: number) => ends[which]?.() }
}

test('a picture goes where it was asked for, though the typing went on', async () => {
  const { rich, end } = await uploading('One.\n')
  typeIn('AB')
  const added = rich.add(named('p.png'))
  typeIn('CD')
  end(0)
  await added
  assert.equal(rich.markdown(), 'AB![](a.md.assets/p.png)CDOne.\n')
  await rich.destroy()
})

test('a picture replaces nothing, whatever is selected when its upload ends', async () => {
  const { rich, end } = await uploading('One.\n\nTwo.\n')
  const added = rich.add(named('p.png'))
  // Everything selected, as with Ctrl+A, which the test page does not do by itself.
  const range = document.createRange()
  range.selectNodeContents(editorOf())
  window.getSelection()?.removeAllRanges()
  window.getSelection()?.addRange(range)
  document.dispatchEvent(new window.Event('selectionchange'))
  end(0)
  await added
  assert.match(rich.markdown(), /One\.[\s\S]*Two\./)
  assert.match(rich.markdown(), /p\.png/)
  await rich.destroy()
})

test('pictures asked for one after the other keep that order, whichever is up first', async () => {
  for (const order of [
    [0, 1],
    [1, 0],
  ]) {
    const { rich, end } = await uploading('Text.\n')
    const added = [rich.add(named('one.png')), rich.add(named('two.png'))]
    for (const which of order) {
      end(which)
      await added[which]
    }
    const wanted = '![](a.md.assets/one.png)![](a.md.assets/two.png)Text.\n'
    assert.equal(rich.markdown(), wanted, `ended in the order ${order}`)
    await rich.destroy()
  }
})

test('and so do those asked for before the cursor was put anywhere', async () => {
  const { rich, end } = await uploading('Text.\n', false)
  const added = [rich.add(named('one.png')), rich.add(named('two.png'))]
  for (const which of [1, 0]) {
    end(which)
    await added[which]
  }
  assert.match(rich.markdown(), /^Text\.[\s\S]*one\.png[\s\S]*two\.png/)
  await rich.destroy()
})

test('with no cursor put yet, a picture goes at the end and front matter stays', async () => {
  for (const content of ['---\ntitle: x\n---\n\nText.\n', '---\n\nText.\n']) {
    const rich = await opened(content)
    await rich.add(file())
    const saved = rich.markdown()
    assert.ok(saved.startsWith(content.trimEnd()), saved)
    assert.match(saved, /!\[new\]\(a\.md\.assets\/new\.png\)\n?$/)
    await rich.destroy()
  }
})

test('a picture asked for inside a code block goes after it, and the code stays whole', async () => {
  const rich = await opened('```\ncode\n```\n\nText.\n')
  editorOf().focus()
  await rich.add(file())
  assert.ok(rich.markdown().startsWith('```\ncode\n```\n'), rich.markdown())
  assert.match(rich.markdown(), /new\.png[\s\S]*Text\./)
  await rich.destroy()
})

/** Paste picture files, or drop them on the editor. */
function give(how: 'paste' | 'drop', files: File[]) {
  const carried = { files, getData: () => '', types: ['Files'] }
  if (how === 'paste') {
    const init = { bubbles: true, cancelable: true, clipboardData: carried }
    editorOf().dispatchEvent(new ClipboardEvent('paste', init as unknown as ClipboardEventInit))
    return
  }
  const event = new DragEvent('drop', { bubbles: true, cancelable: true })
  Object.defineProperty(event, 'dataTransfer', { value: carried })
  // The test page lays nothing out, so it is told what is under the pointer: the end of the
  // first paragraph.
  const first = editorOf().querySelector('p') as HTMLElement
  const under = {
    elementFromPoint: () => first,
    caretPositionFromPoint: () => ({ offsetNode: first, offset: 1 }),
  }
  for (const [name, value] of Object.entries(under))
    Object.defineProperty(document, name, { configurable: true, value })
  const range = window.Range.prototype as unknown as Record<string, unknown>
  range.getClientRects = () => []
  range.getBoundingClientRect = () => new window.DOMRect()
  editorOf().dispatchEvent(event)
  delete range.getClientRects
  delete range.getBoundingClientRect
  for (const name of Object.keys(under)) delete (document as unknown as Record<string, unknown>)[name]
}

for (const how of ['paste', 'drop'] as const) {
  test(`${how}: a picture is kept though the text around it is replaced meanwhile`, async () => {
    const { rich, end } = await uploading('One.\n\nTwo.\n')
    give(how, [named('p.png')])
    await pause(20)
    const range = document.createRange()
    range.selectNodeContents(editorOf())
    window.getSelection()?.removeAllRanges()
    window.getSelection()?.addRange(range)
    document.dispatchEvent(new window.Event('selectionchange'))
    typeIn('New')
    assert.doesNotMatch(rich.markdown(), /One|Two/)
    end(0)
    await pause(50)
    assert.match(rich.markdown(), /New/)
    assert.match(rich.markdown(), /!\[\]\(a\.md\.assets\/p\.png\)/)
    await rich.destroy()
  })
}

test('a dropped picture goes where it was dropped', async () => {
  const { rich, end } = await uploading('One.\n\nTwo.\n')
  give('drop', [named('p.png')])
  await pause(20)
  end(0)
  await pause(50)
  assert.equal(rich.markdown(), 'One.![](a.md.assets/p.png)\n\nTwo.\n')
  await rich.destroy()
})

test('a pasted picture on its way is said to be, and no longer once it is in', async () => {
  const { rich, end } = await uploading('One.\n')
  give('paste', [named('p.png')])
  await pause(20)
  assert.match(editorOf().textContent ?? '', /Upload in progress/)
  end(0)
  await pause(50)
  assert.doesNotMatch(editorOf().textContent ?? '', /Upload in progress/)
  await rich.destroy()
})

test('a picture dragged within the editor takes no file with it', async () => {
  const rich = await opened('![a](x.png) and text\n', () => 'data:,')
  let files = [file()]
  // What a browser puts on the drag of a picture, as far as the editor asks.
  const dataTransfer = {
    get files() {
      return files
    },
    items: { clear: () => (files = []) },
    clearData: () => {},
    setData: () => {},
    effectAllowed: 'all',
  }
  const event = new window.Event('dragstart', { bubbles: true, cancelable: true })
  Object.defineProperty(event, 'dataTransfer', { value: dataTransfer })
  editorOf().querySelector('img[alt=a]')?.dispatchEvent(event)
  assert.equal(files.length, 0)
  await rich.destroy()
})

test('one that was retired takes no picture, and tells of nothing', async () => {
  let answer = () => {}
  const late: string[] = []
  const heard: string[] = []
  const root = document.body.appendChild(document.createElement('div'))
  const rich = createRich(root, {
    content: 'Hello\n',
    show: String,
    upload: () => {
      const picture = { src: 'a.png', alt: '', link: '![](a.png)' }
      return new Promise((resolve) => (answer = () => resolve(picture)))
    },
    late: (picture) => late.push(picture.link),
    onChange: (markdown) => heard.push(markdown),
  })
  await rich.ready
  typeIn('x')
  const added = rich.add(new window.File(['x'], 'a.png', { type: 'image/png' }))
  rich.retire()
  answer()
  await added
  // Longer than the pause after which what was typed is told.
  await new Promise((resolve) => setTimeout(resolve, 300))
  assert.deepEqual(late, ['![](a.png)'])
  assert.deepEqual(heard, [])
  await rich.destroy()
})
