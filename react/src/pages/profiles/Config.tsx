import { ConfigBrowser } from '../../ConfigBrowser.tsx'

export function Config({ profile }: { profile: string }) {
  return (
    <section>
      <h2>Config documents of {profile}</h2>
      <ConfigBrowser key={profile} profile={profile} />
    </section>
  )
}
