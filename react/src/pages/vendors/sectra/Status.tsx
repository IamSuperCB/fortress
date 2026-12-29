import { useState } from 'react'

import { api } from '../../../api.ts'
import { KeyValues } from '../../../KeyValues.tsx'
import { Loadable } from '../../../Loadable.tsx'
import { Notice } from '../../../Notice.tsx'
import { formatRoute } from '../../../route.ts'
import { useApiResource } from '../../../useApiResource.ts'
import type { Connection, Reach } from '../../../vendors/sectra/types.ts'

/** The Sectra system of a profile: what it is set to, and whether it answers. */
export function Status({ profile, owner }: { profile: string; owner: boolean }) {
  // Part of the key, so that checking again shows that it is being checked.
  const [turn, setTurn] = useState(0)
  const params = { profile }
  const settings = useApiResource(`sectraSettings:${profile}:${turn}`, () =>
    api<Connection>('sectraSettings', { params }),
  )
  const reach = useApiResource(`sectraStatus:${profile}:${turn}`, () =>
    api<Reach>('sectraStatus', { params }),
  )
  const config = formatRoute({ section: 'profile', page: 'config', params })

  return (
    <section>
      <h2>Sectra of {profile}</h2>
      <p className="muted">
        Set on the command line, in this profile’s <code>vendor_sectra</code> document.
        {/* Anyone else is refused the profile's documents. */}
        {owner && (
          <>
            {' '}
            <a href={config}>Its documents</a> show it, with the secret hidden.
          </>
        )}
      </p>
      {!reach.data && !reach.error ? (
        <p className="muted">Sending a C-ECHO…</p>
      ) : (
        <Loadable resource={reach}>
          {({ reachable, detail }) => (
            <Notice kind={reachable ? 'info' : 'warning'}>
              {reachable ? 'Reachable' : 'Not reachable'}: {detail}
            </Notice>
          )}
        </Loadable>
      )}
      <Loadable resource={settings}>{(values) => <KeyValues values={values} />}</Loadable>
      <button onClick={() => setTurn(turn + 1)}>Check again</button>
    </section>
  )
}
