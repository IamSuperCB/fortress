import { useState } from 'react'

import { api, messageOf } from '../../api.ts'
import type { EndpointName, Params } from '../../contract.ts'
import { save } from '../../download.ts'
import { Notice } from '../../Notice.tsx'
import { useAction } from '../../useAction.ts'
import { useUp } from '../../useUp.ts'
import { counted, sentText, type Fail, type Removed, type Sent } from './state.ts'

/** A change, whose failure is also told of where the buttons have gone meanwhile. */
function useChange(fail: Fail) {
  const action = useAction(() => {})
  const up = useUp()
  const change = (what: string, ask: () => Promise<void>) =>
    void action.run(async () => {
      try {
        await ask()
      } catch (error) {
        if (!up.current) fail(`${what} failed: ${messageOf(error)}`)
        throw error
      }
    })
  return { ...action, change }
}

/** Take a study, a series or an instance away, or delete it. */
export function Actions({
  profile,
  what,
  instances,
  params,
  download,
  file,
  remove,
  onRemoved,
  fail,
}: {
  profile: string
  what: 'study' | 'series' | 'instance'
  instances: number
  params: Params
  download: EndpointName
  file: string
  remove: EndpointName
  onRemoved: (done: Removed) => void
  fail: Fail
}) {
  const { busy, problem, run, change } = useChange(fail)

  function take() {
    void run(async () => save(await api<Blob>(download, { params, as: 'blob' }), file))
  }

  function drop() {
    const goes =
      what === 'instance' ? 'It is removed' : `${counted(instances, 'instance')} will be removed`
    const ask = `Delete this ${what}? ${goes} from the archive of ${profile} for good.`
    if (!window.confirm(ask)) return
    change(`Deleting the ${what}`, async () =>
      onRemoved(await api<Removed>(remove, { params })),
    )
  }

  return (
    <>
      <div className="actions">
        <button onClick={take} disabled={busy}>
          Download
        </button>
        <button className="danger" onClick={drop} disabled={busy}>
          Delete
        </button>
        {busy && <span className="muted">Working…</span>}
      </div>
      {problem && <Notice kind="error">{problem}</Notice>}
    </>
  )
}

/** Copy or move a study or a series to another profile's archive. */
export function Send({
  profile,
  others,
  study,
  series,
  instances,
  onSent,
  fail,
}: {
  profile: string
  others: string[]
  study: string
  series?: string
  instances: number
  onSent: (text: string, allGone: boolean) => void
  fail: Fail
}) {
  const [destination, setDestination] = useState('')
  const [overwrite, setOverwrite] = useState(false)
  const chosen = others.includes(destination) ? destination : (others[0] ?? '')
  const { busy, problem, change } = useChange(fail)

  function send(move: boolean) {
    const goes = `Move ${counted(instances, 'instance')} to ${chosen}?`
    if (move && !window.confirm(`${goes} They are deleted from ${profile}.`)) return
    const body = { destination: chosen, study_uid: study, series_uid: series, move, overwrite }
    const what = `${move ? 'Moving' : 'Copying'} the ${series ? 'series' : 'study'} to ${chosen}`
    change(what, async () => {
      const done = await api<Sent>('archiveTransfer', { params: { profile }, body })
      onSent(sentText(done, move, chosen), move && !done.skipped && !done.failed)
    })
  }

  if (!others.length) {
    return <p className="muted">With another profile, this could be copied or moved there.</p>
  }
  return (
    <>
      <div className="actions">
        <label>
          To profile{' '}
          <select value={chosen} onChange={(event) => setDestination(event.target.value)}>
            {others.map((name) => (
              <option key={name}>{name}</option>
            ))}
          </select>
        </label>
        <button onClick={() => send(false)} disabled={busy}>
          Copy
        </button>
        <button onClick={() => send(true)} disabled={busy}>
          Move
        </button>
        <label className="check">
          <input
            type="checkbox"
            checked={overwrite}
            onChange={(event) => setOverwrite(event.target.checked)}
          />
          Replace instances it already has
        </label>
        {busy && <span className="muted">Working…</span>}
      </div>
      {problem && <Notice kind="error">{problem}</Notice>}
    </>
  )
}
