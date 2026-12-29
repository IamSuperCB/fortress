import { useState, type FormEvent } from 'react'

import { api } from '../../api.ts'
import { Notice } from '../../Notice.tsx'
import {
  REPO_TYPES,
  settingsChanges,
  settingsForm,
  type ScpSettings,
  type SettingsForm,
} from './state.ts'
import { useAction } from '../../useAction.ts'

const FIELDS = [
  ['host', 'Address to listen on'],
  ['port', 'Port'],
  ['timeout', 'Timeout in seconds'],
  ['max_pdu_length', 'Largest PDU in bytes, 0 for no limit'],
  ['maximum_associations', 'Associations at once'],
  ['min_free_mb', 'Disk space a store must leave, in MiB'],
] as const

const TLS = [
  ['tls_certfile_set', 'Certificate'],
  ['tls_keyfile_set', 'Key'],
  ['tls_cafile_set', 'Authority for callers'],
] as const

export function SettingsSection({
  settings,
  onChanged,
}: {
  settings: ScpSettings
  onChanged: () => void
}) {
  // The form starts over when what it edits changes on the server, and only then.
  const served = JSON.stringify(settingsForm(settings))
  const [from, setFrom] = useState(served)
  const [form, setForm] = useState<SettingsForm>(() => settingsForm(settings))
  if (served !== from) {
    setFrom(served)
    setForm(settingsForm(settings))
  }
  const [said, setSaid] = useState('')
  const { busy, problem, run } = useAction(onChanged)
  const set = (changes: Partial<SettingsForm>) => {
    setSaid('')
    setForm((was) => ({ ...was, ...changes }))
  }

  function save(event: FormEvent) {
    event.preventDefault()
    const result = settingsChanges(form, settings)
    if ('error' in result) return setSaid(result.error)
    if (Object.keys(result.changes).length === 0) return setSaid('Nothing is changed.')
    setSaid('')
    void run(async () => {
      const answer = await api<{ restarts_listener: boolean }>('scpSettingsChange', {
        body: result.changes,
      })
      setSaid(
        answer.restarts_listener
          ? 'Saved. A running listener opens its port again; open associations finish.'
          : 'Saved. It applies to the next association.',
      )
    })
  }

  return (
    <form className="card settings" onSubmit={save}>
      <h3>Settings</h3>
      {FIELDS.map(([name, label]) => (
        <label key={name}>
          {label}
          <input value={form[name]} onChange={(event) => set({ [name]: event.target.value })} />
        </label>
      ))}
      <label>
        Transfer syntaxes accepted, one a line; none means every one
        <textarea
          rows={3}
          value={form.transfer_syntaxes}
          onChange={(event) => set({ transfer_syntaxes: event.target.value })}
        />
      </label>
      <label>
        Layout of new archives
        <select
          value={form.repo_type}
          onChange={(event) => set({ repo_type: event.target.value })}
        >
          {REPO_TYPES.map((type) => (
            <option key={type}>{type}</option>
          ))}
        </select>
      </label>
      <label className="check">
        <input
          type="checkbox"
          checked={form.tls_require_client_cert}
          onChange={(event) => set({ tls_require_client_cert: event.target.checked })}
        />
        With an authority set, require a caller’s certificate
      </label>
      <p className="muted">
        TLS files: {TLS.map(([name, label]) => `${label} ${settings[name] ? 'set' : 'not set'}`).join(', ')}
        . They are set on the command line, with <code>dicom scp settings set</code>.
      </p>
      {problem && <Notice kind="error">{problem}</Notice>}
      {said && <Notice>{said}</Notice>}
      <button type="submit" disabled={busy}>
        Save settings
      </button>
    </form>
  )
}
