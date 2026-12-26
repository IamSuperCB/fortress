import { useSyncExternalStore } from 'react'

import { endpoints } from './contract.ts'
import { createSyncStore } from './createSyncStore.ts'
import { assetFingerprint } from './sync.ts'

const EVERY_MS = 60_000

async function fetched(address: string): Promise<Response> {
  const response = await fetch(address, { cache: 'no-store' })
  if (!response.ok) throw new Error(`${address} answered ${response.status}`)
  return response
}

const store = createSyncStore({
  contract: endpoints,
  // Read as the app loads, before anything adds to the page.
  loaded: assetFingerprint(document.documentElement.innerHTML),
  openapi: async () => (await fetched('/openapi.json')).json(),
  page: async () => (await fetched('/')).text(),
  now: () => Date.now(),
  repeat(check) {
    const whenSeen = () => {
      if (document.visibilityState === 'visible') check()
    }
    const timer = setInterval(whenSeen, EVERY_MS)
    document.addEventListener('visibilitychange', whenSeen)
    return () => {
      clearInterval(timer)
      document.removeEventListener('visibilitychange', whenSeen)
    }
  },
})

export function useSyncStatus() {
  return useSyncExternalStore(store.subscribe, store.get)
}
