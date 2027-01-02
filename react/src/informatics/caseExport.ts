/** Taking a teaching case out of the app, as Markdown, PDF or JSON.
 *
 * An exported file can be passed to anyone, so it holds what a case teaches and never its
 * identifiers: all three formats are made from `exportedCase`, which names every field that
 * leaves. */
import type { TDocumentDefinitions } from 'pdfmake/interfaces'

import { PICK_LISTS, WRITE_UP, type CaseRow } from './teaching.ts'

export const FORMATS = [
  { id: 'md', label: 'Markdown', type: 'text/markdown' },
  { id: 'pdf', label: 'PDF', type: 'application/pdf' },
  { id: 'json', label: 'JSON', type: 'application/json' },
] as const

export type Format = (typeof FORMATS)[number]['id']

export function exportedCase({ file, entry }: CaseRow) {
  return {
    teaching_file: file.name,
    author: file.author,
    title: entry.title,
    diagnosis: entry.diagnosis,
    modality: entry.modality,
    body_region: entry.body_region,
    subspecialty: entry.subspecialty,
    difficulty: entry.difficulty,
    confirmed_by: entry.confirmed_by,
    tags: [...entry.tags],
    clinical_history: entry.clinical_history,
    findings: entry.findings,
    differential: entry.differential,
    teaching_points: entry.teaching_points,
    references: entry.references,
    created: entry.created,
    updated: entry.updated,
  }
}

type Exported = ReturnType<typeof exportedCase>
type Labelled = [label: string, value: string]

const filled = (pairs: [string, string | null][]): Labelled[] =>
  pairs.filter((pair): pair is Labelled => Boolean(pair[1]))

/** The short fields that are filled, as the case view lists them. */
function facts(shared: Exported): Labelled[] {
  return filled([
    ['Diagnosis', shared.diagnosis],
    ...PICK_LISTS.map(([name, label]): [string, string | null] => [label, shared[name]]),
    ['Tags', shared.tags.join(', ')],
  ])
}

function writeUp(shared: Exported): Labelled[] {
  return filled(WRITE_UP.map(([name, label]) => [label, shared[name]]))
}

function source(shared: Exported): string {
  const changed = new Date(shared.updated).toLocaleDateString() // as the case view writes it
  return (
    `From the teaching file "${shared.teaching_file}", by ${shared.author}. ` +
    `Last changed ${changed}.`
  )
}

export function toJson(row: CaseRow): string {
  return `${JSON.stringify(exportedCase(row), null, 2)}\n`
}

/** A web address in typed text. */
const ADDRESS = /(https?:\/\/[^\s<>\\`]+)/

/** Whether it ends with a `)` that closes no `(` of its own. */
const unopened = (text: string) =>
  text.endsWith(')') && text.split(')').length > text.split('(').length

/** The address in what was found: up to a `]` that closes no `[` of its own, and without the
 * punctuation of the sentence around it. */
function addressIn(found: string): string {
  let open = 0
  let end = 0
  for (; end < found.length; end++) {
    if (found[end] === '[') open++
    else if (found[end] === ']' && !open--) break
  }
  let address = found.slice(0, end)
  while (/[?!.,:;*_~'"]$/.test(address) || unopened(address)) address = address.slice(0, -1)
  return address
}

/** Text with nothing of it read as markup, and web addresses that still work. `after` is what
 * will be written next. */
function asTyped(text: string, after: string): string {
  const parts = text.split(ADDRESS)
  return parts
    .map((part, index) => {
      if (!(index % 2)) return part.replace(/[\\`*_[\]<>&~|#]/g, '\\$&')
      const next = parts[index + 1] || after
      // A bare address would take in the backslash of what is escaped right after it, and
      // brackets in one can be read as a link or a picture. As <address>, it is read whole.
      if (!/[[\]]/.test(part) && !/^[<>\\`]/.test(next)) return part
      const address = addressIn(part)
      return `<${address}>${asTyped(part.slice(address.length), next)}`
    })
    .join('')
}

/** One line of typed text as Markdown that shows it as typed: nothing in it is read as markup,
 * and its indentation stays. */
function markdownLine(line: string, index: number, lines: string[]): string {
  const indent = /^[ \t]*/.exec(line)?.[0] ?? ''
  const broken = index < lines.length - 1 ? '\\' : '' // what ends a line that another follows
  const body = asTyped(line.slice(indent.length), broken)
    .replace(/^[=+\-:]/, '\\$&') // a list, a rule or an underlined heading
    .replace(/^(\d+)([.)])/, '$1\\$2') // a numbered list
  // Some readers trim even a no-break space off the start of a paragraph, but not the entity.
  const space = index === 0 ? '&nbsp;' : '\u00a0'
  return indent.replaceAll('\t', '    ').replaceAll(' ', space) + body
}

/** Typed text as Markdown: blank lines part paragraphs, and every other line stays a line. */
export function markdownText(text: string): string {
  return text
    .split(/\n(?:[ \t]*\n)+/)
    .map((paragraph) => paragraph.split('\n').map(markdownLine).join('\\\n'))
    .join('\n\n')
}

export function toMarkdown(row: CaseRow): string {
  const shared = exportedCase(row)
  const listed = facts(shared)
    .map(([label, value]) => `- **${label}:** ${markdownText(value)}`)
    .join('\n')
  const blocks = [
    `# ${markdownText(shared.title)}`,
    markdownText(source(shared)),
    listed,
    ...writeUp(shared).map(([label, text]) => `## ${label}\n\n${markdownText(text)}`),
  ]
  return `${blocks.filter(Boolean).join('\n\n')}\n`
}

/** What reports are likely to use and the PDF's font (Roboto) has no shape for, written out in
 * characters it has. Markdown and JSON keep the originals. */
const SPELLED: Record<string, string> = {
  '→': '->',
  '⟶': '->',
  '←': '<-',
  '↔': '<->',
  '⇒': '==>',
  '⇐': '<==',
  '⇔': '<==>',
  '↑': '(up)',
  '↗': '(up)',
  '↓': '(down)',
  '↘': '(down)',
  '↕': '(up/down)',
  '∼': '~',
  '≅': '≈',
  '≡': '==',
  '≪': '<<',
  '≫': '>>',
  '∓': '-/+',
  '∝': '(proportional to)',
  '∅': 'ø',
  '⌀': 'ø',
  '♀': '(female)',
  '♂': '(male)',
  '⅓': '1/3',
  '⅔': '2/3',
  '✓': '(yes)',
  '✔': '(yes)',
  '✗': '(no)',
  '★': '*',
  '‣': '•',
  '◦': '•',
}
const UNPRINTABLE = new RegExp(`[${Object.keys(SPELLED).join('')}]`, 'g')

function printed(text: string): string {
  return text
    .replaceAll('\t', '    ') // the font has no tab
    .replaceAll('\ufe0f', '') // nor the mark that asks for a symbol's emoji form
    .replace(/(\d)(?=[⅓⅔])/g, '$1 ') // 2⅓ is not 21/3
    .replace(UNPRINTABLE, (found) => SPELLED[found] ?? found)
}

/** fontkit takes an object that switches features off; pdfmake's types know only the list
 * that switches them on. */
const NO_LIGATURES = { liga: false } as unknown as []

/** The PDF's pages, as pdfmake takes them. Every text is a plain string, printed as it is. */
export function toPdfDocument(row: CaseRow): TDocumentDefinitions {
  const shared = exportedCase(row)
  const listed = facts(shared)
  return {
    info: { title: shared.title },
    pageSize: 'A4',
    pageMargins: [50, 50, 50, 60],
    // Without ligatures: pdfmake records a joined "fi" or "fl" as one letter, so copying or
    // searching the PDF would lose the other.
    defaultStyle: { fontSize: 11, lineHeight: 1.2, fontFeatures: NO_LIGATURES },
    styles: {
      title: { fontSize: 18, bold: true, margin: [0, 0, 0, 4] },
      source: { fontSize: 9, color: '#555555', margin: [0, 0, 0, 10] },
      heading: { fontSize: 12, bold: true, margin: [0, 12, 0, 4] },
    },
    content: [
      { text: printed(shared.title), style: 'title' },
      { text: printed(source(shared)), style: 'source' },
      ...(listed.length
        ? [
            {
              layout: 'noBorders',
              table: {
                widths: ['auto', '*'],
                body: listed.map(([label, value]) => [
                  { text: label, bold: true },
                  { text: printed(value) },
                ]),
              },
            },
          ]
        : []),
      ...writeUp(shared).flatMap(([label, text]) => [
        { text: label, style: 'heading', headlineLevel: 1 },
        { text: printed(text), preserveLeadingSpaces: true },
      ]),
    ],
    footer: (page: number, pages: number) => ({
      text: `${page} / ${pages}`,
      alignment: 'center',
      fontSize: 9,
    }),
    // A heading does not end a page: it goes over with its text.
    pageBreakBefore: (node, queries) =>
      node.headlineLevel === 1 && queries.getFollowingNodesOnPage().length === 0,
  }
}

/** The case's title as a file name, without what a file system or a reader of names can't
 * take. */
export function exportFileName(title: string, format: Format): string {
  const clean = title.replace(/[\\/:*?"<>|\p{Cc}\p{Cf}]+/gu, '-').replace(/\s+/g, ' ')
  const name = Array.from(clean)
    .slice(0, 80)
    .join('')
    .replace(/^[. -]+|[. -]+$/g, '')
  return `${name || 'teaching-case'}.${format}`
}
