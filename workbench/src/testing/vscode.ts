/** A stand-in for the `vscode` module that records what it is asked, for the tests. */
import { statSync } from 'node:fs'

export const made = {
  commands: [] as unknown[][],
  errors: [] as string[],
  questions: [] as { question: string; detail: string }[],
  tasks: [] as string[][],
  updates: [] as unknown[][],
  provider: null as { resolveWebviewView(view: unknown): void } | null,
  /** Documents shown, addresses opened and lines typed into terminals. */
  opened: [] as string[],
  notices: [] as string[],
}

export const answers = {
  next: undefined as string | undefined,
  exitCode: 0,
  /** Why no task can start, when none can. */
  refuse: undefined as string | undefined,
  /** A task then ends without ever having had a process. */
  noProcess: false,
}

export const settings: Record<string, { workspaceValue?: unknown; globalValue?: unknown }> = {}

const nothing = { dispose() {} }

export const window = {
  registerWebviewViewProvider(_id: string, provider: typeof made.provider) {
    made.provider = provider
    return nothing
  },
  async showWarningMessage(question: string, options: { detail: string }) {
    made.questions.push({ question, detail: options.detail })
    return answers.next
  },
  async showErrorMessage(message: string) {
    made.errors.push(message)
  },
  async showInformationMessage(message: string) {
    made.notices.push(message)
    return undefined
  },
  async showTextDocument(uri: { fsPath: string }) {
    made.opened.push(uri.fsPath)
  },
  createTerminal: ({ name }: { name: string }) => ({
    show() {},
    sendText: (text: string) => void made.opened.push(`${name}> ${text}`),
  }),
  createOutputChannel: () => ({ append() {}, appendLine() {}, show() {}, dispose() {} }),
}

export const workspace = {
  workspaceFolders: [] as { uri: { scheme: string; fsPath: string } }[],
  getConfiguration: () => ({
    inspect: (key: string) => settings[key],
    async update(key: string, value: unknown, target: unknown) {
      made.updates.push([key, value, target])
      settings[key] = { ...settings[key], globalValue: value }
    },
  }),
  onDidChangeConfiguration: () => nothing,
  onDidChangeWorkspaceFolders: () => nothing,
  fs: { stat: async (uri: { fsPath: string }) => void statSync(uri.fsPath) },
}

export const commands = {
  async executeCommand(...args: unknown[]) {
    made.commands.push(args)
  },
}

export const env = {
  shell: '/bin/sh',
  remoteName: undefined,
  asExternalUri: async (uri: unknown) => uri,
  async openExternal(uri: { toString(): string }) {
    made.opened.push(uri.toString())
  },
}

export const Uri = {
  file: (fsPath: string) => ({ scheme: 'file', fsPath }),
  parse: (address: string) => ({ toString: () => address }),
}

export const TaskScope = { Workspace: 2 }
export const TaskRevealKind = { Always: 1 }
export const ConfigurationTarget = { Global: 1 }

export class ProcessExecution {
  readonly process: string
  readonly args: string[]

  constructor(process: string, args: string[]) {
    this.process = process
    this.args = args
  }
}

export class Task {
  presentationOptions = {}
  readonly definition: object
  readonly execution: ProcessExecution

  constructor(
    definition: object,
    _scope: unknown,
    _name: string,
    _source: string,
    execution: ProcessExecution,
  ) {
    this.definition = definition
    this.execution = execution
  }
}

type Ended = (event: { execution: unknown; exitCode: number }) => void
const ended = new Set<Ended>()
const gone = new Set<(event: { execution: unknown }) => void>()

export const tasks = {
  async executeTask(task: Task) {
    const { process, args } = task.execution
    if (answers.refuse) throw new Error(answers.refuse)
    made.tasks.push([process, ...args])
    const execution = { task }
    setImmediate(() => {
      if (answers.noProcess) {
        for (const listener of gone) listener({ execution })
        return
      }
      for (const listener of ended) listener({ execution, exitCode: answers.exitCode })
    })
    return execution
  },
  onDidEndTaskProcess(listener: Ended) {
    ended.add(listener)
    return { dispose: () => void ended.delete(listener) }
  },
  onDidEndTask(listener: (event: { execution: unknown }) => void) {
    gone.add(listener)
    return { dispose: () => void gone.delete(listener) }
  },
}
