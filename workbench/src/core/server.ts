/** Where an app's web server is, and whose server answers there. */
import { X509Certificate } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { request as http, type IncomingMessage } from 'node:http'
import { request as https } from 'node:https'
import { BlockList, isIP } from 'node:net'
import type { TLSSocket } from 'node:tls'

export interface Address {
  host: string
  port: number
  /** Empty when the server speaks plain HTTP. */
  tls_certfile: string
}

/** The address to call for a server that listens on `host`. */
export function connectHost(host: string): string {
  if (host === '' || host === '0.0.0.0') return '127.0.0.1'
  return host === '::' ? '::1' : host
}

const LOOPBACK = new BlockList()
LOOPBACK.addSubnet('127.0.0.0', 8)
LOOPBACK.addAddress('::1', 'ipv6')

/** Whether only this machine reaches `host`. The server serves `/docs` then, and not otherwise. */
export function isLoopback(host: string): boolean {
  if (host.toLowerCase() === 'localhost') return true
  const family = isIP(host)
  return family !== 0 && LOOPBACK.check(host, family === 6 ? 'ipv6' : 'ipv4')
}

export function webUrl({ host, port, tls_certfile }: Address): string {
  const name = connectHost(host)
  const written = name.includes(':') ? `[${name}]` : name
  return `${tls_certfile ? 'https' : 'http'}://${written}:${port}/`
}

export function docsUrl(address: Address): string {
  return `${webUrl(address)}docs`
}

/** VS Code's own browser can't be told to accept a certificate. */
export function opensInEditor(url: string): boolean {
  return url.startsWith('http://')
}

export type Probe =
  | { state: 'stopped' }
  | { state: 'up'; app: string }
  | { state: 'other'; why: string }

/** Whether the peer showed the very certificate the file starts with. */
function sameCertificate(socket: TLSSocket, file: string): boolean {
  try {
    const expected = new X509Certificate(readFileSync(file)).fingerprint256
    return socket.getPeerX509Certificate()?.fingerprint256 === expected
  } catch {
    return false
  }
}

const OTHER: Probe = { state: 'other', why: 'something else is on the port' }

/** Ask the port who is there. Only the health route is read, which needs no sign-in. */
export function probe(address: Address, timeout = 1500): Promise<Probe> {
  const secure = address.tls_certfile !== ''
  return new Promise((resolve) => {
    const answered = (response: IncomingMessage) => {
      if (secure && !sameCertificate(response.socket as TLSSocket, address.tls_certfile)) {
        resolve({ state: 'other', why: 'what answers shows another certificate' })
        response.destroy()
        return
      }
      let text = ''
      response.on('data', (chunk) => {
        text += chunk
        if (text.length > 10_000) response.destroy()
      })
      response.on('close', () => {
        try {
          const { app } = JSON.parse(text)
          resolve(typeof app === 'string' ? { state: 'up', app } : OTHER)
        } catch {
          resolve(OTHER)
        }
      })
    }
    const options = {
      host: connectHost(address.host),
      port: address.port,
      path: '/api/core/health',
      agent: false,
      // For the whole answer: a time-out on silence would never end one that trickles.
      signal: AbortSignal.timeout(timeout),
    }
    // The certificate is compared above, with the one file the server itself names.
    const call = secure
      ? https({ ...options, rejectUnauthorized: false }, answered)
      : http(options, answered)
    call.on('error', (error: NodeJS.ErrnoException) => {
      resolve(error.code === 'ECONNREFUSED' ? { state: 'stopped' } : OTHER)
    })
    call.end()
  })
}
