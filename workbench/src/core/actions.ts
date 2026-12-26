/** What the Dev tab can run. None of it installs anything except `SETUP.install`. */

export const PROJECTS = ['python', 'react', 'chromium', 'workbench'] as const
export type Project = (typeof PROJECTS)[number]

export interface Action {
  id: string
  label: string
  /** The folder it runs in, or the repository's root when empty. */
  project: Project | ''
  command: [string, ...string[]]
}

const uv = (...args: string[]): Action['command'] => ['uv', 'run', '--no-sync', ...args]

const nodeChecks = (project: Project): Action[] => [
  { id: `${project}.test`, label: 'Tests', project, command: ['npm', 'test'] },
  { id: `${project}.types`, label: 'Types', project, command: ['npm', 'run', 'typecheck'] },
  { id: `${project}.build`, label: 'Build', project, command: ['npm', 'run', 'build'] },
]

/** Checks, which end by themselves. */
export const CHECKS: Action[] = [
  { id: 'python.test', label: 'Tests', project: 'python', command: uv('pytest', '-q') },
  { id: 'python.lint', label: 'Lint', project: 'python', command: uv('ruff', 'check', '.') },
  {
    id: 'python.format',
    label: 'Format',
    project: 'python',
    command: uv('ruff', 'format', '--check', '.'),
  },
  { id: 'python.lock', label: 'Lock file', project: 'python', command: ['uv', 'lock', '--check'] },
  ...nodeChecks('react'),
  ...nodeChecks('chromium'),
  ...nodeChecks('workbench'),
]

const watch = (project: Project): Action => ({
  id: `${project}.watch`,
  label: 'Watch build',
  project,
  command: ['npm', 'run', 'build', '--', '--watch'],
})

/** Servers and watchers, which run until stopped. */
export const DEV: Action[] = [
  { id: 'react.dev', label: 'Dev server, solitude', project: 'react', command: ['npm', 'run', 'dev'] },
  {
    id: 'react.dev-multitude',
    label: 'Dev server, multitude',
    project: 'react',
    command: ['npm', 'run', 'dev:multitude'],
  },
  watch('chromium'),
  watch('workbench'),
]

export const SETUP = {
  check: {
    id: 'setup.check',
    label: 'Check the installation',
    project: '',
    command: ['bash', '.dotfiles/install-ubuntu.sh', '--check'],
  },
  install: {
    id: 'setup.install',
    label: 'Install what is missing',
    project: '',
    command: ['bash', '.dotfiles/install-ubuntu.sh'],
  },
  package: {
    id: 'setup.package',
    label: 'Package the extension',
    project: 'workbench',
    command: ['npm', 'run', 'package'],
  },
} satisfies Record<string, Action>
