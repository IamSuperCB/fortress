import { api } from '../../api.ts'
import { Notice } from '../../Notice.tsx'
import { describeState, type ScpStatus } from './state.ts'
import { useAction } from '../../useAction.ts'

export function Listener({ status, onChanged }: { status: ScpStatus; onChanged: () => void }) {
  const { busy, problem, run } = useAction(onChanged)
  const set = (enabled: boolean) =>
    run(() => api('scpSettingsChange', { body: { enabled } }))
  return (
    <div className="card">
      <h3>Listener</h3>
      <p>
        <span className={`dot ${status.state}`} aria-hidden="true" /> {describeState(status)}
      </p>
      {status.state === 'running' && (
        <p className="muted">
          Open associations: {status.active_associations}
          {status.outdated_associations > 0 &&
            ` (${status.outdated_associations} on terms a new one would not get)`}
        </p>
      )}
      {status.ae_titles
        .filter((title) => title.problem)
        .map((title) => (
          <Notice key={title.ae_title} kind="warning">
            {title.ae_title}: {title.problem}
          </Notice>
        ))}
      {problem && <Notice kind="error">{problem}</Notice>}
      <button disabled={busy} onClick={() => set(!status.enabled)}>
        {status.enabled ? 'Turn off' : 'Turn on'}
      </button>
    </div>
  )
}
