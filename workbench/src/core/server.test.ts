import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { mkdtempSync, readFileSync, rmSync } from 'node:fs'
import { createServer as http, type RequestListener } from 'node:http'
import { createServer as https } from 'node:https'
import { createServer as tcp, type AddressInfo, type Server } from 'node:net'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import test from 'node:test'

import { connectHost, docsUrl, isLoopback, opensInEditor, probe, webUrl } from './server.ts'

async function listen(t: test.TestContext, server: Server): Promise<number> {
  await new Promise<void>((resolve) => server.listen(0, '127.0.0.1', resolve))
  t.after(() => void server.close())
  return (server.address() as AddressInfo).port
}

const health: RequestListener = (request, response) => {
  assert.equal(request.url, '/api/core/health')
  response.end(JSON.stringify({ status: 'ok', version: '1.0.0', app: 'solitude' }))
}

const plain = (port: number) => ({ host: '0.0.0.0', port, tls_certfile: '' })

test('addresses are written for the browser', () => {
  assert.equal(connectHost('0.0.0.0'), '127.0.0.1')
  assert.equal(connectHost('::'), '::1')
  assert.equal(webUrl({ host: '::', port: 8000, tls_certfile: '' }), 'http://[::1]:8000/')
  const secure = { host: 'localhost', port: 8001, tls_certfile: '/x' }
  assert.equal(docsUrl(secure), 'https://localhost:8001/docs')
  assert.ok(opensInEditor('http://127.0.0.1:8000/'))
  assert.ok(!opensInEditor(webUrl(secure)))
})

test('loopback is told as the server tells it', () => {
  for (const host of ['localhost', 'LocalHost', '127.0.0.1', '127.1.2.3', '::1', '0:0:0:0:0:0:0:1']) {
    assert.ok(isLoopback(host), host)
  }
  // `0.0.0.0` and `::` are called on loopback, but other machines reach them too.
  for (const host of ['', '0.0.0.0', '::', '192.168.1.5', '128.0.0.1', 'fe80::1', 'my.host']) {
    assert.ok(!isLoopback(host), host)
  }
})

test('the app that answers is named, and a free port is stopped', async (t) => {
  const server = http(health)
  const port = await listen(t, server)
  assert.deepEqual(await probe(plain(port)), { state: 'up', app: 'solitude' })
  await new Promise((resolve) => server.close(resolve))
  assert.deepEqual(await probe(plain(port)), { state: 'stopped' })
})

test('whatever else is on the port is not taken for the app', async (t) => {
  const page = await listen(t, http((_request, response) => response.end('<html>')))
  assert.equal((await probe(plain(page))).state, 'other')
  const mute = await listen(t, tcp((socket) => socket.end()))
  assert.equal((await probe(plain(mute))).state, 'other')
})

test('over TLS only the certificate the server names is believed', async (t) => {
  const folder = mkdtempSync(join(tmpdir(), 'workbench-'))
  t.after(() => rmSync(folder, { recursive: true, force: true }))
  // Made for this run, so that no key is ever kept in the repository.
  const make = (name: string) => {
    const [key, cert] = [join(folder, `${name}.key`), join(folder, `${name}.crt`)]
    const args = ['req', '-x509', '-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:prime256v1']
    args.push('-nodes', '-days', '1', '-subj', '/CN=localhost', '-keyout', key, '-out', cert)
    execFileSync('openssl', args, { stdio: 'ignore' })
    return { key, cert }
  }
  let served: { key: string; cert: string }
  let other: { key: string; cert: string }
  try {
    served = make('served')
    other = make('other')
  } catch {
    t.skip('openssl is not there to make a certificate')
    return
  }
  const server = https(
    { key: readFileSync(served.key), cert: readFileSync(served.cert) },
    health,
  )
  const port = await listen(t, server)
  const address = { host: '127.0.0.1', port, tls_certfile: served.cert }
  assert.deepEqual(await probe(address), { state: 'up', app: 'solitude' })
  const wrong = await probe({ ...address, tls_certfile: other.cert })
  assert.deepEqual(wrong, { state: 'other', why: 'what answers shows another certificate' })
})

test('an answer that never finishes is given up on', async (t) => {
  const trickle = (socket: import('node:net').Socket, first: string) => {
    socket.write(first)
    // Often enough that the connection is never idle.
    const more = setInterval(() => socket.write('a'), 50)
    socket.on('error', () => {})
    socket.on('close', () => clearInterval(more))
  }
  const open = new Set<import('node:net').Socket>()
  t.after(() => void open.forEach((socket) => socket.destroy()))
  // One whose body never ends, and one that never gets through its headers.
  for (const first of ['HTTP/1.1 200 OK\r\n\r\n{', 'HTTP/1.1 200 OK\r\nX-Slow: ']) {
    const server = tcp((socket) => {
      open.add(socket)
      socket.once('data', () => trickle(socket, first))
    })
    const port = await listen(t, server)
    let timer: NodeJS.Timeout | undefined
    const late = new Promise((resolve) => (timer = setTimeout(resolve, 3000, 'still waiting')))
    const found = await Promise.race([probe(plain(port), 300), late])
    clearTimeout(timer)
    assert.deepEqual(found, { state: 'other', why: 'something else is on the port' })
  }
})
