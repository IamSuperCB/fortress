/** Taking the workspace's colour theme to the user's own settings. */

export const THEME_KEYS = [
  'workbench.colorTheme',
  'workbench.preferredDarkColorTheme',
  'workbench.preferredLightColorTheme',
  'workbench.preferredHighContrastColorTheme',
  'workbench.preferredHighContrastLightColorTheme',
  'window.autoDetectColorScheme',
]

export interface ThemeChange {
  key: string
  /** The user's value now, `undefined` when it is not set. */
  from: unknown
  to: unknown
}

/** What copying would change: each setting the workspace has and the user has otherwise. */
export function themeChanges(
  read: (key: string) => { workspace?: unknown; user?: unknown },
): ThemeChange[] {
  return THEME_KEYS.flatMap((key) => {
    const { workspace, user } = read(key)
    return workspace === undefined || workspace === user ? [] : [{ key, from: user, to: workspace }]
  })
}

export function describeChange({ key, from, to }: ThemeChange): string {
  return `${key}: ${from === undefined ? 'not set' : String(from)} → ${String(to)}`
}
