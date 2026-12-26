/** Whether a DICOM listener's port answers. */
import { connect } from 'node:net'

import { connectHost } from './server.ts'

/** Connect and hang up. With no request sent, this is not a DICOM association. */
export function listening(host: string, port: number, timeout = 1000): Promise<boolean> {
  return new Promise((resolve) => {
    const socket = connect({ host: connectHost(host), port })
    const done = (answers: boolean) => {
      socket.destroy()
      resolve(answers)
    }
    socket.setTimeout(timeout, () => done(false))
    socket.once('connect', () => done(true))
    socket.once('error', () => done(false))
  })
}
