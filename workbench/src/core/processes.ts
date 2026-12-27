/** Running commands: once for their answer, or kept going until this window stops them. */
import { execFile, spawn } from 'node:child_process'
import { accessSync, constants } from 'node:fs'
import { delimiter, join } from 'node:path'

export interface Result {
  code: number | null
  stdout: string
  stderr: string
}

export type Run = (program: string, args: string[], cwd: string) => Promise<Result>

/** A `Run` that gives each command the environment `environment` answers with. */
export function runner(environment: () => Promise<NodeJS.ProcessEnv>, timeout = 30_000): Run {
  return async (program, args, cwd) => {
    const env = await environment()
    return new Promise((resolve) => {
      const options = { cwd, env, timeout, maxBuffer: 4 * 1024 * 1024 }
      const child = execFile(program, args, options, (error, stdout, stderr) => {
        const code = !error ? 0 : typeof error.code === 'number' ? error.code : null
        resolve({ code, stdout, stderr: stderr || (error?.message ?? '') })
      })
      // Nothing is typed to it, so a shell that asks a question does not wait.
      child.stdin?.end()
    })
  }
}

const MARK = '__IAMSUPERCB_PATH__'

/** The `PATH` between the marks, whatever else the shell's start-up printed. */
export function parseLoginPath(output: string): string | null {
  const parts = output.split(MARK)
  return parts.length >= 3 ? parts[1] || null : null
}

/** The `PATH` of a login shell, where tools such as nvm put Node. */
export async function loginPath(shell: string, run: Run, cwd: string): Promise<string | null> {
  const script = `printf '%s%s%s' ${MARK} "$PATH" ${MARK}`
  return parseLoginPath((await run(shell, ['-ilc', script], cwd)).stdout)
}

/** Where on `path` a program is, or `null`. */
export function findProgram(name: string, path: string): string | null {
  for (const folder of path.split(delimiter)) {
    if (!folder) continue
    const file = join(folder, name)
    try {
      accessSync(file, constants.X_OK)
      return file
    } catch {
      continue
    }
  }
  return null
}

export interface Managed {
  /** Resolves with the exit code once the command has ended. */
  ended: Promise<number | null>
  /** Whether anything it started is still running. */
  alive(): boolean
  /** End the command and everything it started, killing what takes longer than `grace`. */
  stop(grace?: number): Promise<void>
}

const pause = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))

/** Start a command in a process group of its own, so that all of it can be stopped. */
export function keepRunning(
  program: string,
  args: string[],
  options: {
    cwd: string
    env: NodeJS.ProcessEnv
    output: (text: string) => void
    /** How long it has to end before it is killed. */
    grace?: number
  },
): Managed {
  const { cwd, env, output, grace = 5000 } = options
  const child = spawn(program, args, {
    cwd,
    env,
    detached: true,
    stdio: ['ignore', 'pipe', 'pipe'],
  })
  child.stdout.on('data', (chunk) => output(String(chunk)))
  child.stderr.on('data', (chunk) => output(String(chunk)))
  const ended = new Promise<number | null>((resolve) => {
    child.on('error', (error) => {
      output(`${error.message}\n`)
      resolve(null)
    })
    child.on('exit', resolve)
  })

  // A group that was once seen empty is never signalled again: its number may be reused.
  let gone = child.pid === undefined
  function signal(name: NodeJS.Signals | 0): boolean {
    if (gone) return false
    try {
      process.kill(-(child.pid as number), name)
      return true
    } catch {
      gone = true
      return false
    }
  }
  async function wait(ms: number) {
    // Not the wall clock, which can jump while this waits.
    const until = performance.now() + ms
    while (signal(0) && performance.now() < until) await pause(50)
  }

  return {
    ended,
    alive: () => signal(0),
    async stop(within = grace) {
      signal('SIGTERM')
      await wait(within)
      signal('SIGKILL')
      await wait(2000)
    },
  }
}

/** How long each has to end as the window closes, for which VS Code allows five seconds. */
const CLOSING_GRACE = 2000

/** What this window started, and so may stop. */
export class Started {
  private readonly running = new Map<string, Managed>()
  /** Those being stopped, or ended with something of theirs still running. */
  private readonly ending = new Set<Managed>()

  has(key: string): boolean {
    return this.running.has(key)
  }

  add(key: string, managed: Managed): void {
    this.running.set(key, managed)
    void managed.ended.then(() => {
      if (this.running.get(key) === managed) this.running.delete(key)
      if (managed.alive()) this.ending.add(managed)
    })
  }

  async stop(key: string): Promise<void> {
    const managed = this.running.get(key)
    if (!managed) return
    this.ending.add(managed)
    await managed.stop()
    this.ending.delete(managed)
    // Another may have been started under the name in the meantime.
    if (this.running.get(key) === managed) this.running.delete(key)
  }

  /** Stop everything, as the window closes. */
  async stopAll(): Promise<void> {
    const all = new Set([...this.running.values(), ...this.ending])
    await Promise.all([...all].map((each) => each.stop(CLOSING_GRACE)))
  }
}
