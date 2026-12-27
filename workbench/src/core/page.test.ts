import assert from 'node:assert/strict'
import test from 'node:test'

import { Page } from '../testing/page.ts'
import { page } from './page.ts'
import { render } from './render.ts'

test('the page allows only its own style and script', () => {
  const html = page('abc123')
  assert.match(html, /default-src 'none'; style-src 'nonce-abc123'; script-src 'nonce-abc123'/)
  assert.match(html, /<style nonce="abc123">/)
  assert.match(html, /<script nonce="abc123">/)
  assert.equal(html.match(/<script/g)?.length, 1)
})

test('the page asks for nothing from anywhere', () => {
  assert.doesNotMatch(page('n'), /https?:|<link|<img|src=|url\(|@import|\sstyle="/)
})

const content = () =>
  render({ branch: '', apps: [], projects: [], checkingAll: false, setup: {}, theme: [] })

test('the page’s script shows one tab, and sends what is pressed', () => {
  const shown = new Page(page('n'))
  assert.deepEqual(shown.posted, [{ type: 'ready' }])
  shown.receive({ type: 'render', html: content() })
  assert.deepEqual(shown.shown(), ['solitude'])
  assert.equal(shown.tab('solitude').attributes['aria-selected'], 'true')

  shown.press(shown.tab('dev'))
  assert.deepEqual(shown.shown(), ['dev'])
  assert.deepEqual(shown.state, { tab: 'dev' })
  assert.equal(shown.tab('solitude').attributes['aria-selected'], 'false')
  assert.equal(shown.posted.length, 1)

  // A press lands on what is inside the button.
  shown.press(shown.button('Run all checks').querySelectorAll('span')[0]!)
  assert.deepEqual(shown.posted.at(-1), { type: 'checkAll' })
  // There is nothing to copy, so that button is off.
  shown.press(shown.button('Copy the theme…'))
  assert.equal(shown.posted.length, 2)
})

test('a redraw keeps the tab, the focus and the place', () => {
  const shown = new Page(page('n'), { tab: 'dev' })
  shown.receive({ type: 'render', html: content() })
  assert.deepEqual(shown.shown(), ['dev'])
  const before = shown.button('Run all checks')
  before.focus()
  shown.scrollTop = 120
  shown.receive({ type: 'render', html: content() })
  const after = shown.button('Run all checks')
  // Not `assert.equal`, which would print both pages if it failed.
  assert.ok(after !== before && shown.focused === after)
  assert.equal(shown.scrollTop, 120)
  assert.deepEqual(shown.shown(), ['dev'])
})
