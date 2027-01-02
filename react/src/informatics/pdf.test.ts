import assert from 'node:assert/strict'
import test from 'node:test'
import { inflateSync } from 'node:zlib'

import { toPdfDocument } from './caseExport.ts'
import { pdfBlob, pdfOf } from './pdf.ts'
import type { CaseRow } from './teaching.ts'

function caseRow(): CaseRow {
  const entry = {
    id: 'c1',
    title: 'Ring lesion → abscess',
    diagnosis: 'Abscess',
    modality: 'MR',
    body_region: null,
    subspecialty: null,
    difficulty: null,
    tags: ['ring'],
    clinical_history: 'Fever.\n\tfor a week',
    findings: null,
    differential: null,
    teaching_points: null,
    confirmed_by: null,
    references: 'https://example.org/a',
    patient_id: 'PAT-SECRET',
    mrn_integration_id: null,
    accession_number: null,
    acc_no_integration_id: null,
    created: '2026-01-02T12:00:00Z',
    updated: '2026-01-03T12:00:00Z',
  }
  const who = { author: 'ann', mine: true, deletable: true }
  const file = { id: 'f1', name: 'Call', ...who, created: '', cases: [entry] }
  return { file, entry }
}

const bytesOf = async (blob: Promise<Blob>) => Buffer.from(await (await blob).arrayBuffer())

/** How many glyphs a PDF's pages write, four hex digits each. */
function glyphs(pdf: Buffer): number {
  let written = ''
  for (const [, packed] of pdf.toString('latin1').matchAll(/stream\n([\s\S]*?)\nendstream/g)) {
    let stream: string
    try {
      stream = inflateSync(Buffer.from(packed!, 'latin1')).toString('latin1')
    } catch {
      continue
    }
    // A page shows text as `[<hex> 0 <hex>] TJ`; other streams have no `TJ`.
    for (const [shown] of stream.matchAll(/\[[^\]]*\] TJ/g)) {
      written += [...shown.matchAll(/<([0-9a-f]*)>/g)].map((found) => found[1]).join('')
    }
  }
  return written.length / 4
}

test('a case becomes a PDF with the real library', async () => {
  const bytes = await bytesOf(pdfBlob(caseRow()))
  assert.equal(bytes.subarray(0, 5).toString(), '%PDF-')
})

test('no letters are joined, so that the text can be copied and searched', async () => {
  const typed = 'fiflffffi'
  const document = { ...toPdfDocument(caseRow()), content: [{ text: typed }], footer: undefined }
  assert.equal(glyphs(await bytesOf(pdfOf(document))), typed.length)
})
