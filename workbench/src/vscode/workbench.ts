/** What the sidebar knows and does. The page shows `view()` and sends back messages. */
import { existsSync } from 'node:fs'
import { join } from 'node:path'
import * as vscode from 'vscode'

import { CHECKS, DEV, PROJECTS, SETUP, type Action } from '../core/actions.ts'
import { listening } from '../core/dicom.ts'
import type { Message, SERVER_ACTIONS } from '../core/messages.ts'
import {
  APPS,
  loadOverview,
  NOT_INSTALLED,
  type App,
  type Folders,
  type Overview,
} from '../core/overview.ts'
import type { AppView, ServerView, Status, View } from '../core/render.ts'
import { branch, projectVersion } from '../core/repo.ts'
import { docsUrl, isLoopback, probe, webUrl, type Address, type Probe } from '../core/server.ts'
import { openDocument, openFolder, openTerminal, openUrl } from './open.ts'
import { Processes } from './processes.ts'
import { runTask } from './tasks.ts'
import { copyTheme, pendingThemeChanges } from './theme.ts'

/** How often the ports are asked while the view is shown. */
const POLL_MS = 5000
/** Every so many polls the apps are read again too. */
const POLLS_PER_READ = 6
/** How long a server has to answer after it is started. */
const START_MS = 60_000

interface AppState {
  overview: Overview | null
  unread: string
  failed: string
  probe: Probe
  listening: boolean | null
  action: 'starting' | 'stopping' | null
  /** Counts what was asked of the server, so that an overtaken start says nothing. */
  asked: number
}

const newApp = (): AppState => ({
  overview: null,
  unread: '',
  failed: '',
  probe: { state: 'stopped' },
  listening: null,
  action: null,
  asked: 0,
})

const pause = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))
const said = (error: unknown) => (error instanceof Error ? error.message : String(error))
const key = (app: App) => `server.${app}`

function address(state: AppState): Address | null {
  const server = state.overview?.server
  return server && server.error === null ? server : null
}

export class Workbench {
  private readonly root: string
  private readonly processes: Processes
  private readonly apps: Record<App, AppState> = { solitude: newApp(), multitude: newApp() }
  private readonly statuses = new Map<string, Status>()
  private readonly listeners: (() => void)[] = []
  private checkingAll = false
  private timer: NodeJS.Timeout | null = null
  private polls = 0
  private reading: Promise<void> | null = null

  constructor(root: string) {
    this.root = root
    this.processes = new Processes(root, () => void this.poll())
  }

  onChange(listener: () => void): void {
    this.listeners.push(listener)
  }

  changed(): void {
    for (const listener of this.listeners) listener()
  }

  /** Ask the ports only while someone can see the answer. */
  setVisible(visible: boolean): void {
    if (visible && !this.timer) {
      void this.read()
      this.timer = setInterval(() => {
        this.polls += 1
        void (this.polls % POLLS_PER_READ === 0 ? this.read() : this.poll())
      }, POLL_MS)
    } else if (!visible && this.timer) {
      clearInterval(this.timer)
      this.timer = null
    }
  }

  /** Stop everything this window started. */
  async close(): Promise<void> {
    this.setVisible(false)
    this.listeners.length = 0
    await this.processes.stopAll()
    this.processes.dispose()
  }

  view(): View {
    const { root, processes, statuses } = this
    return {
      branch: branch(root),
      apps: APPS.map((app) => this.appView(app)),
      projects: PROJECTS.map((project) => ({
        project,
        version: projectVersion(root, project),
        checks: CHECKS.filter((each) => each.project === project).map(({ id, label }) => ({
          id,
          label,
          status: statuses.get(id) ?? 'idle',
        })),
        dev: DEV.filter((each) => each.project === project).map(({ id, label }) => ({
          id,
          label,
          running: processes.has(id),
          hasLog: processes.hasLog(id),
        })),
      })),
      checkingAll: this.checkingAll,
      setup: {
        check: statuses.get(SETUP.check.id),
        install: statuses.get(SETUP.install.id),
        package: statuses.get(SETUP.package.id),
      },
      theme: pendingThemeChanges(),
    }
  }

  private appView(app: App): AppView {
    const state = this.apps[app]
    const { overview, probe: found, listening: answers, action } = state
    const listensAt = address(state)
    const ours = this.processes.has(key(app))
    let server: ServerView['state']
    if (action) server = action
    else if (found.state === 'up') server = found.app === app ? 'running' : 'other'
    else if (ours) server = 'starting'
    else server = found.state
    let why = found.state === 'other' ? found.why : ''
    if (found.state === 'up' && found.app !== app) why = `${found.app}’s server is on it`
    const unusable = overview?.server.error ?? ''
    return {
      app,
      overview,
      problem: state.failed || state.unread || unusable,
      server: {
        state: server,
        url: listensAt ? webUrl(listensAt) : '',
        docs: listensAt !== null && isLoopback(listensAt.host),
        ours,
        why,
        hasLog: this.processes.hasLog(key(app)),
      },
      listening: answers,
    }
  }

  /** Read what the apps hold, then ask their ports. */
  read(): Promise<void> {
    this.reading ??= (async () => {
      await Promise.all(
        APPS.map(async (app) => {
          const state = this.apps[app]
          try {
            state.overview = await loadOverview(this.root, app, this.processes.run)
            state.unread = ''
          } catch (error) {
            // What was last read stays, so that a server this window started can be seen.
            state.unread = said(error)
          }
        }),
      )
      await this.poll()
    })().finally(() => {
      this.reading = null
    })
    return this.reading
  }

  private async poll(): Promise<void> {
    await Promise.all(
      APPS.map(async (app) => {
        const state = this.apps[app]
        const listensAt = address(state)
        const scp = state.overview?.dicom_scp
        const [found, answers] = await Promise.all([
          listensAt ? probe(listensAt) : ({ state: 'stopped' } as const),
          scp && scp.error === null && scp.enabled ? listening(scp.host, scp.port) : null,
        ])
        state.probe = found
        state.listening = answers
      }),
    )
    this.changed()
  }

  async handle(message: Message): Promise<void> {
    try {
      await this.obey(message)
    } catch (error) {
      void vscode.window.showErrorMessage(`Workbench: ${said(error)}`)
      this.changed()
    }
  }

  private async obey(message: Message): Promise<void> {
    switch (message.type) {
      case 'ready':
        this.changed()
        return this.read()
      case 'refresh':
        this.processes.rediscover()
        for (const app of APPS) this.apps[app].failed = ''
        return this.read()
      case 'checkAll':
        return this.checkAll()
      case 'check':
        return this.check(CHECKS.find((each) => each.id === message.id) as Action)
      case 'server':
        return this.server(message.app, message.action)
      case 'document': {
        // Only a file the app itself listed is opened.
        const found = this.folders(message.app, message.profile)?.documents.find(
          (each) => each.name === message.name,
        )
        if (found) await openDocument(found.file)
        return
      }
      case 'folder': {
        const found = this.folders(message.app, message.profile)
        if (found) await openFolder(found[`${message.kind}_dir`])
        return
      }
      case 'dev':
        return this.dev(message.id, message.action)
      case 'setup':
        return this.setup(message.id)
      case 'terminal':
        return openTerminal(this.root, message.project)
      case 'theme':
        await copyTheme()
        return this.changed()
    }
  }

  private folders(app: App, profile: string | null): Folders | undefined {
    const overview = this.apps[app].overview
    return profile === null
      ? overview?.core
      : overview?.profiles.find((each) => each.name === profile)
  }

  private async server(app: App, action: (typeof SERVER_ACTIONS)[number]): Promise<void> {
    const listensAt = address(this.apps[app])
    switch (action) {
      case 'start':
        return this.startServer(app)
      case 'stop':
        return this.stopServer(app)
      case 'restart':
        await this.stopServer(app)
        return this.startServer(app)
      case 'log':
        return this.processes.showLog(key(app))
      case 'web':
        if (listensAt) await openUrl(webUrl(listensAt))
        return
      case 'docs':
        if (listensAt) await openUrl(docsUrl(listensAt))
    }
  }

  private async startServer(app: App): Promise<void> {
    const state = this.apps[app]
    const listensAt = address(state)
    if (!listensAt || state.action || this.processes.has(key(app))) return
    const asked = ++state.asked
    const current = () => state.asked === asked
    state.action = 'starting'
    state.failed = ''
    this.changed()
    try {
      // The port is asked first, so that another server is never mistaken for this one.
      state.probe = await probe(listensAt)
      if (state.probe.state !== 'stopped') return
      const python = join(this.root, 'python')
      if (!existsSync(join(python, '.venv'))) throw new Error(NOT_INSTALLED)
      const command = ['uv', 'run', '--no-sync', app, 'serve']
      await this.processes.start(key(app), `${app} server`, command, python)
      const until = Date.now() + START_MS
      while (current() && this.processes.has(key(app)) && Date.now() < until) {
        state.probe = await probe(listensAt)
        if (state.probe.state === 'up') break
        await pause(500)
      }
      if (current() && !this.processes.has(key(app))) {
        throw new Error(`The ${app} server stopped while starting. See its log.`)
      }
    } catch (error) {
      if (current()) state.failed = said(error)
    } finally {
      if (current()) {
        state.action = null
        this.changed()
      }
    }
  }

  /** Stop the server, if this window started it. */
  private async stopServer(app: App): Promise<void> {
    const state = this.apps[app]
    if (!this.processes.has(key(app))) return
    const asked = ++state.asked
    state.action = 'stopping'
    state.failed = ''
    this.changed()
    try {
      await this.processes.stop(key(app))
    } finally {
      if (state.asked === asked) {
        state.action = null
        await this.poll()
      }
    }
  }

  /** Run a command in a task, and keep its mark. Whether it succeeded. */
  private async run(action: Action): Promise<boolean> {
    if (this.statuses.get(action.id) === 'running') return false
    // `uv run` would make an environment where there is none.
    const [program, verb] = action.command
    const needsEnvironment = program === 'uv' && verb === 'run'
    if (needsEnvironment && !existsSync(join(this.root, action.project, '.venv'))) {
      throw new Error(NOT_INSTALLED)
    }
    this.statuses.set(action.id, 'running')
    this.changed()
    let passed = false
    try {
      passed = await runTask(this.root, action, this.processes)
    } finally {
      this.statuses.set(action.id, passed ? 'passed' : 'failed')
      this.changed()
    }
    return passed
  }

  private async check(action: Action): Promise<void> {
    await this.run(action)
  }

  private async checkAll(): Promise<void> {
    if (this.checkingAll) return
    this.checkingAll = true
    this.changed()
    let first: unknown
    // One at a time: they share the machine, and each has its own terminal to read.
    for (const action of CHECKS) {
      try {
        await this.run(action)
      } catch (error) {
        // One that cannot run does not keep the others from running.
        this.statuses.set(action.id, 'failed')
        first ??= error
      }
    }
    this.checkingAll = false
    this.changed()
    if (first) throw first
  }

  private async dev(id: string, verb: 'start' | 'stop' | 'log'): Promise<void> {
    const action = DEV.find((each) => each.id === id) as Action
    if (verb === 'log') return this.processes.showLog(id)
    if (verb === 'stop') {
      await this.processes.stop(id)
    } else {
      const title = `${action.project} ${action.label.toLowerCase()}`
      await this.processes.start(id, title, action.command, join(this.root, action.project))
      this.processes.showLog(id)
    }
    this.changed()
  }

  private async setup(id: keyof typeof SETUP): Promise<void> {
    const version = projectVersion(this.root, 'workbench')
    const file = `iamsupercb-workbench-${version}.vsix`
    const asked = {
      check: null,
      install: {
        question: 'Install what is missing?',
        detail:
          'Runs .dotfiles/install-ubuntu.sh in a terminal. It downloads tools and project ' +
          'dependencies, and may ask there for your sudo password.',
        answer: 'Install',
      },
      package: {
        question: 'Package and install the extension?',
        detail: `Builds workbench/${file} and installs it into this VS Code.`,
        answer: 'Package and install',
      },
    }[id]
    if (asked) {
      const { question, detail, answer } = asked
      const given = await vscode.window.showWarningMessage(
        question,
        { modal: true, detail },
        answer,
      )
      if (given !== answer) return
    }
    const passed = await this.run(SETUP[id])
    if (id === 'install') {
      this.processes.rediscover()
      return this.read()
    }
    if (id === 'package' && passed) {
      await vscode.commands.executeCommand(
        'workbench.extensions.installExtension',
        vscode.Uri.file(join(this.root, 'workbench', file)),
      )
      const reload = await vscode.window.showInformationMessage(
        'The Workbench is installed. Reload the window to use it.',
        'Reload',
      )
      if (reload === 'Reload') {
        await vscode.commands.executeCommand('workbench.action.reloadWindow')
      }
    }
  }
}
