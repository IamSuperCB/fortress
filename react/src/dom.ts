/** A page for the tests that need a browser's. Imported before what uses it. */
import { JSDOM } from 'jsdom'

// An address, without which the page has no storage.
export const { window } = new JSDOM('<!doctype html><body></body>', {
  pretendToBeVisual: true,
  url: 'http://localhost/',
})
for (const name of Object.getOwnPropertyNames(window)) {
  if (name in globalThis) continue
  Object.defineProperty(globalThis, name, {
    configurable: true,
    get: () => window[name as keyof typeof window],
  })
}

// Node has its own of these, which the page's `addEventListener` does not take as a signal.
for (const name of ['AbortController', 'AbortSignal'] as const) {
  Object.defineProperty(globalThis, name, { configurable: true, value: window[name] })
}

// The page lays nothing out, so a range has nowhere to be. The editor asks as it scrolls to the
// cursor.
window.Range.prototype.getClientRects = () => [] as unknown as DOMRectList
window.Range.prototype.getBoundingClientRect = () => new window.DOMRect()

/** What the clipboard or a drag holds, as far as the tests make it. */
class Carried extends window.Event {
  readonly clipboardData: unknown
  constructor(type: string, init: EventInit & { clipboardData?: unknown } = {}) {
    super(type, init)
    this.clipboardData = init.clipboardData ?? null
  }
}
// The page has neither of these, and the Rich editor asks whether an event is one.
for (const name of ['ClipboardEvent', 'DragEvent']) {
  Object.defineProperty(globalThis, name, {
    configurable: true,
    value: name === 'DragEvent' ? class extends Carried {} : Carried,
  })
}
