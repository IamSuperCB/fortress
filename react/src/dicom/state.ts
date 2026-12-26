/** What the server says of the DICOM listener, and the form that changes it. */

export type ScpState = 'disabled' | 'running' | 'failed' | 'no_ae_titles'

export interface ScpStatus {
  state: ScpState
  enabled: boolean
  detail: string | null
  host: string | null
  port: number | null
  tls: boolean
  started_at: string | null
  active_associations: number
  outdated_associations: number
  ae_titles: { ae_title: string; profile: string; problem: string | null }[]
}

export interface ScpSettings {
  enabled: boolean
  host: string
  port: number
  timeout: number
  max_pdu_length: number
  maximum_associations: number
  transfer_syntaxes: string[]
  repo_type: string
  tls_require_client_cert: boolean
  min_free_mb: number
  tls_certfile_set: boolean
  tls_keyfile_set: boolean
  tls_cafile_set: boolean
}

export interface Caller {
  ae_title: string
  host: string
}

export interface Destination {
  ae_title: string
  host: string
  port: number
  tls: boolean
  transfer_syntaxes: string[]
}

export interface AeTitle {
  ae_title: string
  profile: string
  allowed_callers: Caller[]
  allow_any_caller: boolean
  move_destinations: Destination[]
  transfer_syntaxes: string[]
  repo_type: string | null
}

export const REPO_TYPES = ['hierarchical', 'filesystem']

const NUMBERS = [
  'port',
  'timeout',
  'max_pdu_length',
  'maximum_associations',
  'min_free_mb',
] as const

type NumberName = (typeof NUMBERS)[number]

export type SettingsForm = Record<NumberName | 'host' | 'transfer_syntaxes' | 'repo_type', string> & {
  tls_require_client_cert: boolean
}

export function settingsForm(settings: ScpSettings): SettingsForm {
  return {
    host: settings.host,
    port: String(settings.port),
    timeout: String(settings.timeout),
    max_pdu_length: String(settings.max_pdu_length),
    maximum_associations: String(settings.maximum_associations),
    min_free_mb: String(settings.min_free_mb),
    transfer_syntaxes: settings.transfer_syntaxes.join('\n'),
    repo_type: settings.repo_type,
    tls_require_client_cert: settings.tls_require_client_cert,
  }
}

/** A list typed with commas, spaces or new lines between. */
export function words(typed: string): string[] {
  return typed.split(/[\s,]+/).filter(Boolean)
}

/** What the form changes, leaving out what it doesn't, or why it can't be sent. */
export function settingsChanges(
  form: SettingsForm,
  settings: ScpSettings,
): { changes: Record<string, unknown> } | { error: string } {
  const changes: Record<string, unknown> = {}
  for (const name of NUMBERS) {
    const typed = form[name].trim()
    if (!/^\d+$/.test(typed)) return { error: `${name} is a whole number` }
    if (Number(typed) !== settings[name]) changes[name] = Number(typed)
  }
  if (form.host.trim() !== settings.host) changes.host = form.host.trim()
  if (form.repo_type !== settings.repo_type) changes.repo_type = form.repo_type
  if (form.tls_require_client_cert !== settings.tls_require_client_cert) {
    changes.tls_require_client_cert = form.tls_require_client_cert
  }
  const syntaxes = words(form.transfer_syntaxes)
  if (syntaxes.join() !== settings.transfer_syntaxes.join()) changes.transfer_syntaxes = syntaxes
  return { changes }
}

export function describeState(status: ScpStatus): string {
  switch (status.state) {
    case 'running':
      return `Listening on ${status.host}:${status.port}${status.tls ? ' with TLS' : ''}`
    case 'failed':
      return `Failed to start${status.detail ? `: ${status.detail}` : ''}`
    case 'no_ae_titles':
      return 'On, but there is no AE title, so it does not listen'
    default:
      return 'Off'
  }
}

/** What to send to take a caller off, and what else that takes with it. */
export function callerRemoval(
  caller: Caller,
  all: Caller[],
): { query: { caller: string; host: string }; alsoRemoves: number } {
  // Without a host the server removes the title for every host.
  const alsoRemoves = caller.host
    ? 0
    : all.filter((other) => other.ae_title === caller.ae_title && other.host).length
  return { query: { caller: caller.ae_title, host: caller.host }, alsoRemoves }
}
