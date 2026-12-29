import assert from 'node:assert/strict'
import test from 'node:test'

import { createViewer, isBlank, showInTab, VIEWER_NAME, type ViewerTab } from './viewer.ts'

// A window as a browser would show it to us: another site's address cannot be read. A navigation
// takes effect at once, or (`slow`) only when `commit` is called.
function fakeTab({ slow = false } = {}) {
  let address = 'about:blank'
  let pending: string | null = null
  const tab = {
    closed: false,
    opener: 'the app' as unknown,
    focused: 0,
    visited: [] as string[],
    location: {
      get href(): string {
        if (address !== 'about:blank') throw new Error('cross-origin')
        return address
      },
      replace(url: string) {
        tab.visited.push(url)
        pending = url
        if (!slow) tab.commit()
      },
    },
    commit() {
      if (pending !== null) address = pending
      pending = null
    },
    focus() {
      tab.focused += 1
    },
    close() {
      tab.closed = true
    },
  }
  return tab
}

function opener(tabs: (ViewerTab | null)[]) {
  const calls: string[] = []
  const open = (url: string, target: string) => {
    calls.push(`${url}|${target}`)
    return tabs.shift() ?? null
  }
  return { calls, take: createViewer(open) }
}

test('reusing, every launch gets the one named tab, which stays linked', () => {
  const tab = fakeTab()
  const { calls, take } = opener([tab])
  assert.equal(take(true), tab)
  assert.equal(take(true), tab)
  assert.deepEqual(calls, [`|${VIEWER_NAME}`])
  assert.equal(tab.opener, 'the app')
})

test('a reused tab that was closed is opened again', () => {
  const [first, second] = [fakeTab(), fakeTab()]
  const { calls, take } = opener([first, second])
  take(true)
  first.close()
  assert.equal(take(true), second)
  assert.equal(calls.length, 2)
})

test('without reuse each launch is a new tab with its link cut', () => {
  const [first, second] = [fakeTab(), fakeTab()]
  const { calls, take } = opener([first, second])
  assert.equal(take(false), first)
  assert.equal(take(false), second)
  assert.deepEqual(calls, ['|_blank', '|_blank'])
  assert.equal(first.opener, null)
  assert.equal(second.opener, null)
})

test('a blocked popup is null, and the next launch tries again', () => {
  const tab = fakeTab()
  const { take } = opener([null, tab])
  assert.equal(take(true), null)
  assert.equal(take(true), tab)
})

test('a blank tab is sent straight to the address and brought forward', async () => {
  const tab = fakeTab()
  await showInTab(tab, 'https://pacs.test/#/a')
  assert.deepEqual(tab.visited, ['https://pacs.test/#/a'])
  assert.equal(tab.focused, 1)
  assert.equal(isBlank(tab), false)
})

test('a tab showing a study is emptied first, so the next one is a fresh load', async () => {
  const tab = fakeTab({ slow: true })
  tab.location.replace('https://pacs.test/#/a')
  tab.commit()
  let waits = 0
  await showInTab(tab, 'https://pacs.test/#/b', async () => {
    waits += 1
    tab.commit() // the tab becomes blank only after a moment
  })
  assert.deepEqual(tab.visited.slice(1), ['about:blank', 'https://pacs.test/#/b'])
  assert.equal(waits, 1)
})

test('a tab that never empties is sent to the address all the same', async () => {
  const tab = fakeTab({ slow: true })
  tab.location.replace('https://pacs.test/#/a')
  tab.commit()
  let waits = 0
  await showInTab(tab, 'https://pacs.test/#/b', async () => {
    waits += 1
  })
  assert.equal(tab.visited.at(-1), 'https://pacs.test/#/b')
  assert.equal(waits, 60)
})
