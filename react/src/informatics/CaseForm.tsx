import { useState, useSyncExternalStore, type ChangeEvent, type FormEvent } from 'react'

import { Notice } from '../Notice.tsx'
import { DEFAULTS } from '../vendors/sectra/launch.ts'
import { caseDrafts } from './caseDrafts.ts'
import {
  canSaveCase,
  differing,
  DISCARD_CASE,
  IDENTIFIERS,
  PICK_LISTS,
  WRITE_UP,
  type CaseValues,
} from './teaching.ts'
import { Toggle } from './Toggle.tsx'
import type { TeachingOptions } from './types.ts'

const HINTS: Partial<Record<keyof CaseValues, string>> = DEFAULTS

/** What the form calls each field. */
const NAMES = new Map<keyof CaseValues, string>([
  ['title', 'Title'],
  ['diagnosis', 'Diagnosis'],
  ...PICK_LISTS,
  ['tags', 'Tags'],
  ...WRITE_UP,
  ...IDENTIFIERS,
])

/** The fields of a teaching case, for adding one and for changing one. */
export function CaseForm({
  label,
  options,
  draft,
  initial,
  busy,
  hideIdentifiers,
  problem,
  onSave,
  onCancel,
}: {
  /** What the form does, which is also its button. */
  label: string
  options: TeachingOptions
  /** Where what is typed is kept while the case isn't saved. */
  draft: string
  initial: CaseValues
  busy: boolean
  /** Behind a button, when changing a case that has them. */
  hideIdentifiers?: boolean
  /** Why the last save was refused. */
  problem: string
  onSave: (values: CaseValues) => void
  onCancel?: () => void
}) {
  const kept = useSyncExternalStore(caseDrafts.subscribe, () => caseDrafts.get(draft))
  const values = kept?.values ?? initial
  // What is typed during a save is not in it, and is dropped with the rest when it ends.
  const locked = busy || kept?.saving === true
  // Changed elsewhere since the typing began, and saving would put those fields back.
  const since = kept && !kept.saving ? differing(kept.from, initial) : []
  const stale = since.length > 0 && differing(values, initial).length > 0
  const [identifiers, setIdentifiers] = useState(!hideIdentifiers)
  const identifiersId = hideIdentifiers ? 'edit-identifiers' : 'add-identifiers'

  const field = (name: keyof CaseValues) => ({
    name,
    value: values[name],
    onChange: (event: ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) =>
      caseDrafts.type(draft, { ...values, [name]: event.target.value }, initial),
  })
  // Read-only and not disabled, so that the cursor stays where it is.
  const typed = (name: keyof CaseValues) => ({ ...field(name), readOnly: locked })

  function submit(event: FormEvent) {
    event.preventDefault()
    if (!stale) onSave(values)
  }

  function cancel() {
    if (kept && !window.confirm(DISCARD_CASE)) return
    caseDrafts.forget(draft)
    onCancel?.()
  }

  return (
    <form className="card" aria-label={label} onSubmit={submit}>
      <p className="muted">
        Everyone using this profile can read this. Leave names and other patient details out of
        the title and the text.
      </p>
      <label>
        Title
        <input required maxLength={200} {...typed('title')} />
      </label>
      <label>
        Diagnosis
        <input maxLength={200} {...typed('diagnosis')} />
      </label>
      {PICK_LISTS.map(([name, text]) => (
        <label key={name}>
          {text}
          <select {...field(name)} disabled={locked}>
            <option value="">Not given</option>
            {options[name].map((choice) => (
              <option key={choice} value={choice}>
                {choice}
              </option>
            ))}
          </select>
        </label>
      ))}
      <label>
        Tags
        <input placeholder="separated by commas" {...typed('tags')} />
      </label>
      {WRITE_UP.map(([name, text]) => (
        <label key={name}>
          {text}
          <textarea rows={3} maxLength={4000} {...typed(name)} />
        </label>
      ))}
      <fieldset>
        <legend>Study to open</legend>
        {hideIdentifiers && (
          <Toggle
            open={identifiers}
            controls={identifiersId}
            onToggle={() => setIdentifiers(!identifiers)}
          >
            Show identifiers
          </Toggle>
        )}
        <div id={identifiersId} hidden={!identifiers}>
          {IDENTIFIERS.map(([name, text]) => (
            <label key={name}>
              {text}
              <input autoComplete="off" placeholder={HINTS[name]} {...typed(name)} />
            </label>
          ))}
          <p className="muted">
            Give a patient, an accession, or both. Each reader launches as themselves.
          </p>
        </div>
      </fieldset>
      {stale && (
        <Notice kind="warning">
          <p>
            This case has been changed since you started typing:{' '}
            {since.map((name) => NAMES.get(name)).join(', ')}. To save, choose what to do with
            your typing. Fields you left alone take the case as it is now.
          </p>
          <div className="actions">
            <button type="button" onClick={() => caseDrafts.rebase(draft, initial)}>
              Keep my typing
            </button>
            <button type="button" onClick={() => caseDrafts.forget(draft)}>
              Drop my typing
            </button>
          </div>
        </Notice>
      )}
      {problem && <Notice kind="error">{problem}</Notice>}
      <div className="actions">
        <button type="submit" disabled={locked || stale || !canSaveCase(values)}>
          {label}
        </button>
        {onCancel && (
          <button type="button" disabled={locked} onClick={cancel}>
            Cancel
          </button>
        )}
      </div>
    </form>
  )
}
