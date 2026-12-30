import { useState, type ChangeEvent, type FormEvent } from 'react'

import { Notice } from '../Notice.tsx'
import { DEFAULTS } from '../vendors/sectra/launch.ts'
import { canSaveCase, IDENTIFIERS, PICK_LISTS, WRITE_UP, type CaseValues } from './teaching.ts'
import { Toggle } from './Toggle.tsx'
import type { TeachingOptions } from './types.ts'

const HINTS: Partial<Record<keyof CaseValues, string>> = DEFAULTS

/** The fields of a teaching case, for adding one and for changing one. */
export function CaseForm({
  label,
  options,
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
  initial: CaseValues
  busy: boolean
  /** Behind a button, when changing a case that has them. */
  hideIdentifiers?: boolean
  /** Why the last save was refused. */
  problem: string
  onSave: (values: CaseValues) => void
  onCancel?: () => void
}) {
  const [values, setValues] = useState(initial)
  const [identifiers, setIdentifiers] = useState(!hideIdentifiers)
  const identifiersId = onCancel ? 'edit-identifiers' : 'add-identifiers'

  const field = (name: keyof CaseValues) => ({
    name,
    value: values[name],
    onChange: (event: ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) =>
      setValues({ ...values, [name]: event.target.value }),
  })

  function submit(event: FormEvent) {
    event.preventDefault()
    onSave(values)
  }

  return (
    <form className="card" aria-label={label} onSubmit={submit}>
      <p className="muted">
        Everyone using this profile can read this. Leave names and other patient details out of
        the title and the text.
      </p>
      <label>
        Title
        <input required maxLength={200} {...field('title')} />
      </label>
      <label>
        Diagnosis
        <input maxLength={200} {...field('diagnosis')} />
      </label>
      {PICK_LISTS.map(([name, text]) => (
        <label key={name}>
          {text}
          <select {...field(name)}>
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
        <input placeholder="separated by commas" {...field('tags')} />
      </label>
      {WRITE_UP.map(([name, text]) => (
        <label key={name}>
          {text}
          <textarea rows={3} maxLength={4000} {...field(name)} />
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
              <input autoComplete="off" placeholder={HINTS[name]} {...field(name)} />
            </label>
          ))}
          <p className="muted">
            Give a patient, an accession, or both. Each reader launches as themselves.
          </p>
        </div>
      </fieldset>
      {problem && <Notice kind="error">{problem}</Notice>}
      <div className="actions">
        <button type="submit" disabled={busy || !canSaveCase(values)}>
          {label}
        </button>
        {onCancel && (
          <button type="button" onClick={onCancel}>
            Cancel
          </button>
        )}
      </div>
    </form>
  )
}
