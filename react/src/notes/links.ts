/** Where the links and pictures of a note lead. */

export type Target =
  | { kind: 'external'; address: string }
  | { kind: 'note'; path: string }
  | { kind: 'file'; path: string }
  | { kind: 'none' }

const SCHEME = /^([a-z][a-z0-9+.-]*):/i

/** The place a relative link leads from the note `from`, or `null` if it leaves the location. */
export function resolvePath(from: string, link: string): string | null {
  const bare = link.split(/[?#]/)[0] ?? ''
  if (!bare || bare.startsWith('/')) return null
  const parts = from.split('/').slice(0, -1)
  for (const written of bare.split('/')) {
    let part: string
    try {
      part = decodeURIComponent(written)
    } catch {
      return null
    }
    if (part === '' || part === '.') continue
    if (part.includes('/') || (part === '..' && !parts.length)) return null
    if (part === '..') parts.pop()
    else parts.push(part)
  }
  return parts.join('/') || null
}

export function target(from: string, link: string): Target {
  const scheme = SCHEME.exec(link)?.[1]?.toLowerCase()
  if (scheme === 'http' || scheme === 'https' || scheme === 'mailto') {
    return { kind: 'external', address: link }
  }
  if (link.startsWith('//')) return { kind: 'external', address: `https:${link}` }
  if (scheme) return { kind: 'none' }
  const path = resolvePath(from, link)
  if (path === null) return { kind: 'none' }
  return /\.(md|txt)$/i.test(path) ? { kind: 'note', path } : { kind: 'file', path }
}
