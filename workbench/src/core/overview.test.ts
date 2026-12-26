import assert from 'node:assert/strict'
import { mkdirSync, mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import test from 'node:test'

import { loadOverview, NOT_INSTALLED, parseOverview } from './overview.ts'
import type { Run } from './processes.ts'

const good = {
  app: 'multitude',
  server: { host: '127.0.0.1', port: 8001, tls_certfile: '', error: null },
  dicom_scp: { error: 'the document is broken' },
  core: { config_dir: '/c', ephemeral_dir: '/e', documents: [] },
  profiles: [],
}

test('a complete overview is read, with a part that says why it cannot be', () => {
  assert.equal(parseOverview(JSON.stringify(good)).app, 'multitude')
})

test('anything else is refused', () => {
  const bad = [
    'uv: command not found',
    'null',
    JSON.stringify({ ...good, app: 'other' }),
    JSON.stringify({ ...good, server: {} }),
    JSON.stringify({ ...good, core: { config_dir: '/c' } }),
    JSON.stringify({ ...good, profiles: [{}] }),
  ]
  for (const each of bad) assert.throws(() => parseOverview(each), /overview/)
})

function repository(t: test.TestContext, installed: boolean): string {
  const root = mkdtempSync(join(tmpdir(), 'workbench-'))
  t.after(() => rmSync(root, { recursive: true, force: true }))
  mkdirSync(join(root, 'python', installed ? '.venv' : 'src'), { recursive: true })
  return root
}

test('nothing is run where the dependencies are not installed', async (t) => {
  const run: Run = () => assert.fail('a command was run')
  await assert.rejects(loadOverview(repository(t, false), 'solitude', run), {
    message: NOT_INSTALLED,
  })
})

test('the app is asked without installing anything', async (t) => {
  const root = repository(t, true)
  const run: Run = async (program, args, cwd) => {
    assert.deepEqual([program, ...args], ['uv', 'run', '--no-sync', 'multitude', 'overview'])
    assert.equal(cwd, join(root, 'python'))
    return { code: 0, stdout: JSON.stringify(good), stderr: '' }
  }
  assert.equal((await loadOverview(root, 'multitude', run)).app, 'multitude')
})

test('a failure says what the command said last', async (t) => {
  const run: Run = async () => ({ code: 1, stdout: '', stderr: 'warning\nno such app\n' })
  await assert.rejects(loadOverview(repository(t, true), 'solitude', run), /^Error: no such app$/)
})
