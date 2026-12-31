import { HubRooms } from '../../../home/HubRooms.tsx'
import type { System } from '../../../home/systems.ts'
import { useHome } from '../../../home/useHome.ts'
import { Loadable } from '../../../Loadable.tsx'
import { Notice } from '../../../Notice.tsx'
import { enabling } from '../../../vendors/enabling.ts'

/** The rooms, lights and scenes of one home system, to see and switch. */
export function Rooms({
  app,
  profile,
  enabled,
  system: { name, title, vendor, pair },
}: {
  /** The command that sets a hub up. */
  app: string
  profile: string
  /** The vendors the profile has on. */
  enabled: string[]
  system: System
}) {
  return (
    <section>
      <h2>
        {title} of {profile}
      </h2>
      {!enabled.includes(vendor) ? (
        <Notice>
          The profile {profile} has not switched {name} on. Pair it, switch it on, then reload:
          <pre>
            {`${app} -p ${profile} ${pair}\n`}
            {enabling(app, profile, enabled, vendor)}
          </pre>
        </Notice>
      ) : (
        <OfHub profile={profile} vendor={vendor} />
      )}
    </section>
  )
}

function OfHub({ profile, vendor }: { profile: string; vendor: string }) {
  const home = useHome(profile, vendor)
  return (
    <Loadable resource={home.hub}>
      {(hub) => <HubRooms profile={profile} hub={hub} home={home} />}
    </Loadable>
  )
}
