/** Where the Workbench shows: only in a window that has this repository. */
import { existsSync } from 'node:fs'
import { join } from 'node:path'

export const WORKSPACE_FILE = 'fortress.code-workspace'

/** The open folder that holds the workspace file, or `null`. */
export function repositoryRoot(folders: string[]): string | null {
  return folders.find((folder) => existsSync(join(folder, WORKSPACE_FILE))) ?? null
}
