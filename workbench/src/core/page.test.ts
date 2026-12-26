import assert from 'node:assert/strict'
import test from 'node:test'

import { page } from './page.ts'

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
