import { Fragment, useState, useSyncExternalStore, type FormEvent } from 'react'

import { api } from '../../../api.ts'
import { session } from '../../../auth.ts'
import { address, counted, shownDate } from '../../../dicom/archives/state.ts'
import { Notice } from '../../../Notice.tsx'
import {
  canSearch,
  createFinder,
  type Retrieval,
  type SearchForm,
} from '../../../informatics/find.ts'
import type { Found, FoundStudy } from '../../../informatics/types.ts'
import type { Reach } from '../../../ReachNotice.tsx'
import { ReachNotice } from '../../../ReachNotice.tsx'
import { useAction } from '../../../useAction.ts'

const finder = createFinder(api)
// What was found is for who searched: it goes with the session.
session.subscribe(() => {
  if (!session.get().tokens) finder.forget()
})

type Box = [keyof SearchForm, string, string]

const TYPED: Box[] = [
  ['patient_id', 'Patient ID', ''],
  ['patient_name', 'Patient name', 'Doe^Jane or Doe*'],
  ['accession_number', 'Accession number', ''],
  ['modality', 'Modality', 'CT'],
]
/** The two ends of a range, which stay side by side. */
const DATES: Box[] = [
  ['from', 'Study date from', ''],
  ['to', 'to', ''],
]

/** Whether the archive answers now, which is asked only when the button is pressed. */
function Echo({ profile }: { profile: string }) {
  const [reach, setReach] = useState<Reach>()
  const { busy, problem, run } = useAction(() => {})

  function echo() {
    // The answer of before is not this attempt's.
    setReach(undefined)
    void run(async () => setReach(await api<Reach>('informaticsStatus', { params: { profile } })))
  }

  return (
    <>
      <div className="adding">
        <button type="button" disabled={busy} onClick={echo}>
          Echo
        </button>
        {busy && <span className="muted">Sending a C-ECHO…</span>}
      </div>
      {problem && <Notice kind="error">{problem}</Notice>}
      {reach && <ReachNotice {...reach} />}
    </>
  )
}

/** Search the archive a profile names, and have it send a study into the profile's own. */
export function Studies({ profile }: { profile: string }) {
  const { form, found, searching, problem, retrievals } = useSyncExternalStore(
    finder.subscribe,
    () => finder.get(profile),
  )
  // One at a time: each holds a connection to the archive until it is done.
  const retrieving = Object.values(retrievals).some((each) => each.busy)

  function search(event: FormEvent) {
    event.preventDefault()
    void finder.search(profile)
  }

  function boxes(type: 'text' | 'date', each: Box[]) {
    return (
      <div className="adding">
        {each.map(([name, label, hint]) => (
          <label key={name}>
            {label}
            {/* Not remembered by the browser: these are patient identifiers. */}
            <input
              name={name}
              type={type}
              autoComplete="off"
              maxLength={200}
              placeholder={hint}
              value={form[name]}
              onChange={(event) => finder.fill(profile, { [name]: event.target.value })}
            />
          </label>
        ))}
      </div>
    )
  }

  function outcome(study: FoundStudy, { busy, done, problem }: Retrieval) {
    if (busy) return <p className="muted">Retrieving…</p>
    if (!done) return <Notice kind="error">{problem}</Notice>
    const arrived = done.sent + done.warning
    return (
      <>
        {arrived > 0 && (
          <p>
            Received {counted(arrived, 'instance')}.{' '}
            <a href={address({ profile, study: study.study_uid })}>
              Open in this profile’s archive
            </a>
          </p>
        )}
        {done.failed > 0 && <p>{counted(done.failed, 'instance')} failed.</p>}
        {done.problem && <Notice kind="warning">{done.problem}</Notice>}
      </>
    )
  }

  function results({ studies, more, unreadable }: Found) {
    return (
      <>
        {more && (
          <Notice kind="warning">
            Only the newest {studies.length} are shown: narrow the search.
          </Notice>
        )}
        {unreadable && (
          <Notice kind="warning">
            Some of what the archive sent can’t be read, and is left out.
          </Notice>
        )}
        {studies.length === 0 ? (
          <p className="muted">
            No study found. Some archives also find nothing when more studies match than their
            limit: narrow the search if you expected some.
          </p>
        ) : (
          <>
            <p className="muted">
              {studies.length === 1 ? '1 study' : `${studies.length} studies`}, the newest first.
            </p>
            {/* Its own row may be gone, after another search. */}
            {retrieving && (
              <p className="muted" role="status">
                A study is being retrieved. Another can be asked for once it is through.
              </p>
            )}
            <div className="wide">
              <table className="list">
                <thead>
                  <tr>
                    <th>Patient</th>
                    <th>ID</th>
                    <th>Accession</th>
                    <th>Date</th>
                    <th>Description</th>
                    <th>Modalities</th>
                    <th>Instances</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {studies.map((study) => {
                    const retrieval = retrievals[study.study_uid]
                    return (
                      <Fragment key={study.study_uid}>
                        <tr>
                          <td>{study.patient_name || '(no name)'}</td>
                          <td>
                            {study.patient_id}
                            {study.issuer_of_patient_id && (
                              <span className="muted"> ({study.issuer_of_patient_id})</span>
                            )}
                          </td>
                          <td>{study.accession_number}</td>
                          <td>{shownDate(study.study_date)}</td>
                          <td>{study.description}</td>
                          <td>{study.modalities.join(', ')}</td>
                          <td>{study.instances}</td>
                          <td>
                            <button
                              disabled={retrieving}
                              onClick={() => void finder.retrieve(profile, study.study_uid)}
                            >
                              Retrieve
                            </button>
                          </td>
                        </tr>
                        {/* Across the table, where a long sentence squeezes no column. */}
                        {retrieval && (
                          <tr className="outcome">
                            <td colSpan={8}>{outcome(study, retrieval)}</td>
                          </tr>
                        )}
                      </Fragment>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </>
        )}
      </>
    )
  }

  return (
    <section>
      <h2>Find studies</h2>
      <p className="muted">
        Searches the archive that {profile} names under Informatics. Retrieve has it send a study
        into this profile’s DICOM archive, which needs this server’s DICOM listener running.
      </p>
      <Echo profile={profile} />
      <form className="card" aria-label="Find studies" onSubmit={search}>
        {boxes('text', TYPED)}
        {boxes('date', DATES)}
        <p className="muted">Give at least one. In text, * stands for anything.</p>
        <button type="submit" disabled={searching || !canSearch(form)}>
          Search
        </button>
      </form>
      {searching && <p className="muted">Asking the archive…</p>}
      {problem && <Notice kind="error">{problem}</Notice>}
      {found && results(found)}
    </section>
  )
}
