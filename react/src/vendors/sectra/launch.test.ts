import assert from 'node:assert/strict'
import test from 'node:test'

import {
  canLaunch,
  EMPTY_LAUNCH,
  fallbackUrl,
  isOpenable,
  launchBody,
  sealedValue,
  type LaunchForm,
} from './launch.ts'

const form = (changes: Partial<LaunchForm>): LaunchForm => ({ ...EMPTY_LAUNCH, ...changes })
const BASE = 'http://pacs.test/api/profiles/default/vendors/sectra/unseal'

test('the body is trimmed, leaves out what is blank and carries the fallback address', () => {
  const padded = form({ user_id: '  ', patient_id: ' P1 ', mrn_integration_id: ' MRN ' })
  assert.deepEqual(launchBody(padded, BASE), {
    patient_id: 'P1',
    mrn_integration_id: 'MRN',
    fallback_url: BASE,
  })
  assert.deepEqual(launchBody(EMPTY_LAUNCH, BASE), { fallback_url: BASE })
})

test('asking needs a patient or an accession, and no user', () => {
  assert.equal(canLaunch(EMPTY_LAUNCH), false)
  assert.equal(canLaunch(form({ user_id: 'u1' })), false)
  assert.equal(canLaunch(form({ patient_id: '  ' })), false)
  assert.equal(canLaunch(form({ patient_id: 'P1' })), true)
  assert.equal(canLaunch(form({ accession_number: 'A1' })), true)
})

test('only an http or https address is offered as a link', () => {
  assert.equal(isOpenable('https://pacs.test/uniview/#/a?x=1'), true)
  assert.equal(isOpenable('HTTP://pacs.test/x'), true)
  const refused = ['', 'javascript:alert(1)', '//pacs.test/x', 'data:text/html,x', ' https://x']
  for (const value of refused) assert.equal(isOpenable(value), false, value)
})

test('the sealed value is read from after the first question mark, behind a # too', () => {
  const query = 'sharedSecretEncryptedUrlQuery=ab%2Bc%2F%3D%3D'
  assert.equal(sealedValue(`${BASE}?${query}`), 'ab+c/==')
  assert.equal(sealedValue(`https://pacs.test/uniview/#/apiLaunch?${query}`), 'ab+c/==')
  assert.equal(sealedValue(`${BASE}?other=1`), '')
  assert.equal(sealedValue(BASE), '')
})

test('the fallback address is this server’s unseal route for the profile', () => {
  assert.equal(
    fallbackUrl('my work', 'http://127.0.0.1:8000'),
    'http://127.0.0.1:8000/api/profiles/my%20work/vendors/sectra/unseal',
  )
})
