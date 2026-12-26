import { useCallback, useEffect, useRef, useState } from 'react'

import { messageOf } from './api.ts'

export interface Resource<T> {
  data: T | undefined
  error: string | undefined
  reload: () => void
}

/** Something fetched from the server. `key` says which, so one answer never passes for another. */
export function useApiResource<T>(key: string, load: () => Promise<T>): Resource<T> {
  const [state, setState] = useState<{ key: string; data?: T; error?: string }>({ key })
  const [turn, setTurn] = useState(0)
  const latest = useRef(load)
  latest.current = load

  useEffect(() => {
    let current = true
    latest.current().then(
      (data) => current && setState({ key, data }),
      (error) =>
        current &&
        setState((was) => ({
          key,
          data: was.key === key ? was.data : undefined,
          error: messageOf(error),
        })),
    )
    return () => {
      current = false
    }
  }, [key, turn])

  const reload = useCallback(() => setTurn((was) => was + 1), [])
  const fresh = state.key === key
  return {
    data: fresh ? state.data : undefined,
    error: fresh ? state.error : undefined,
    reload,
  }
}
