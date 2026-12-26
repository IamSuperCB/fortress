import { api } from '../../api.ts'
import { Loadable } from '../../Loadable.tsx'
import { NotesBrowser } from '../../notes/NotesBrowser.tsx'
import type { Route } from '../../route.ts'
import { useApiResource } from '../../useApiResource.ts'
import { goTo } from '../../useRoute.ts'

interface Location {
  id: string
  writeable: boolean
  has_visibility: boolean
}

export function Notes({ user, route }: { user: string; route: Route }) {
  const locations = useApiResource('noteLocations', () =>
    api<{ locations: Location[] }>('noteLocations'),
  )
  const chosen = route.params.location ?? 'core'
  return (
    <section>
      <h2>Notes</h2>
      <Loadable resource={locations}>
        {({ locations: found }) => (
          <>
            {found.length > 1 && (
              <label>
                Kept in{' '}
                <select
                  value={chosen}
                  onChange={(event) =>
                    goTo({ ...route, params: { location: event.target.value } })
                  }
                >
                  {found.map(({ id, writeable }) => (
                    <option key={id} value={id}>
                      {id}
                      {writeable ? '' : ' (read-only)'}
                    </option>
                  ))}
                </select>
              </label>
            )}
            <NotesBrowser
              key={chosen}
              scope={{ kind: 'core', location: chosen }}
              user={user}
              route={route}
            />
          </>
        )}
      </Loadable>
    </section>
  )
}
