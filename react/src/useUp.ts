import { useEffect, useRef } from 'react'

/** Whether the view is still on the page. What it asked of the server can end after it has left,
 * and must not then take the user anywhere. */
export function useUp() {
  const up = useRef(false)
  useEffect(() => {
    up.current = true
    return () => {
      up.current = false
    }
  }, [])
  return up
}
