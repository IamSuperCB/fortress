import { Notice } from '../Notice.tsx'
import { enabling } from './enabling.ts'

const NAMES: Record<string, string> = {
  lutron: 'Lutron Caséta',
  philips: 'Philips Hue',
  sectra: 'Sectra',
}

/** Said where a vendor is needed, of a profile that has not switched it on, which is done on the
 * command line. */
export function VendorOff({
  app,
  profile,
  vendor,
  enabled,
  so = '',
}: {
  /** The command that switches it on. */
  app: string
  profile: string
  vendor: string
  /** What the profile has on already. */
  enabled: string[]
  /** What follows from it, to end the first sentence with. */
  so?: string
}) {
  return (
    <Notice>
      The profile {profile} has not switched {NAMES[vendor] ?? vendor} on{so}. Switch it on, then
      reload: <code>{enabling(app, profile, enabled, vendor)}</code>
    </Notice>
  )
}
