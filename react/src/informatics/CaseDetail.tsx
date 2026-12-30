import { Fragment, useState } from 'react'

import { ExportDialog } from './ExportDialog.tsx'
import { IDENTIFIERS, PICK_LISTS, WRITE_UP, type CaseRow } from './teaching.ts'
import { Toggle } from './Toggle.tsx'

/** One case as it is taught from. Its identifiers stay off the screen until asked for, so the
 * page can be shown to a room. Give it the case's id as `key`, so another starts hidden. */
export function CaseDetail({
  row,
  launching,
  busy,
  onLaunch,
  onBack,
  onEdit,
  onRemove,
}: {
  row: CaseRow
  launching: boolean
  /** A change is being made. */
  busy: boolean
  /** Absent where a case can't be launched. */
  onLaunch: (() => void) | undefined
  onBack: () => void
  onEdit: () => void
  onRemove: () => void
}) {
  const { file, entry } = row
  const [identifiers, setIdentifiers] = useState(false)
  const [exporting, setExporting] = useState(false)
  const facts = [
    ['Diagnosis', entry.diagnosis] as const,
    ...PICK_LISTS.map(([name, text]) => [text, entry[name]] as const),
    ['Tags', entry.tags.join(', ')] as const,
  ]

  return (
    <article>
      <div className="actions">
        <button type="button" onClick={onBack}>
          Back to the cases
        </button>
        {onLaunch && (
          <button type="button" disabled={launching} onClick={onLaunch}>
            Launch
          </button>
        )}
        <button type="button" onClick={() => setExporting(true)}>
          Export
        </button>
        {file.mine && (
          <>
            <button type="button" disabled={busy} onClick={onEdit}>
              Edit
            </button>
            <button type="button" className="danger" disabled={busy} onClick={onRemove}>
              Remove
            </button>
          </>
        )}
      </div>
      <h3>{entry.title}</h3>
      <p className="muted">
        From {file.name}, by {file.author}. Last changed{' '}
        {new Date(entry.updated).toLocaleDateString()}.
      </p>
      <dl className="facts">
        {facts.map(
          ([text, value]) =>
            value && (
              <Fragment key={text}>
                <dt>{text}</dt>
                <dd>{value}</dd>
              </Fragment>
            ),
        )}
      </dl>
      {WRITE_UP.map(
        ([name, text]) =>
          entry[name] && (
            <section key={name}>
              <h4>{text}</h4>
              <p className="write-up">{entry[name]}</p>
            </section>
          ),
      )}
      <Toggle
        open={identifiers}
        controls="case-identifiers"
        onToggle={() => setIdentifiers(!identifiers)}
      >
        Show identifiers
      </Toggle>
      <div id="case-identifiers" hidden={!identifiers}>
        {identifiers && (
          <dl className="facts">
            {IDENTIFIERS.map(
              ([name, text]) =>
                entry[name] && (
                  <Fragment key={name}>
                    <dt>{text}</dt>
                    <dd>{entry[name]}</dd>
                  </Fragment>
                ),
            )}
          </dl>
        )}
      </div>
      {exporting && <ExportDialog row={row} onClose={() => setExporting(false)} />}
    </article>
  )
}
