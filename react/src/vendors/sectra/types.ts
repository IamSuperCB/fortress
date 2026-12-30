/** What the server's Sectra routes answer with and take. */

export interface Connection {
  vendor: string
  host: string
  port: number
  ae_title: string
  remote_ae: string
  timeout: number
}

export interface Reach {
  vendor: string
  reachable: boolean
  status_code: number | null
  detail: string
}

/** What a sealed query held. The values are patient identifiers. */
export interface Unsealed {
  parameters: Record<string, string>
  sealed_at: string
  utc_kind: boolean
}

export interface Check {
  name: string
  result: 'pass' | 'fail' | 'skipped'
  /** Why it failed or was not made, or empty. */
  detail: string
}

/** How a launch query did. */
export interface Validation {
  valid: boolean
  checks: Check[]
  /** What was sealed, only of a query that is authentic and in time. Patient identifiers. */
  parameters: Record<string, string> | null
  sealed_at: string | null
  utc_kind: boolean | null
}
