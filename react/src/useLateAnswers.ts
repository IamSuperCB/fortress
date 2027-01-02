import { useRef } from 'react'

/** For dropping an answer that comes after what it was asked about has left the page. */
export function useLateAnswers() {
  const turn = useRef(0)

  /** Says, when called later, whether what is asked now is still wanted. */
  function asking(): () => boolean {
    const asked = turn.current
    return () => turn.current === asked
  }

  return {
    asking,
    /** Nothing asked before now is wanted any more. */
    drop() {
      turn.current += 1
    },
    /** Ask, and take the answer. If it was dropped meanwhile, neither the answer nor a failure
     * is heard of. */
    async ask<T>(question: () => Promise<T>, take: (answer: T) => void): Promise<void> {
      const wanted = asking()
      try {
        const answer = await question()
        if (wanted()) take(answer)
      } catch (error) {
        if (wanted()) throw error
      }
    },
  }
}
