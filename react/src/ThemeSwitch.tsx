import { useSyncExternalStore } from 'react'

import { chooseTheme, parsePreference, subscribeTheme, themePreference } from './theme.ts'

export function ThemeSwitch() {
  const preference = useSyncExternalStore(subscribeTheme, themePreference)
  return (
    <label className="theme">
      Theme{' '}
      <select
        value={preference}
        onChange={(event) => chooseTheme(parsePreference(event.target.value))}
      >
        <option value="dark">Dark</option>
        <option value="light">Light</option>
        <option value="system">System</option>
      </select>
    </label>
  )
}
