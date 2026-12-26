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
