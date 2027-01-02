import { Notice } from './Notice.tsx'

/** Whether a system answered a check, such as a C-ECHO, as its `status` route says it. */
export interface Reach {
  reachable: boolean
  detail: string
  vendor?: string
  /** A DICOM system's only: the DIMSE status, or null without an answer to give one. */
  status_code?: number | null
}

/** Whether a system answered a check, and what it said. */
export function ReachNotice({ reachable, detail }: Reach) {
  return (
    <Notice kind={reachable ? 'info' : 'warning'}>
      {reachable ? 'Reachable' : 'Not reachable'}: {detail}
    </Notice>
  )
}
