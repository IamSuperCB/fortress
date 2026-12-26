/** The sidebar view: the page, what is sent to it and what comes back. */
import { randomBytes } from 'node:crypto'
import * as vscode from 'vscode'

import { parseMessage } from '../core/messages.ts'
import { page } from '../core/page.ts'
import { render } from '../core/render.ts'
import type { Workbench } from './workbench.ts'

export class Panel implements vscode.WebviewViewProvider {
  private readonly workbench: Workbench
  private view: vscode.WebviewView | null = null
  /** What the page shows, so that it is redrawn only when that changes. */
  private sent = ''

  constructor(workbench: Workbench) {
    this.workbench = workbench
    workbench.onChange(() => this.show())
  }

  resolveWebviewView(view: vscode.WebviewView): void {
    this.view = view
    this.sent = ''
    view.webview.options = { enableScripts: true, localResourceRoots: [] }
    view.webview.onDidReceiveMessage((value) => {
      const message = parseMessage(value)
      if (!message) return
      // A page that says it is ready has nothing on it.
      if (message.type === 'ready') this.sent = ''
      void this.workbench.handle(message)
    })
    view.onDidChangeVisibility(() => this.workbench.setVisible(view.visible))
    view.onDidDispose(() => {
      this.view = null
      this.workbench.setVisible(false)
    })
    view.webview.html = page(randomBytes(16).toString('base64'))
    this.workbench.setVisible(view.visible)
  }

  private show(): void {
    if (!this.view) return
    const html = render(this.workbench.view())
    if (html === this.sent) return
    this.sent = html
    void this.view.webview.postMessage({ type: 'render', html })
  }
}
