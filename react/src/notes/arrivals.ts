/**
 * Links of uploaded pictures on their way into a note's text. An upload can outlast the view that
 * asked for it, so whichever view of the note is up takes them in, into the text as it then is.
 */

export interface Arrival {
  link: string
  /** The text before the place it was asked for. */
  before: string
}

const waiting = new Map<string, Arrival[]>()
const views = new Map<string, () => void>()

export function arrived(note: string, arrival: Arrival): void {
  waiting.set(note, [...(waiting.get(note) ?? []), arrival])
  views.get(note)?.()
}

/**
 * Take in what arrives for a note, starting with what arrived while no view of it was up. The
 * function returned ends it.
 */
export function receive(note: string, take: (arrivals: Arrival[]) => void): () => void {
  const deliver = () => {
    const found = waiting.get(note)
    if (!found) return
    waiting.delete(note)
    take(found)
  }
  views.set(note, deliver)
  deliver()
  return () => {
    if (views.get(note) === deliver) views.delete(note)
  }
}

/** `text` with the link where it was asked for, or at the end if the text before it changed. */
export function placed(text: string, { link, before }: Arrival): string {
  const at = text.startsWith(before) ? before.length : text.length
  return text.slice(0, at) + link + text.slice(at)
}
