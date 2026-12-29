import { DEFAULTS, type LaunchForm } from './launch.ts'

const FIELDS = [
  ['user_id', 'PACS user', DEFAULTS.user_id],
  ['patient_id', 'Patient ID', ''],
  ['mrn_integration_id', 'Patient integration ID', DEFAULTS.mrn_integration_id],
  ['accession_number', 'Accession number', ''],
  ['acc_no_integration_id', 'Accession integration ID', DEFAULTS.acc_no_integration_id],
] as const

/** The inputs of a launch, for launching and for adding a study to a list. */
export function LaunchFields({
  form,
  owner,
  onChange,
}: {
  form: LaunchForm
  /** Whether the caller may launch as another; anyone else is only themselves. */
  owner: boolean
  onChange: (form: LaunchForm) => void
}) {
  return (
    <>
      {FIELDS.filter(([name]) => owner || name !== 'user_id').map(([name, label, hint]) => (
        <label key={name}>
          {label}
          {/* Not remembered by the browser: these are patient identifiers. */}
          <input
            name={name}
            autoComplete="off"
            placeholder={hint}
            value={form[name]}
            onChange={(event) => onChange({ ...form, [name]: event.target.value })}
          />
        </label>
      ))}
      <p className="muted">Give a patient, an accession, or both.</p>
    </>
  )
}
