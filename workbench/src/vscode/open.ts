/** Opening web pages, documents, folders and terminals. */
import { join } from 'node:path'
import * as vscode from 'vscode'

import type { Project } from '../core/actions.ts'
import { opensInEditor } from '../core/server.ts'
import { activateCommand } from '../core/terminal.ts'

/** Show a page: inside VS Code when it can, in the browser otherwise. */
export async function openUrl(url: string): Promise<void> {
  const local = await vscode.env.asExternalUri(vscode.Uri.parse(url))
  if (opensInEditor(url)) {
    try {
      await vscode.commands.executeCommand('simpleBrowser.show', local.toString(true))
      return
    } catch {
      // That command belongs to a built-in extension that can be turned off.
    }
  }
  await vscode.env.openExternal(local)
}

export async function openDocument(file: string): Promise<void> {
  await vscode.window.showTextDocument(vscode.Uri.file(file), { preview: true })
}

/** Show a folder in the desktop's file manager, or say where it is. */
export async function openFolder(folder: string): Promise<void> {
  const uri = vscode.Uri.file(folder)
  try {
    await vscode.workspace.fs.stat(uri)
  } catch {
    await vscode.window.showInformationMessage(`Nothing has been kept there yet: ${folder}`)
    return
  }
  if (vscode.env.remoteName) {
    // A remote window has no file manager of its own, so a terminal opens there instead.
    vscode.window.createTerminal({ name: 'Workbench folder', cwd: uri }).show()
  } else {
    await vscode.commands.executeCommand('revealFileInOS', uri)
  }
}

export function openTerminal(root: string, project: Project): void {
  const terminal = vscode.window.createTerminal({
    name: `Workbench: ${project}`,
    cwd: join(root, project),
  })
  terminal.show()
  if (project === 'python') terminal.sendText(activateCommand(vscode.env.shell))
}
