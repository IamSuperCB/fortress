/** The session: held in memory, and copied to this tab's storage so that a reload keeps it. */

export const SESSION_KEY = 'iamsupercb.session'

export interface Tokens {
  access_token: string
  refresh_token: string
}

export interface SessionState {
  tokens: Tokens | null
  /** The server refused to renew it, so the sign-in page says why it is showing. */
  ended: boolean
}

export interface SessionStore {
  get(): SessionState
  set(tokens: Tokens): void
  clear(ended?: boolean): void
  subscribe(listener: () => void): () => void
}

function stored(storage: Storage | null): Tokens | null {
  try {
    const found = JSON.parse(storage?.getItem(SESSION_KEY) ?? 'null')
    return typeof found?.access_token === 'string' && typeof found?.refresh_token === 'string'
      ? found
      : null
  } catch {
    return null
  }
}

export function createSessionStore(storage: () => Storage | null): SessionStore {
  let state: SessionState | null = null
  const listeners = new Set<() => void>()
  const current = () => (state ??= { tokens: stored(storage()), ended: false })
  const change = (next: SessionState) => {
    state = next
    try {
      if (next.tokens) storage()?.setItem(SESSION_KEY, JSON.stringify(next.tokens))
      else storage()?.removeItem(SESSION_KEY)
    } catch {
      // A tab that can't store keeps the session until it is reloaded.
    }
    for (const listener of listeners) listener()
  }
  return {
    get: current,
    set: (tokens) =>
      change({
        tokens: { access_token: tokens.access_token, refresh_token: tokens.refresh_token },
        ended: false,
      }),
    clear: (ended = false) => change({ tokens: null, ended }),
    subscribe(listener) {
      listeners.add(listener)
      return () => listeners.delete(listener)
    },
  }
}

export const session = createSessionStore(() =>
  typeof sessionStorage === 'undefined' ? null : sessionStorage,
)
