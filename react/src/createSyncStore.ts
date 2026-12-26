/** Keeps the answer to "is this tab behind?", asking while somebody is looking. */
import { assetFingerprint, contractStatus, isStale, missingEndpoints } from './sync.ts'
import type { ContractStatus, Endpoint } from './sync.ts'

export interface SyncState {
  status: ContractStatus
  missing: string[]
  stale: boolean
  checkedAt: number | null
}

export interface SyncSources {
  contract: Record<string, Endpoint>
  /** The fingerprint of the build that is running. */
  loaded: string
  openapi: () => Promise<unknown>
  page: () => Promise<string>
  now: () => number
  /** Call `check` from time to time, and give back what stops it. */
  repeat: (check: () => void) => () => void
}

export function createSyncStore(sources: SyncSources) {
  let state: SyncState = { status: 'unchecked', missing: [], stale: false, checkedAt: null }
  let running: Promise<void> | null = null
  let stop: (() => void) | null = null
  const listeners = new Set<() => void>()

  const change = (next: SyncState) => {
    state = next
    for (const listener of listeners) listener()
  }

  function check(): Promise<void> {
    running ??= (async () => {
      try {
        const [openapi, page] = await Promise.all([sources.openapi(), sources.page()])
        const missing = missingEndpoints(sources.contract, openapi)
        change({
          status: contractStatus(missing, true),
          missing,
          stale: isStale(sources.loaded, assetFingerprint(page)),
          checkedAt: sources.now(),
        })
      } catch {
        // What was known stays known.
        change({ ...state, status: 'unreachable', checkedAt: sources.now() })
      } finally {
        running = null
      }
    })()
    return running
  }

  return {
    get: () => state,
    check,
    subscribe(listener: () => void) {
      listeners.add(listener)
      if (!stop) {
        void check()
        stop = sources.repeat(() => void check())
      }
      return () => {
        listeners.delete(listener)
        if (!listeners.size && stop) {
          stop()
          stop = null
        }
      }
    },
  }
}
