/** What the server's Lutron Caséta routes answer with. */

export interface Connection {
  vendor: string
  host: string
  port: number
  timeout: number
  paired: boolean
}

export interface Reach {
  vendor: string
  reachable: boolean
  detail: string
}
