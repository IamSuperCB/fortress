import { useState } from 'react'

import { api } from './api.ts'
import type { Connection as Informatics } from './informatics/types.ts'
import { KeyValues } from './KeyValues.tsx'
import { Loadable } from './Loadable.tsx'
import { ReachNotice, type Reach } from './ReachNotice.tsx'
import { formatRoute } from './route.ts'
import { useApiResource } from './useApiResource.ts'
import type { Connection as Caseta } from './vendors/lutron/types.ts'
import type { Connection as Hue } from './vendors/philips/types.ts'
import type { Connection as Sectra } from './vendors/sectra/types.ts'

/** What the `settings` route of each system answers with. */
interface Settings {
  informatics: Informatics
  sectra: Sectra
  hue: Hue
  caseta: Caseta
}

/** Each system's routes for its settings and for asking whether it answers. */
const ROUTES = {
  informatics: { settings: 'informaticsSettings', status: 'informaticsStatus' },
  sectra: { settings: 'sectraSettings', status: 'sectraStatus' },
  hue: { settings: 'hueSettings', status: 'hueStatus' },
  caseta: { settings: 'casetaSettings', status: 'casetaStatus' },
} as const

/** Where a profile's connection to another system is set, what it is set to, and whether that
 * system answers, which can be checked again. */
export function ConnectionStatus({
  system,
  profile,
  owner,
  setIn,
  paired = false,
  hidden,
  asking,
}: {
  system: keyof Settings
  profile: string
  owner: boolean
  /** The profile's document it is set in. */
  setIn: string
  /** Whether it was also paired on the command line. */
  paired?: boolean
  /** What that document hides when it is shown. */
  hidden?: 'secret' | 'key'
  /** Said until the system has been asked. */
  asking: string
}) {
  // Part of the key, so that checking again shows that it is being checked.
  const [turn, setTurn] = useState(0)
  const params = { profile }
  const routes = ROUTES[system]
  const settings = useApiResource(`${routes.settings}:${profile}:${turn}`, () =>
    api<Settings[keyof Settings]>(routes.settings, { params }),
  )
  const reach = useApiResource(`${routes.status}:${profile}:${turn}`, () =>
    api<Reach>(routes.status, { params }),
  )
  const config = formatRoute({ section: 'profile', page: 'config', params })

  return (
    <>
      <p className="muted">
        {paired ? 'Paired and set' : 'Set'} on the command line, in this profile’s{' '}
        <code>{setIn}</code> document.
        {/* Anyone else is refused the profile's documents. */}
        {owner && (
          <>
            {' '}
            <a href={config}>Its documents</a> show it{hidden && `, with the ${hidden} hidden`}.
          </>
        )}
      </p>
      {!reach.data && !reach.error ? (
        <p className="muted">{asking}</p>
      ) : (
        <Loadable resource={reach}>{(found) => <ReachNotice {...found} />}</Loadable>
      )}
      <Loadable resource={settings}>{(values) => <KeyValues values={values} />}</Loadable>
      <button onClick={() => setTurn(turn + 1)}>Check again</button>
    </>
  )
}
