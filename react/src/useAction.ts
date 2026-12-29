import { useState } from 'react'

import { messageOf } from './api.ts'

/** A change to the server, with whether it is under way and what went wrong. */
export function useAction(done: () => void) {
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState('')

  async function run(action: () => Promise<unknown>): Promise<boolean> {
    setBusy(true)
    setProblem('')
    try {
      await action()
      done()
      return true
    } catch (error) {
      setProblem(messageOf(error))
      return false
    } finally {
      setBusy(false)
    }
  }

  /** Take back what went wrong, once it no longer says anything about what is shown. */
  const clear = () => setProblem('')

  return { busy, problem, run, clear }
}
