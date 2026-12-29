import { useState, type FormEvent } from 'react'

import { api } from '../../api.ts'
import { Notice } from '../../Notice.tsx'
import { callerRemoval, type AeTitle, type Caller } from './state.ts'
import { useAction } from '../../useAction.ts'

export function AeTitleCard({
  entry,
  profiles,
  onChanged,
}: {
  entry: AeTitle
  profiles: string[]
  onChanged: () => void
}) {
  const params = { ae_title: entry.ae_title }
  const { busy, problem, run } = useAction(onChanged)

  function removeTitle() {
    if (!window.confirm(`Stop serving ${entry.ae_title}? Its archive stays.`)) return
    void run(() => api('aeTitleRemove', { params }))
  }

  function removeCaller(caller: Caller) {
    const { query, alsoRemoves } = callerRemoval(caller, entry.allowed_callers)
    const more = `This also removes ${caller.ae_title} with each of its ${alsoRemoves} hosts.`
    if (alsoRemoves && !window.confirm(more)) return
    void run(() => api('callerRemove', { params, query }))
  }

  return (
    <div className="card">
      <h4>{entry.ae_title}</h4>
      <label>
        Serves the archive of
        <select
          value={entry.profile}
          disabled={busy}
          onChange={(event) => {
            const body = { profile: event.target.value }
            void run(() => api('aeTitleProfile', { params, body }))
          }}
        >
          {[...new Set([entry.profile, ...profiles])].map((name) => (
            <option key={name}>{name}</option>
          ))}
        </select>
      </label>

      <h5>Callers</h5>
      <label className="check">
        <input
          type="checkbox"
          checked={entry.allow_any_caller}
          disabled={busy}
          onChange={(event) => {
            const body = { allow: event.target.checked }
            void run(() => api('allowAnyCaller', { params, body }))
          }}
        />
        Anyone who can reach the port may call
      </label>
      {!entry.allow_any_caller && entry.allowed_callers.length === 0 && (
        <p className="muted">Nobody may call yet.</p>
      )}
      <ul className="rows">
        {entry.allowed_callers.map((caller) => (
          <li key={`${caller.ae_title} ${caller.host}`}>
            <span>
              {caller.ae_title} <span className="muted">from {caller.host || 'any host'}</span>
            </span>
            <button disabled={busy} onClick={() => removeCaller(caller)}>
              Remove
            </button>
          </li>
        ))}
      </ul>
      {!entry.allow_any_caller && (
        <Adding
          fields={[
            ['ae_title', 'Caller’s AE title'],
            ['host', 'Address or subnet (any)'],
          ]}
          optional={['host']}
          label="Allow caller"
          busy={busy}
          add={(body) => run(() => api('callerAdd', { params, body }))}
        />
      )}

      <h5>Where C-MOVE may send</h5>
      <ul className="rows">
        {entry.move_destinations.map((destination) => (
          <li key={destination.ae_title}>
            <span>
              {destination.ae_title}{' '}
              <span className="muted">
                {destination.host}:{destination.port}
                {destination.tls && ' with TLS'}
              </span>
            </span>
            <button
              disabled={busy}
              onClick={() => {
                const query = { destination: destination.ae_title }
                void run(() => api('destinationRemove', { params, query }))
              }}
            >
              Remove
            </button>
          </li>
        ))}
      </ul>
      <Adding
        fields={[
          ['ae_title', 'AE title'],
          ['host', 'Host'],
          ['port', 'Port'],
        ]}
        check={['tls', 'TLS']}
        label="Add destination"
        busy={busy}
        add={({ port, ...body }) =>
          run(() => api('destinationAdd', { params, body: { ...body, port: Number(port) } }))
        }
      />

      {problem && <Notice kind="error">{problem}</Notice>}
      <button className="danger" disabled={busy} onClick={removeTitle}>
        Remove AE title
      </button>
    </div>
  )
}

/** A small form that adds one thing, and empties once it is taken. */
function Adding({
  fields,
  optional = [],
  check,
  label,
  busy,
  add,
}: {
  /** Each field's name and what it is called. */
  fields: [string, string][]
  optional?: string[]
  check?: [string, string]
  label: string
  busy: boolean
  add: (values: Record<string, string | boolean>) => Promise<boolean>
}) {
  const [typed, setTyped] = useState<Record<string, string>>({})
  const [checked, setChecked] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    const values: Record<string, string | boolean> = {}
    for (const [name] of fields) values[name] = (typed[name] ?? '').trim()
    if (check) values[check[0]] = checked
    if (await add(values)) {
      setTyped({})
      setChecked(false)
    }
  }

  return (
    <form className="adding" onSubmit={submit}>
      {fields.map(([name, placeholder]) => (
        <input
          key={name}
          aria-label={placeholder}
          placeholder={placeholder}
          required={!optional.includes(name)}
          value={typed[name] ?? ''}
          onChange={(event) => setTyped({ ...typed, [name]: event.target.value })}
        />
      ))}
      {check && (
        <label className="check">
          <input
            type="checkbox"
            checked={checked}
            onChange={(event) => setChecked(event.target.checked)}
          />
          {check[1]}
        </label>
      )}
      <button type="submit" disabled={busy}>
        {label}
      </button>
    </form>
  )
}
