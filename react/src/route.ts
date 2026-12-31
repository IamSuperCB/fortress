/** Which page is shown, kept in the address after `#`, so that a reload comes back to it. */
import { SYSTEMS } from './home/systems.ts'

export const PAGES = {
  core: ['health', 'settings', 'os', 'paths', 'config', 'notes', 'dicom', 'informatics', 'home'],
  profile: ['paths', 'config', 'notes'],
  /** One page for each vendor, which the server offers by the same name. */
  vendors: ['lutron', 'philips', 'sectra'],
} as const

/** The pages under a page, which has one of its own that leads to them. */
export const SUBPAGES: Partial<Record<string, readonly string[]>> = {
  dicom: ['scp', 'archives'],
  informatics: ['worklists', 'teaching', 'studies'],
  home: Object.keys(SYSTEMS),
  sectra: ['launch', 'validate'],
}

export type Section = keyof typeof PAGES

export interface Route {
  section: Section
  page: string
  /** A page under that one, where the address names one. */
  sub?: string
  params: Record<string, string>
}

export function parseRoute(hash: string): Route {
  const [path = '', query = ''] = hash.replace(/^#\/?/, '').split('?')
  const [section, page, sub] = path.split('/')
  const known = Object.hasOwn(PAGES, section ?? '')
  if (!known || !(PAGES[section as Section] as readonly string[]).includes(page ?? '')) {
    return { section: 'core', page: 'health', params: {} }
  }
  const route: Route = {
    section: section as Section,
    page: page as string,
    params: Object.fromEntries(new URLSearchParams(query)),
  }
  if (sub && SUBPAGES[route.page]?.includes(sub)) route.sub = sub
  return route
}

export function formatRoute({ section, page, sub, params }: Route): string {
  const path = [section, page, sub].filter(Boolean).join('/')
  const query = new URLSearchParams(params).toString()
  return `#/${path}${query ? `?${query}` : ''}`
}
