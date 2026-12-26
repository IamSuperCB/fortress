/** Which page is shown, kept in the address after `#`, so that a reload comes back to it. */

export const PAGES = {
  core: ['health', 'settings', 'os', 'paths', 'config', 'notes', 'dicom'],
  profile: ['paths', 'config', 'notes'],
} as const

export type Section = keyof typeof PAGES

export interface Route {
  section: Section
  page: string
  params: Record<string, string>
}

export function parseRoute(hash: string): Route {
  const [path = '', query = ''] = hash.replace(/^#\/?/, '').split('?')
  const [section, page] = path.split('/')
  const known = section === 'core' || section === 'profile'
  if (!known || !(PAGES[section] as readonly string[]).includes(page ?? '')) {
    return { section: 'core', page: 'health', params: {} }
  }
  return { section, page: page as string, params: Object.fromEntries(new URLSearchParams(query)) }
}

export function formatRoute({ section, page, params }: Route): string {
  const query = new URLSearchParams(params).toString()
  return `#/${section}/${page}${query ? `?${query}` : ''}`
}
