/**
 * What ends after the view that asked for it may have left: an upload, whose link is on its way
 * into a note's text, and a save. Whichever view of the note is up takes it in.
 */

import type { Draft } from './drafts.ts'
import type { Note } from './state.ts'

export interface Arrival {
  link: string
  /** The text before the place it was asked for, where that is known. */
  before?: string
}

const waiting = new Map<string, Arrival[]>()
const views = new Map<string, () => void>()

type Saved = (note: Note, sent: Draft) => void
const watchers = new Map<string, Saved>()

/** Hear of saves that end for a note though an earlier view asked. The function returned ends it. */
export function watchSaves(note: string, take: Saved): () => void {
  watchers.set(note, take)
  return () => {
    if (watchers.get(note) === take) watchers.delete(note)
  }
}

/** Hand a save that has ended to the view of its note that is up. Whether there was one. */
export function saveEnded(note: string, saved: Note, sent: Draft): boolean {
  const take = watchers.get(note)
  take?.(saved, sent)
  return take !== undefined
}

/** How many pictures are being uploaded for each note, whichever view of it asked. */
const sending = new Map<string, number>()
const counted = new Set<() => void>()

function count(note: string, by: number): void {
  const left = (sending.get(note) ?? 0) + by
  if (left) sending.set(note, left)
  else sending.delete(note)
  for (const tell of counted) tell()
}

/** Run an upload for a note, which counts as on its way until it ends. */
export async function uploading<T>(note: string, upload: () => Promise<T>): Promise<T> {
  count(note, 1)
  try {
    return await upload()
  } finally {
    count(note, -1)
  }
}

export const isUploading = (note: string) => sending.has(note)

/** Hear when that may have changed. The function returned ends it. */
export function watchUploads(tell: () => void): () => void {
  counted.add(tell)
  return () => void counted.delete(tell)
}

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

/** Whether what is put straight after `text` could become part of a table, code or HTML. */
function swallows(text: string): boolean {
  // The lines since the last empty one, which a table or a block of HTML runs through.
  const block = text.trimEnd().split(/\n[ \t\r]*\n/).at(-1)!
  return /\||^ {0,3}(```|~~~|<)|^( {4}|\t)/m.test(block)
}

/**
 * `text` with the link where it was asked for, or at the end if that place is not known or the
 * text before it changed. An empty line sets it apart from an end that would take it in.
 */
export function placed(text: string, { link, before }: Arrival): string {
  const at = before !== undefined && text.startsWith(before) ? before.length : text.length
  if (at < text.length || !swallows(text)) return text.slice(0, at) + link + text.slice(at)
  const gap = text.endsWith('\n\n') ? '' : text.endsWith('\n') ? '\n' : '\n\n'
  return text + gap + link
}
