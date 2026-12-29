import assert from 'node:assert/strict'
import test from 'node:test'

import remarkGfm from 'remark-gfm'
import remarkParse from 'remark-parse'
import { unified } from 'unified'

import { arrived, placed, receive, type Arrival } from './arrivals.ts'

test('a link goes where it was asked for, or at the end once that place has changed', () => {
  const arrival = { link: '![p](x.png)', before: 'one ' }
  assert.equal(placed('one two', arrival), 'one ![p](x.png)two')
  assert.equal(placed('one two and more', arrival), 'one ![p](x.png)two and more')
  assert.equal(placed('One two', arrival), 'One two![p](x.png)')
  assert.equal(placed('typed', { link: '![p](x.png)', before: '' }), '![p](x.png)typed')
  assert.equal(placed('typed', { link: '![p](x.png)' }), 'typed![p](x.png)')
})

/** Whether the Markdown shows a picture as one: in a paragraph of the note itself. */
function pictured(text: string): boolean {
  const { children } = unified().use(remarkParse).use(remarkGfm).parse(text)
  return children.some(
    (block) => block.type === 'paragraph' && block.children.some((part) => part.type === 'image'),
  )
}

test('a link put after a table or a code block does not become part of it', () => {
  const ends = [
    '|a|\n|-|\n|1|',
    '|a|\n|-|\n|1|\n',
    'a|b\n-|-\n1|2\n',
    '```\ncode\n```',
    '~~~\ncode\n~~~\n',
    '    code',
    '<div>\n</div>\n',
  ]
  for (const text of ends) {
    for (const before of [undefined, text]) {
      const result = placed(text, { link: '![p](x.png)', before })
      assert.ok(result.startsWith(text) && pictured(result), JSON.stringify(result))
    }
  }
})

test('what arrives is taken once, by the view that is up or the next one', () => {
  const taken: string[] = []
  const take = (arrivals: Arrival[]) => taken.push(...arrivals.map((each) => each.link))
  arrived('note', { link: 'early', before: '' })
  const end = receive('note', take)
  arrived('note', { link: 'while up', before: '' })
  arrived('another', { link: 'elsewhere', before: '' })
  end()
  arrived('note', { link: 'while away', before: '' })
  assert.deepEqual(taken, ['early', 'while up'])
  receive('note', take)()
  receive('note', take)()
  assert.deepEqual(taken, ['early', 'while up', 'while away'])
})

test('a view that ends after the next began leaves the next in place', () => {
  const taken: string[] = []
  const endOld = receive('twice', () => taken.push('old'))
  const endNew = receive('twice', () => taken.push('new'))
  endOld()
  arrived('twice', { link: 'x', before: '' })
  assert.deepEqual(taken, ['new'])
  endNew()
})
