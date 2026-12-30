import { useRef, useState, type FormEvent } from 'react'

import { api } from '../../../api.ts'
import { KeyValues } from '../../../KeyValues.tsx'
import { Notice } from '../../../Notice.tsx'
import { useAction } from '../../../useAction.ts'
import type { Validation } from '../../../vendors/sectra/types.ts'

/** Judge a launch URL or sealed value check by check, whatever made it. What is pasted and what
 * it held are patient identifiers: they live in this page alone, and a change drops the report,
 * also one still on its way. */
export function Validate({ profile }: { profile: string }) {
  const [query, setQuery] = useState('')
  /** Counts changes to the box: an answer to an older one is dropped. */
  const edits = useRef(0)
  const [report, setReport] = useState<Validation>()
  const judging = useAction(() => {})

  function change(next: string) {
    edits.current += 1
    setQuery(next)
    setReport(undefined)
    judging.clear()
  }

  function judge(event: FormEvent) {
    event.preventDefault()
    const asked = edits.current
    setReport(undefined) // its age may be another now
    void judging.run(async () => {
      try {
        const body = { query: query.trim() }
        const found = await api<Validation>('sectraValidate', { params: { profile }, body })
        if (edits.current === asked) setReport(found)
      } catch (error) {
        if (edits.current === asked) throw error
      }
    })
  }

  const late = report?.checks.some((check) => check.name === 'age' && check.result === 'fail')

  return (
    <section>
      <h2>Sectra launch validation</h2>
      <p>
        Checks a launch URL, or only its sealed value, from this app or any other implementation of
        the format, with the profile’s <code>launch_shared_secret</code> and time limits. It opens
        nothing in the viewer.
      </p>
      <form className="card" aria-label="Validate a launch URL" onSubmit={judge}>
        <label>
          Launch URL or sealed value
          <textarea
            rows={4}
            autoComplete="off"
            spellCheck={false}
            value={query}
            onChange={(event) => change(event.target.value)}
          />
        </label>
        <button type="submit" disabled={judging.busy || !query.trim()}>
          Validate
        </button>
      </form>
      {judging.problem && <Notice kind="error">{judging.problem}</Notice>}
      {report && (
        <section aria-label="Validation">
          <Notice kind={report.valid ? 'info' : 'warning'}>
            {report.valid ? 'Valid: every check passed.' : 'Not valid.'}
          </Notice>
          <div className="wide">
            <table className="list checks">
              <thead>
                <tr>
                  <th>Check</th>
                  <th>Result</th>
                  <th>Why</th>
                </tr>
              </thead>
              <tbody>
                {report.checks.map(({ name, result, detail }) => (
                  <tr key={name}>
                    <td>
                      <code>{name}</code>
                    </td>
                    <td>
                      {result === 'fail' ? <span className="badge warning">fail</span> : result}
                    </td>
                    <td>{detail}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {report.sealed_at && <p>Sealed at {new Date(report.sealed_at).toLocaleString()}.</p>}
          {report.utc_kind === false && (
            <Notice kind="warning">The timestamp lacks the .NET DateTimeKind.Utc bit.</Notice>
          )}
          {report.parameters && (
            <>
              <h3>What was sealed</h3>
              <KeyValues values={report.parameters} />
            </>
          )}
          {late && <p className="muted">It is out of time, so what it holds is not shown.</p>}
        </section>
      )}
    </section>
  )
}
