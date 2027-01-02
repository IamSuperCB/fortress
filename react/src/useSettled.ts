import { useEffect, useState } from 'react'

/** A value once it has stopped changing for `ms` milliseconds, so that what is typed is acted on
 * after it and not at each letter. */
export function useSettled<T>(value: T, ms: number): T {
  const [settled, setSettled] = useState(value)
  useEffect(() => {
    const timer = setTimeout(() => setSettled(value), ms)
    return () => clearTimeout(timer)
  }, [value, ms])
  return settled
}
