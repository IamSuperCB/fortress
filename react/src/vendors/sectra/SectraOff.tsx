import { Notice } from '../../Notice.tsx'

/** Said where Sectra is needed, of a profile that has not switched it on, which is done on the
 * command line. */
export function SectraOff({
  app,
  profile,
  so = '',
}: {
  /** The command that switches it on. */
  app: string
  profile: string
  /** What follows from it, to end the first sentence with. */
  so?: string
}) {
  return (
    <Notice>
      The profile {profile} has not switched Sectra on{so}. Switch it on, then reload:{' '}
      <code>{`${app} -p ${profile} config set vendors --json '{"enabled": ["sectra"]}'`}</code>
    </Notice>
  )
}
