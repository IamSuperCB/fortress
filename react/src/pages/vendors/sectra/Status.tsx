import { ConnectionStatus } from '../../../ConnectionStatus.tsx'

/** The Sectra system of a profile: what it is set to, and whether it answers. */
export function Status({ profile, owner }: { profile: string; owner: boolean }) {
  return (
    <section>
      <h2>Sectra of {profile}</h2>
      <ConnectionStatus
        system="sectra"
        profile={profile}
        owner={owner}
        setIn="vendor_sectra"
        hidden="secret"
        asking="Sending a C-ECHO…"
      />
    </section>
  )
}
