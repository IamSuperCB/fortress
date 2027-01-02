/** The Sectra pages in the app, against a made-up server. */
import assert from 'node:assert/strict'
import test from 'node:test'

import { fill, opened, SEALED } from '../../served.ts'

const BASE = '/api/profiles/default/vendors/sectra'
const at = (page: string) => `#/vendors/sectra${page}?profile=default`

test('Vendors are offered for a profile that has one on, and only then', async (context) => {
  const page = await opened(context, '#/core/health')
  const headings = () => page.texts('nav h2')
  await page.until(() => headings().includes('Vendors'))
  const link = page.all('nav a').find((found) => found.textContent === 'Sectra')!
  assert.equal(link.getAttribute('href'), '#/vendors/sectra?profile=default')

  window.location.hash = link.getAttribute('href')!
  await page.until(() => page.texts('main [role=status]').length === 1)
  assert.equal(page.heading(), 'Sectra of default')
  assert.match(page.texts('main [role=status]')[0]!, /Not reachable: SECTRA did not answer/)
  assert.deepEqual(page.texts('nav li li a'), [
    'SCP',
    'Archives',
    'Worklists',
    'Teaching files',
    'Find studies',
    'Philips Hue rooms',
    'Lutron Caséta rooms',
    'Launch',
    'Validate',
  ])

  // The other profile has none on: the page says so and asks Sectra of nothing.
  fill(page.all('nav select')[0]!, 'research')
  await page.until(() => page.texts('main').join().includes('research has not switched'))
  assert.equal(
    page.texts('main code')[0],
    `solitude -p research config set vendors --json '{"enabled": ["sectra"]}'`,
  )
  assert.ok(!headings().includes('Vendors'))
  assert.equal(window.location.hash, '#/vendors/sectra?profile=research')
  assert.ok(!page.sent.some((each) => each.path.includes('research/vendors/sectra')))
})

test('a launch URL is made, unsealed by this server, and dropped on a change', async (context) => {
  const page = await opened(context, at('/launch'))
  await page.until(() => page.field('Patient ID') !== null)
  assert.equal(document.title, 'Sectra Launch · iamsupercb')
  assert.ok(page.field('PACS user'), 'the owner may name one')
  assert.ok(page.button('Make launch URL')!.disabled)

  fill(page.field('Patient ID'), ' PAT-1 ')
  await page.press('Make launch URL')
  await page.until(() => page.all('main .launch-url').length === 1)
  assert.deepEqual(page.changes().at(-1), {
    method: 'POST',
    path: `${BASE}/launch`,
    query: '',
    body: {
      patient_id: 'PAT-1',
      fallback_url: `http://localhost${BASE}/unseal`,
    },
  })
  const open = page.all('main a.button')[0]!
  assert.deepEqual([open.getAttribute('href'), open.getAttribute('rel')], [SEALED, 'noreferrer'])

  // Only the sealed value goes anywhere, and to this server.
  await page.press('Unseal')
  await page.until(() => page.texts('main pre').join().includes('PAT-1'))
  const unsealed = page.sent.at(-1)!
  assert.deepEqual(
    [unsealed.path, new URLSearchParams(unsealed.query).get('sharedSecretEncryptedUrlQuery')],
    [`${BASE}/unseal`, 'ab+c='],
  )
  await page.press('Copy')
  await page.until(() => page.texts('main [role=status]').join().includes('Could not copy'))

  fill(page.field('Patient ID'), 'PAT-2')
  await page.pause()
  assert.equal(page.all('main .launch-url').length, 0)
  assert.equal(page.all('main pre').length, 0)
  // Nothing of it is kept in the browser, or put in the address.
  assert.equal(localStorage.length, 0)
  assert.ok(!JSON.stringify({ ...sessionStorage }).includes('PAT'))
  assert.equal(window.location.hash, at('/launch'))
})

test('an answer to what was asked before a change is dropped', async (context) => {
  let answer = () => {}
  const slow = new Promise<void>((resolve) => (answer = resolve))
  const page = await opened(context, at('/launch'), { slow, owner: false })
  await page.until(() => page.field('Patient ID') !== null)
  // Anyone else is only themselves, so there is nothing to name.
  assert.ok(page.field('PACS user') === null)

  fill(page.field('Patient ID'), 'PAT-1')
  await page.press('Make launch URL')
  fill(page.field('Patient ID'), 'PAT-2')
  answer()
  await page.until(() => !page.button('Make launch URL')!.disabled)
  assert.equal(page.all('main .launch-url').length, 0)
  assert.equal(page.alerts().length, 0)
})

test('a pasted launch URL is judged check by check, and dropped on a change', async (context) => {
  const page = await opened(context, at('/validate'))
  const box = () => page.field('Launch URL or sealed value')
  const checks = () => page.all('main table.list tbody tr').map((row) => row.textContent ?? '')
  const said = () => page.texts('main').join()
  await page.until(() => box() !== null)
  assert.equal(document.title, 'Sectra Validate · iamsupercb')
  assert.ok(page.button('Validate')!.disabled)

  fill(box(), `  ${SEALED}\n`)
  await page.press('Validate')
  await page.until(() => checks().length === 2)
  assert.deepEqual(page.changes().at(-1), {
    method: 'POST',
    path: `${BASE}/validate`,
    query: '',
    body: { query: SEALED },
  })
  assert.match(page.texts('main [role=status]').join(), /Valid: every check passed/)
  assert.match(page.texts('main table.key-values').join(), /PAT-1/)
  assert.doesNotMatch(said(), /DateTimeKind|out of time/)

  fill(box(), 'old')
  await page.pause()
  assert.equal(page.all('main table').length, 0)
  await page.press('Validate')
  await page.until(() => checks().length === 2)
  assert.match(page.texts('main [role=status]').join(), /Not valid/)
  assert.match(checks()[1]!, /age.*fail.*900 seconds ago/)
  assert.match(said(), /out of time, so what it holds is not shown/)
  assert.match(said(), /DateTimeKind/)
  assert.equal(page.all('main table.key-values').length, 0)

  fill(box(), 'no secret')
  await page.press('Validate')
  await page.until(() => page.alerts().join().includes('launch_shared_secret'))
  assert.equal(page.all('main table').length, 0)
  // Nothing of it is kept in the browser, or put in the address.
  assert.equal(localStorage.length, 0)
  assert.ok(!JSON.stringify({ ...sessionStorage }).includes('sharedSecret'))
  assert.equal(window.location.hash, at('/validate'))
})

test('a report on what was in the box before a change is dropped', async (context) => {
  let answer = () => {}
  const slow = new Promise<void>((resolve) => (answer = resolve))
  const page = await opened(context, at('/validate'), { slow, owner: false })
  const box = () => page.field('Launch URL or sealed value')
  await page.until(() => box() !== null)

  fill(box(), 'first')
  await page.press('Validate')
  fill(box(), 'second')
  answer()
  await page.until(() => !page.button('Validate')!.disabled)
  assert.equal(page.all('main table').length, 0)
  assert.equal(page.alerts().length, 0)
})

test('a failure for what was in the box before a change is dropped too', async (context) => {
  let answer = () => {}
  const slow = new Promise<void>((resolve) => (answer = resolve))
  const page = await opened(context, at('/validate'), { slow })
  const box = () => page.field('Launch URL or sealed value')
  await page.until(() => box() !== null)

  fill(box(), 'no secret') // which the server refuses
  await page.press('Validate')
  fill(box(), 'second')
  answer()
  await page.until(() => !page.button('Validate')!.disabled)
  assert.equal(page.alerts().length, 0)
})

test('an unsealing still on its way is dropped when the URL is made again', async (context) => {
  let answer = () => {}
  const unsealing = new Promise<void>((resolve) => (answer = resolve))
  const page = await opened(context, at('/launch'), { unsealing })
  await page.until(() => page.field('Patient ID') !== null)
  fill(page.field('Patient ID'), 'PAT-1')
  await page.press('Make launch URL')
  await page.press('Unseal')
  await page.press('Make launch URL')
  await page.until(() => page.changes().length === 2 && page.all('main .launch-url').length === 1)
  answer()
  await page.until(() => !page.button('Unseal')!.disabled)
  assert.equal(page.all('main pre').length, 0)
})
