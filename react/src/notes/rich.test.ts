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

async function opened(content: string, show: (src: string) => Promise<string> | string = String) {
  const root = document.body.appendChild(document.createElement('div'))
  const rich = createRich(root, {
    content,
    show,
    upload: async () => ({ src: 'a.md.assets/new.png', alt: 'new' }),
    onChange: () => {},
  })
  await rich.ready
  return rich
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
