import { Fields } from '../../Fields.tsx'

export function Paths({ profile }: { profile: string }) {
  return <Fields title={`Paths of ${profile}`} endpoint="profilePaths" params={{ profile }} />
}
