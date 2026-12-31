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

/** Sends the changes to each thing one at a time, as two on their way at once may arrive in the
 * other order. What is asked while one is under way is sent when that one is through, and only
 * the latest of it. A refusal drops what waited. */
export function inTurn() {
  const under = new Map<string, { waiting?: Change }>()
  /** True to the caller who saw the last of them through. */
  async function send(
    key: string,
    change: Change,
    ask: (change: Change) => Promise<unknown>,
  ): Promise<boolean> {
    const busy = under.get(key)
    if (busy) {
      busy.waiting = latest(busy.waiting, change)
      return false
    }
    const mine: { waiting?: Change } = {}
    under.set(key, mine)
    try {
      for (let next: Change | undefined = change; next; next = mine.waiting) {
        mine.waiting = undefined
        await ask(next)
      }
      return true
    } finally {
      under.delete(key)
    }
  }
  /** Forget what waits to be sent to a thing. What is on its way goes on. */
  send.drop = (key: string) => {
    const busy = under.get(key)
    if (busy) busy.waiting = undefined
  }
  return send
}
