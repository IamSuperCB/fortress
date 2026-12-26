import { useSyncStatus } from './useSyncStatus.ts'

const SAYS = {
  unchecked: 'Checking the server…',
  'in-step': 'In step with the server',
  drifted: 'The server and this page differ',
  unreachable: 'The server can’t be reached',
}

export function SyncStatusLine() {
  const { status, stale, checkedAt } = useSyncStatus()
  return (
    <span className="muted">
      {status === 'in-step' && stale ? 'A newer version is being served' : SAYS[status]}
      {checkedAt !== null && ` · checked ${new Date(checkedAt).toLocaleTimeString()}`}
    </span>
  )
}
