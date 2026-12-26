import type { ReactNode } from 'react'

import { Notice } from './Notice.tsx'
import type { Resource } from './useApiResource.ts'

/** A resource once it is here, and what went wrong if anything did. */
export function Loadable<T>({
  resource,
  children,
}: {
  resource: Resource<T>
  children: (data: T) => ReactNode
}) {
  if (resource.data === undefined) {
    if (!resource.error) return <p className="muted">Loading…</p>
    return (
      <Notice kind="error">
        {resource.error} <button onClick={resource.reload}>Try again</button>
      </Notice>
    )
  }
  return (
    <>
      {resource.error && <Notice kind="error">{resource.error}</Notice>}
      {children(resource.data)}
    </>
  )
}
