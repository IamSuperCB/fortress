import { useMemo, useSyncExternalStore } from 'react'

import { formatRoute, parseRoute, type Route } from './route.ts'

function subscribe(listener: () => void) {
  window.addEventListener('hashchange', listener)
  return () => window.removeEventListener('hashchange', listener)
}

export function goTo(route: Route): void {
  window.location.hash = formatRoute(route)
}

export function useRoute(): Route {
  const hash = useSyncExternalStore(subscribe, () => window.location.hash)
  return useMemo(() => parseRoute(hash), [hash])
}
