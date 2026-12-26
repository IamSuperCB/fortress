/** Calls to the server, with the session's token, renewing it when it runs out. */
import { session, type SessionStore, type Tokens } from './auth.ts'
import { methodOf, url, type EndpointName, type Params, type Query } from './contract.ts'

export class ApiError extends Error {
  /** 0 when the server couldn't be reached. */
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

export interface CallOptions {
  params?: Params
  query?: Query
  /** Sent as JSON. */
  body?: unknown
  /** Sent as it is, for a picture. */
  file?: Blob
  /** What to make of the answer. */
  as?: 'json' | 'blob'
}

export type Api = <T = void>(name: EndpointName, options?: CallOptions) => Promise<T>

/** The server's `detail`, which is a sentence, or a list for a request it couldn't read. */
export async function failure(response: Response): Promise<ApiError> {
  let detail: unknown
  try {
    detail = (await response.json())?.detail
  } catch {
    detail = undefined
  }
  if (Array.isArray(detail)) {
    detail = detail
      .map((item) => `${(item?.loc ?? []).slice(1).join('.')}: ${item?.msg ?? 'not valid'}`)
      .join('; ')
  }
  const text = typeof detail === 'string' && detail ? detail : ''
  return new ApiError(response.status, text || `The server answered ${response.status}.`)
}

export function createApi(send: typeof fetch, store: SessionStore): Api {
  let renewing: Promise<void> | null = null

  async function request(name: EndpointName, options: CallOptions, tokens: Tokens | null) {
    const headers: Record<string, string> = {}
    if (tokens) headers.Authorization = `Bearer ${tokens.access_token}`
    let body: BodyInit | undefined
    if (options.file) {
      headers['Content-Type'] = 'application/octet-stream'
      body = options.file
    } else if (options.body !== undefined) {
      headers['Content-Type'] = 'application/json'
      body = JSON.stringify(options.body)
    }
    try {
      return await send(url(name, options.params, options.query), {
        method: methodOf(name),
        headers,
        body,
      })
    } catch {
      throw new ApiError(0, "The server can't be reached.")
    }
  }

  /** Trade the refresh token for a new pair. It works once, so only one request does it. */
  async function renew(used: Tokens): Promise<void> {
    if (store.get().tokens !== used) return
    renewing ??= (async () => {
      try {
        const body = { refresh_token: used.refresh_token }
        const response = await request('tokenRefresh', { body }, null)
        // Signed out, or in again, while this was on its way: its answer is for nobody.
        if (response.status === 401) {
          if (store.get().tokens === used) store.clear(true)
          return
        }
        if (!response.ok) throw await failure(response)
        const tokens = (await response.json()) as Tokens
        if (store.get().tokens === used) store.set(tokens)
      } finally {
        renewing = null
      }
    })()
    await renewing
  }

  return async function call<T = void>(name: EndpointName, options: CallOptions = {}) {
    const used = store.get().tokens
    let response = await request(name, options, used)
    if (response.status === 401 && used) {
      await renew(used)
      const tokens = store.get().tokens
      if (tokens) {
        response = await request(name, options, tokens)
        if (response.status === 401 && store.get().tokens === tokens) store.clear(true)
      }
    }
    if (!response.ok) throw await failure(response)
    if (response.status === 204) return undefined as T
    return (await (options.as === 'blob' ? response.blob() : response.json())) as T
  }
}

export const api = createApi((input, init) => fetch(input, init), session)

/** What to show for something thrown. */
export function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : String(error)
}
