import { Component, type ReactNode } from 'react'

import { Notice } from './Notice.tsx'

/** Keeps a page that breaks from taking the rest of the app with it. */
export class ErrorBoundary extends Component<{ children: ReactNode }, { failed: string }> {
  state = { failed: '' }

  static getDerivedStateFromError(error: unknown) {
    return { failed: error instanceof Error ? error.message : String(error) }
  }

  render() {
    if (!this.state.failed) return this.props.children
    return (
      <Notice kind="error">
        This page stopped working: {this.state.failed}{' '}
        <button onClick={() => window.location.reload()}>Reload</button>
      </Notice>
    )
  }
}
