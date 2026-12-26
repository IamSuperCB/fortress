/** A terminal in the Python project, with its environment active. */
import { basename } from 'node:path'

/** What activates `.venv` in the user's shell. */
export function activateCommand(shell: string): string {
  switch (basename(shell)) {
    case 'fish':
      return 'source .venv/bin/activate.fish'
    case 'csh':
    case 'tcsh':
      return 'source .venv/bin/activate.csh'
    default:
      return '. .venv/bin/activate'
  }
}
