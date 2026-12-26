import assert from 'node:assert/strict'
import { existsSync, readFileSync } from 'node:fs'
import test from 'node:test'

const file = (path: string) => new URL(`../${path}`, import.meta.url)
const manifest = JSON.parse(readFileSync(file('package.json'), 'utf8'))

test('activates on the workspace file this repository has', () => {
  assert.deepEqual(manifest.activationEvents, ['workspaceContains:fortress.code-workspace'])
  assert.ok(existsSync(file('../fortress.code-workspace')))
})

test('runs beside the workspace and only when it is trusted', () => {
  assert.deepEqual(manifest.extensionKind, ['workspace'])
  assert.equal(manifest.capabilities.untrustedWorkspaces.supported, false)
})

test('the sidebar icon exists', () => {
  assert.ok(existsSync(file(manifest.contributes.viewsContainers.activitybar[0].icon)))
})
