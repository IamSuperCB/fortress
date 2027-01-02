import { useEffect, useState, useSyncExternalStore, type FormEvent } from 'react'

import { api } from '../../../api.ts'
import { Loadable } from '../../../Loadable.tsx'
import { Notice } from '../../../Notice.tsx'
import { useAction } from '../../../useAction.ts'
import { useApiResource } from '../../../useApiResource.ts'
import { CaseDetail } from '../../../informatics/CaseDetail.tsx'
import { caseDrafts, caseKey } from '../../../informatics/caseDrafts.ts'
import { CaseForm } from '../../../informatics/CaseForm.tsx'
import {
  ASK_ANOTHER_CASE,
  caseBody,
  caseLaunch,
  caseRows,
  caseValues,
  CHANGED_SINCE,
  confirmDeleteFile,
  confirmRemoveCase,
  differing,
  DISCARD_CASE,
  droppedCases,
  EMPTY_CASE,
  filterRows,
  NO_FILTERS,
  shownFile,
  tagsIn,
  type CaseRow,
  type CaseValues,
} from '../../../informatics/teaching.ts'
import { Toggle } from '../../../informatics/Toggle.tsx'
import type {
  TeachingFile,
  TeachingLibrary,
  TeachingOptions,
} from '../../../informatics/types.ts'
import { useViewerLaunch } from '../../../vendors/sectra/useViewerLaunch.ts'
import { VendorOff } from '../../../vendors/VendorOff.tsx'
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
 * cases hold patient identifiers: the server keeps them, not the browser. One being written is
 * kept in memory until it is saved or discarded. */
export function Teaching({
  app,
  user,
  profile,
  enabled,
}: {
  app: string
  /** Who is signed in, whose unsaved cases are shown. */
  user: string
  profile: string
  /** The vendors the profile has on. */
  enabled: string[]
}) {
  // Launching is Sectra's, so it needs the profile to have that on.
  const launches = enabled.includes('sectra')
  // Draws again as cases are kept and dropped, which marks them in the list.
  useSyncExternalStore(caseDrafts.subscribe, caseDrafts.version)
  const addKey = caseKey(user, profile, 'add')
  const editKey = (id: string) => caseKey(user, profile, id)
  // Read again after a save, also one that a view of this page asked for and has left.
  const library = useApiResource(
    `informaticsTeaching:${profile} ${caseDrafts.saves()}`,
    () => api<TeachingLibrary>('informaticsTeaching', { params: { profile } }),
    `informaticsTeaching:${profile}`,
  )
  const options = useApiResource(`informaticsTeachingOptions:${profile}`, () =>
    api<TeachingOptions>('informaticsTeachingOptions', { params: { profile } }),
  )
  const [chosen, setChosen] = useState(lastFile)
  const [filters, setFilters] = useState(NO_FILTERS)
  const [openId, setOpenId] = useState('')
  const [editing, setEditing] = useState(false)
  const [adding, setAdding] = useState(() => caseDrafts.get(addKey) !== undefined)
  /** Counts the cases added: empties those fields, and asks about another. */
  const [added, setAdded] = useState(0)
  const [managing, setManaging] = useState(false)
  const [name, setName] = useState('')
  /** Whether a case's form asked for the change that was refused. */
  const [byForm, setByForm] = useState(false)
  const viewer = useViewerLaunch(profile)
  const { busy, problem, run, clear } = useAction(() => {})
  /** Cases that were being changed and have gone, whose typing went with them. */
  const [dropped, setDropped] = useState(0)

  // Typing into a case removed elsewhere could be neither opened nor dropped.
  const read = library.waiting ? undefined : library.data
  useEffect(() => {
    // A file that can't be read for now is not gone.
    if (!read || read.unreadable > 0) return
    const cases = new Set(caseRows(read.files, '').map((row) => row.entry.id))
    const gone = caseDrafts.forgetGone(user, profile, cases)
    if (gone) setDropped(gone)
  }, [read, user, profile])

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
    // Back to the typing, where some is kept.
    setEditing(caseDrafts.get(editKey(id)) !== undefined)
    setDropped(0)
    clear()
    viewer.dismiss()
  }

  /** Make a change, then read the files again, also after a refusal: they may have changed
   * elsewhere. Says whether the change was made. */
  async function change(action: () => Promise<unknown>, fromForm = false) {
    viewer.dismiss()
    setDropped(0)
    setByForm(fromForm)
    const done = await run(action)
    library.reload()
    return done
  }

  function create(event: FormEvent) {
    event.preventDefault()
    void change(async () => {
      const body = { name }
      const made = await api<TeachingFile>('informaticsTeachingAdd', { params: { profile }, body })
      setName('')
      choose(made.id)
    })
  }

  function deleteFile(file: TeachingFile) {
    if (!window.confirm(confirmDeleteFile(file))) return
    void change(async () => {
      await api('informaticsTeachingDelete', { params: { profile, file_id: file.id } })
      for (const entry of file.cases) caseDrafts.forget(editKey(entry.id))
      choose('')
    })
  }

  async function add(file: TeachingFile, values: CaseValues) {
    const params = { profile, file_id: file.id }
    const send = () => api('informaticsCaseAdd', { params, body: caseBody(values) })
    const done = await change(() => caseDrafts.save(addKey, send), true)
    if (done) setAdded((count) => count + 1)
  }

  async function save(row: CaseRow, values: CaseValues) {
    const params = { profile, file_id: row.file.id, case_id: row.entry.id }
    const key = editKey(row.entry.id)
    // What the form was filled from, as far as this page has read it.
    const from = caseDrafts.get(key)?.from ?? caseValues(row.entry)
    const send = async () => {
      // It may have been changed since: in another tab, or from another machine.
      const now = await api<TeachingLibrary>('informaticsTeaching', { params: { profile } })
      const found = caseRows(now.files, '').find((each) => each.entry.id === row.entry.id)
      if (found) {
        const current = caseValues(found.entry)
        const changed = differing(from, current).length && differing(values, current).length
        if (changed) throw new Error(CHANGED_SINCE)
      }
      await api('informaticsCaseChange', { params, body: caseBody(values) })
    }
    const done = await change(() => caseDrafts.save(key, send), true)
    if (done) setEditing(false)
  }

  function remove(row: CaseRow) {
    if (!window.confirm(confirmRemoveCase(row))) return
    const params = { profile, file_id: row.file.id, case_id: row.entry.id }
    void change(async () => {
      await api('informaticsCaseRemove', { params })
      caseDrafts.forget(editKey(row.entry.id))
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
        {dropped > 0 && <Notice kind="warning">{droppedCases(dropped)}</Notice>}
        {launches && <ViewerControls viewer={viewer} />}
        {open &&
          (editing && open.file.mine ? (
            <CaseForm
              key={open.entry.id}
              label="Save case"
              options={choices}
              draft={editKey(open.entry.id)}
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
              onLaunch={
                launches ? () => viewer.launch(caseLaunch(open.entry)) : undefined
              }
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
              {file?.deletable && (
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
          {file && !file.mine && (
            <p>
              Only {file.author} can change this teaching file.
              {file.deletable && ' You can delete it under Manage files.'}
            </p>
          )}
          {/* With no file of their own, the form and its Cancel are nowhere to be found. */}
          {caseDrafts.get(addKey) && !files.some((each) => each.mine) && (
            <Notice kind="warning">
              What you typed into a new case is still here, with no teaching file of yours for it
              to go into. Create one under Manage files, or{' '}
              <button
                type="button"
                onClick={() => window.confirm(DISCARD_CASE) && caseDrafts.forget(addKey)}
              >
                drop it
              </button>
              .
            </Notice>
          )}
          {!file && files.some((each) => each.mine) && (
            <p className="muted">To add a case, choose one of your teaching files.</p>
          )}
          <div id="add-case" hidden={!(adding && file?.mine)}>
            <CaseForm
              key={added}
              label="Add case"
              options={choices}
              draft={addKey}
              initial={EMPTY_CASE}
              busy={busy}
              problem={open ? '' : beside}
              onSave={(values) => file && void add(file, values)}
              onCancel={() => {
                setAdding(false)
                clear()
              }}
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
                      <td>
                        {row.entry.title}
                        {row.file.mine && caseDrafts.get(editKey(row.entry.id)) && (
                          <span className="badge warning">unsaved</span>
                        )}
                      </td>
                      <td>{row.entry.diagnosis}</td>
                      <td>{row.entry.modality}</td>
                      <td>{row.entry.body_region}</td>
                      <td>{row.entry.difficulty}</td>
                      {!file && <td>{row.file.name}</td>}
                      <td>
                        <div className="actions">
                          <button onClick={() => show(row.entry.id)}>Open</button>
                          {launches && (
                            <button
                              disabled={viewer.launching}
                              onClick={() => viewer.launch(caseLaunch(row.entry))}
                            >
                              Launch
                            </button>
                          )}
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
      <h2>Teaching files</h2>
      <p className="muted">
        Cases to teach from, shared by everyone using this profile. Only the author of a teaching
        file can change it.
        {launches && ' Launch opens a case’s study in the viewer.'}
      </p>
      {!launches && <VendorOff
          app={app}
          profile={profile}
          vendor="sectra"
          enabled={enabled}
          so=", so cases can’t be launched"
        />}
      <Loadable resource={library}>
        {(found) => <Loadable resource={options}>{(choices) => view(found, choices)}</Loadable>}
      </Loadable>
    </section>
  )
}
