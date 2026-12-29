import { useEffect, useRef } from 'react'

import { save } from '../../download.ts'
import { Notice } from '../../Notice.tsx'
import { useAction } from '../../useAction.ts'
import { exportFileName, FORMATS, toJson, toMarkdown, type Format } from './caseExport.ts'
import { pdfBlob } from './pdf.ts'
import type { CaseRow } from './teaching.ts'

async function fileOf(row: CaseRow, format: Format, type: string): Promise<Blob> {
  if (format === 'pdf') return pdfBlob(row)
  return new Blob([format === 'md' ? toMarkdown(row) : toJson(row)], { type })
}

/** Asks what to export a case as, and downloads it. Shown as soon as it is rendered; `onClose`
 * is called however it is closed, Escape included. */
export function ExportDialog({ row, onClose }: { row: CaseRow; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null)
  const { busy, problem, run } = useAction(() => {})

  useEffect(() => {
    if (!dialog.current?.open) dialog.current?.showModal()
  }, [])

  function take(format: Format, type: string) {
    void run(async () => {
      const file = await fileOf(row, format, type)
      if (!dialog.current?.open) return // cancelled while it was being made
      save(file, exportFileName(row.entry.title, format))
      dialog.current.close()
    })
  }

  return (
    <dialog ref={dialog} aria-labelledby="export-heading" onClose={onClose}>
      <h3 id="export-heading">Export this case as</h3>
      <p>Patient and accession identifiers are not included.</p>
      <div className="actions">
        {FORMATS.map(({ id, label, type }) => (
          <button key={id} type="button" disabled={busy} onClick={() => take(id, type)}>
            {label}
          </button>
        ))}
        <button type="button" onClick={() => dialog.current?.close()}>
          Cancel
        </button>
      </div>
      {/* A browser doesn't try a failed load of the PDF library again until a reload. */}
      {problem && (
        <Notice kind="error">The file could not be made. Reload and try again. ({problem})</Notice>
      )}
    </dialog>
  )
}
