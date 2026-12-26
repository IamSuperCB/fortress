/** A list of paths as a tree of folders. */

export type Entry<T> =
  | { kind: 'folder'; name: string; path: string; entries: Entry<T>[] }
  | { kind: 'note'; name: string; item: T }

type Folder<T> = Extract<Entry<T>, { kind: 'folder' }>

const byName = (one: { name: string }, other: { name: string }) =>
  one.name.localeCompare(other.name, undefined, { sensitivity: 'base', numeric: true })

function ordered<T>(entries: Entry<T>[]): Entry<T>[] {
  for (const entry of entries) {
    if (entry.kind === 'folder') entry.entries = ordered(entry.entries)
  }
  // Folders first.
  return entries.sort(
    (one, other) =>
      Number(one.kind === 'note') - Number(other.kind === 'note') || byName(one, other),
  )
}

export function outline<T extends { path: string }>(items: T[]): Entry<T>[] {
  const top: Entry<T>[] = []
  const folders = new Map<string, Folder<T>>()
  for (const item of items) {
    const parts = item.path.split('/')
    const name = parts.pop() as string
    let entries = top
    let path = ''
    for (const part of parts) {
      path = path ? `${path}/${part}` : part
      let folder = folders.get(path)
      if (!folder) {
        folder = { kind: 'folder', name: part, path, entries: [] }
        folders.set(path, folder)
        entries.push(folder)
      }
      entries = folder.entries
    }
    entries.push({ kind: 'note', name, item })
  }
  return ordered(top)
}
