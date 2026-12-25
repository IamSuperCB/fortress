import * as vscode from 'vscode'

import { placeholderPage } from './core/page.ts'

/** Register the sidebar view. */
export function activate(context: vscode.ExtensionContext): void {
  context.subscriptions.push(
    vscode.window.registerWebviewViewProvider('iamsupercbWorkbench.main', {
      resolveWebviewView(view) {
        view.webview.html = placeholderPage()
      },
    }),
  )
}

/** Nothing to stop yet. */
export function deactivate(): void {}
