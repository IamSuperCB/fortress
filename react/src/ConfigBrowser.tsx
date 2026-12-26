import { useState } from 'react'

import { api } from './api.ts'
import { Loadable } from './Loadable.tsx'
import { useApiResource } from './useApiResource.ts'

/** The config documents of the core, or of a profile. */
export function ConfigBrowser({ profile }: { profile?: string }) {
  const params: Record<string, string> = profile ? { profile } : {}
  const scope = profile ?? ''
  const names = useApiResource(`config:${scope}`, () =>
    api<{ names: string[] }>(profile ? 'profileConfigNames' : 'configNames', { params }),
  )
  const [chosen, setChosen] = useState('')

  return (
    <Loadable resource={names}>
      {({ names: found }) =>
        found.length === 0 ? (
          <p className="muted">There are no documents.</p>
        ) : (
          <>
            <div className="chips">
              {found.map((name) => (
                <button key={name} aria-pressed={name === chosen} onClick={() => setChosen(name)}>
                  {name}
                </button>
              ))}
            </div>
            {found.includes(chosen) && (
              <Document key={`${scope}:${chosen}`} profile={profile} name={chosen} />
            )}
          </>
        )
      }
    </Loadable>
  )
}

function Document({ profile, name }: { profile?: string; name: string }) {
  const params: Record<string, string> = profile ? { profile, name } : { name }
  const document = useApiResource(`document:${profile ?? ''}:${name}`, () =>
    api<object>(profile ? 'profileConfig' : 'config', { params }),
  )
  return (
    <Loadable resource={document}>
      {(value) => <pre className="document">{JSON.stringify(value, null, 2)}</pre>}
    </Loadable>
  )
}
