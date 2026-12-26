import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import test from 'node:test'

import {
  findProgram,
  keepRunning,
  loginPath,
  parseLoginPath,
  runner,
  Started,
} from './processes.ts'

const here = { cwd: process.cwd(), env: process.env }

const alive = (pid: number) => {
  try {
    process.kill(pid, 0)
    return true
  } catch {
    return false
  }
}

test('the login shell’s PATH is found between the marks', async () => {
  assert.equal(parseLoginPath('hello\n__IAMSUPERCB_PATH__/a:/b__IAMSUPERCB_PATH__'), '/a:/b')
  assert.equal(parseLoginPath('nothing'), null)
  const run = runner(async () => ({ ...process.env, PATH: '/usr/bin:/bin' }))
  assert.match((await loginPath('/bin/sh', run, process.cwd())) ?? '', /\/bin/)
})

test('a command’s answer, failure and absence are told apart', async () => {
  const run = runner(async () => process.env)
  assert.deepEqual(await run('sh', ['-c', 'echo yes'], '.'), {
    code: 0,
    stdout: 'yes\n',
    stderr: '',
  })
  assert.equal((await run('sh', ['-c', 'exit 3'], '.')).code, 3)
  const missing = await run('no-such-program-here', [], '.')
  assert.equal(missing.code, null)
  assert.match(missing.stderr, /ENOENT/)
})

test('a program is looked for on the path', () => {
  assert.equal(findProgram('sh', '/nowhere:/bin'), '/bin/sh')
  assert.equal(findProgram('sh', '/nowhere'), null)
})

test('stopping ends everything the command started', async () => {
  let printed = ''
  let child = () => {}
  const said = new Promise<void>((resolve) => (child = resolve))
  const managed = keepRunning('sh', ['-c', 'sleep 30 & echo $!; wait'], {
    ...here,
    output: (text) => {
      printed += text
      child()
    },
  })
  await said
  const grandchild = Number(printed.trim())
  assert.ok(alive(grandchild))
  await managed.stop()
  await managed.ended
  assert.ok(!alive(grandchild))
})

test('a command that ignores the request to end is killed', async () => {
  let ready = () => {}
  const said = new Promise<void>((resolve) => (ready = resolve))
  const managed = keepRunning('sh', ['-c', 'trap "" TERM; echo up; sleep 30'], {
    ...here,
    output: () => ready(),
    grace: 200,
  })
  await said
  await managed.stop()
  assert.equal(await managed.ended, null)
})

test('only what was started here is stopped', async (t) => {
  const stranger = spawn('sleep', ['30'])
  t.after(() => void stranger.kill('SIGKILL'))
  const started = new Started()
  const managed = keepRunning('sleep', ['30'], { ...here, output: () => {} })
  started.add('mine', managed)
  assert.ok(started.has('mine'))
  await started.stopAll()
  await managed.ended
  assert.ok(!started.has('mine'))
  assert.ok(alive(stranger.pid as number))
})

test('a command that ends by itself is forgotten', async () => {
  const started = new Started()
  const managed = keepRunning('true', [], { ...here, output: () => {} })
  started.add('short', managed)
  assert.equal(await managed.ended, 0)
  assert.ok(!started.has('short'))
})
