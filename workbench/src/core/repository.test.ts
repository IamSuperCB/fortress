import assert from 'node:assert/strict'
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import test from 'node:test'
import { fileURLToPath } from 'node:url'

import { branch, projectVersion } from './repo.ts'
import { activateCommand } from './terminal.ts'
import { describeChange, themeChanges } from './theme.ts'
import { repositoryRoot, WORKSPACE_FILE } from './visibility.ts'

function folder(t: test.TestContext): string {
  const made = mkdtempSync(join(tmpdir(), 'workbench-'))
  t.after(() => rmSync(made, { recursive: true, force: true }))
  return made
}

test('the branch is read from the repository’s files', (t) => {
  const root = folder(t)
  assert.equal(branch(root), '')
  mkdirSync(join(root, '.git'))
  writeFileSync(join(root, '.git', 'HEAD'), 'ref: refs/heads/feature/x\n')
  assert.equal(branch(root), 'feature/x')
  writeFileSync(join(root, '.git', 'HEAD'), '0123456789abcdef\n')
  assert.equal(branch(root), 'detached at 0123456')

  const linked = folder(t)
  writeFileSync(join(linked, '.git'), `gitdir: ${join(root, '.git')}\n`)
  assert.equal(branch(linked), 'detached at 0123456')
})

test('each project’s version is read from its manifest', () => {
  const root = fileURLToPath(new URL('../../..', import.meta.url))
  const versions = ['python', 'react', 'chromium', 'workbench'].map((each) =>
    projectVersion(root, each),
  )
  assert.match(versions[0] as string, /^\d+\.\d+\.\d+$/)
  assert.equal(new Set(versions).size, 1)
})

test('the view shows only where the workspace file is', (t) => {
  const [other, root] = [folder(t), folder(t)]
  assert.equal(repositoryRoot([other, root]), null)
  writeFileSync(join(root, WORKSPACE_FILE), '{}')
  assert.equal(repositoryRoot([other, root]), root)
  assert.equal(repositoryRoot([]), null)
})

test('the environment is activated as the shell needs', () => {
  assert.equal(activateCommand('/usr/bin/zsh'), '. .venv/bin/activate')
  assert.equal(activateCommand('/usr/bin/fish'), 'source .venv/bin/activate.fish')
})

test('only theme settings the workspace has and the user lacks would be copied', () => {
  const set: Record<string, { workspace?: unknown; user?: unknown }> = {
    'workbench.colorTheme': { workspace: 'Dark' },
    'window.autoDetectColorScheme': { workspace: true, user: true },
    'workbench.preferredLightColorTheme': { user: 'Mine' },
    'editor.tabSize': { workspace: 2 },
  }
  const changes = themeChanges((key) => set[key] ?? {})
  assert.deepEqual(changes, [{ key: 'workbench.colorTheme', from: undefined, to: 'Dark' }])
  assert.equal(describeChange(changes[0]!), 'workbench.colorTheme: not set → Dark')
})
