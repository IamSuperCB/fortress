/** The profile the profile pages show, remembered between visits. */

export const PROFILE_KEY = 'iamsupercb.profile'

/** The remembered one while it exists, else `default`, else the first. */
export function pickProfile(remembered: string | null, names: string[]): string | null {
  if (remembered && names.includes(remembered)) return remembered
  return names.includes('default') ? 'default' : (names[0] ?? null)
}

export function rememberedProfile(): string | null {
  try {
    return localStorage.getItem(PROFILE_KEY)
  } catch {
    return null
  }
}

export function rememberProfile(name: string): void {
  try {
    localStorage.setItem(PROFILE_KEY, name)
  } catch {
    // Chosen again next time.
  }
}
