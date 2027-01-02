/** One hub of a profile, asked again every few seconds, and switching what it has. */
import { useEffect, useRef, useState } from 'react'

import { api, messageOf } from '../api.ts'
import { session } from '../auth.ts'
import { useApiResource, type Resource } from '../useApiResource.ts'
import { inTurn, merged } from './changes.ts'
import type { Change, Hub, Scene } from './types.ts'

const AGAIN_MS = 5000

// One for the whole app: a page left and come back to must not get ahead of what it asked before.
const send = inTurn()
// What waits was asked by whoever is leaving, and is not to be sent as whoever comes next.
session.subscribe(() => {
  if (!session.get().tokens) send.forget()
})

export type Kind = 'rooms' | 'zones' | 'lights' | 'fans' | 'shades'

/** Where each kind of thing is changed, and what its ID is called there. */
const CHANGED = {
  rooms: ['homeRoom', 'room_id'],
  zones: ['homeZone', 'zone_id'],
  lights: ['homeLight', 'light_id'],
  fans: ['homeFan', 'fan_id'],
  shades: ['homeShade', 'shade_id'],
} as const

/** A hub as it was answered, and which request asked for it. */
type Answer = { hub: Hub; request: number }

/** A change asked for, and the last request whose answer may still be from before it. */
interface Asked {
  change: Change
  until: number
}

export interface HomeState {
  hub: Resource<Hub>
  /** What was refused, by the card it was asked from. */
  problems: Record<string, string>
  switchTo: (vendor: string, kind: Kind, id: string, change: Change, card: string) => void
  /** Stop a shade where it is. */
  stop: (vendor: string, id: string, card: string) => void
  recall: (vendor: string, id: string, card: string) => void
}

/** The hub with what was asked and may not be told of yet. */
function overlaid({ hub, request }: Answer, asked: Record<string, Asked>): Hub {
  function as<T extends { id: string }>(kind: Kind, thing: T): T {
    const wanted = asked[`${hub.vendor}/${kind}/${thing.id}`]
    return wanted && request <= wanted.until ? { ...thing, ...wanted.change } : thing
  }
  return {
    ...hub,
    rooms: hub.rooms.map((room) => ({
      ...as('rooms', room),
      lights: room.lights.map((light) => as('lights', light)),
      fans: room.fans.map((fan) => as('fans', fan)),
      shades: room.shades.map((shade) => as('shades', shade)),
    })),
    other_lights: hub.other_lights.map((light) => as('lights', light)),
    other_fans: hub.other_fans.map((fan) => as('fans', fan)),
    other_shades: hub.other_shades.map((shade) => as('shades', shade)),
    // The same lights as above, so what was asked of one shows in both places.
    zones: hub.zones.map((zone) => ({
      ...as('zones', zone),
      lights: zone.lights.map((light) => as('lights', light)),
    })),
  }
}

export function useHome(profile: string, vendor: string): HomeState {
  const sent = useRef(0)
  const unanswered = useRef(0)
  const [asked, setAsked] = useState<Record<string, Asked>>({})
  const [problems, setProblems] = useState<Record<string, string>>({})
  const answer = useApiResource(`home:${profile}:${vendor}`, async (): Promise<Answer> => {
    const request = ++sent.current
    unanswered.current += 1
    try {
      return { hub: await api<Hub>('homeHub', { params: { profile, vendor } }), request }
    } finally {
      unanswered.current -= 1
    }
  })

  const again = answer.reload
  useEffect(() => {
    const timer = setInterval(() => {
      // Not while one is on its way: each request drops the one before, so a hub slow to answer
      // would never be heard.
      if (document.visibilityState === 'visible' && unanswered.current === 0) again()
    }, AGAIN_MS)
    return () => clearInterval(timer)
  }, [again])

  /** The hub's name in the queue, which every profile and page shares. */
  const at = (vendor: string) => JSON.stringify([profile, vendor])

  /** What a change to this reaches, as far as the hub has told: a room or a zone is its lights
   * too. A light is in both, so what is asked of either is sent in the order asked. */
  function reached(thing: string): string[] {
    const hub = answer.data?.hub
    const group =
      hub?.rooms.find((each) => thing === `rooms/${each.id}`) ??
      hub?.zones.find((each) => thing === `zones/${each.id}`)
    return [thing, ...(group?.lights.map((light) => `lights/${light.id}`) ?? [])]
  }

  /** A room's scene reaches that room and its lights, a zone's that zone and its own, and one of
   * the whole home anything. */
  function reachedByScene(id: string): string[] | null {
    const hub = answer.data?.hub
    const saved = (each: { scenes: Scene[] }) => each.scenes.some((own) => own.id === id)
    const room = hub?.rooms.find(saved)
    const zone = hub?.zones.find(saved)
    const group = room ? `rooms/${room.id}` : zone && `zones/${zone.id}`
    return group ? [`scenes/${id}`, ...reached(group)] : null
  }

  const said = (card: string, problem: string) =>
    setProblems((was) => ({ ...was, [card]: problem }))

  async function switching(
    vendor: string,
    kind: Kind,
    id: string,
    change: Change,
    card: string,
  ) {
    const key = `${vendor}/${kind}/${id}`
    setAsked((was) => {
      const before = was[key]?.until === Infinity ? was[key].change : {}
      return { ...was, [key]: { change: merged(before, change), until: Infinity } }
    })
    said(card, '')
    const [name, ident] = CHANGED[kind]
    const params = { profile, vendor, [ident]: id }
    const thing = `${kind}/${id}`
    const target = { hub: at(vendor), thing, reaches: reached(thing) }
    try {
      await send(target, change, (body) => api(name, { params, body }))
      const until = sent.current
      // Not there any more if the shade was stopped meanwhile.
      setAsked((was) => (was[key] ? { ...was, [key]: { change: was[key].change, until } } : was))
    } catch (error) {
      setAsked(({ [key]: _refused, ...rest }) => rest)
      said(card, messageOf(error))
    }
    again()
  }

  async function stopping(vendor: string, id: string, card: string) {
    const key = `${vendor}/shades/${id}`
    // A position not yet sent is not sent, and the hub says where the shade stopped.
    send.drop({ hub: at(vendor), thing: `shades/${id}` })
    setAsked(({ [key]: _stopped, ...rest }) => rest)
    said(card, '')
    try {
      await api('homeShadeStop', { params: { profile, vendor, shade_id: id } })
    } catch (error) {
      said(card, messageOf(error))
    }
    again()
  }

  async function recall(vendor: string, id: string, card: string) {
    said(card, '')
    const target = { hub: at(vendor), thing: `scenes/${id}`, reaches: reachedByScene(id) }
    try {
      // After what was asked of its lights before it, which would otherwise undo it.
      await send(target, {}, () => api('homeScene', { params: { profile, vendor, scene_id: id } }))
    } catch (error) {
      said(card, messageOf(error))
    }
    again()
  }

  return {
    hub: { ...answer, data: answer.data && overlaid(answer.data, asked) },
    problems,
    switchTo: (...what) => void switching(...what),
    stop: (...what) => void stopping(...what),
    recall: (...what) => void recall(...what),
  }
}
