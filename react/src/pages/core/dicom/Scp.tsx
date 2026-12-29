import { useEffect } from 'react'

import { api } from '../../../api.ts'
import { AeTitles } from '../../../dicom/scp/AeTitles.tsx'
import { Listener } from '../../../dicom/scp/Listener.tsx'
import { SettingsSection } from '../../../dicom/scp/SettingsSection.tsx'
import type { AeTitle, ScpSettings, ScpStatus } from '../../../dicom/scp/state.ts'
import { Loadable } from '../../../Loadable.tsx'
import { useApiResource } from '../../../useApiResource.ts'

/** The listener that other DICOM systems send to and ask. */
export function Scp() {
  const status = useApiResource('scpStatus', () => api<ScpStatus>('scpStatus'))
  const settings = useApiResource('scpSettings', () => api<ScpSettings>('scpSettings'))
  const titles = useApiResource('aeTitles', () => api<{ ae_titles: AeTitle[] }>('aeTitles'))
  const profiles = useApiResource('profiles', () => api<{ names: string[] }>('profiles'))
  const reload = () => {
    status.reload()
    settings.reload()
    titles.reload()
  }

  // Associations come and go, and the command line changes the same settings.
  const again = status.reload
  useEffect(() => {
    const timer = setInterval(() => {
      if (document.visibilityState === 'visible') again()
    }, 5000)
    return () => clearInterval(timer)
  }, [again])

  // In `multitude` anyone but the server's own account is refused, and this says so once.
  return (
    <section>
      <h2>DICOM SCP</h2>
      <Loadable resource={status}>
        {(found) => (
          <>
            <Listener status={found} onChanged={reload} />
            <Loadable resource={settings}>
              {(values) => <SettingsSection settings={values} onChanged={reload} />}
            </Loadable>
            <Loadable resource={titles}>
              {({ ae_titles }) => (
                <AeTitles
                  titles={ae_titles}
                  profiles={profiles.data?.names ?? []}
                  onChanged={reload}
                />
              )}
            </Loadable>
          </>
        )}
      </Loadable>
    </section>
  )
}
