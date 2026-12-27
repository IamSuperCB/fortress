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

test('a stop does not drop a command started while it was under way', async () => {
  const started = new Started()
  let exit = () => {}
  let emptied = () => {}
  const old = {
    ended: new Promise<number | null>((resolve) => (exit = () => resolve(0))),
    stop: () => new Promise<void>((resolve) => (emptied = resolve)),
    alive: () => false,
  }
  started.add('server', old)
  const stopping = started.stop('server')
  // The command has ended, though the rest of its group has not.
  exit()
  await old.ended
  let stopped = false
  started.add('server', {
    ended: new Promise<number | null>(() => {}),
    stop: async () => void (stopped = true),
    alive: () => true,
  })
  emptied()
  await stopping
  assert.ok(started.has('server'))
  await started.stopAll()
  assert.ok(stopped)
})

/** A shell script kept running, and the process it says it left behind. */
async function leaving(t: test.TestContext, script: string) {
  let heard = (_text: string) => {}
  const said = new Promise<string>((resolve) => (heard = resolve))
  const managed = keepRunning('sh', ['-c', script], { ...here, output: (text) => heard(text) })
  const pid = Number((await said).trim())
  t.after(() => {
    if (alive(pid)) process.kill(pid, 'SIGKILL')
  })
  assert.ok(alive(pid))
  return { managed, pid }
}

// Says its number, then will not end when asked to.
const STUBBORN = 'trap "" TERM; echo $$; exec sleep 30'
// The window may be closed for five seconds in all, so it must not take them.
const IN_TIME = 4000

test('closing kills what will not end, while the window is still there', async (t) => {
  const { managed, pid } = await leaving(t, STUBBORN)
  const started = new Started()
  started.add('server', managed)
  const before = performance.now()
  await started.stopAll()
  assert.ok(performance.now() - before < IN_TIME, 'closing took too long')
  assert.ok(!alive(pid))
})

test('closing finishes a stop that is under way', async (t) => {
  // The shell ends when asked to, and what it started does not.
  const { managed, pid } = await leaving(t, `sh -c '${STUBBORN}' & wait`)
  const started = new Started()
  started.add('server', managed)
  const stopping = started.stop('server')
  await managed.ended
  const before = performance.now()
  await started.stopAll()
  assert.ok(performance.now() - before < IN_TIME, 'closing took too long')
  assert.ok(!alive(pid))
  await stopping
})

test('closing stops what a command left behind when it ended', async (t) => {
  const { managed, pid } = await leaving(t, 'sleep 30 > /dev/null 2>&1 & echo $!')
  const started = new Started()
  started.add('server', managed)
  await managed.ended
  assert.ok(!started.has('server'))
  await started.stopAll()
  assert.ok(!alive(pid))
})
