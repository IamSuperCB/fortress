import { api } from '../../api.ts'
import { KeyValues } from '../../KeyValues.tsx'
import { Loadable } from '../../Loadable.tsx'
import { useApiResource } from '../../useApiResource.ts'

export function Settings() {
  const settings = useApiResource('settings', () => api<Record<string, object>>('settings'))
  return (
    <section>
      <h2>Settings</h2>
      <p className="muted">What this server loaded when it started. Secrets are hidden.</p>
      <Loadable resource={settings}>
        {(found) =>
          Object.entries(found).map(([name, values]) => (
            <div key={name}>
              <h3>{name}</h3>
              <KeyValues values={values} />
            </div>
          ))
        }
      </Loadable>
    </section>
  )
}
