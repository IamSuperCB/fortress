import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'

import { CHECKS, DEV, SETUP, type Action } from './actions.ts'
import { parseMessage } from './messages.ts'

const all: Action[] = [...CHECKS, ...DEV, ...Object.values(SETUP)]

test('each action has an id of its own', () => {
  assert.equal(new Set(all.map((each) => each.id)).size, all.length)
})

test('nothing but the installer installs', () => {
  for (const { id, command } of all) {
    if (id === SETUP.install.id) continue
    const [program, verb] = command
    if (program === 'uv' && verb === 'run') assert.equal(command[2], '--no-sync', id)
    if (program === 'uv') assert.ok(verb === 'run' || command.join(' ') === 'uv lock --check', id)
    if (program === 'npm') assert.ok(verb === 'run' || verb === 'test', id)
  }
})

test('every npm script that is run exists', () => {
  for (const { project, command } of all) {
    if (command[0] !== 'npm') continue
    const manifest = new URL(`../../../${project}/package.json`, import.meta.url)
    const { scripts } = JSON.parse(readFileSync(manifest, 'utf8'))
    const script = command[1] === 'run' ? (command[2] as string) : (command[1] as string)
    assert.ok(script in scripts, `${project} has no ${script} script`)
  }
})

test('only known messages are obeyed', () => {
  assert.ok(parseMessage({ type: 'server', app: 'solitude', action: 'start' }))
  assert.ok(parseMessage({ type: 'document', app: 'multitude', profile: null, name: 'x' }))
  const refused = [
    null,
    'ready',
    {},
    { type: 'run', command: 'rm -rf /' },
    { type: 'server', app: 'solitude', action: 'delete' },
    { type: 'server', app: 'other', action: 'start' },
    { type: 'check', id: 'setup.install' },
    { type: 'dev', id: 'python.test', action: 'start' },
    { type: 'setup', id: '__proto__' },
    { type: 'folder', app: 'solitude', profile: 1, kind: 'config' },
    { type: 'folder', app: 'solitude', profile: null, kind: 'secrets' },
    { type: 'terminal', project: '../..' },
  ]
  for (const each of refused) assert.equal(parseMessage(each), null, JSON.stringify(each))
})
