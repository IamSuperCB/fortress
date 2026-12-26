/** Servers and watchers this window keeps running, each with an output channel for its log. */
import * as vscode from 'vscode'

import { findProgram, keepRunning, loginPath, runner, Started, type Run } from '../core/processes.ts'

export class Processes {
  private readonly started = new Started()
  private readonly logs = new Map<string, vscode.OutputChannel>()
  private found: Promise<NodeJS.ProcessEnv> | null = null
  private closed = false
  private readonly root: string
  private readonly changed: () => void

  constructor(root: string, changed: () => void) {
    this.root = root
    this.changed = changed
  }

  /** This window's environment, with the `PATH` a terminal would have. */
  environment(): Promise<NodeJS.ProcessEnv> {
    this.found ??= (async () => {
      const env = { ...process.env }
      const plain = runner(async () => env, 15_000)
      const path = await loginPath(vscode.env.shell, plain, this.root)
      if (path) env.PATH = path
      return env
    })()
    return this.found
  }

  /** Forget the `PATH`, so that a tool installed since is found. */
  rediscover(): void {
    this.found = null
  }

  /** Run a command once and answer with what it printed. */
  readonly run: Run = (program, args, cwd) => runner(() => this.environment())(program, args, cwd)

  /** Where a program is on that `PATH`. */
  async program(name: string): Promise<string> {
    const found = findProgram(name, (await this.environment()).PATH ?? '')
    if (!found) throw new Error(`${name} was not found. See Dev, then Setup.`)
    return found
  }

  has(key: string): boolean {
    return this.started.has(key)
  }

  hasLog(key: string): boolean {
    return this.logs.has(key)
  }

  showLog(key: string): void {
    this.logs.get(key)?.show(true)
  }

  async start(key: string, title: string, command: string[], cwd: string): Promise<void> {
    const [name = '', ...args] = command
    const program = await this.program(name)
    // Unbuffered, so that the log shows lines as they are written.
    const env = { ...(await this.environment()), PYTHONUNBUFFERED: '1' }
    // The window may have closed while the program was looked for.
    if (this.closed || this.started.has(key)) return
    let log = this.logs.get(key)
    if (!log) {
      log = vscode.window.createOutputChannel(`Workbench: ${title}`)
      this.logs.set(key, log)
    }
    const channel = log
    channel.appendLine(`$ ${command.join(' ')}`)
    const managed = keepRunning(program, args, {
      cwd,
      env,
      output: (text) => channel.append(text),
    })
    this.started.add(key, managed)
    void managed.ended.then((code) => {
      channel.appendLine(code === null ? '[stopped]' : `[ended with code ${code}]`)
      // After `Started` has dropped it.
      setImmediate(this.changed)
    })
  }

  stop(key: string): Promise<void> {
    return this.started.stop(key)
  }

  /** Stop everything, and start nothing from now on. */
  stopAll(): Promise<void> {
    this.closed = true
    return this.started.stopAll()
  }

  dispose(): void {
    for (const log of this.logs.values()) log.dispose()
    this.logs.clear()
  }
}
