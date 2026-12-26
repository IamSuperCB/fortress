/** Facts read from the repository's files, with neither `git` nor another extension. */
import { readFileSync, statSync } from 'node:fs'
import { join, resolve } from 'node:path'

/** The branch checked out, from `.git/HEAD`, or an empty string outside a repository. */
export function branch(root: string): string {
  try {
    let git = join(root, '.git')
    // In a linked working tree `.git` is a file that names the folder.
    if (statSync(git).isFile()) {
      git = resolve(root, readFileSync(git, 'utf8').replace(/^gitdir:\s*/, '').trim())
    }
    const head = readFileSync(join(git, 'HEAD'), 'utf8').trim()
    const found = /^ref: refs\/heads\/(.+)$/.exec(head)
    return found ? (found[1] as string) : `detached at ${head.slice(0, 7)}`
  } catch {
    return ''
  }
}

/** A project's version, as its manifest says. */
export function projectVersion(root: string, project: string): string {
  try {
    if (project === 'python') {
      const text = readFileSync(join(root, project, 'pyproject.toml'), 'utf8')
      return /^version = "([^"]+)"/m.exec(text)?.[1] ?? ''
    }
    return String(JSON.parse(readFileSync(join(root, project, 'package.json'), 'utf8')).version)
  } catch {
    return ''
  }
}
