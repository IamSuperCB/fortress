import { Component, type ReactNode } from 'react'

import { Notice } from '../Notice.tsx'

/** Keeps the note editable in the plain editor when the Rich one can't be loaded or breaks. */
export class RichBoundary extends Component<
  { fallback: ReactNode; children: ReactNode },
  { failed: string }
> {
  state = { failed: '' }

  static getDerivedStateFromError(error: unknown) {
    return { failed: error instanceof Error ? error.message : String(error) }
  }

  render() {
    if (!this.state.failed) return this.props.children
    return (
      <>
        <Notice kind="error">
          The Rich editor can’t be used: {this.state.failed} This is the plain one.
        </Notice>
        {this.props.fallback}
      </>
    )
  }
}
