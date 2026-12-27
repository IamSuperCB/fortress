/** The extension against a stand-in for VS Code, in a repository with nothing installed. */
import assert from 'node:assert/strict'
import { chmodSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { registerHooks } from 'node:module'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import test from 'node:test'

import { NOT_INSTALLED } from './core/overview.ts'
import { answers, env, made, settings, workspace } from './testing/vscode.ts'

registerHooks({
  resolve(specifier, context, next) {
    if (specifier !== 'vscode') return next(specifier, context)
    return { url: new URL('./testing/vscode.ts', import.meta.url).href, shortCircuit: true }
  },
})
const { activate, deactivate } = await import('./extension.ts')

async function until(found: () => boolean, what: string) {
  const end = Date.now() + 5000
  while (!found()) {
    assert.ok(Date.now() < end, `never ${what}`)
    await new Promise((resolve) => setTimeout(resolve, 10))
  }
}

test('the sidebar shows, asks before it changes anything, and ignores the rest', async (t) => {
  const root = mkdtempSync(join(tmpdir(), 'workbench-'))
  t.after(async () => {
    await deactivate()
    rmSync(root, { recursive: true, force: true })
  })
  writeFileSync(join(root, 'fortress.code-workspace'), '{}')
  mkdirSync(join(root, 'python'))
  // Tasks are only recorded, so the programs need only be found, with no shell to ask.
  mkdirSync(join(root, 'bin'))
  for (const name of ['uv', 'npm', 'bash']) {
    writeFileSync(join(root, 'bin', name), '#!/bin/sh\n')
    chmodSync(join(root, 'bin', name), 0o755)
  }
  env.shell = join(root, 'no-shell')
  process.env.PATH = join(root, 'bin')
  workspace.workspaceFolders = [{ uri: { scheme: 'file', fsPath: root } }]
  settings['workbench.colorTheme'] = { workspaceValue: 'Dark' }

  await activate({ subscriptions: [] } as never)
  assert.deepEqual(made.commands[0], ['setContext', 'iamsupercbWorkbench.visible', true])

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
  await until(() => shown.includes(NOT_INSTALLED), 'said what is missing')

  await t.test('a message it does not know does nothing', () => {
    send({ type: 'run', command: ['rm', '-rf', '/'] })
    assert.equal(made.tasks.length, 0)
  })

  await t.test('checks that would make an environment are refused', async () => {
    send({ type: 'check', id: 'python.test' })
    await until(() => made.errors.length === 1, 'showed an error')
    assert.match(made.errors[0] as string, /not installed/)
    assert.equal(made.tasks.length, 0)
  })

  await t.test('running all checks goes on past one that cannot run', async () => {
    send({ type: 'checkAll' })
    await until(() => made.errors.length === 2, 'showed why')
    const ran = made.tasks.map(([program, ...args]) => [program?.split('/').at(-1), ...args])
    assert.deepEqual(ran[0], ['uv', 'lock', '--check'])
    assert.equal(ran.filter(([program]) => program === 'npm').length, 9)
    assert.equal(ran.length, 10)
    made.tasks.length = 0
  })

  /** The mark beside one check. */
  const mark = () =>
    /<span class="mark (\w+)"(?:(?!<li>).)*?Run lock file of python/.exec(shown)?.[1]

  await t.test('a task that cannot start says why', async (t) => {
    t.after(() => (answers.refuse = undefined))
    const errors = made.errors.length
    answers.refuse = 'there is no shell for it'
    send({ type: 'check', id: 'python.lock' })
    await until(() => made.errors.length > errors, 'said why')
    assert.match(made.errors.at(-1) as string, /there is no shell for it/)
    assert.equal(mark(), 'failed')
  })

  await t.test('a task that never gets a process is marked as failed', async (t) => {
    t.after(() => {
      answers.noProcess = false
      made.tasks.length = 0
    })
    send({ type: 'check', id: 'python.lock' })
    await until(() => mark() === 'passed', 'passed')
    answers.noProcess = true
    send({ type: 'check', id: 'python.lock' })
    await until(() => mark() === 'failed', 'marked it')
  })

  await t.test('a server is not started where nothing is installed', async () => {
    const before = shown
    send({ type: 'server', app: 'solitude', action: 'start' })
    await new Promise((resolve) => setTimeout(resolve, 100))
    assert.equal(shown, before)
  })

  await t.test('the installer runs only after a yes', async () => {
    send({ type: 'setup', id: 'install' })
    await until(() => made.questions.length === 1, 'asked')
    await new Promise((resolve) => setImmediate(resolve))
    assert.equal(made.tasks.length, 0)
    answers.next = 'Install'
    send({ type: 'setup', id: 'install' })
    await until(() => made.tasks.length === 1, 'ran the installer')
    assert.deepEqual(made.tasks[0]?.slice(1), ['.dotfiles/install-ubuntu.sh'])
  })

  await t.test('the extension is installed only from a package that was built', async () => {
    answers.next = 'Package and install'
    answers.exitCode = 1
    send({ type: 'setup', id: 'package' })
    await until(() => shown.includes('aria-label="failed"'), 'marked the failure')
    const installed = () =>
      made.commands.some(([name]) => name === 'workbench.extensions.installExtension')
    assert.ok(!installed())
    answers.exitCode = 0
    send({ type: 'setup', id: 'package' })
    await until(installed, 'installed the package')
  })

  await t.test('the theme is copied only after a yes', async () => {
    answers.next = undefined
    send({ type: 'theme' })
    await until(() => made.questions.at(-1)?.question.includes('theme') ?? false, 'asked')
    await new Promise((resolve) => setImmediate(resolve))
    assert.equal(made.updates.length, 0)
    answers.next = 'Copy'
    send({ type: 'theme' })
    await until(() => made.updates.length === 1, 'copied')
    assert.deepEqual(made.updates[0], ['workbench.colorTheme', 'Dark', 1])
  })
})
