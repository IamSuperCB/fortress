import { Notice } from './Notice.tsx'
import { useSyncStatus } from './useSyncStatus.ts'

/** Says when this tab and the server no longer match. */
export function SyncBanner() {
  const { stale, missing } = useSyncStatus()
  if (!stale && !missing.length) return null
  return (
    <Notice kind="warning">
      {stale && <span>The server now has a newer version of this app. </span>}
      {missing.length > 0 && (
        <span title={missing.join('\n')}>
          The server doesn’t offer {missing.length} of the things this page uses, so parts of it
          may not work.{' '}
        </span>
      )}
      <button onClick={() => window.location.reload()}>Reload</button>
    </Notice>
  )
}
