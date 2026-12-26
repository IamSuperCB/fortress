import assert from 'node:assert/strict'
import test from 'node:test'

import { outline, type Entry } from './outline.ts'

type Item = { path: string }

const lines = (entries: Entry<Item>[], depth = 0): string[] =>
  entries.flatMap((entry) => [
    `${'  '.repeat(depth)}${entry.name}${entry.kind === 'folder' ? '/' : ''}`,
    ...(entry.kind === 'folder' ? lines(entry.entries, depth + 1) : []),
  ])

test('paths become folders, which come before notes, in order', () => {
  const paths = ['z.md', 'b/2.md', 'b/10.md', 'A/deep/x.md', 'b/A.md', 'a.md']
  assert.deepEqual(lines(outline(paths.map((path) => ({ path })))), [
    'A/',
    '  deep/',
    '    x.md',
    'b/',
    '  2.md',
    '  10.md',
    '  A.md',
    'a.md',
    'z.md',
  ])
})

test('the same path twice is listed twice', () => {
  assert.equal(outline([{ path: 'a.md' }, { path: 'a.md' }]).length, 2)
})
