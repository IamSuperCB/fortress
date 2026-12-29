/** What a Sectra launch asks for, and what is done with the answer. Nothing here keeps any of
 * it: the values are patient identifiers. */
import { url } from '../../contract.ts'

export const EMPTY_LAUNCH = {
  user_id: '',
  patient_id: '',
  mrn_integration_id: '',
  accession_number: '',
  acc_no_integration_id: '',
}

export type LaunchForm = typeof EMPTY_LAUNCH

/** What a blank field stands for, which the server fills in. */
export const DEFAULTS = {
  user_id: 'default: your own name',
  mrn_integration_id: 'default: the profile’s setting',
  acc_no_integration_id: 'default: the profile’s setting',
}

/** The fields that are filled in, trimmed. A blank one is left out, so its default applies. */
export function filledFields(form: LaunchForm): Partial<LaunchForm> {
  return Object.fromEntries(
    Object.entries(form)
      .map(([name, value]) => [name, value.trim()] as const)
      .filter(([, value]) => value),
  )
}

export function launchBody(form: LaunchForm, fallback: string) {
  return { ...filledFields(form), fallback_url: fallback }
}

/** Enough to ask: a patient or an accession. What else is missing is for the server to say. */
export function canLaunch(form: LaunchForm): boolean {
  return form.patient_id.trim() !== '' || form.accession_number.trim() !== ''
}

/** Whether an address may be offered or opened: http or https only, whatever was answered. */
export function isOpenable(address: string): boolean {
  return /^https?:\/\//i.test(address)
}

export const QUERY_NAME = 'sharedSecretEncryptedUrlQuery'

/** The sealed value in a launch URL, empty if it has none. Only this goes to the unseal route,
 * so the request is to this server, never to the address the URL holds. */
export function sealedValue(address: string): string {
  // After the first `?`: a viewer's address has a `#` before it, so this is not its `search`.
  const at = address.indexOf('?')
  if (at === -1) return ''
  return new URLSearchParams(address.slice(at + 1)).get(QUERY_NAME) ?? ''
}

/** This server's own unseal route, where the sealed query goes when the profile's `launch_url`
 * is blank. The server can't know by which origin people reach it, so the page says. */
export function fallbackUrl(profile: string, origin: string): string {
  return new URL(url('sectraUnseal', { profile }), origin).href
}
