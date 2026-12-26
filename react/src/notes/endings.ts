/**
 * A text box turns every line ending into `\n`. These put a note's own endings back, so that
 * saving one changed line doesn't rewrite them all.
 */

/** The text as a text box holds it. */
export function boxText(text: string): string {
  return text.replace(/\r\n?/g, '\n')
}

/** Where in `text` the position `at` of its box text is. */
function placeOf(text: string, at: number): number {
  let place = 0
  for (let seen = 0; seen < at; seen += 1) place += text.startsWith('\r\n', place) ? 2 : 1
  return place
}

/**
 * What a text box holds, with the line endings of the text it started from. What comes before
 * the first change and after the last stays exactly as it was.
 */
export function withEndings(original: string, typed: string): string {
  const before = boxText(original)
  if (before === original) return typed
  const most = Math.min(before.length, typed.length)
  let head = 0
  while (head < most && before[head] === typed[head]) head += 1
  let tail = 0
  while (tail < most - head && before.at(-1 - tail) === typed.at(-1 - tail)) tail += 1
  // New lines end as the text's first one does.
  const ending = /\r\n?|\n/.exec(original)?.[0] ?? '\n'
  return (
    original.slice(0, placeOf(original, head)) +
    typed.slice(head, typed.length - tail).replaceAll('\n', ending) +
    original.slice(placeOf(original, before.length - tail))
  )
}
