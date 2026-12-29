import { Notice } from '../../Notice.tsx'
import type { Viewer } from './useViewerLaunch.ts'

/** The choice of viewer tab, and what came of the last launch from a list. */
export function ViewerControls({ viewer }: { viewer: Viewer }) {
  return (
    <>
      <div className="actions">
        <label className="check">
          <input
            type="checkbox"
            checked={viewer.reuse}
            onChange={(event) => viewer.chooseReuse(event.target.checked)}
          />
          Reuse the viewer tab
        </label>
      </div>
      {viewer.problem && <Notice kind="error">{viewer.problem}</Notice>}
      {viewer.blocked && (
        <Notice kind="warning">
          The browser did not open a tab.{' '}
          <a href={viewer.blocked} target="_blank" rel="noreferrer">
            Open the viewer
          </a>
        </Notice>
      )}
    </>
  )
}
