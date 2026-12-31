import { useState } from 'react'

import { api } from '../../../api.ts'
import { KeyValues } from '../../../KeyValues.tsx'
import { Loadable } from '../../../Loadable.tsx'
import { ReachNotice } from '../../../ReachNotice.tsx'
import { formatRoute } from '../../../route.ts'
import { useApiResource } from '../../../useApiResource.ts'
import type { Connection, Reach } from '../../../vendors/philips/types.ts'

/** The Hue bridge of a profile: what it is set to, and whether it answers. */
export function Hue({ profile, owner }: { profile: string; owner: boolean }) {
  // Part of the key, so that checking again shows that it is being checked.
  const [turn, setTurn] = useState(0)
  const params = { profile }
  const settings = useApiResource(`hueSettings:${profile}:${turn}`, () =>
    api<Connection>('hueSettings', { params }),
  )
  const reach = useApiResource(`hueStatus:${profile}:${turn}`, () =>
    api<Reach>('hueStatus', { params }),
  )
  const config = formatRoute({ section: 'profile', page: 'config', params })
  const rooms = formatRoute({ section: 'core', page: 'home', sub: 'hue', params })

  return (
    <section>
      <h2>Philips Hue of {profile}</h2>
      <p>
        The bridge’s rooms and lights are under Home Automation, on{' '}
        <a href={rooms}>Philips Hue rooms</a>.
      </p>
      <p className="muted">
        Paired and set on the command line, in this profile’s <code>vendor_philips_hue</code>{' '}
        document.
        {/* Anyone else is refused the profile's documents. */}
        {owner && (
          <>
            {' '}
            <a href={config}>Its documents</a> show it, with the key hidden.
          </>
        )}
      </p>
      {!reach.data && !reach.error ? (
        <p className="muted">Asking the bridge…</p>
      ) : (
        <Loadable resource={reach}>{(found) => <ReachNotice {...found} />}</Loadable>
      )}
      <Loadable resource={settings}>{(values) => <KeyValues values={values} />}</Loadable>
      <button onClick={() => setTurn(turn + 1)}>Check again</button>
      <p className="muted">This app is not a Philips or Signify product.</p>
    </section>
  )
}
