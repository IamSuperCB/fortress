/** The listener's page in the app, against a made-up server that keeps what it is told. */
import assert from 'node:assert/strict'
import test, { type TestContext } from 'node:test'

import { window } from '../../dom.ts'
import { fill, opened } from '../../served.ts'
import type { AeTitle, ScpSettings, ScpStatus } from './state.ts'

const BASE = '/api/core/dicom/scp'

/** The listener's settings and AE titles, and the routes that read and change them. */
function made() {
  const settings: ScpSettings = {
    enabled: true,
    host: '127.0.0.1',
    port: 11112,
    timeout: 30,
    max_pdu_length: 16382,
    maximum_associations: 10,
    transfer_syntaxes: [],
    repo_type: 'hierarchical',
    tls_require_client_cert: true,
    min_free_mb: 1024,
    tls_certfile_set: true,
    tls_keyfile_set: false,
    tls_cafile_set: false,
  }
  const titles: AeTitle[] = [
    {
      ae_title: 'APP',
      profile: 'default',
      allowed_callers: [
        { ae_title: 'CT', host: '' },
        { ae_title: 'CT', host: '10.0.0.1' },
        { ae_title: 'MR', host: '10.0.0.2' },
      ],
      allow_any_caller: false,
      move_destinations: [
        { ae_title: 'PACS', host: 'pacs.test', port: 104, tls: true, transfer_syntaxes: [] },
      ],
      transfer_syntaxes: [],
      repo_type: null,
    },
  ]
  const status = (): ScpStatus => ({
    state: settings.enabled ? 'running' : 'disabled',
    enabled: settings.enabled,
    detail: null,
    host: settings.host,
    port: settings.port,
    tls: false,
    started_at: null,
    active_associations: 2,
    outdated_associations: 1,
    ae_titles: titles.map(({ ae_title, profile }) => ({
      ae_title,
      profile,
      problem: profile === 'gone' ? 'there is no profile gone' : null,
    })),
  })
  /** How many times the settings have been answered. */
  let reads = 0
  /** What the next change is refused with. */
  let refusal: string | null = null

  function scp(method: string, part: string, body: any, query: string): Response {
    const [, , name = '', rest = ''] = part.split('/')
    const title = titles.find((each) => each.ae_title === name)
    if (method === 'GET') {
      if (part === '') return Response.json(status())
      if (part === '/settings') {
        reads += 1
        return Response.json(settings)
      }
      if (part === '/ae-titles') return Response.json({ ae_titles: titles })
    }
    if (refusal) {
      const detail = refusal
      refusal = null
      return Response.json({ detail }, { status: 422 })
    }
    if (method === 'PATCH' && part === '/settings') {
      Object.assign(settings, body)
      return Response.json({ settings, restarts_listener: 'host' in body || 'port' in body })
    }
    if (method === 'POST' && part === '/ae-titles') {
      const added = { ...titles[0]!, ...body, allowed_callers: [], move_destinations: [] }
      titles.push(added)
      return Response.json(added, { status: 201 })
    }
    if (!title) return Response.json({ detail: `no ${method} ${part}` }, { status: 404 })
    if (method === 'PUT' && rest === '') title.profile = body.profile
    else if (method === 'PUT' && rest === 'allow-any-caller') title.allow_any_caller = body.allow
    else if (method === 'DELETE' && rest === '') titles.splice(titles.indexOf(title), 1)
    else if (method === 'POST' && rest === 'callers') title.allowed_callers.push(body)
    else if (method === 'POST' && rest === 'destinations') title.move_destinations.push(body)
    else if (method === 'DELETE' && rest === 'callers') {
      const gone = new URLSearchParams(query)
      title.allowed_callers = title.allowed_callers.filter(
        (each) =>
          each.ae_title !== gone.get('caller') ||
          (gone.get('host') !== null && gone.get('host') !== '' && each.host !== gone.get('host')),
      )
    } else if (method === 'DELETE' && rest === 'destinations') {
      const gone = new URLSearchParams(query).get('destination')
      title.move_destinations = title.move_destinations.filter((each) => each.ae_title !== gone)
    } else return Response.json({ detail: `no ${method} ${part}` }, { status: 404 })
    return method === 'DELETE' ? new Response(null, { status: 204 }) : Response.json(title)
  }

  return {
    settings,
    titles,
    scp,
    reads: () => reads,
    refuse: (detail: string) => {
      refusal = detail
    },
  }
}

/** The page, once all of it is here, and what is done on it. */
async function listening(context: TestContext) {
  const server = made()
  const page = await opened(context, '#/core/dicom/scp', { scp: server.scp })
  await page.until(() => page.texts('main h4').includes('APP'))
  const changes = () => page.changes().map(({ method, path, body }) => [method, path, body])
  const input = (label: string) => page.all<HTMLInputElement>(`main input[aria-label="${label}"]`)[0]!
  return {
    ...page,
    server,
    changes,
    input,
    /** The checkbox beside these words. */
    box: (words: string) =>
      page
        .all('main label.check')
        .find((label) => label.textContent!.trim() === words)!
        .querySelector('input')!,
    /** Press Remove in the row that starts with this. */
    remove(row: string) {
      const found = page.all('main ul.rows li').find((each) => each.textContent!.startsWith(row))
      found!.querySelector('button')!.click()
    },
    callers: () => page.texts('main ul.rows li').map((row) => row.replace(/Remove$/, '')),
    said: () => page.texts('main form.settings [role=status]'),
  }
}

test('the listener is shown with what is wrong, and turned off and on', async (context) => {
  const page = await listening(context)
  const shown = () => page.texts('main .card')[0]!
  assert.match(shown(), /Listening on 127\.0\.0\.1:11112/)
  assert.match(shown(), /Open associations: 2 \(1 on terms a new one would not get\)/)
  await page.press('Turn off')
  await page.until(() => page.button('Turn on') !== undefined)
  assert.match(shown(), /Off/)
  assert.doesNotMatch(shown(), /Open associations/)
  await page.press('Turn on')
  await page.until(() => page.button('Turn off') !== undefined)
  assert.deepEqual(page.changes(), [
    ['PATCH', `${BASE}/settings`, { enabled: false }],
    ['PATCH', `${BASE}/settings`, { enabled: true }],
  ])

  fill(page.field('Serves the archive of'), 'research')
  await page.until(() => page.field('Serves the archive of')!.value === 'research')
  page.server.titles[0]!.profile = 'gone'
  await page.press('Turn off')
  await page.until(() => page.texts('main .notice.warning').length === 1)
  assert.deepEqual(page.texts('main .notice.warning'), ['APP: there is no profile gone'])
})

test('only what is changed of the settings is saved', async (context) => {
  const page = await listening(context)
  assert.equal(page.field('Port')!.value, '11112')
  assert.match(page.texts('main form.settings p')[0]!, /Certificate set, Key not set/)
  await page.press('Save settings')
  await page.until(() => page.said().join() === 'Nothing is changed.')
  fill(page.field('Port'), '104.5')
  await page.press('Save settings')
  await page.until(() => page.said().join() === 'port is a whole number')
  assert.deepEqual(page.changes(), [])

  fill(page.field('Port'), '104')
  await page.press('Save settings')
  await page.until(() => page.said().join().startsWith('Saved. A running listener opens its port'))
  // What is typed before the saved settings are read back is replaced by them.
  await page.until(() => page.server.reads() === 2)
  await page.pause()
  fill(page.field('Timeout in seconds'), '60')
  assert.deepEqual(page.said(), [])
  await page.press('Save settings')
  await page.until(() => page.said().join() === 'Saved. It applies to the next association.')
  await page.until(() => page.server.reads() === 3)
  await page.pause()
  assert.deepEqual(page.changes(), [
    ['PATCH', `${BASE}/settings`, { port: 104 }],
    ['PATCH', `${BASE}/settings`, { timeout: 60 }],
  ])

  page.server.refuse('port: out of range')
  fill(page.field('Port'), '70000')
  await page.press('Save settings')
  await page.until(() => page.alerts().join() === 'port: out of range')
  assert.equal(page.field('Port')!.value, '70000')
})

test('what is typed stays until the settings change on the server', async (context) => {
  const page = await listening(context)
  const asked = () => page.sent.filter((each) => each.path === `${BASE}/settings`).length
  fill(page.field('Port'), '999')
  // Reads everything again, and the settings the form edits are as they were.
  const before = asked()
  await page.press('Turn off')
  await page.until(() => asked() > before + 1 && page.button('Turn on') !== undefined)
  await page.pause()
  assert.equal(page.field('Port')!.value, '999')

  page.server.settings.timeout = 45 // as the command line would
  await page.press('Turn on')
  await page.until(() => page.field('Timeout in seconds')!.value === '45')
  assert.equal(page.field('Port')!.value, '11112')
})

test('an AE title is added for a profile, and removed once agreed to', async (context) => {
  const page = await listening(context)
  const name = () => page.input('New AE title')
  fill(name(), ' NEW ')
  fill(page.all('main select[aria-label="Profile it serves"]')[0]!, 'research')
  page.server.refuse('that AE title is taken')
  await page.press('Add AE title')
  await page.until(() => page.alerts().join() === 'that AE title is taken')
  assert.equal(name().value, ' NEW ')
  await page.press('Add AE title')
  await page.until(() => page.texts('main h4').includes('NEW') && name().value === '')
  const added = ['POST', `${BASE}/ae-titles`, { ae_title: 'NEW', profile: 'research' }]
  assert.deepEqual(page.changes(), [added, added])

  const asked: string[] = []
  let agree = false
  context.mock.method(window, 'confirm', (question: string) => {
    asked.push(question)
    return agree
  })
  await page.press('Remove AE title')
  assert.equal(page.changes().length, 2)
  agree = true
  await page.press('Remove AE title')
  await page.until(() => !page.texts('main h4').includes('APP'))
  assert.deepEqual(asked, Array(2).fill('Stop serving APP? Its archive stays.'))
  assert.deepEqual(page.changes().at(-1), ['DELETE', `${BASE}/ae-titles/APP`, undefined])
})

test('callers are allowed and taken off, and a wide removal is asked about', async (context) => {
  const page = await listening(context)
  const asked: string[] = []
  let agree = false
  context.mock.method(window, 'confirm', (question: string) => {
    asked.push(question)
    return agree
  })
  const removals = () => page.sent.filter((each) => each.method === 'DELETE').map((each) => each.query)

  page.remove('CT from any host')
  assert.deepEqual(asked, ['This also removes CT with each of its 1 hosts.'])
  assert.deepEqual(removals(), [])
  // One host of one caller takes nothing else with it, so nothing is asked.
  page.remove('CT from 10.0.0.1')
  await page.until(() => !page.callers().includes('CT from 10.0.0.1'))
  assert.equal(asked.length, 1)
  assert.deepEqual(removals(), ['caller=CT&host=10.0.0.1'])

  fill(page.input('Caller’s AE title'), ' US ')
  await page.press('Allow caller')
  await page.until(() => page.callers().includes('US from any host'))
  assert.deepEqual(page.changes().at(-1), [
    'POST',
    `${BASE}/ae-titles/APP/callers`,
    { ae_title: 'US', host: '' },
  ])
  assert.equal(page.input('Caller’s AE title').value, '')

  agree = true
  page.remove('MR from 10.0.0.2')
  await page.until(() => !page.callers().includes('MR from 10.0.0.2'))

  page.box('Anyone who can reach the port may call').click()
  await page.until(() => page.button('Allow caller') === undefined)
  assert.equal(page.box('Anyone who can reach the port may call').checked, true)
  assert.deepEqual(page.changes().at(-1), [
    'PUT',
    `${BASE}/ae-titles/APP/allow-any-caller`,
    { allow: true },
  ])
})

test('where C-MOVE may send is added and taken off', async (context) => {
  const page = await listening(context)
  fill(page.input('AE title'), 'VIEWER')
  fill(page.input('Host'), 'viewer.test')
  fill(page.input('Port'), '4242')
  page.box('TLS').click()
  await page.press('Add destination')
  await page.until(() => page.callers().includes('VIEWER viewer.test:4242 with TLS'))
  assert.deepEqual(page.changes(), [
    [
      'POST',
      `${BASE}/ae-titles/APP/destinations`,
      { ae_title: 'VIEWER', host: 'viewer.test', port: 4242, tls: true },
    ],
  ])
  await page.until(() => page.input('AE title').value === '')
  assert.equal(page.box('TLS').checked, false)

  page.remove('PACS')
  await page.until(() => !page.callers().some((row) => row.startsWith('PACS')))
  assert.equal(page.sent.find((each) => each.method === 'DELETE')!.query, 'destination=PACS')
})

test('someone who may not see the listener is told so once', async (context) => {
  const refused = () =>
    Response.json({ detail: 'Only the server’s own account can see this.' }, { status: 403 })
  const page = await opened(context, '#/core/dicom/scp', { scp: refused })
  await page.until(() => page.alerts().length > 0)
  await page.pause()
  assert.deepEqual(page.alerts(), ['Only the server’s own account can see this. Try again'])
  assert.deepEqual(page.texts('main h3'), [])
})
