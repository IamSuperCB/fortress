/** Commands that end by themselves, run as VS Code tasks so that their terminal shows them. */
import { join } from 'node:path'
import * as vscode from 'vscode'

import type { Action } from '../core/actions.ts'
import type { Processes } from './processes.ts'

/** Run a command to its end. Whether it succeeded. */
export async function runTask(root: string, action: Action, processes: Processes): Promise<boolean> {
  const [name, ...args] = action.command
  const program = await processes.program(name)
  const found = await processes.environment()
  const title = action.project ? `${action.project}: ${action.label}` : action.label
  const task = new vscode.Task(
    { type: 'process', id: action.id },
    vscode.TaskScope.Workspace,
    title,
    'Workbench',
    new vscode.ProcessExecution(program, args, {
      cwd: join(root, action.project),
      // Only what tools need; the task's terminal brings the rest of the environment.
      env: { PATH: found.PATH ?? '' },
    }),
    [],
  )
  task.presentationOptions = { reveal: vscode.TaskRevealKind.Always, clear: true }

  return new Promise((resolve, reject) => {
    let execution: vscode.TaskExecution | undefined
    const mine = (other: vscode.TaskExecution) =>
      other === execution || other.task.definition.id === action.id
    const listeners = [
      vscode.tasks.onDidEndTaskProcess((event) => {
        if (mine(event.execution)) done(event.exitCode === 0)
      }),
      // A task that never got a process ends without the event above.
      vscode.tasks.onDidEndTask((event) => {
        if (mine(event.execution)) setTimeout(() => done(false), 500)
      }),
    ]
    let ended = false
    function done(passed: boolean) {
      if (ended) return
      ended = true
      for (const listener of listeners) listener.dispose()
      resolve(passed)
    }
    vscode.tasks.executeTask(task).then(
      (started) => {
        execution = started
      },
      (error) => {
        // Rejected first: once `done` has resolved the promise, the reason is dropped.
        reject(error)
        done(false)
      },
    )
  })
}
