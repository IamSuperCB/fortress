/** The sidebar's document: its own style and script, allowed by a nonce, and nothing else. */

const STYLE = `
body { padding: 0 12px 16px; font-family: var(--vscode-font-family); font-size: var(--vscode-font-size);
  color: var(--vscode-foreground); }
nav { display: flex; gap: 2px; margin: 0 -12px 8px; padding: 0 12px; position: sticky; top: 0;
  background: var(--vscode-sideBar-background); border-bottom: 1px solid var(--vscode-panel-border); }
button { display: inline-flex; align-items: center; gap: 4px; border: 0; border-radius: 3px;
  padding: 4px 10px; font: inherit; cursor: pointer; color: var(--vscode-button-foreground);
  background: var(--vscode-button-background); }
button:hover:enabled { background: var(--vscode-button-hoverBackground); }
button:disabled { opacity: 0.45; cursor: default; }
button:focus-visible { outline: 1px solid var(--vscode-focusBorder); outline-offset: 1px; }
button.quiet { color: var(--vscode-button-secondaryForeground);
  background: var(--vscode-button-secondaryBackground); }
button.quiet:hover:enabled { background: var(--vscode-button-secondaryHoverBackground); }
button.bare { padding: 3px 5px; background: transparent; color: var(--vscode-foreground); }
nav button { background: transparent; color: var(--vscode-descriptionForeground); border-radius: 0;
  padding: 7px 8px; border-bottom: 2px solid transparent; }
nav button:hover:enabled { background: transparent; color: var(--vscode-foreground); }
nav button[aria-selected='true'] { color: var(--vscode-foreground);
  border-bottom-color: var(--vscode-focusBorder); }
h2 { font-size: 1.05em; margin: 16px 0 6px; }
h3 { font-size: 1em; margin: 10px 0 4px; }
p { margin: 4px 0; }
ul { list-style: none; margin: 4px 0; padding: 0; }
.actions { display: flex; flex-wrap: wrap; gap: 4px; margin: 6px 0; }
.rows li { display: flex; align-items: center; gap: 6px; min-height: 26px; }
.rows .name { flex: 1; }
.documents li { margin: 2px 0; }
.changes li { margin: 2px 0; overflow-wrap: anywhere; }
.muted { color: var(--vscode-descriptionForeground); overflow-wrap: anywhere; }
.problem { color: var(--vscode-errorForeground); overflow-wrap: anywhere; white-space: pre-wrap; }
.status { display: flex; align-items: baseline; gap: 6px; overflow-wrap: anywhere; }
.icon { width: 16px; height: 16px; flex: none; }
.mark { display: inline-flex; width: 16px; justify-content: center; }
.mark.passed { color: var(--vscode-testing-iconPassed); }
.mark.failed { color: var(--vscode-testing-iconFailed); }
.icon-loading { animation: turn 1s linear infinite; }
@keyframes turn { to { transform: rotate(360deg); } }
.dot { display: inline-block; flex: none; width: 8px; height: 8px; border-radius: 50%;
  background: var(--vscode-descriptionForeground); }
.dot.running { background: var(--vscode-testing-iconPassed); }
.dot.starting, .dot.stopping, .dot.other { background: var(--vscode-editorWarning-foreground); }
`

// Runs in the webview: shows what the extension rendered, and sends back what was pressed.
const SCRIPT = `
const vscode = acquireVsCodeApi()
const root = document.getElementById('root')
let tab = vscode.getState()?.tab ?? 'solitude'
function show() {
  for (const page of root.querySelectorAll('[data-page]')) page.hidden = page.dataset.page !== tab
  for (const each of root.querySelectorAll('[data-tab]')) {
    each.setAttribute('aria-selected', String(each.dataset.tab === tab))
  }
}
window.addEventListener('message', (event) => {
  if (event.data?.type !== 'render') return
  const focused = document.activeElement?.dataset
  const scrolled = document.scrollingElement.scrollTop
  root.innerHTML = event.data.html
  show()
  for (const each of root.querySelectorAll('button')) {
    const same = focused?.send ? each.dataset.send === focused.send
      : focused?.tab && each.dataset.tab === focused.tab
    if (same && !each.closest('[hidden]')) { each.focus(); break }
  }
  document.scrollingElement.scrollTop = scrolled
})
root.addEventListener('click', (event) => {
  const pressed = event.target.closest('button')
  if (!pressed || pressed.disabled) return
  if (pressed.dataset.tab) {
    tab = pressed.dataset.tab
    vscode.setState({ tab })
    show()
  } else if (pressed.dataset.send) {
    vscode.postMessage(JSON.parse(pressed.dataset.send))
  }
})
vscode.postMessage({ type: 'ready' })
`

export function page(nonce: string): string {
  return `<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta
      http-equiv="Content-Security-Policy"
      content="default-src 'none'; style-src 'nonce-${nonce}'; script-src 'nonce-${nonce}'"
    />
    <title>Workbench</title>
    <style nonce="${nonce}">${STYLE}</style>
  </head>
  <body>
    <div id="root"><p>Reading the repository…</p></div>
    <script nonce="${nonce}">${SCRIPT}</script>
  </body>
</html>`
}
