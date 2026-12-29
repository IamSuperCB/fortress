import { useCallback, useEffect, useRef, useState } from 'react'

import { messageOf } from './api.ts'

export interface Resource<T> {
  data: T | undefined
  error: string | undefined
  reload: () => void
  /** While another view of the same thing is on its way, and what is here is the one before. */
  waiting: boolean
}

interface State<T> {
  key: string
  of: string
  data?: T
  error?: string
}

/** Something fetched from the server. `key` says which, so one answer never passes for another.
 * `of` says what it is a view of, where there are several, as the pages of a list: what was
 * fetched of it stays until the next view is here. */
export function useApiResource<T>(
  key: string,
  load: () => Promise<T>,
  of: string = key,
): Resource<T> {
  const [state, setState] = useState<State<T>>({ key, of })
  const [turn, setTurn] = useState(0)
  const latest = useRef(load)
  latest.current = load

  useEffect(() => {
    let current = true
    latest.current().then(
      (data) => current && setState({ key, of, data }),
      (error) =>
        current &&
        setState((was) => ({
          key,
          of,
          data: was.of === of ? was.data : undefined,
          error: messageOf(error),
        })),
    )
    return () => {
      current = false
    }
  }, [key, of, turn])

  const reload = useCallback(() => setTurn((was) => was + 1), [])
  const fresh = state.key === key
  const data = state.of === of ? state.data : undefined
  return {
    data,
    error: fresh ? state.error : undefined,
    reload,
    waiting: !fresh && data !== undefined,
  }
}
