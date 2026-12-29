/** What the server says a profile offers, and whether the caller is its owner. */
export interface Vendors {
  enabled: string[]
  /** Whether the caller may launch as any PACS user. */
  owner: boolean
}
