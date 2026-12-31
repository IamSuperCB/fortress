import { useState, type FormEvent } from 'react'

import { api } from '../../../api.ts'
import { Loadable } from '../../../Loadable.tsx'
import { Notice } from '../../../Notice.tsx'
import { useAction } from '../../../useAction.ts'
import { useApiResource } from '../../../useApiResource.ts'
import { canLaunch, DEFAULTS, EMPTY_LAUNCH, filledFields } from '../../../vendors/sectra/launch.ts'
import { LaunchFields } from '../../../vendors/sectra/LaunchFields.tsx'
import { Toggle } from '../../../informatics/Toggle.tsx'
import type { Study, Worklist } from '../../../informatics/types.ts'
import { useViewerLaunch } from '../../../vendors/sectra/useViewerLaunch.ts'
import { VendorOff } from '../../../vendors/VendorOff.tsx'
import { ViewerControls } from '../../../vendors/sectra/ViewerControls.tsx'
import {
  confirmDeleteWorklist,
  confirmRemoveStudy,
  shownWorklist,
  studyForm,
} from '../../../informatics/worklists.ts'

/** The list that was chosen, kept while the app is open. */
let lastList = ''

/** A blank cell of a field that has a default says what a launch will use. */
function cell(value: string | null, standsFor: string) {
  return value ?? <span className="muted">{standsFor}</span>
}

/** The caller's own worklists in a profile. The server keeps the identifiers, not the
 * browser. */
export function Worklists({
  app,
  profile,
  owner,
  enabled,
}: {
  app: string
  profile: string
  owner: boolean
  /** The vendors the profile has on. */
  enabled: string[]
}) {
  // Launching is Sectra's, so it needs the profile to have that on.
  const launches = enabled.includes('sectra')
  const lists = useApiResource(`informaticsWorklists:${profile}`, () =>
    api<Worklist[]>('informaticsWorklists', { params: { profile } }),
  )
  const [chosen, setChosen] = useState(lastList)
  const [name, setName] = useState('')
  const [study, setStudy] = useState(EMPTY_LAUNCH)
  const [adding, setAdding] = useState(false)
  const [managing, setManaging] = useState(false)
  const viewer = useViewerLaunch(profile)
  const { busy, problem, run } = useAction(() => {})

  function choose(id: string) {
    lastList = id
    setChosen(id)
    viewer.dismiss()
  }

  /** Make a change, then read the lists again, also after a refusal: they may have changed
   * elsewhere. */
  function change(action: () => Promise<unknown>) {
    viewer.dismiss()
    void run(action).then(() => lists.reload())
  }

  function create(event: FormEvent) {
    event.preventDefault()
    change(async () => {
      const body = { name }
      const made = await api<Worklist>('informaticsWorklistAdd', { params: { profile }, body })
      setName('')
      choose(made.id)
    })
  }

  function deleteList(list: Worklist) {
    if (!window.confirm(confirmDeleteWorklist(list))) return
    const params = { profile, worklist_id: list.id }
    change(() => api('informaticsWorklistDelete', { params }))
  }

  function add(event: FormEvent, list: Worklist) {
    event.preventDefault()
    change(async () => {
      const params = { profile, worklist_id: list.id }
      await api('informaticsStudyAdd', { params, body: filledFields(study) })
      setStudy(EMPTY_LAUNCH)
    })
  }

  function remove(list: Worklist, row: Study) {
    if (!window.confirm(confirmRemoveStudy(list.name, row))) return
    const params = { profile, worklist_id: list.id, study_id: row.id }
    change(() => api('informaticsStudyRemove', { params }))
  }

  function view(found: Worklist[]) {
    const shown = shownWorklist(found, chosen)
    return (
      <>
        <div className="actions">
          <label>
            Worklist{' '}
            <select
              value={shown?.id ?? ''}
              disabled={!shown}
              onChange={(event) => choose(event.target.value)}
            >
              {!shown && <option value="">No worklists yet</option>}
              {found.map((list) => (
                <option key={list.id} value={list.id}>
                  {list.name}
                </option>
              ))}
            </select>
          </label>
          <Toggle open={managing} controls="manage-lists" onToggle={() => setManaging(!managing)}>
            Manage lists
          </Toggle>
        </div>
        <div id="manage-lists" hidden={!managing}>
          <div className="actions">
            <form className="actions" aria-label="New worklist" onSubmit={create}>
              <label>
                New worklist{' '}
                <input
                  maxLength={100}
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                />
              </label>
              <button type="submit" disabled={busy || !name.trim()}>
                Create list
              </button>
            </form>
            {shown && (
              <button className="danger" disabled={busy} onClick={() => deleteList(shown)}>
                Delete list
              </button>
            )}
          </div>
        </div>
        {problem && <Notice kind="error">{problem}</Notice>}
        {shown && studies(shown)}
      </>
    )
  }

  function studies(list: Worklist) {
    return (
      <>
        <h3>{list.name}</h3>
        <Toggle open={adding} controls="add-study" onToggle={() => setAdding(!adding)}>
          Add a study
        </Toggle>
        <div id="add-study" hidden={!adding}>
          <form className="card" aria-label="Add a study" onSubmit={(event) => add(event, list)}>
            <LaunchFields form={study} owner={owner} onChange={setStudy} />
            <button type="submit" disabled={busy || !canLaunch(study)}>
              Add study
            </button>
          </form>
        </div>
        {launches && <ViewerControls viewer={viewer} />}
        {list.studies.length === 0 ? (
          <p className="muted">No studies in this list.</p>
        ) : (
          <div className="wide">
            <table className="list">
              <thead>
                <tr>
                  <th>Patient ID</th>
                  <th>Accession number</th>
                  <th>Patient integration ID</th>
                  <th>Accession integration ID</th>
                  {owner && <th>PACS user</th>}
                  <th />
                </tr>
              </thead>
              <tbody>
                {list.studies.map((row) => (
                  <tr key={row.id}>
                    <td>{row.patient_id}</td>
                    <td>{row.accession_number}</td>
                    <td>{cell(row.mrn_integration_id, DEFAULTS.mrn_integration_id)}</td>
                    <td>{cell(row.acc_no_integration_id, DEFAULTS.acc_no_integration_id)}</td>
                    {owner && <td>{cell(row.user_id, DEFAULTS.user_id)}</td>}
                    <td>
                      <div className="actions">
                        {launches && (
                          <button
                            disabled={viewer.launching}
                            onClick={() => viewer.launch(studyForm(row))}
                          >
                            Launch
                          </button>
                        )}
                        <button disabled={busy} onClick={() => remove(list, row)}>
                          Remove
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </>
    )
  }

  return (
    <section>
      <h2>Worklists</h2>
      <p className="muted">
        Your own worklists in this profile, kept on the server.
        {launches && ' Launch opens a study in the viewer.'}
      </p>
      {!launches && (
        <VendorOff
          app={app}
          profile={profile}
          vendor="sectra"
          enabled={enabled}
          so=", so studies can’t be launched"
        />
      )}
      <Loadable resource={lists}>{view}</Loadable>
    </section>
  )
}
