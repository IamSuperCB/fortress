import { Notice } from './Notice.tsx'

/** Whether a system answered a check, such as a C-ECHO, and what it said. */
export function ReachNotice({ reachable, detail }: { reachable: boolean; detail: string }) {
  return (
    <Notice kind={reachable ? 'info' : 'warning'}>
      {reachable ? 'Reachable' : 'Not reachable'}: {detail}
    </Notice>
  )
}
