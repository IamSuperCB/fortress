/** What the formatting bar does to the note, and says of the cursor. */
import assert from 'node:assert/strict'
import test from 'node:test'

import { window } from '../dom.ts'
import {
  commandFor,
  formatAt,
  nameLanguage,
  UNPLACED,
  type Action,
  type Format,
} from './format.ts'

const { createRich } = await import('./rich.ts')
const { defaultValueCtx, Editor, editorViewCtx, rootCtx, serializerCtx } =
  await import('@milkdown/kit/core')
const { commonmark } = await import('@milkdown/kit/preset/commonmark')
const { gfm } = await import('@milkdown/kit/preset/gfm')
const { NodeSelection } = await import('@milkdown/kit/prose/state')

/** An editor, what it last reported of the cursor, and ways to put the cursor in it. */
async function opened(content: string) {
  const root = document.body.appendChild(document.createElement('div'))
  let format: Format = UNPLACED
  const rich = createRich(root, {
    content,
    show: String,
    upload: async () => null,
    late: () => {},
    onChange: () => {},
    onFormat: (now) => (format = now),
  })
  await rich.ready
  const editor = root.querySelector<HTMLElement>('.ProseMirror') as HTMLElement

  /** Where the editor's text first holds `part`. */
  function find(part: string): [Text, number] {
    const walker = document.createTreeWalker(editor, NodeFilter.SHOW_TEXT)
    while (walker.nextNode()) {
      const node = walker.currentNode as Text
      if (node.data.includes(part)) return [node, node.data.indexOf(part)]
    }
    assert.fail(`no text: ${part}`)
  }

  function select([start, from]: [Text, number], [end, to]: [Text, number]) {
    editor.focus()
    const range = document.createRange()
    range.setStart(start, from)
    range.setEnd(end, to)
    window.getSelection()?.removeAllRanges()
    window.getSelection()?.addRange(range)
    document.dispatchEvent(new window.Event('selectionchange'))
  }

  return {
    ...rich,
    editor,
    format: () => format,
    /** Put the cursor before `part`. */
    cursor: (part: string) => select(find(part), find(part)),
    /** Select from the start of `first` to the end of `last`. */
    select(first: string, last = first) {
      const [end, to] = find(last)
      select(find(first), [end, to + last.length])
    },
    /** Put text in where the cursor is. */
    type(text: string) {
      const data = (type: string) => (type === 'text/plain' ? text : '')
      const clipboardData = { files: [], getData: data }
      const init = { bubbles: true, cancelable: true, clipboardData }
      editor.dispatchEvent(new ClipboardEvent('paste', init as unknown as ClipboardEventInit))
    },
    async close() {
      await rich.destroy()
      root.remove()
    },
  }
}

/** Written as the editor would not write it, so that a rewrite of a neighbour shows. */
const around = (middle: string) => `Title\n=====\n\n${middle}\n\n+ kept  item\n`

const BLOCK_CHANGES: [Action, string, Action][] = [
  ['h2', '## plain text', 'paragraph'],
  ['bullet', '* plain text', 'bullet'],
  ['ordered', '1. plain text', 'ordered'],
  ['task', '* [ ] plain text', 'task'],
  ['quote', '> plain text', 'quote'],
  ['codeBlock', '```\nplain text\n```', 'codeBlock'],
]

for (const [action, written, back] of BLOCK_CHANGES) {
  test(`${action} changes the block at the cursor, no other, and can be taken back`, async () => {
    const rich = await opened(around('plain text'))
    rich.cursor('text')
    rich.apply(action)
    assert.equal(rich.markdown(), around(written))
    assert.ok(rich.format().block === action || rich.format().on.includes(action))
    rich.apply(back)
    assert.equal(rich.markdown(), around('plain text'))
    await rich.close()
  })
}

const MARKS: [Action, string][] = [
  ['bold', '**plain** text'],
  ['italic', '*plain* text'],
  ['strikethrough', '~~plain~~ text'],
  ['code', '`plain` text'],
]

for (const [action, written] of MARKS) {
  test(`${action} marks the selected text, and takes the mark off again`, async () => {
    const rich = await opened(around('plain text'))
    rich.select('plain')
    rich.apply(action)
    assert.equal(rich.markdown(), around(written))
    assert.deepEqual(rich.format().on, [action])
    rich.apply(action)
    assert.equal(rich.markdown(), around('plain text'))
    await rich.close()
  })
}

test('with nothing selected, a mark is for what is typed next', async () => {
  const rich = await opened('text\n')
  rich.cursor('text')
  rich.apply('bold')
  assert.deepEqual(rich.format().on, ['bold'])
  rich.type('new')
  assert.equal(rich.markdown(), '**new**text\n')
  await rich.close()
})

test('a table goes after the block, with the cursor in it, and the selection stays', async () => {
  const rich = await opened('keep these words\n\nafter\n')
  rich.select('these')
  rich.apply('table')
  rich.type('x')
  assert.match(rich.markdown(), /^keep these words\n\n\| x +\|[^]*\| :-[^]*\|\n\nafter\n$/)
  await rich.close()
})

test('a divider has the cursor on a new line after it, when nothing else is there', async () => {
  const rich = await opened('text\n')
  rich.cursor('text')
  rich.apply('divider')
  rich.type('more')
  assert.equal(rich.markdown(), 'text\n\n***\n\nmore\n')
  await rich.close()
})

test('and before other blocks adds no empty line to the file', async () => {
  const rich = await opened('text\n\n+ kept\n')
  rich.cursor('text')
  rich.apply('divider')
  assert.equal(rich.markdown(), 'text\n\n***\n\n+ kept\n')
  await rich.close()
})

test('with no cursor put yet, the change is at the end and front matter stays', async () => {
  const content = '---\ntitle: x\n---\n\nText.\n'
  const rich = await opened(content)
  rich.apply('table')
  assert.ok(rich.markdown().startsWith(`${content}\n|`), rich.markdown())
  await rich.close()
})

test('a block made code and back keeps its lines', async () => {
  const rich = await opened('one\ntwo\n\nafter\n')
  rich.cursor('one')
  rich.apply('codeBlock')
  assert.equal(rich.markdown(), '```\none\ntwo\n```\n\nafter\n')
  rich.apply('paragraph')
  assert.equal(rich.markdown(), 'one\\\ntwo\n\nafter\n')
  rich.apply('codeBlock')
  assert.equal(rich.markdown(), '```\none\ntwo\n```\n\nafter\n')
  await rich.close()
})

test('and by the editor’s own shortcut', async () => {
  const rich = await opened('one\ntwo\n')
  rich.cursor('one')
  const keys = { key: 'c', code: 'KeyC', ctrlKey: true, altKey: true }
  const init = { ...keys, bubbles: true, cancelable: true }
  rich.editor.dispatchEvent(new window.KeyboardEvent('keydown', init))
  assert.equal(rich.markdown(), '```\none\ntwo\n```\n')
  await rich.close()
})

test('selected paragraphs become one code block, a line each', async () => {
  const rich = await opened('npm install\n\nnpm test\n\nafter\n')
  rich.select('install', 'npm test')
  rich.apply('codeBlock')
  assert.equal(rich.markdown(), '```\nnpm install\nnpm test\n```\n\nafter\n')
  await rich.close()
})

test('what the cursor is in is reported as it moves', async () => {
  const content = '## Head\n\n**bold** and [a link](https://example.invalid)\n\n* item\n'
  const rich = await opened(content)
  assert.deepEqual(rich.format(), UNPLACED)
  rich.cursor('ead')
  assert.equal(rich.format().block, 'h2')
  rich.cursor('old')
  assert.equal(rich.format().block, 'paragraph')
  assert.deepEqual(rich.format().on, ['bold'])
  rich.cursor('link')
  assert.deepEqual(rich.format().on, ['link'])
  rich.cursor('tem')
  assert.deepEqual(rich.format().on, ['bullet'])
  assert.ok(rich.format().off.includes('h1'))
  await rich.close()
})

test('what can’t be done at the cursor is reported, and changes nothing', async () => {
  const content = '| h |\n| - |\n| cell |\n\nsee ![x](x.png) here\n'
  const rich = await opened(content)
  rich.cursor('cell')
  for (const action of ['h1', 'bullet', 'quote', 'codeBlock'] as const) {
    assert.ok(rich.format().off.includes(action), action)
    rich.apply(action)
  }
  // A code block would drop the picture.
  rich.cursor('see')
  assert.ok(rich.format().off.includes('codeBlock'))
  rich.apply('codeBlock')
  assert.equal(rich.markdown(), content)
  await rich.close()
})

test('the link the cursor is in is taken off', async () => {
  const rich = await opened('a [linked word](https://example.invalid) b\n')
  rich.cursor('word')
  rich.apply('link')
  assert.equal(rich.markdown(), 'a linked word b\n')
  assert.ok(rich.format().off.includes('link'), 'there is nothing left to take off')
  await rich.close()
})

test('an editor that takes no edits is not changed', async () => {
  const rich = await opened('text\n')
  rich.cursor('text')
  rich.setReadOnly(true)
  rich.apply('h1')
  assert.equal(rich.markdown(), 'text\n')
  rich.setReadOnly(false)
  rich.apply('h1')
  assert.equal(rich.markdown(), '# text\n')
  rich.retire()
  rich.apply('h2')
  assert.ok(!rich.editor.querySelector('h2'), 'one that was retired was changed')
  await rich.close()
})

const fenced = (name: string) => `\`\`\`${name}\nx = 1\n\`\`\``

test('the language of a code block is reported in it, and nowhere else', async () => {
  const rich = await opened(`${fenced('py')}\n\n\`\`\`\nbare\n\`\`\`\n\ntext\n`)
  rich.cursor('x = 1')
  assert.equal(rich.format().language, 'py')
  rich.cursor('bare')
  assert.equal(rich.format().language, '')
  rich.cursor('text')
  assert.equal(rich.format().language, null)
  // A selection that goes on past the block is not in it.
  rich.select('bare', 'text')
  assert.equal(rich.format().language, null)
  await rich.close()
})

test('a code block selected whole, as by its handle, is named and unmade like any other', async () => {
  const root = document.body.appendChild(document.createElement('div'))
  const editor = await Editor.make()
    .config((ctx) => {
      ctx.set(rootCtx, root)
      ctx.set(defaultValueCtx, `${fenced('py')}\n`)
    })
    .use(commonmark)
    .use(gfm)
    .create()
  editor.action((ctx) => {
    const view = ctx.get(editorViewCtx)
    const written = () => ctx.get(serializerCtx)(view.state.doc)
    const whole = () =>
      view.dispatch(view.state.tr.setSelection(NodeSelection.create(view.state.doc, 0)))
    whole()
    assert.equal(formatAt(ctx, view.state).language, 'py')
    nameLanguage(ctx, 'bash')(view.state, view.dispatch, view)
    assert.equal(written(), `${fenced('bash')}\n`)
    // Its lit button takes the code block off, rather than making it anew without its language.
    whole()
    commandFor(ctx, 'codeBlock')(view.state, view.dispatch, view)
    assert.equal(written(), 'x = 1\n')
  })
  await editor.destroy()
  root.remove()
})

test('naming the language rewrites that block only, and no name takes it off', async () => {
  const rich = await opened(around(fenced('')))
  rich.cursor('x = 1')
  rich.setLanguage('c++')
  assert.equal(rich.format().language, 'c++')
  assert.equal(rich.markdown(), around(fenced('c++')))
  // A fence takes neither a space nor a backtick.
  rich.setLanguage(' py`thon ')
  assert.equal(rich.markdown(), around(fenced('python')))
  rich.setLanguage('')
  assert.equal(rich.markdown(), around(fenced('')))
  await rich.close()
})

test('no language is named outside a code block, or while no edits are taken', async () => {
  const content = `${fenced('')}\n\ntext\n`
  const rich = await opened(content)
  // The editor starts with its own cursor in the first block, which nobody put there.
  rich.setLanguage('python')
  rich.cursor('text')
  rich.setLanguage('python')
  assert.equal(rich.markdown(), content)
  // Not at the very start, where the editor takes a jump just after focus for the browser's own.
  rich.cursor('= 1')
  rich.setReadOnly(true)
  rich.setLanguage('python')
  assert.equal(rich.markdown(), content)
  rich.setReadOnly(false)
  rich.setLanguage('python')
  assert.equal(rich.markdown(), `${fenced('python')}\n\ntext\n`)
  await rich.close()
})
