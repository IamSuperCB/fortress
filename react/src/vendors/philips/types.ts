/** What the server's Philips Hue routes answer with. */

export interface Connection {
  vendor: string
  host: string
  port: number
  timeout: number
  bridge_id: string
  paired: boolean
}
