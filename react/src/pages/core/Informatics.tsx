import { ConnectionStatus } from '../../ConnectionStatus.tsx'
import { formatRoute } from '../../route.ts'

/** What there is under Informatics, and the archive a profile finds studies in: what it is set
 * to, and whether it answers. */
export function Informatics({ profile, owner }: { profile: string; owner: boolean }) {
  const params = { profile }
  const to = (sub: string) => formatRoute({ section: 'core', page: 'informatics', sub, params })

  return (
    <section>
      <h2>Informatics of {profile}</h2>
      <div className="card">
        <h3>
          <a href={to('worklists')}>Worklists</a>
        </h3>
        <p>Your own lists of studies, to launch from.</p>
      </div>
      <div className="card">
        <h3>
          <a href={to('teaching')}>Teaching files</a>
        </h3>
        <p>Cases to teach from, shared by everyone using the profile.</p>
      </div>
      {/* The server refuses the search to anyone else. */}
      {owner && (
        <div className="card">
          <h3>
            <a href={to('studies')}>Find studies</a>
          </h3>
          <p>Search the archive below, and have it send a study into this profile.</p>
        </div>
      )}
      <h3>The archive studies are found in</h3>
      <ConnectionStatus
        system="informatics"
        profile={profile}
        owner={owner}
        setIn="informatics"
        asking="Sending a C-ECHO…"
      />
    </section>
  )
}
