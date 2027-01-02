/** The controller against a stand-in `uv` that answers `overview` and serves the health route. */
import assert from 'node:assert/strict'
import {
  chmodSync,
  existsSync,
  mkdirSync,
  mkdtempSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from 'node:fs'
import { registerHooks } from 'node:module'
import { createServer, type AddressInfo } from 'node:net'
import { tmpdir } from 'node:os'
import { delimiter, join } from 'node:path'
import test from 'node:test'

import { listening } from './core/dicom.ts'
import { env, made, workspace } from './testing/vscode.ts'

registerHooks({
  resolve(specifier, context, next) {
    if (specifier !== 'vscode') return next(specifier, context)
    return { url: new URL('./testing/vscode.ts', import.meta.url).href, shortCircuit: true }
  },
})
const { activate, deactivate } = await import('./extension.ts')

async function freePort(): Promise<number> {
  const server = createServer()
  await new Promise<void>((resolve) => server.listen(0, '127.0.0.1', resolve))
  const { port } = server.address() as AddressInfo
  await new Promise((resolve) => server.close(resolve))
  return port
}

async function until(found: () => boolean | Promise<boolean>, what: string) {
  const end = Date.now() + 15_000
  while (!(await found())) {
    assert.ok(Date.now() < end, `never ${what}`)
    await new Promise((resolve) => setTimeout(resolve, 20))
  }
}

test('a server is started and stopped from the sidebar, and on closing', async (t) => {
  const root = mkdtempSync(join(tmpdir(), 'workbench-'))
  t.after(async () => {
    await deactivate()
    rmSync(root, { recursive: true, force: true })
  })
  writeFileSync(join(root, 'fortress.code-workspace'), '{}')
  mkdirSync(join(root, 'python', '.venv'), { recursive: true })
  mkdirSync(join(root, 'bin'))
  const ports = { solitude: await freePort(), multitude: await freePort() }
  const document = join(root, 'notes.json')
  writeFileSync(document, '{}')
  /** Each server's process, and the file whose presence keeps the next one from listening. */
  const pids = join(root, 'pids')
  const slow = join(root, 'slow')
  const served = () => (existsSync(pids) ? readFileSync(pids, 'utf8').trim().split('\n') : [])
  const alive = (pid: number) => {
    try {
      process.kill(pid, 0)
      return true
    } catch {
      return false
    }
  }
  writeFileSync(
    join(root, 'bin', 'uv'),
    `#!${process.execPath}
const [, , app, verb] = process.argv.slice(2)
const ports = ${JSON.stringify(ports)}
const folders = { config_dir: ${JSON.stringify(root)}, ephemeral_dir: '/nowhere-yet', documents: [] }
if (verb === 'overview') {
  console.log(JSON.stringify({
    app,
    server: {
      host: app === 'solitude' ? '127.0.0.1' : '0.0.0.0',
      port: ports[app], tls_certfile: '', error: null,
    },
    dicom_scp: { error: 'not set up' },
    core: folders,
    profiles: [{ ...folders, name: 'default', documents: [{ name: 'notes', file: ${JSON.stringify(document)} }] }],
  }))
} else {
  const fs = require('node:fs')
  fs.appendFileSync(${JSON.stringify(pids)}, process.pid + '\\n')
  if (fs.existsSync(${JSON.stringify(slow)})) setInterval(() => {}, 1000)
  else require('node:http')
    .createServer((request, response) => response.end(JSON.stringify({ app })))
    .listen(ports[app], '127.0.0.1')
}
`,
  )
  chmodSync(join(root, 'bin', 'uv'), 0o755)
  // No shell to ask, so this process's own `PATH` is used.
  env.shell = join(root, 'no-shell')
  process.env.PATH = `${join(root, 'bin')}${delimiter}${process.env.PATH}`
  workspace.workspaceFolders = [{ uri: { scheme: 'file', fsPath: root } }]

  await activate({ subscriptions: [] } as never)
  let send: (message: unknown) => void = () => {}
  let shown = ''
  made.provider?.resolveWebviewView({
    visible: true,
    webview: {
      options: {},
      html: '',
      onDidReceiveMessage: (listener: typeof send) => (send = listener),
      postMessage: async (message: { html: string }) => (shown = message.html),
    },
    onDidChangeVisibility: () => {},
    onDidDispose: () => {},
  })
  send({ type: 'ready' })
  const solitude = () => /data-page="solitude">(.*?)<\/section>/s.exec(shown)?.[1] ?? ''
  const up = () => listening('127.0.0.1', ports.solitude)
  await until(() => solitude().includes('Profile default'), 'read the apps')
  const server = (action: string) => send({ type: 'server', app: 'solitude', action })

  await t.test('only a document the app listed is opened', async () => {
    const open = (name: string) =>
      send({ type: 'document', app: 'solitude', profile: 'default', name })
    open('../../etc/passwd')
    open('notes')
    await until(() => made.opened.length === 1, 'opened the document')
    assert.deepEqual(made.opened, [document])
  })

  await t.test('a folder that is not there yet is said to be empty', async () => {
    send({ type: 'folder', app: 'solitude', profile: null, kind: 'ephemeral' })
    await until(() => made.notices.length === 1, 'said so')
    assert.match(made.notices[0] as string, /nowhere-yet/)
  })

  await t.test('the Python terminal has its environment activated', () => {
    send({ type: 'terminal', project: 'python' })
    assert.equal(made.opened.at(-1), 'Workbench: python> . .venv/bin/activate')
  })

  await t.test('start, open and stop', async () => {
    server('start')
    await until(() => solitude().includes('started here'), 'started')
    server('web')
    const address = `http://127.0.0.1:${ports.solitude}/`
    await until(
      () => made.commands.some(([name, url]) => name === 'simpleBrowser.show' && url === address),
      'opened the page',
    )
    server('stop')
    await until(async () => !(await up()) && solitude().includes('Stopped'), 'stopped')
    assert.doesNotMatch(solitude(), /stopped while starting/)
    assert.deepEqual(made.errors, [])
  })

  await t.test('stop during a start ends it, and nothing is said to have failed', async () => {
    writeFileSync(slow, '')
    const before = served().length
    server('start')
    await until(() => served().length > before, 'ran the server')
    await until(() => solitude().includes('Starting…'), 'said it was starting')
    server('stop')
    await until(() => solitude().includes('Stopped'), 'stopped')
    rmSync(slow)
    assert.ok(!alive(Number(served().at(-1))))
    // Long enough for the start that was overtaken to have looked again.
    await new Promise((resolve) => setTimeout(resolve, 700))
    assert.doesNotMatch(solitude(), /stopped while starting/)
    assert.match(solitude(), /Stopped/)
    assert.deepEqual(made.errors, [])
  })

  await t.test('restart ends the server and starts another', async () => {
    server('start')
    await until(() => solitude().includes('started here'), 'started')
    const before = served().length
    const first = Number(served().at(-1))
    server('restart')
    await until(() => served().length > before, 'ran another')
    await until(async () => (await up()) && solitude().includes('started here'), 'restarted')
    assert.ok(!alive(first))
    server('stop')
    await until(async () => !(await up()) && solitude().includes('Stopped'), 'stopped')
    assert.deepEqual(made.errors, [])
  })

  await t.test('API docs is offered only for a server on loopback', async () => {
    const multitude = () => /data-page="multitude">(.*?)<\/section>/s.exec(shown)?.[1] ?? ''
    const docs = (html: string) =>
      html.split('<button').find((each) => each.includes('aria-label="API docs"')) ?? ''
    const off = (html: string) => / disabled/.test(docs(html).split('>')[0] as string)
    for (const app of ['solitude', 'multitude']) send({ type: 'server', app, action: 'start' })
    await until(
      () => [solitude(), multitude()].every((html) => html.includes('started here')),
      'started both',
    )
    assert.ok(!off(solitude()))
    assert.ok(off(multitude()))
    for (const app of ['solitude', 'multitude']) send({ type: 'server', app, action: 'stop' })
    await until(
      () => [solitude(), multitude()].every((html) => html.includes('Stopped')),
      'stopped both',
    )
    assert.deepEqual(made.errors, [])
  })

  await t.test('closing the window stops it', async () => {
    server('start')
    await until(up, 'started again')
    await deactivate()
    assert.equal(await up(), false)
  })
})
