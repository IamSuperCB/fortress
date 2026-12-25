import assert from 'node:assert/strict'
import { existsSync, readFileSync } from 'node:fs'
import test from 'node:test'

const file = (path: string) => new URL(`../${path}`, import.meta.url)
const manifest = JSON.parse(readFileSync(file('public/manifest.json'), 'utf8'))

test('a Manifest V3 extension with a popup and no permissions', () => {
  assert.equal(manifest.manifest_version, 3)
  assert.equal(manifest.permissions, undefined)
  assert.equal(manifest.host_permissions, undefined)
  assert.ok(existsSync(file(manifest.action.default_popup)))
})
