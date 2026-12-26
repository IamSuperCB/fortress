import * as vscode from 'vscode'

import { Panel } from './vscode/panel.ts'
import { findRepository } from './vscode/visibility.ts'
import { Workbench } from './vscode/workbench.ts'

let workbench: Workbench | null = null

/** Register the sidebar view, once this window has the repository. */
export async function activate(context: vscode.ExtensionContext): Promise<void> {
  const look = async () => {
    const root = await findRepository()
    if (!root || workbench) return
    workbench = new Workbench(root)
    context.subscriptions.push(
      vscode.window.registerWebviewViewProvider('iamsupercbWorkbench.main', new Panel(workbench)),
    )
  }
  context.subscriptions.push(
    vscode.workspace.onDidChangeWorkspaceFolders(look),
    vscode.workspace.onDidChangeConfiguration(() => workbench?.changed()),
  )
  await look()
}

/** Stop what this window started; VS Code waits for it as the window closes. */
export async function deactivate(): Promise<void> {
  const closing = workbench
  workbench = null
  await closing?.close()
}
