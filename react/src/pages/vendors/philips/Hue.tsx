import { ConnectionStatus } from '../../../ConnectionStatus.tsx'
import { formatRoute } from '../../../route.ts'

/** The Hue bridge of a profile: what it is set to, and whether it answers. */
export function Hue({ profile, owner }: { profile: string; owner: boolean }) {
  const rooms = formatRoute({ section: 'core', page: 'home', sub: 'hue', params: { profile } })

  return (
    <section>
      <h2>Philips Hue of {profile}</h2>
      <p>
        The bridge’s rooms, zones and lights are under Home Automation, on{' '}
        <a href={rooms}>Philips Hue rooms</a>.
      </p>
      <ConnectionStatus
        system="hue"
        profile={profile}
        owner={owner}
        setIn="vendor_philips_hue"
        paired
        hidden="key"
        asking="Asking the bridge…"
      />
      <p className="muted">This app is not a Philips or Signify product.</p>
    </section>
  )
}
