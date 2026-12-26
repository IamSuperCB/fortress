import type { ReactNode } from 'react'

export function Notice({
  kind = 'info',
  children,
}: {
  kind?: 'info' | 'warning' | 'error'
  children: ReactNode
}) {
  return (
    <div className={`notice ${kind}`} role={kind === 'error' ? 'alert' : 'status'}>
      {children}
    </div>
  )
}
