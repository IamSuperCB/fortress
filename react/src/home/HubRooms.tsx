import { Notice } from '../Notice.tsx'
import { formatRoute } from '../route.ts'
import { FanLine, ShadeLine } from './Devices.tsx'
import { Lamp } from './Lamp.tsx'
import type { Fan, Hub, Light, Scene, Shade } from './types.ts'
import type { HomeState } from './useHome.ts'

/** What one hub has: the scenes of the whole home, a card for each room, and one for what is in
 * none. */
export function HubRooms({
  profile,
  hub: { vendor, name, problem, rooms, scenes, ...others },
  home: { problems, switchTo, stop, recall },
}: {
  profile: string
  hub: Hub
  home: HomeState
}) {
  const about = formatRoute({ section: 'vendors', page: vendor, params: { profile } })
  const { other_lights, other_fans, other_shades } = others
  const loose = other_lights.length + other_fans.length + other_shades.length

  const things = (lights: Light[], fans: Fan[], shades: Shade[], card: string) => (
    <ul className="rows">
      {lights.map((light) => (
        <li key={light.id}>
          <Lamp
            lamp={light}
            onChange={(change) => switchTo(vendor, 'lights', light.id, change, card)}
          />
        </li>
      ))}
      {fans.map((fan) => (
        <li key={fan.id}>
          <FanLine fan={fan} onSpeed={(speed) => switchTo(vendor, 'fans', fan.id, { speed }, card)} />
        </li>
      ))}
      {shades.map((shade) => (
        <li key={shade.id}>
          <ShadeLine
            shade={shade}
            onMove={(position) => switchTo(vendor, 'shades', shade.id, { position }, card)}
            onStop={() => stop(vendor, shade.id, card)}
          />
        </li>
      ))}
    </ul>
  )
  const chips = (found: Scene[], of: string, card: string) =>
    found.length > 0 && (
      <div className="chips" role="group" aria-label={`Scenes of ${of}`}>
        {found.map((scene) => (
          <button type="button" key={scene.id} onClick={() => recall(vendor, scene.id, card)}>
            {scene.name}
          </button>
        ))}
      </div>
    )
  const refused = (card: string) =>
    problems[card] && <Notice kind="error">{problems[card]}</Notice>

  return (
    <>
      <h3>
        <a href={about}>{name}</a>
      </h3>
      {problem && <Notice kind="warning">{problem}</Notice>}
      {scenes.length > 0 && (
        <div className="card">
          <h4>Scenes</h4>
          {chips(scenes, name, `${vendor}/scenes`)}
          {refused(`${vendor}/scenes`)}
        </div>
      )}
      {rooms.map((room) => {
        const card = `${vendor}/${room.id}`
        return (
          <div className="card" key={room.id}>
            {/* A room is switched by its lights: with none, there is nothing to switch. */}
            {room.lights.length > 0 ? (
              <Lamp
                heading
                lamp={room}
                onChange={(change) => switchTo(vendor, 'rooms', room.id, change, card)}
              />
            ) : (
              <h4>{room.name}</h4>
            )}
            {chips(room.scenes, room.name, card)}
            {things(room.lights, room.fans, room.shades, card)}
            {refused(card)}
          </div>
        )
      })}
      {loose > 0 && (
        <div className="card">
          <h4>In no room</h4>
          {things(other_lights, other_fans, other_shades, `${vendor}/others`)}
          {refused(`${vendor}/others`)}
        </div>
      )}
      {!problem && rooms.length === 0 && loose === 0 && (
        <p className="muted">It has no rooms or lights.</p>
      )}
    </>
  )
}
