import { ConnectionStatus } from '../../../ConnectionStatus.tsx'
import { formatRoute } from '../../../route.ts'

/** The Caséta hub of a profile: what it is set to, and whether it answers. */
export function Caseta({ profile, owner }: { profile: string; owner: boolean }) {
  const rooms = formatRoute({ section: 'core', page: 'home', sub: 'caseta', params: { profile } })

  return (
    <section>
      <h2>Lutron Caséta of {profile}</h2>
      <p>
        The hub’s rooms, lights and scenes are under Home Automation, on{' '}
        <a href={rooms}>Lutron Caséta rooms</a>.
      </p>
      <ConnectionStatus
        system="caseta"
        profile={profile}
        owner={owner}
        setIn="vendor_lutron_caseta"
        paired
        hidden="key"
        asking="Asking the hub…"
      />
      <p className="muted">
        This app is not a Lutron product, and Lutron does not document how it talks to the hub.
      </p>
    </section>
  )
}
