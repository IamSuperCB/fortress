/** The view asks the ports only while it is shown. */
import assert from 'node:assert/strict'
import { mkdtempSync, rmSync } from 'node:fs'
import { registerHooks } from 'node:module'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import test from 'node:test'

import { env } from '../testing/vscode.ts'

registerHooks({
  resolve(specifier, context, next) {
    if (specifier !== 'vscode') return next(specifier, context)
    return { url: new URL('../testing/vscode.ts', import.meta.url).href, shortCircuit: true }
  },
})
const { Panel } = await import('./panel.ts')
const { Workbench } = await import('./workbench.ts')

/** Long enough for the reading of a repository with nothing installed. */
const settle = () => new Promise((resolve) => setTimeout(resolve, 100))

test('hiding the view stops the asking, and showing it again starts it', async (t) => {
  const root = mkdtempSync(join(tmpdir(), 'workbench-'))
  env.shell = join(root, 'no-shell')
  const workbench = new Workbench(root)
  t.after(async () => {
    await workbench.close()
    rmSync(root, { recursive: true, force: true })
  })
  // The page is redrawn after every time the ports are asked.
  let asked = 0
  workbench.onChange(() => (asked += 1))
  t.mock.timers.enable({ apis: ['setInterval'] })

  let visibility = () => {}
  let disposed = () => {}
  const view = {
    visible: true,
    webview: {
      options: {},
      html: '',
      onDidReceiveMessage: () => {},
      postMessage: async () => true,
    },
    onDidChangeVisibility: (listener: () => void) => (visibility = listener),
    onDidDispose: (listener: () => void) => (disposed = listener),
  }
  new Panel(workbench).resolveWebviewView(view as never)
  const tick = async () => {
    const before = asked
    t.mock.timers.tick(5000)
    await settle()
    return asked - before
  }

  await settle()
  assert.equal(await tick(), 1)
  view.visible = false
  visibility()
  assert.equal(await tick(), 0)
  view.visible = true
  visibility()
  await settle()
  assert.equal(await tick(), 1)
  disposed()
  assert.equal(await tick(), 0)
})
