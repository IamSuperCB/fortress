/** Copying the workspace's colour theme to the user's own settings. */
import * as vscode from 'vscode'

import { describeChange, themeChanges, type ThemeChange } from '../core/theme.ts'

export function pendingThemeChanges(): ThemeChange[] {
  const configuration = vscode.workspace.getConfiguration()
  return themeChanges((key) => {
    const found = configuration.inspect(key)
    return { workspace: found?.workspaceValue, user: found?.globalValue }
  })
}

/** Change the user's settings, after they have seen what would change and agreed. */
export async function copyTheme(): Promise<void> {
  const changes = pendingThemeChanges()
  if (changes.length === 0) return
  const agreed = await vscode.window.showWarningMessage(
    'Copy the colour theme to your user settings?',
    { modal: true, detail: changes.map(describeChange).join('\n') },
    'Copy',
  )
  if (agreed !== 'Copy') return
  const configuration = vscode.workspace.getConfiguration()
  for (const { key, to } of changes) {
    await configuration.update(key, to, vscode.ConfigurationTarget.Global)
  }
}
