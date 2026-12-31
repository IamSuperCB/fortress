/** What the server says a profile offers, and whether the caller is its owner. */
export interface Vendors {
  enabled: string[]
  /** Whether the caller is the server's account, or the app has one user. */
  owner: boolean
}
