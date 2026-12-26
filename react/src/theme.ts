/** Dark by default, light, or whatever the system says. */

export type ThemePreference = 'dark' | 'light' | 'system'
export type Theme = 'dark' | 'light'

export const THEME_KEY = 'iamsupercb.theme'

export function parsePreference(value: string | null): ThemePreference {
  return value === 'light' || value === 'system' ? value : 'dark'
}

export function resolveTheme(preference: ThemePreference, systemIsLight: boolean): Theme {
  if (preference !== 'system') return preference
  return systemIsLight ? 'light' : 'dark'
}

const listeners = new Set<() => void>()
const systemLight = () => window.matchMedia('(prefers-color-scheme: light)')

export function themePreference(): ThemePreference {
  try {
    return parsePreference(localStorage.getItem(THEME_KEY))
  } catch {
    return 'dark'
  }
}

/** The theme on the page now. */
export function currentTheme(): Theme {
  return document.documentElement.dataset.theme === 'light' ? 'light' : 'dark'
}

function applyTheme(): void {
  document.documentElement.dataset.theme = resolveTheme(themePreference(), systemLight().matches)
  for (const listener of listeners) listener()
}

export function chooseTheme(preference: ThemePreference): void {
  try {
    localStorage.setItem(THEME_KEY, preference)
  } catch {
    // Not kept, so the next visit is dark again.
  }
  applyTheme()
}

/** Put the theme on the page, and keep it in step with the system. */
export function startTheme(): void {
  applyTheme()
  systemLight().addEventListener('change', applyTheme)
}

export function subscribeTheme(listener: () => void): () => void {
  listeners.add(listener)
  return () => listeners.delete(listener)
}
