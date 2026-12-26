import { NotesBrowser } from '../../notes/NotesBrowser.tsx'
import type { Route } from '../../route.ts'

export function Notes({ profile, user, route }: { profile: string; user: string; route: Route }) {
  return (
    <section>
      <h2>Notes of {profile}</h2>
      <NotesBrowser key={profile} scope={{ kind: 'profile', profile }} user={user} route={route} />
    </section>
  )
}
