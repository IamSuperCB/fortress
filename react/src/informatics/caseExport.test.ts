import assert from 'node:assert/strict'
import test from 'node:test'

import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

import {
  exportedCase,
  exportFileName,
  markdownText,
  toJson,
  toMarkdown,
  toPdfDocument,
} from './caseExport.ts'
import type { CaseRow } from './teaching.ts'
import type { Case } from './types.ts'

const row = (values: Partial<Case> = {}): CaseRow => {
  const entry: Case = {
    id: 'c1',
    title: 'Ring lesion',
    diagnosis: 'Abscess',
    modality: 'MR',
    body_region: null,
    subspecialty: null,
    difficulty: null,
    tags: ['ring', 'DWI'],
    clinical_history: 'Fever.',
    findings: 'Smooth rim.\nRestriction.',
    differential: null,
    teaching_points: null,
    confirmed_by: null,
    references: null,
    patient_id: 'PAT-SECRET',
    mrn_integration_id: 'MRN-SECRET',
    accession_number: 'ACC-SECRET',
    acc_no_integration_id: 'ISSUER-SECRET',
    created: '2026-01-02T12:00:00Z',
    updated: '2026-01-03T12:00:00Z',
    ...values,
  }
  const file = {
    id: 'f1',
    name: 'Call cases',
    author: 'ann',
    mine: false,
    created: '2026-01-01T12:00:00Z',
    cases: [entry],
  }
  return { file, entry }
}

// What a Markdown reader shows: the HTML of GitHub-flavoured Markdown.
const rendered = (markdown: string) =>
  renderToStaticMarkup(createElement(ReactMarkdown, { remarkPlugins: [remarkGfm] }, markdown))

const shown = (markdown: string) =>
  rendered(markdown)
    .replace(/<br\/>\n?/g, '\n')
    .replace(/<\/p>\n<p>/g, '\n\n')
    .replace(/<[^>]*>/g, '')
    .replaceAll('&lt;', '<')
    .replaceAll('&gt;', '>')
    .replaceAll('&quot;', '"')
    .replaceAll('&#x27;', "'")
    .replaceAll('&amp;', '&')
    .replaceAll('\u00a0', ' ')

test('no identifier leaves in any format', () => {
  const all = [
    toJson(row()),
    toMarkdown(row()),
    JSON.stringify(toPdfDocument(row())),
    JSON.stringify(exportedCase(row())),
  ]
  for (const text of all) assert.doesNotMatch(text, /SECRET|patient_id|accession|integration/i)
})

test('JSON holds the named fields, blank ones as null', () => {
  const { created, updated, ...rest } = JSON.parse(toJson(row()))
  assert.deepEqual([created, updated], ['2026-01-02T12:00:00Z', '2026-01-03T12:00:00Z'])
  assert.deepEqual(rest, {
    teaching_file: 'Call cases',
    author: 'ann',
    title: 'Ring lesion',
    diagnosis: 'Abscess',
    modality: 'MR',
    body_region: null,
    subspecialty: null,
    difficulty: null,
    confirmed_by: null,
    tags: ['ring', 'DWI'],
    clinical_history: 'Fever.',
    findings: 'Smooth rim.\nRestriction.',
    differential: null,
    teaching_points: null,
    references: null,
  })
})

test('Markdown has the title, the filled fields and a section for each filled part', () => {
  const markdown = toMarkdown(row())
  assert.match(markdown, /^# Ring lesion\n\nFrom the teaching file "Call cases", by ann\. /)
  assert.match(markdown, /- \*\*Diagnosis:\*\* Abscess\n- \*\*Modality:\*\* MR\n- \*\*Tags:\*\* /)
  assert.match(markdown, /## Clinical history\n\nFever\.\n\n## Imaging findings\n\n/)
  assert.match(markdown, /Smooth rim\.\\\nRestriction\.\n$/)
  assert.doesNotMatch(markdown, /Body region|Differential|References/)
})

test('a case with only a title exports without empty lists or sections', () => {
  const bare = row({ diagnosis: null, modality: null, tags: [], findings: null })
  const markdown = toMarkdown({ ...bare, entry: { ...bare.entry, clinical_history: null } })
  assert.match(markdown, /^# Ring lesion\n\nFrom [^\n]*\n$/)
})

test('Markdown shows typed text as it was typed, with nothing of it read as markup', () => {
  const typed = [
    '# not a heading',
    '- not a list',
    '+ nor this',
    '1. or this',
    '2) nor that',
    '**not bold** and _not italic_ and `not code` and ~~not struck~~',
    '===',
    '---',
    '[not a link](x) ![not an image](y)',
    '<img src=x onerror="alert(1)"> <script>alert(2)</script> &amp; &copy;',
    'a | b',
    ':--|--:',
    '    not a code block, still indented',
    'a backslash \\ at the end \\',
    '',
    '~~~',
    'not a fence',
  ].join('\n')
  const html = rendered(markdownText(typed))
  const tags = new Set([...html.matchAll(/<\/?([a-z0-9]+)/g)].map((found) => found[1]))
  assert.deepEqual([...tags].sort(), ['br', 'p'])
  assert.equal(shown(markdownText(typed)), typed)
})

test('indentation at the start of a paragraph stays too', () => {
  const typed = '    first\n\n\tsecond\n  third'
  assert.equal(shown(markdownText(typed)), '    first\n\n    second\n  third')
  const written = '&nbsp;&nbsp;&nbsp;&nbsp;'
  assert.ok(markdownText(typed).startsWith(`${written}first\n\n${written}second`))
})

test('a web address stays one that works', () => {
  const address = 'https://example.org/a_b_c?x=1&y=2#part'
  const html = rendered(markdownText(`See ${address} for more_`))
  assert.match(html, /<a href="https:\/\/example\.org\/a_b_c\?x=1&amp;y=2#part">/)
  assert.equal(shown(markdownText(`See ${address} for more_`)), `See ${address} for more_`)
})

test('the title and the names cannot make markup either', () => {
  const hostile = row({ title: '<b>T</b> #', diagnosis: '[d](x)' })
  hostile.file.name = '![f](y)'
  hostile.file.author = '<i>a</i>'
  assert.doesNotMatch(rendered(toMarkdown(hostile)), /<(b|i|a|img)[ >]/)
})

test('the PDF holds each text as it is, with tabs as spaces', () => {
  const document = toPdfDocument(row({ references: 'a\tb <x>' }))
  const text = JSON.stringify(document.content)
  const wanted = ['Ring lesion', 'Abscess', 'ring, DWI', 'Clinical history', 'Imaging findings']
  for (const part of [...wanted, 'References', 'a    b <x>']) assert.ok(text.includes(part), part)
  assert.ok(!text.includes('Differential'))
})

test('the PDF spells out what its font cannot print, the other formats keep it', () => {
  const typed = 'A→B, ↑ signal, ♀ 2⅓ ✔\ufe0f ≥ 5 µm α'
  const arrows = row({ title: 'T → U', tags: ['↓'], findings: typed })
  const text = JSON.stringify(toPdfDocument(arrows).content)
  for (const part of ['A->B, (up) signal, (female) 2 1/3 (yes) ≥ 5 µm α', 'T -> U', '(down)']) {
    assert.ok(text.includes(part), part)
  }
  assert.doesNotMatch(text, /[→↑↓♀⅓✔]/)
  assert.equal(JSON.parse(toJson(arrows)).findings, typed)
  assert.ok(toMarkdown(arrows).includes('A→B, ↑ signal'))
})

test('a file is named after the case, without what a name cannot hold', () => {
  assert.equal(exportFileName('Ring-enhancing lesion', 'pdf'), 'Ring-enhancing lesion.pdf')
  assert.equal(exportFileName('../a\\b: "c"?', 'md'), 'a-b- -c.md')
  assert.equal(exportFileName('left\u202Efdp.exe', 'json'), 'left-fdp.exe.json')
  assert.equal(exportFileName(' .. ', 'md'), 'teaching-case.md')
  assert.equal(exportFileName('é'.repeat(200), 'md'), `${'é'.repeat(80)}.md`)
})
