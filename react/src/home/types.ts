/** What the server's Home Automation routes answer with and take. */

export interface Light {
  id: string
  name: string
  on: boolean
  /** In percent, or null for what can't be dimmed. */
  brightness: number | null
}

export type Speed = 'off' | 'low' | 'medium' | 'medium-high' | 'high'

export interface Fan {
  id: string
  name: string
  /** Null if the hub did not say. */
  speed: Speed | null
}

export interface Shade {
  id: string
  name: string
  /** How far open in percent, 0 being closed, or null if the hub did not say. */
  position: number | null
}

export interface Scene {
  id: string
  name: string
}

/** A room is on if any of its lights is, and is switched and dimmed as one. That is its lights'
 * business: its fans and shades are each on their own. */
export interface Room extends Light {
  lights: Light[]
  scenes: Scene[]
  fans: Fan[]
  shades: Shade[]
}

/** Lights grouped across rooms, switched and dimmed as one. Each of them is in its room too, or
 * among those in none. */
export interface Zone extends Light {
  lights: Light[]
  scenes: Scene[]
}

export interface Hub {
  vendor: string
  name: string
  /** Why nothing of it is here, if it could not be asked. */
  problem: string | null
  rooms: Room[]
  other_lights: Light[]
  /** The scenes of the whole home. A room's or a zone's own are in it. */
  scenes: Scene[]
  other_fans: Fan[]
  other_shades: Shade[]
  zones: Zone[]
}

/** What to make of one thing: of a room, a zone or a light, `on`, `brightness` or both, and a
 * brightness switches on; of a fan, a speed; of a shade, a position. */
export interface Change {
  on?: boolean
  brightness?: number
  speed?: Speed
  position?: number
}
