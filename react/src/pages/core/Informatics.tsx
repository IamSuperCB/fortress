import { useState } from 'react'

import { api } from '../../api.ts'
import type { Connection, Reach } from '../../informatics/types.ts'
import { KeyValues } from '../../KeyValues.tsx'
import { Loadable } from '../../Loadable.tsx'
import { Notice } from '../../Notice.tsx'
import { formatRoute } from '../../route.ts'
import { useApiResource } from '../../useApiResource.ts'

/** What there is under Informatics, and the archive a profile finds studies in: what it is set
 * to, and whether it answers. */
export function Informatics({ profile, owner }: { profile: string; owner: boolean }) {
  // Part of the key, so that checking again shows that it is being checked.
  const [turn, setTurn] = useState(0)
  const params = { profile }
  const settings = useApiResource(`informaticsSettings:${profile}:${turn}`, () =>
    api<Connection>('informaticsSettings', { params }),
  )
  const reach = useApiResource(`informaticsStatus:${profile}:${turn}`, () =>
    api<Reach>('informaticsStatus', { params }),
  )
  const config = formatRoute({ section: 'profile', page: 'config', params })
  const to = (sub: string) => formatRoute({ section: 'core', page: 'informatics', sub, params })

  return (
    <section>
      <h2>Informatics of {profile}</h2>
      <div className="card">
        <h3>
          <a href={to('worklists')}>Worklists</a>
        </h3>
        <p>Your own lists of studies, to launch from.</p>
      </div>
      <div className="card">
        <h3>
          <a href={to('teaching')}>Teaching files</a>
        </h3>
        <p>Cases to teach from, shared by everyone using the profile.</p>
      </div>
      {/* The server refuses the search to anyone else. */}
      {owner && (
        <div className="card">
          <h3>
            <a href={to('studies')}>Find studies</a>
          </h3>
          <p>Search the archive below, and have it send a study into this profile.</p>
        </div>
      )}
      <h3>The archive studies are found in</h3>
      <p className="muted">
        Set on the command line, in this profile’s <code>informatics</code> document.
        {/* Anyone else is refused the profile's documents. */}
        {owner && (
          <>
            {' '}
            <a href={config}>Its documents</a> show it.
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
