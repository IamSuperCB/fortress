import assert from 'node:assert/strict'
import test from 'node:test'

import {
  callerRemoval,
  describeState,
  settingsChanges,
  settingsForm,
  words,
  type ScpSettings,
  type ScpStatus,
} from './state.ts'

const settings: ScpSettings = {
  enabled: false,
  host: '127.0.0.1',
  port: 11112,
  timeout: 30,
  max_pdu_length: 16382,
  maximum_associations: 10,
  transfer_syntaxes: [],
  repo_type: 'hierarchical',
  tls_require_client_cert: true,
  min_free_mb: 1024,
  tls_certfile_set: false,
  tls_keyfile_set: false,
  tls_cafile_set: false,
}

test('only what the form changes is sent', () => {
  const form = settingsForm(settings)
  assert.deepEqual(settingsChanges(form, settings), { changes: {} })
  const changed = { ...form, port: ' 104 ', transfer_syntaxes: 'RLELossless,\n 1.2.840' }
  assert.deepEqual(settingsChanges(changed, settings), {
    changes: { port: 104, transfer_syntaxes: ['RLELossless', '1.2.840'] },
  })
})

test('a number that is none is refused before it is sent', () => {
  for (const port of ['', '1.5', '-1', 'x']) {
    const result = settingsChanges({ ...settingsForm(settings), port }, settings)
    assert.deepEqual(result, { error: 'port is a whole number' })
  }
})

test('a list is typed with commas, spaces or lines', () => {
  assert.deepEqual(words(' a, b\n\nc '), ['a', 'b', 'c'])
  assert.deepEqual(words(''), [])
})

test('the listener’s state is said in words', () => {
  const status: ScpStatus = {
    state: 'running',
    enabled: true,
    detail: null,
    host: '127.0.0.1',
    port: 11112,
    tls: true,
    started_at: null,
    active_associations: 0,
    outdated_associations: 0,
    ae_titles: [],
  }
  assert.equal(describeState(status), 'Listening on 127.0.0.1:11112 with TLS')
  assert.equal(describeState({ ...status, state: 'disabled' }), 'Off')
  assert.match(describeState({ ...status, state: 'failed', detail: 'in use' }), /: in use$/)
  assert.match(describeState({ ...status, state: 'no_ae_titles' }), /no AE title/)
})

test('taking off a caller of any host says what goes with it', () => {
  const callers = [
    { ae_title: 'CT', host: '' },
    { ae_title: 'CT', host: '10.0.0.1' },
    { ae_title: 'MR', host: '10.0.0.2' },
  ]
  assert.deepEqual(callerRemoval(callers[0]!, callers), {
    query: { caller: 'CT', host: '' },
    alsoRemoves: 1,
  })
  assert.equal(callerRemoval(callers[1]!, callers).alsoRemoves, 0)
})
