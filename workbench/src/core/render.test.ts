import assert from 'node:assert/strict'
import test from 'node:test'

import { parseMessage } from './messages.ts'
import type { Overview } from './overview.ts'
import { escape, render, type AppView, type ServerView, type View } from './render.ts'

const overview: Overview = {
  app: 'solitude',
  server: { host: '127.0.0.1', port: 8000, tls_certfile: '', error: null },
  dicom_scp: {
    enabled: true,
    host: '0.0.0.0',
    port: 11112,
    tls: false,
    ae_titles: [{ ae_title: '<AE>', profile: 'default' }],
    error: null,
  },
  core: { config_dir: '/c', ephemeral_dir: '/e', documents: [] },
  profiles: [
    {
      name: '"><img src=x>',
      config_dir: '/c/p',
      ephemeral_dir: '/e/p',
      documents: [{ name: "a'b<script>", file: '/c/p/a.json' }],
    },
  ],
}

const app = (server: Partial<ServerView>, more: Partial<AppView> = {}): AppView => ({
  app: 'solitude',
  overview,
  problem: '',
  listening: true,
  server: {
    state: 'stopped',
    url: 'http://127.0.0.1:8000/',
    docs: true,
    ours: false,
    why: '',
    hasLog: false,
    ...server,
  },
  ...more,
})

const view = (apps: AppView[], more: Partial<View> = {}): View => ({
  branch: 'funday',
  apps,
  projects: [
    {
      project: 'python',
      version: '1.2.3',
      checks: [{ id: 'python.test', label: 'Tests', status: 'passed' }],
      dev: [],
    },
  ],
  checkingAll: false,
  setup: {},
  theme: [],
  ...more,
})

/** The button that sends a message, as written in the page. */
function button(html: string, message: object): string {
  const sent = `data-send="${escape(JSON.stringify(message))}"`
  const found = html.split('<button').find((each) => each.includes(sent))
  assert.ok(found, `no button sends ${JSON.stringify(message)}`)
  return found.slice(0, found.indexOf('>'))
}

const act = (action: string) => ({ type: 'server', app: 'solitude', action })
const enabled = (html: string, message: object) => !/ disabled$/.test(button(html, message))

test('what comes from outside is shown as text', () => {
  const html = render(view([app({}, { problem: '<b>no</b>' })], { branch: '<i>x</i>' }))
  assert.doesNotMatch(html, /<img|<script|<b>no|<i>x|<AE>/)
  assert.match(html, /&lt;b&gt;no&lt;\/b&gt;/)
})

test('a stopped server can be started and nothing else', () => {
  const html = render(view([app({})]))
  assert.ok(enabled(html, act('start')))
  for (const each of ['stop', 'restart', 'log', 'web', 'docs']) {
    assert.ok(!enabled(html, act(each)), each)
  }
})

test('a server started here can be stopped, one started elsewhere cannot', () => {
  const here = render(view([app({ state: 'running', ours: true, hasLog: true })]))
  for (const each of ['stop', 'restart', 'log', 'web', 'docs']) {
    assert.ok(enabled(here, act(each)), each)
  }
  assert.ok(!enabled(here, act('start')))
  assert.match(here, /started here/)

  const elsewhere = render(view([app({ state: 'running' })]))
  assert.ok(!enabled(elsewhere, act('stop')))
  assert.ok(enabled(elsewhere, act('web')))
  assert.match(elsewhere, /started elsewhere/)
})

test('API docs is off for a server that serves none, and says why', () => {
  const html = render(view([app({ state: 'running', docs: false })]))
  assert.ok(!enabled(html, act('docs')))
  assert.ok(enabled(html, act('web')))
  assert.match(html, /API docs are off: the server is not on loopback/)

  for (const server of [{ state: 'running' } as const, { docs: false }]) {
    assert.doesNotMatch(render(view([app(server)])), /API docs are off/)
  }
})

test('without an address there is nothing to start', () => {
  const html = render(view([app({ url: '' }, { overview: null, problem: 'not installed' })]))
  assert.ok(!enabled(html, act('start')))
  assert.match(html, /not installed/)
})

test('every button sends a message the extension accepts', () => {
  const html = render(view([app({ state: 'running', ours: true })]))
  const sent = [...html.matchAll(/data-send="([^"]*)"/g)].map((each) =>
    (each[1] as string)
      .replaceAll('&quot;', '"')
      .replaceAll('&#39;', "'")
      .replaceAll('&lt;', '<')
      .replaceAll('&gt;', '>')
      .replaceAll('&amp;', '&'),
  )
  assert.ok(sent.length > 10)
  for (const each of sent) assert.ok(parseMessage(JSON.parse(each)), each)
})
