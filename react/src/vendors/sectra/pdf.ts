/** A case as a PDF. */
import type { TDocumentDefinitions } from 'pdfmake/interfaces'

import { toPdfDocument } from './caseExport.ts'
import type { CaseRow } from './teaching.ts'

export function pdfBlob(row: CaseRow): Promise<Blob> {
  return pdfOf(toPdfDocument(row))
}

export async function pdfOf(document: TDocumentDefinitions): Promise<Blob> {
  // Fetched only when asked for: the library and its font are large.
  const [library, fonts] = await Promise.all([
    import('pdfmake/build/pdfmake.js'),
    import('pdfmake/build/vfs_fonts.js'),
  ])
  // A CommonJS build, so what it offers arrives as the default export.
  const pdfMake = (library as unknown as { default: typeof library }).default
  pdfMake.addVirtualFileSystem(fonts.default)
  pdfMake.setUrlAccessPolicy(() => false) // a case never makes it fetch anything
  return pdfMake.createPdf(document).getBlob()
}
