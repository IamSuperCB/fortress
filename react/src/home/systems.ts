/** The home systems, each of which has a page of its own under Home Automation. */

export interface System {
  /** What people call it. */
  name: string
  /** What its page is called. */
  title: string
  /** What the server calls its vendor. */
  vendor: string
  /** The command that pairs it, after the program and the profile. */
  pair: string
}

/** By the name of the page in the address. */
export const SYSTEMS: Record<string, System> = {
  hue: {
    name: 'Philips Hue',
    title: 'Philips Hue rooms',
    vendor: 'philips',
    pair: 'vendors philips hue pair --host <bridge IP>',
  },
  caseta: {
    name: 'Lutron Caséta',
    title: 'Lutron Caséta rooms',
    vendor: 'lutron',
    pair: 'vendors lutron caseta pair --host <hub IP>',
  },
}
