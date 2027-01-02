/** Changes on their way to a hub: what is shown meanwhile, and sending them in order. */
import type { Change } from './types.ts'

/** What a thing will be once this is through, after what was asked before it. */
export function merged(before: Change, asked: Change): Change {
  return { ...before, ...asked, ...(asked.brightness !== undefined && { on: true }) }
}

/** What to send after the change under way, given what already waits and what is asked now. */
export function latest(waiting: Change | undefined, asked: Change): Change {
  // A brightness, or off, leaves nothing of what waited to be said. `on` alone keeps a brightness.
  if (asked.on === false || asked.brightness !== undefined) return asked
  return { ...waiting, ...asked }
}

/** What a change is sent to, and what it changes. */
export interface Target {
  /** Which hub of which profile. One hub's changes never wait for another's. */
  hub: string
  /** What is asked, such as `lights/3`. A later change to it takes the place of one that waits. */
  thing: string
  /** All that it changes, `thing` among them: a room is switched by its lights. Null is anything
   * the hub has. */
  reaches: readonly string[] | null
}

/** Whether two changes could undo each other, so that the order they arrive in matters. */
function clash(one: Target, other: Target): boolean {
  if (one.hub !== other.hub) return false
  if (!one.reaches || !other.reaches) return true
  return one.reaches.some((each) => other.reaches!.includes(each))
}

/** All that was asked of one thing, over when the last of it is through. */
interface Asked {
  key: string
  left: number
  through: Promise<void>
  done: () => void
  failed: (error: unknown) => void
}

interface Entry {
  target: Target
  change: Change
  ask: (change: Change) => Promise<unknown>
  of: Asked
}

/** Sends changes that reach the same things one at a time and in the order asked, as two on their
 * way at once may arrive in the other order. What reaches other things does not wait. Of what
 * waits for one thing only the latest is sent, unless something that reaches it was asked for in
 * between. */
export function inTurn() {
  const asked = new Map<string, Asked>()
  let under: Entry[] = []
  let waiting: Entry[] = []
  const keyOf = ({ hub, thing }: Pick<Target, 'hub' | 'thing'>) => JSON.stringify([hub, thing])

  function over(of: Asked) {
    // Not one that was started after this was forgotten.
    if (asked.get(of.key) === of) asked.delete(of.key)
  }

  /** Take these from what waits. */
  function unsend(unwanted: (entry: Entry) => boolean) {
    const gone = waiting.filter(unwanted)
    waiting = waiting.filter((entry) => !gone.includes(entry))
    for (const { of } of gone) {
      of.left -= 1
      if (of.left) continue
      over(of)
      of.done()
    }
  }

  /** Send what nothing under way, and nothing asked before it, is in the way of. */
  function go() {
    const ahead = [...under]
    for (const entry of [...waiting]) {
      if (!ahead.some((other) => clash(other.target, entry.target))) void deliver(entry)
      ahead.push(entry)
    }
  }

  async function deliver(entry: Entry) {
    const { of } = entry
    waiting = waiting.filter((each) => each !== entry)
    under.push(entry)
    let refusal: { error: unknown } | undefined
    try {
      await entry.ask(entry.change)
    } catch (error) {
      refusal = { error }
    }
    under = under.filter((each) => each !== entry)
    of.left -= 1
    if (refusal) {
      over(of)
      of.failed(refusal.error)
      unsend((each) => each.of === of)
    } else if (!of.left) {
      over(of)
      of.done()
    }
    go()
  }

  /** Over when all that was asked of the thing is through, for everyone who asked. A refusal
   * fails it for all of them, and drops what waited for that thing. */
  function send(target: Target, change: Change, ask: Entry['ask']): Promise<void> {
    const key = keyOf(target)
    let of = asked.get(key)
    if (!of) {
      let done!: () => void
      let failed!: (error: unknown) => void
      const through = new Promise<void>((resolve, reject) => {
        done = resolve
        failed = reject
      })
      of = { key, left: 0, through, done, failed }
      asked.set(key, of)
    }
    // The one that waits for this thing, unless something that reaches it has been asked since.
    let mine: Entry | undefined
    for (let index = waiting.length - 1; index >= 0; index -= 1) {
      const other = waiting[index]!
      if (other.of === of) mine = other
      if (mine || clash(other.target, target)) break
    }
    if (mine) Object.assign(mine, { target, ask, change: latest(mine.change, change) })
    else {
      of.left += 1
      waiting.push({ target, change, ask, of })
    }
    go()
    return of.through
  }
  /** Forget what waits to be sent to a thing. What is on its way goes on. */
  send.drop = (target: Pick<Target, 'hub' | 'thing'>) => {
    const of = asked.get(keyOf(target))
    if (of) unsend((each) => each.of === of)
    go()
  }
  /** Forget all that waits, and wait for nothing that is on its way. */
  send.forget = () => {
    unsend(() => true)
    under = []
    asked.clear()
  }
  return send
}
