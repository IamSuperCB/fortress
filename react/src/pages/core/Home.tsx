import { Lamp } from '../../home/Lamp.tsx'
import { SYSTEMS } from '../../home/systems.ts'
import type { Zone } from '../../home/types.ts'
import { useHome } from '../../home/useHome.ts'
import { Loadable } from '../../Loadable.tsx'
import { Notice } from '../../Notice.tsx'
import { formatRoute } from '../../route.ts'

/** Home Automation: every room of the profile's home systems, each with a switch. */
export function Home({
  profile,
  enabled,
}: {
  profile: string
  /** The vendors the profile has on. */
  enabled: string[]
}) {
  const page = (sub: string) =>
    formatRoute({ section: 'core', page: 'home', sub, params: { profile } })
  const on = Object.entries(SYSTEMS).filter(([, { vendor }]) => enabled.includes(vendor))

  return (
    <section>
      <h2>Home Automation of {profile}</h2>
      {on.length === 0 && (
        <Notice>
          The profile {profile} has no home system switched on. How to set one up is on its page:{' '}
          {Object.entries(SYSTEMS).map(([sub, { title }], index) => (
            <span key={sub}>
              {index > 0 && ', '}
              <a href={page(sub)}>{title}</a>
            </span>
          ))}
          .
        </Notice>
      )}
      {on.map(([sub, { title, vendor }]) => (
        <Summary key={sub} profile={profile} vendor={vendor} title={title} href={page(sub)} />
      ))}
    </section>
  )
}

/** The rooms and zones of one system, to switch their lights on and off. The rest is on its own
 * page. */
function Summary({
  profile,
  vendor,
  title,
  href,
}: {
  profile: string
  vendor: string
  title: string
  href: string
}) {
  const home = useHome(profile, vendor)

  /** A line for each room or zone, and why any of them was refused. */
  const switches = (kind: 'rooms' | 'zones', groups: Zone[]) => (
    <>
      <ul className="rows">
        {groups.map((group) => (
          <li key={group.id}>
            {group.lights.length > 0 ? (
              <Lamp
                lamp={{ ...group, brightness: null }}
                onChange={(change) =>
                  home.switchTo(vendor, kind, group.id, change, `${vendor}/${group.id}`)
                }
              />
            ) : (
              <div className="lamp">
                <span>{group.name}</span>
              </div>
            )}
          </li>
        ))}
      </ul>
      {groups.map((group) => {
        const refused = home.problems[`${vendor}/${group.id}`]
        return (
          refused && (
            <Notice key={group.id} kind="error">
              {group.name}: {refused}
            </Notice>
          )
        )
      })}
    </>
  )

  return (
    <div className="card">
      <h3>
        <a href={href}>{title}</a>
      </h3>
      <Loadable resource={home.hub}>
        {({ problem, rooms, zones, ...loose }) => {
          const { other_lights: lights, other_fans: fans, other_shades: shades } = loose
          const others = lights.length + fans.length + shades.length
          const thing = others === lights.length ? 'light' : 'device'
          return (
            <>
              {problem && <Notice kind="warning">{problem}</Notice>}
              {switches('rooms', rooms)}
              {others > 0 && (
                <p className="muted">
                  <a href={href}>
                    {others} {others === 1 ? thing : `${thing}s`} in no room
                  </a>
                </p>
              )}
              {zones.length > 0 && (
                <>
                  <h4>Zones</h4>
                  {switches('zones', zones)}
                </>
              )}
              {!problem && rooms.length === 0 && zones.length === 0 && others === 0 && (
                <p className="muted">It has no rooms or lights.</p>
              )}
            </>
          )
        }}
      </Loadable>
    </div>
  )
}
