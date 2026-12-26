import assert from 'node:assert/strict'
import { createServer, type AddressInfo } from 'node:net'
import test from 'node:test'

import { listening } from './dicom.ts'

test('a port is listening only while something accepts on it', async (t) => {
  let received = ''
  const server = createServer((socket) => socket.on('data', (chunk) => (received += chunk)))
  await new Promise<void>((resolve) => server.listen(0, '127.0.0.1', resolve))
  t.after(() => void server.close())
  const { port } = server.address() as AddressInfo
  assert.equal(await listening('0.0.0.0', port), true)
  await new Promise((resolve) => server.close(resolve))
  assert.equal(await listening('127.0.0.1', port), false)
  assert.equal(received, '', 'nothing is sent, so no association is asked for')
})
