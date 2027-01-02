/** The four pages that show what a connection to another system is set to, and whether that system
 * answers. */
import assert from 'node:assert/strict'
import test from 'node:test'

import { opened } from './served.ts'

const PAGES = [
  {
    name: 'Informatics',
    hash: '#/core/informatics',
    part: '/informatics',
    set: 'Set on the command line, in this profile’s informatics document.',
    shown: 'Its documents show it.',
    asking: 'Sending a C-ECHO…',
  },
  {
    name: 'Sectra',
    hash: '#/vendors/sectra',
    part: '/vendors/sectra',
    set: 'Set on the command line, in this profile’s vendor_sectra document.',
    shown: 'Its documents show it, with the secret hidden.',
    asking: 'Sending a C-ECHO…',
  },
  {
    name: 'Philips Hue',
    hash: '#/vendors/philips',
    part: '/vendors/philips/hue',
    set: 'Paired and set on the command line, in this profile’s vendor_philips_hue document.',
    shown: 'Its documents show it, with the key hidden.',
    asking: 'Asking the bridge…',
  },
  {
    name: 'Lutron Caséta',
    hash: '#/vendors/lutron',
    part: '/vendors/lutron/caseta',
    set: 'Paired and set on the command line, in this profile’s vendor_lutron_caseta document.',
    shown: 'Its documents show it, with the key hidden.',
    asking: 'Asking the hub…',
  },
]
const ON = { on: ['default'], hue: ['default'], caseta: ['default'] }
const DOCUMENTS = '#/profile/config?profile=default'

/** A check that is answered when the test says so, and each time it is asked. */
function held() {
  const waiting: ((reachable: boolean) => void)[] = []
  const echo = () =>
    new Promise<Response>((resolve) =>
      waiting.push((reachable) => resolve(Response.json({ reachable, detail: 'it was asked' }))),
    )
  return { echo, waiting }
}

for (const { name, hash, part, set, shown, asking } of PAGES) {
  test(`${name}: what it is set to, whether it answers, and checking again`, async (context) => {
    const check = held()
    const page = await opened(context, `${hash}?profile=default`, { ...ON, echo: check.echo })
    const muted = () => page.texts('main p.muted')
    const status = () => page.texts('main [role=status]')
    const asked = (what: string) =>
      page.sent.filter((each) => each.path.endsWith(`${part}/${what}`)).length

    await page.until(() => muted().includes(asking) && page.rows().length > 0)
    assert.ok(muted().includes(`${set} ${shown}`), muted().join(' | '))
    assert.equal(page.all(`main p.muted a[href="${DOCUMENTS}"]`).length, 1)
    assert.equal(status().length, 0)
    assert.deepEqual([asked('status'), asked('settings')], [1, 1])

    check.waiting[0]!(false)
    await page.until(() => status().length === 1)
    assert.equal(status()[0], 'Not reachable: it was asked')
    assert.ok(!muted().includes(asking))

    // Both are fetched again, and the check is shown to be under way.
    await page.press('Check again')
    await page.until(() => muted().includes(asking) && check.waiting.length === 2)
    assert.equal(status().length, 0)
    await page.until(() => asked('settings') === 2 && page.rows().length > 0)
    check.waiting[1]!(true)
    await page.until(() => status().join() === 'Reachable: it was asked')
    assert.equal(asked('status'), 2)
  })

  test(`${name}: anyone else is not pointed at the profile's documents`, async (context) => {
    const page = await opened(context, `${hash}?profile=default`, { ...ON, owner: false })
    const muted = () => page.texts('main p.muted')
    await page.until(() => page.texts('main [role=status]').length === 1)
    assert.ok(muted().includes(set), muted().join(' | '))
    assert.equal(page.all(`main a[href="${DOCUMENTS}"]`).length, 0)
  })
}
