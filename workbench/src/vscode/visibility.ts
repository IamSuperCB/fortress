/** The view shows only in a window that has this repository. */
import * as vscode from 'vscode'

import { repositoryRoot } from '../core/visibility.ts'

/** The context key the view's `when` clause reads. */
const VISIBLE = 'iamsupercbWorkbench.visible'

/** The repository this window has open, or `null`; the view is shown or hidden to match. */
export async function findRepository(): Promise<string | null> {
  const folders = vscode.workspace.workspaceFolders ?? []
  const root = repositoryRoot(
    folders.filter((each) => each.uri.scheme === 'file').map((each) => each.uri.fsPath),
  )
  await vscode.commands.executeCommand('setContext', VISIBLE, root !== null)
  return root
}
