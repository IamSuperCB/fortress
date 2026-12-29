import { useEffect, useState, type FormEvent } from 'react'

import { api } from '../../../api.ts'
import { Loadable } from '../../../Loadable.tsx'
import { Notice } from '../../../Notice.tsx'
import { useAction } from '../../../useAction.ts'
import { useApiResource } from '../../../useApiResource.ts'
import { CaseDetail } from '../../../vendors/sectra/CaseDetail.tsx'
import { CaseForm } from '../../../vendors/sectra/CaseForm.tsx'
import {
  ASK_ANOTHER_CASE,
  caseBody,
  caseLaunch,
  caseRows,
  caseValues,
  confirmDeleteFile,
  confirmRemoveCase,
  EMPTY_CASE,
  filterRows,
  NO_FILTERS,
  shownFile,
  tagsIn,
  type CaseRow,
  type CaseValues,
} from '../../../vendors/sectra/teaching.ts'
import { Toggle } from '../../../vendors/sectra/Toggle.tsx'
import type {
  TeachingFile,
  TeachingLibrary,
  TeachingOptions,
} from '../../../vendors/sectra/types.ts'
import { useViewerLaunch } from '../../../vendors/sectra/useViewerLaunch.ts'
import { ViewerControls } from '../../../vendors/sectra/ViewerControls.tsx'

/** The teaching file that was chosen (`''` is all of them), kept while the app is open. */
let lastFile = ''

/** The filters that pick from the server's choices, and what each is called. */
const CHOICE_FILTERS = [
  ['modality', 'Modality'],
  ['body_region', 'Body region'],
  ['subspecialty', 'Subspecialty'],
] as const

/** The profile's teaching files. Everyone reads them all; a file's author alone changes it. The
 * cases hold patient identifiers: the server keeps them, not the browser. */
export function Teaching({ profile }: { profile: string }) {
  const library = useApiResource(`sectraTeaching:${profile}`, () =>
    api<TeachingLibrary>('sectraTeaching', { params: { profile } }),
  )
  const options = useApiResource(`sectraTeachingOptions:${profile}`, () =>
    api<TeachingOptions>('sectraTeachingOptions', { params: { profile } }),
  )
  const [chosen, setChosen] = useState(lastFile)
  const [filters, setFilters] = useState(NO_FILTERS)
  const [openId, setOpenId] = useState('')
  const [editing, setEditing] = useState(false)
  const [adding, setAdding] = useState(false)
  /** Counts the cases added: empties those fields, and asks about another. */
  const [added, setAdded] = useState(0)
  const [managing, setManaging] = useState(false)
  const [name, setName] = useState('')
  /** Whether a case's form asked for the change that was refused. */
  const [byForm, setByForm] = useState(false)
  const viewer = useViewerLaunch(profile)
  const { busy, problem, run, clear } = useAction(() => {})

  // The question holds the page still, so it waits until the new case and the emptied fields
  // have been painted. Leaving the page drops it.
  useEffect(() => {
    if (added === 0) return
    const timer = setTimeout(() => {
      if (!window.confirm(ASK_ANOTHER_CASE)) setAdding(false)
    }, 100)
    return () => clearTimeout(timer)
  }, [added])

  function choose(id: string) {
    lastFile = id
    setChosen(id)
    viewer.dismiss()
  }

  function show(id: string) {
    setOpenId(id)
    setEditing(false)
    clear()
    viewer.dismiss()
  }

  /** Make a change, then read the files again, also after a refusal: they may have changed
   * elsewhere. Says whether the change was made. */
  async function change(action: () => Promise<unknown>, fromForm = false) {
    viewer.dismiss()
    setByForm(fromForm)
    const done = await run(action)
    library.reload()
    return done
  }

  function create(event: FormEvent) {
    event.preventDefault()
    void change(async () => {
      const body = { name }
      const made = await api<TeachingFile>('sectraTeachingAdd', { params: { profile }, body })
      setName('')
      choose(made.id)
    })
  }

  function deleteFile(file: TeachingFile) {
    if (!window.confirm(confirmDeleteFile(file))) return
    void change(async () => {
      await api('sectraTeachingDelete', { params: { profile, file_id: file.id } })
      choose('')
    })
  }

  async function add(file: TeachingFile, values: CaseValues) {
    const params = { profile, file_id: file.id }
    const done = await change(
      () => api('sectraCaseAdd', { params, body: caseBody(values) }),
      true,
    )
    if (done) setAdded((count) => count + 1)
  }

  async function save(row: CaseRow, values: CaseValues) {
    const params = { profile, file_id: row.file.id, case_id: row.entry.id }
    const done = await change(
      () => api('sectraCaseChange', { params, body: caseBody(values) }),
      true,
    )
    if (done) setEditing(false)
  }

  function remove(row: CaseRow) {
    if (!window.confirm(confirmRemoveCase(row))) return
    const params = { profile, file_id: row.file.id, case_id: row.entry.id }
    void change(async () => {
      await api('sectraCaseRemove', { params })
      show('')
    })
  }

  function view({ files, unreadable }: TeachingLibrary, choices: TeachingOptions) {
    const file = shownFile(files, chosen)
    const rows = caseRows(files, chosen)
    const tags = tagsIn(rows)
    // A tag chosen in another teaching file may not be one of this one's.
    const tag = tags.includes(filters.tag) ? filters.tag : ''
    const matching = filterRows(rows, { ...filters, tag })
    const open = rows.find((row) => row.entry.id === openId)
    // A refused case is explained beside its form's button, as the form is longer than a
    // screen, and at the top once that form is gone (the case was removed elsewhere).
    const formShown = open ? editing && open.file.mine : adding && file?.mine
    const beside = byForm && formShown ? problem : ''

    return (
      <>
        {unreadable > 0 && (
          <Notice kind="warning">
            Teaching files that could not be read and are not shown: {unreadable}. The server’s
            log says which.
          </Notice>
        )}
        {!beside && problem && <Notice kind="error">{problem}</Notice>}
        <ViewerControls viewer={viewer} />
        {open &&
          (editing && open.file.mine ? (
            <CaseForm
              key={open.entry.id}
              label="Save case"
              options={choices}
              initial={caseValues(open.entry)}
              busy={busy}
              hideIdentifiers
              problem={beside}
              onSave={(values) => void save(open, values)}
              onCancel={() => {
                setEditing(false)
                clear()
              }}
            />
          ) : (
            <CaseDetail
              key={open.entry.id}
              row={open}
              launching={viewer.launching}
              busy={busy}
              onLaunch={() => viewer.launch(caseLaunch(open.entry))}
              onBack={() => show('')}
              onEdit={() => setEditing(true)}
              onRemove={() => remove(open)}
            />
          ))}
        {/* Hidden rather than gone while a case is open, so what was typed stays. */}
        <div hidden={open !== undefined}>
          <div className="actions">
            <label>
              Teaching file{' '}
              <select value={file?.id ?? ''} onChange={(event) => choose(event.target.value)}>
                <option value="">All teaching files</option>
                {files.map((each) => (
                  <option key={each.id} value={each.id}>
                    {each.name} ({each.author})
                  </option>
                ))}
              </select>
            </label>
            <Toggle
              open={managing}
              controls="manage-files"
              onToggle={() => setManaging(!managing)}
            >
              Manage files
            </Toggle>
          </div>
          <div id="manage-files" hidden={!managing}>
            <div className="actions">
              <form className="actions" aria-label="New teaching file" onSubmit={create}>
                <label>
                  New teaching file{' '}
                  <input
                    maxLength={100}
                    value={name}
                    onChange={(event) => setName(event.target.value)}
                  />
                </label>
                <button type="submit" disabled={busy || !name.trim()}>
                  Create file
                </button>
              </form>
              {file?.mine && (
                <button className="danger" disabled={busy} onClick={() => deleteFile(file)}>
                  Delete file
                </button>
              )}
            </div>
          </div>
          <div className="actions" role="search">
            <label>
              Search{' '}
              <input
                type="search"
                value={filters.text}
                onChange={(event) => setFilters({ ...filters, text: event.target.value })}
              />
            </label>
            {CHOICE_FILTERS.map(([key, text]) => (
              <label key={key}>
                {text}{' '}
                <select
                  value={filters[key]}
                  onChange={(event) => setFilters({ ...filters, [key]: event.target.value })}
                >
                  <option value="">Any</option>
                  {choices[key].map((choice) => (
                    <option key={choice} value={choice}>
                      {choice}
                    </option>
                  ))}
                </select>
              </label>
            ))}
            <label>
              Tag{' '}
              <select
                value={tag}
                onChange={(event) => setFilters({ ...filters, tag: event.target.value })}
              >
                <option value="">Any</option>
                {tags.map((each) => (
                  <option key={each} value={each}>
                    {each}
                  </option>
                ))}
              </select>
            </label>
          </div>
          {file?.mine && (
            <Toggle open={adding} controls="add-case" onToggle={() => setAdding(!adding)}>
              Add a case
            </Toggle>
          )}
          {file && !file.mine && <p>Only {file.author} can change this teaching file.</p>}
          {!file && files.some((each) => each.mine) && (
            <p className="muted">To add a case, choose one of your teaching files.</p>
          )}
          <div id="add-case" hidden={!(adding && file?.mine)}>
            <CaseForm
              key={added}
              label="Add case"
              options={choices}
              initial={EMPTY_CASE}
              busy={busy}
              problem={open ? '' : beside}
              onSave={(values) => file && void add(file, values)}
            />
          </div>
          {files.length === 0 && (
            <p className="muted">No teaching files yet. Create one under Manage files.</p>
          )}
          {files.length > 0 && rows.length === 0 && <p className="muted">No cases yet.</p>}
          {rows.length > 0 && (
            <p>
              {matching.length} of {rows.length} {rows.length === 1 ? 'case' : 'cases'}
            </p>
          )}
          {matching.length > 0 && (
            <div className="wide">
              <table className="list">
                <thead>
                  <tr>
                    <th>Title</th>
                    <th>Diagnosis</th>
                    <th>Modality</th>
                    <th>Body region</th>
                    <th>Difficulty</th>
                    {!file && <th>Teaching file</th>}
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {matching.map((row) => (
                    <tr key={row.entry.id}>
                      <td>{row.entry.title}</td>
                      <td>{row.entry.diagnosis}</td>
                      <td>{row.entry.modality}</td>
                      <td>{row.entry.body_region}</td>
                      <td>{row.entry.difficulty}</td>
                      {!file && <td>{row.file.name}</td>}
                      <td>
                        <div className="actions">
                          <button onClick={() => show(row.entry.id)}>Open</button>
                          <button
                            disabled={viewer.launching}
                            onClick={() => viewer.launch(caseLaunch(row.entry))}
                          >
                            Launch
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </>
    )
  }

  return (
    <section>
      <h2>Sectra teaching files</h2>
      <p className="muted">
        Cases to teach from, shared by everyone using this profile. Only the author of a teaching
        file can change it. Launch opens a case’s study in the viewer.
      </p>
      <Loadable resource={library}>
        {(found) => <Loadable resource={options}>{(choices) => view(found, choices)}</Loadable>}
      </Loadable>
    </section>
  )
}
