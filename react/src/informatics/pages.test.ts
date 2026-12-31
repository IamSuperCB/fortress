/** The Informatics pages in the app, against a made-up server. */
import assert from 'node:assert/strict'
import test from 'node:test'

import { window } from '../dom.ts'
import { fakeTab, fill, opened, SEALED, session } from '../served.ts'

const BASE = '/api/profiles/default/informatics'
const at = (page: string) => `#/core/informatics${page}?profile=default`

test('Informatics is offered without any vendor, and shows the archive it searches', async (context) => {
  const page = await opened(context, '#/core/health', { on: [] })
  await page.until(() => page.texts('nav li li a').includes('Find studies'))
  const link = page.all('nav a').find((found) => found.textContent === 'Informatics')!
  assert.equal(link.getAttribute('href'), '#/core/informatics?profile=default')
  assert.ok(!page.texts('nav h2').includes('Vendors'))

  window.location.hash = link.getAttribute('href')!
  await page.until(() => page.texts('main [role=status]').length === 1)
  assert.equal(page.heading(), 'Informatics of default')
  assert.equal(document.title, 'Informatics · iamsupercb')
  assert.match(page.texts('main [role=status]')[0]!, /Reachable: ARCHIVE answered/)
  await page.until(() => page.rows().join().includes('archive.test'))
  assert.deepEqual(page.texts('main .card h3 a'), ['Worklists', 'Teaching files', 'Find studies'])

  const asked = () => page.sent.filter((each) => each.path.endsWith('/informatics/status')).length
  const before = asked()
  await page.press('Check again')
  await page.until(() => asked() === before + 1)

  // The chosen profile's, also after another is chosen.
  fill(page.all('nav select')[0]!, 'research')
  await page.until(() => page.heading() === 'Informatics of research')
  assert.equal(window.location.hash, '#/core/informatics?profile=research')
})

test('without Sectra, studies and cases are kept but not launched', async (context) => {
  const page = await opened(context, at('/worklists'), { on: [] })
  await page.press('Manage lists')
  fill(page.field('New worklist'), 'Monday')
  await page.press('Create list')
  await page.until(() => page.texts('main h3').includes('Monday'))
  await page.press('Add a study')
  fill(page.field('Accession number'), 'ACC-1')
  await page.press('Add study')
  await page.until(() => page.rows().length === 1)
  assert.ok(page.button('Remove') !== undefined)
  assert.ok(page.button('Launch') === undefined)
  assert.equal(page.all('main input[type=checkbox]').length, 0)
  const said = () => page.texts('main [role=status]').join()
  assert.match(said(), /has not switched Sectra on, so studies can’t be launched/)
  assert.equal(
    page.texts('main [role=status] code')[0],
    `solitude -p default config set vendors --json '{"enabled": ["sectra"]}'`,
  )

  window.location.hash = at('/teaching')
  await page.until(() => page.rows().length === 1 && page.heading() === 'Teaching files')
  assert.match(said(), /cases can’t be launched/)
  assert.ok(page.button('Launch') === undefined)
  await page.press('Open')
  await page.until(() => page.texts('main h3').includes('Ring lesion'))
  assert.ok(page.button('Export') !== undefined && page.button('Launch') === undefined)
  assert.ok(!page.sent.some((each) => each.path.includes('/vendors/sectra')))
})

test('a worklist is made, launched into the viewer tab and taken away', async (context) => {
  const page = await opened(context, at('/worklists'))
  const tabs: ReturnType<typeof fakeTab>[] = []
  const targets: string[] = []
  context.mock.method(window, 'open', (_url: string, target: string) => {
    targets.push(target)
    tabs.push(fakeTab())
    return tabs.at(-1)
  })
  let answer = false
  const asked: string[] = []
  context.mock.method(window, 'confirm', (question: string) => {
    asked.push(question)
    return answer
  })

  await page.press('Manage lists')
  fill(page.field('New worklist'), 'Monday')
  await page.press('Create list')
  await page.until(() => page.texts('main h3').includes('Monday'))
  await page.press('Add a study')
  fill(page.field('Accession number'), 'ACC-1')
  await page.press('Add study')
  await page.until(() => page.rows().length === 1)
  assert.deepEqual(page.changes().at(-1)?.body, { accession_number: 'ACC-1' })
  assert.equal(page.field('Accession number')!.value, '')

  // The tab is opened in the click, and reused.
  await page.press('Launch')
  assert.equal(targets.length, 1)
  await page.until(() => tabs[0]!.visited.length === 1)
  assert.deepEqual(tabs[0]!.visited, [SEALED])
  assert.equal(tabs[0]!.opener, 'the app')
  assert.equal(page.changes().at(-1)?.body.accession_number, 'ACC-1')

  // Without reuse, a new tab with its link cut.
  page.all<HTMLInputElement>('main input[type=checkbox]')[0]!.click()
  await page.press('Launch')
  await page.until(() => tabs.length === 2 && tabs[1]!.visited.length === 1)
  assert.equal(targets[1], '_blank')
  assert.ok(tabs[1]!.opener === null)
  page.all<HTMLInputElement>('main input[type=checkbox]')[0]!.click()

  const made = page.changes().length
  await page.press('Remove')
  await page.press('Delete list')
  await page.pause()
  assert.equal(page.changes().length, made, 'sent though refused')
  answer = true
  await page.press('Remove')
  await page.until(() => page.rows().length === 0)
  await page.press('Delete list')
  await page.until(() => page.texts('main option').includes('No worklists yet'))
  assert.equal(asked.length, 4)
  // The reused tab outlives the page: closed, so the next test starts with none kept.
  for (const tab of tabs) tab.close()
})

test('a tab the browser would not open leaves a link', async (context) => {
  const page = await opened(context, at('/teaching'))
  context.mock.method(window, 'open', () => null)
  await page.until(() => page.rows().length === 1)
  await page.press('Launch')
  await page.until(() => page.texts('main a').includes('Open the viewer'))
})

test('a case shows its identifiers only when asked, and exports without them', async (context) => {
  const page = await opened(context, at('/teaching'))
  const saved: string[] = []
  context.mock.method(window.HTMLAnchorElement.prototype, 'click', function (this: unknown) {
    saved.push((this as HTMLAnchorElement).download)
  })
  await page.until(() => page.rows().length === 1)
  const shown = () => page.texts('main').join()
  assert.ok(!shown().includes('PAT-1'))

  await page.press('Open')
  await page.until(() => page.texts('main h3').includes('Ring lesion'))
  assert.ok(!shown().includes('PAT-1'), 'shown before asked')
  // Someone else's file can't be changed.
  assert.ok(page.button('Edit') === undefined && page.button('Remove') === undefined)
  await page.press('Show identifiers')
  await page.until(() => shown().includes('PAT-1'))

  await page.press('Export')
  await page.until(() => page.all('main dialog[open]').length === 1)
  await page.press('Markdown', 'dialog')
  await page.until(() => page.all('main dialog').length === 0)
  assert.deepEqual(saved, ['Ring lesion.md'])
})

test('a case is added to a file of one’s own, and a refusal is said there', async (context) => {
  const page = await opened(context, at('/teaching'))
  const asked: string[] = []
  context.mock.method(window, 'confirm', (question: string) => {
    asked.push(question)
    return false
  })
  await page.press('Manage files')
  fill(page.field('New teaching file'), 'Mine')
  await page.press('Create file')
  await page.press('Add a case')
  const form = 'form[aria-label="Add case"]'
  fill(page.field('Title', form), 'Twice')
  fill(page.field('Patient ID', form), 'PAT-2')
  fill(page.field('Modality', form), 'CT')
  fill(page.field('Teaching points', form), 'Look again.')

  await page.press('Add case', form)
  await page.until(() => page.texts(`${form} [role=alert]`).length === 1)
  assert.deepEqual(page.alerts(), ['title: already there.'])
  assert.equal(page.field('Title', form)!.value, 'Twice', 'what was typed is lost')

  fill(page.field('Title', form), 'Once')
  await page.press('Add case', form)
  await page.until(() => asked.length === 1)
  assert.deepEqual(asked, ['Case added. Do you want to add another one?'])
  assert.deepEqual(page.changes().at(-1)?.body, {
    title: 'Once',
    modality: 'CT',
    teaching_points: 'Look again.',
    patient_id: 'PAT-2',
    tags: [],
  })
  await page.until(() => page.button('Add case', form) === undefined)
  assert.equal(page.alerts().length, 0)
})

test('studies are searched for, retrieved, and linked to in the archive', async (context) => {
  let answer = () => {}
  const retrieving = new Promise<void>((resolve) => (answer = resolve))
  const page = await opened(context, at('/studies'), { retrieving })
  await page.until(() => page.field('Patient ID') !== null)
  assert.equal(page.heading(), 'Find studies')
  assert.equal(document.title, 'Informatics Find studies · iamsupercb')
  assert.ok(page.button('Search')!.disabled)

  fill(page.field('Patient ID'), ' PAT-1 ')
  fill(page.field('Study date from'), '2026-01-01')
  await page.press('Search')
  await page.until(() => page.rows().length === 2)
  assert.deepEqual(page.changes().at(-1), {
    method: 'POST',
    path: `${BASE}/studies/search`,
    query: '',
    body: { patient_id: 'PAT-1', study_date: '20260101-' },
  })
  const cells = () => page.texts('main tbody tr:first-child td')
  assert.deepEqual(cells().slice(0, 7), [
    'Doe^Jane',
    'PAT-1 (SITE)',
    'ACC-1',
    '2026-01-02',
    'Chest',
    'CT, SR',
    '12',
  ])
  assert.match(page.rows()[1]!, /\(no name\)/)
  // What is searched for goes in a body and stays in memory: no address, no storage.
  assert.equal(window.location.hash, at('/studies'))
  assert.ok(!JSON.stringify({ ...sessionStorage }).includes('PAT'))

  page.button('Retrieve')!.click()
  await page.until(() => page.texts('main tbody').join().includes('Retrieving…'))
  assert.equal(page.all('main tbody button:disabled').length, 2, 'one at a time')

  // Away and back while it runs: the search, its results and what became of them are there.
  window.location.hash = at('/teaching')
  await page.until(() => page.heading() !== 'Find studies')
  answer()
  await page.pause()
  window.location.hash = at('/studies')
  await page.until(() => page.texts('main tbody').join().includes('Received 2 instances.'))
  assert.equal(page.field('Patient ID')!.value, ' PAT-1 ')
  const link = page.all('main tbody a')[0]!
  assert.equal(link.textContent?.trim(), 'Open in this profile’s archive')
  assert.equal(link.getAttribute('href'), '#/core/dicom/archives?profile=default&study=2.1')

  // A refusal is told of beside the study it was about.
  page.all<HTMLButtonElement>('main tbody button')[1]!.click()
  await page.until(() => page.alerts().length === 1)
  assert.match(page.alerts()[0]!, /listener is not running/)

  fill(page.field('Patient ID'), 'nobody')
  await page.press('Search')
  await page.until(() => page.texts('main').join().includes('No study found.'))
  assert.match(page.texts('main').join(), /more studies match than their limit/)

  fill(page.field('Patient ID'), 'gone')
  await page.press('Search')
  await page.until(() => page.alerts().join().includes('no association with ARCHIVE'))
  assert.equal(page.rows().length, 0)

  // Another's session finds nothing of it.
  session.clear()
  session.set({ access_token: 'access', refresh_token: 'refresh' })
  await page.until(() => page.field('Patient ID')?.value === '')
})

test('Echo asks the archive only when pressed, and shows that attempt’s answer', async (context) => {
  let answer = (_: Response) => {}
  const echo = () => new Promise<Response>((resolve) => (answer = resolve))
  const page = await opened(context, at('/studies'), { echo })
  await page.until(() => page.button('Echo') !== undefined)
  const asked = () => page.sent.filter((each) => each.path === `${BASE}/status`).length
  await page.pause()
  assert.equal(asked(), 0, 'nothing is sent on opening the page')

  const said = () => page.texts('main [role=status]').join()
  const sending = () => page.texts('main').join().includes('Sending a C-ECHO…')
  /** Press it, and wait until the echo is out. */
  async function press() {
    const before = asked()
    await page.press('Echo')
    await page.until(() => asked() === before + 1 && page.button('Echo')!.disabled)
    assert.ok(sending())
    // Nothing of an earlier attempt is left standing.
    assert.ok(!said().includes('achable'))
    assert.equal(page.alerts().length, 0)
  }
  const found = { reachable: true, detail: 'ARCHIVE answered the C-ECHO' }

  await press()
  answer(Response.json(found))
  await page.until(() => said().includes('Reachable: ARCHIVE answered'))
  assert.ok(!page.button('Echo')!.disabled && !sending())

  await press()
  answer(Response.json({ reachable: false, detail: 'ARCHIVE did not answer the C-ECHO' }))
  await page.until(() => said().includes('Not reachable: ARCHIVE did not answer'))
  assert.equal(page.all('main .notice.warning').length, 1)

  await press()
  answer(Response.json({ detail: 'informatics can’t be used.' }, { status: 422 }))
  await page.until(() => page.alerts().join().includes('informatics can’t be used'))
  assert.ok(!page.button('Echo')!.disabled && !sending())

  // Another profile's archive has not been asked.
  await press()
  answer(Response.json(found))
  await page.until(() => said().includes('Reachable'))
  fill(page.all('nav select')[0]!, 'research')
  await page.until(() => window.location.hash.includes('research') && !said().includes('achable'))
  assert.equal(asked(), 4)
})

test('only the server’s account is offered the search', async (context) => {
  const page = await opened(context, at('/studies'), { owner: false })
  await page.until(() => page.texts('main [role=status]').length === 1)
  assert.match(page.texts('main [role=status]')[0]!, /Only the server’s own account/)
  assert.ok(page.field('Patient ID') === null)
  assert.ok(!page.texts('nav a').includes('Find studies'))
  assert.ok(!page.sent.some((each) => each.path.includes('/studies/')))
})

const ADDING = 'form[aria-label="Add case"]'
const CHANGING = 'form[aria-label="Save case"]'

/** Whether closing or reloading the tab would be asked about. */
function asksBeforeClosing(): boolean {
  const event = new window.Event('beforeunload', { cancelable: true })
  window.dispatchEvent(event)
  return event.defaultPrevented
}

/** A teaching file of one's own, with the fields for a case in it typed into. */
async function writing(page: Awaited<ReturnType<typeof opened>>, title: string) {
  await page.press('Manage files')
  fill(page.field('New teaching file'), 'Mine')
  await page.press('Create file')
  await page.press('Add a case')
  fill(page.field('Title', ADDING), title)
  fill(page.field('Patient ID', ADDING), 'PAT-9')
}

/** Leave the page for another of Informatics, and come back. */
async function away(page: Awaited<ReturnType<typeof opened>>) {
  window.location.hash = at('/worklists')
  await page.until(() => page.heading() !== 'Teaching files')
  window.location.hash = at('/teaching')
  await page.until(() => page.field('Teaching file') !== null)
}

test('a case being written is there on the way back, and closing the tab asks', async (context) => {
  const page = await opened(context, at('/teaching'))
  await page.until(() => page.rows().length === 1)
  assert.ok(!asksBeforeClosing())
  await writing(page, 'Kept')
  assert.ok(asksBeforeClosing())

  await away(page)
  await page.until(() => page.field('Title', ADDING)?.value === 'Kept')
  assert.equal(page.field('Patient ID', ADDING)!.value, 'PAT-9')
  // Another profile has its own, and this one's waits.
  window.location.hash = '#/core/informatics/teaching?profile=research'
  await page.until(() => page.texts('main [role=status]').join().includes('research'))
  assert.equal(page.field('Title', ADDING), null)
  window.location.hash = at('/teaching')
  await page.until(() => page.field('Title', ADDING)?.value === 'Kept')
  // Its identifiers are in memory and nowhere else.
  const stored = JSON.stringify([{ ...localStorage }, { ...sessionStorage }])
  assert.ok(!stored.includes('PAT-9') && !stored.includes('Kept'))

  // Emptied, there is nothing left to lose.
  fill(page.field('Title', ADDING), '')
  fill(page.field('Patient ID', ADDING), '')
  assert.ok(!asksBeforeClosing())
})

test('signing out asks about a case being written, and drops it', async (context) => {
  const page = await opened(context, at('/teaching'))
  let answer = false
  const asked: string[] = []
  context.mock.method(window, 'confirm', (question: string) => {
    asked.push(question)
    return answer
  })
  await writing(page, 'Secret')
  await page.press('Sign out', 'header')
  await page.pause()
  assert.deepEqual(asked, ['You have an unsaved teaching case. Sign out and discard it?'])
  assert.equal(page.field('Title', ADDING)!.value, 'Secret')

  answer = true
  await page.press('Sign out', 'header')
  await page.until(() => page.host.querySelector('.login') !== null)
  assert.ok(!asksBeforeClosing())
})

test('what was typed into a case is dropped by Cancel only when agreed', async (context) => {
  const page = await opened(context, at('/teaching'))
  let answer = false
  const asked: string[] = []
  context.mock.method(window, 'confirm', (question: string) => {
    asked.push(question)
    return answer
  })
  await writing(page, 'First')
  await page.press('Add case', ADDING)
  await page.until(() => page.rows().some((row) => row.includes('First')))
  await page.until(() => asked.length === 1)
  const open = async () => {
    const row = () => page.all('main tbody tr').find((each) => each.textContent?.includes('First'))
    await page.until(() => row() !== undefined)
    row()!.querySelector('button')!.click()
  }
  await open()
  await page.press('Edit')
  // Untouched, it closes at once.
  await page.press('Cancel', CHANGING)
  await page.press('Edit')
  assert.equal(asked.length, 1)

  fill(page.field('Title', CHANGING), 'Changed')
  await page.press('Cancel', CHANGING)
  assert.equal(asked.at(-1), 'Discard what you have typed into this case?')
  assert.equal(page.field('Title', CHANGING)!.value, 'Changed')

  // Left, it is marked in the list, and opening it goes back to the typing.
  await away(page)
  await page.until(() => page.rows().some((row) => row.includes('Firstunsaved')))
  await open()
  await page.until(() => page.field('Title', CHANGING)?.value === 'Changed')
  answer = true
  await page.press('Cancel', CHANGING)
  await page.press('Edit')
  assert.equal(page.field('Title', CHANGING)!.value, 'First')
  assert.ok(!asksBeforeClosing())
})

test('a case is locked while it is saved, also for who left and came back', async (context) => {
  let answer = () => {}
  const saving = new Promise<void>((resolve) => (answer = resolve))
  const page = await opened(context, at('/teaching'), { saving })
  await writing(page, 'Once')
  await page.press('Add case', ADDING)
  const locked = () => {
    const title = page.field('Title', ADDING) as HTMLInputElement
    const modality = page.field('Modality', ADDING) as unknown as HTMLSelectElement
    const notes = page.field('Teaching points', ADDING) as unknown as HTMLTextAreaElement
    return title.readOnly && modality.disabled && notes.readOnly
  }
  await page.until(locked)

  await away(page)
  await page.until(() => page.field('Title', ADDING)?.value === 'Once')
  assert.ok(locked(), 'could be added twice')
  assert.equal(page.button('Add case', ADDING)!.disabled, true)

  answer()
  await page.until(() => page.field('Title', ADDING)?.value === '')
  assert.ok(!locked() && !asksBeforeClosing())
  assert.equal(page.changes().filter((each) => each.path.endsWith('/cases')).length, 1)
})
