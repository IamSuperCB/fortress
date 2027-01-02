/** The sidebar's content as HTML. Every value that is shown goes through `escape`. */
import { SETUP, type Project } from './actions.ts'
import { icon, type IconName } from './icons.ts'
import type { Message } from './messages.ts'
import { APPS, type App, type Folders, type Overview } from './overview.ts'
import { describeChange, type ThemeChange } from './theme.ts'

export type Status = 'idle' | 'running' | 'passed' | 'failed'

export interface ServerView {
  state: 'stopped' | 'starting' | 'running' | 'stopping' | 'other'
  url: string
  /** It serves `/docs`, which it does only when it listens on loopback. */
  docs: boolean
  /** Started by this window, and so stopped by it. */
  ours: boolean
  /** Why it is `other`. */
  why: string
  hasLog: boolean
}

export interface AppView {
  app: App
  overview: Overview | null
  /** Why there is no overview, or what the last thing asked of the app came to. */
  problem: string
  server: ServerView
  /** Whether the DICOM port answers, `null` when not asked. */
  listening: boolean | null
}

export interface ProjectView {
  project: Project
  version: string
  checks: { id: string; label: string; status: Status }[]
  dev: { id: string; label: string; running: boolean; hasLog: boolean }[]
}

export interface View {
  branch: string
  apps: AppView[]
  projects: ProjectView[]
  /** A run of all the checks is under way. */
  checkingAll: boolean
  setup: Partial<Record<keyof typeof SETUP, Status>>
  theme: ThemeChange[]
}

const ENTITIES: Record<string, string> = {
  '&': '&amp;',
  '<': '&lt;',
  '>': '&gt;',
  '"': '&quot;',
  "'": '&#39;',
}

export function escape(value: unknown): string {
  return String(value).replace(/[&<>"']/g, (each) => ENTITIES[each] as string)
}

interface ButtonOptions {
  icon?: IconName
  disabled?: boolean
  /** Show the icon alone; the label is still read out. */
  bare?: boolean
  quiet?: boolean
}

function button(message: Message, label: string, options: ButtonOptions = {}): string {
  const { icon: name, disabled = false, bare = false, quiet = false } = options
  const kind = [bare && 'bare', quiet && 'quiet'].filter(Boolean).join(' ')
  return (
    `<button class="${kind}" data-send="${escape(JSON.stringify(message))}"` +
    ` title="${escape(label)}" aria-label="${escape(label)}"${disabled ? ' disabled' : ''}>` +
    `${name ? icon(name) : ''}${bare ? '' : `<span>${escape(label)}</span>`}</button>`
  )
}

const STATES: Record<ServerView['state'], string> = {
  stopped: 'Stopped',
  starting: 'Starting…',
  running: 'Running',
  stopping: 'Stopping…',
  other: 'The port is taken',
}

function serverSection({ app, server }: AppView): string {
  const { state, url, docs, ours, why, hasLog } = server
  const running = state === 'running'
  const said = [
    STATES[state],
    running ? `at ${url}, started ${ours ? 'here' : 'elsewhere'}` : '',
    state === 'other' ? `: ${why}` : '',
  ]
    .filter(Boolean)
    .join(' ')
    .replace(' :', ':')
  const act = (action: 'start' | 'stop' | 'restart' | 'log' | 'web' | 'docs') =>
    ({ type: 'server', app, action }) as const
  return (
    `<h2>Web server</h2>` +
    `<p class="status"><span class="dot ${state}"></span>${escape(said)}</p>` +
    `<div class="actions">` +
    button(act('start'), 'Start', { icon: 'play', disabled: state !== 'stopped' || !url }) +
    button(act('stop'), 'Stop', { icon: 'debug-stop', disabled: !ours || state === 'stopping' }) +
    button(act('restart'), 'Restart', { icon: 'debug-restart', disabled: !ours || !running }) +
    `</div><div class="actions">` +
    button(act('web'), 'Open', { icon: 'globe', disabled: !running, quiet: true }) +
    button(act('docs'), 'API docs', { icon: 'book', disabled: !running || !docs, quiet: true }) +
    button(act('log'), 'Log', { icon: 'output', disabled: !hasLog, quiet: true }) +
    `</div>` +
    (running && !docs ? '<p class="muted">API docs are off: the server is not on loopback.</p>' : '')
  )
}

function listenerSection({ overview, listening }: AppView): string {
  const scp = overview?.dicom_scp
  if (!scp) return ''
  let said: string
  let dot = 'stopped'
  if (scp.error !== null) {
    said = scp.error
    dot = 'other'
  } else if (!scp.enabled) {
    said = 'Off'
  } else {
    const answer = listening === null ? '' : listening ? ': the port answers' : ': nothing answers'
    said = `On at ${scp.host}:${scp.port}${scp.tls ? ' with TLS' : ''}${answer}`
    dot = listening ? 'running' : 'other'
  }
  const titles =
    scp.error === null && scp.ae_titles.length
      ? `<p class="muted">AE titles: ${scp.ae_titles
          .map((each) => `${escape(each.ae_title)} (${escape(each.profile)})`)
          .join(', ')}</p>`
      : ''
  return (
    `<h2>DICOM listener</h2>` +
    `<p class="status"><span class="dot ${dot}"></span>${escape(said)}</p>${titles}`
  )
}

function scope(app: App, profile: string | null, folders: Folders): string {
  const folder = (kind: 'config' | 'ephemeral', label: string) =>
    button({ type: 'folder', app, profile, kind }, label, { icon: 'folder', quiet: true })
  const documents = folders.documents
    .map(
      ({ name }) =>
        `<li>${button({ type: 'document', app, profile, name }, name, { icon: 'file', quiet: true })}</li>`,
    )
    .join('')
  return (
    `<h3>${profile === null ? 'Core' : `Profile ${escape(profile)}`}</h3>` +
    `<div class="actions">${folder('config', 'Config folder')}` +
    `${folder('ephemeral', 'Data folder')}</div>` +
    (documents ? `<ul class="documents">${documents}</ul>` : '<p class="muted">No documents.</p>')
  )
}

function appPage(view: AppView): string {
  const { app, overview, problem } = view
  return (
    (problem ? `<p class="problem">${escape(problem)}</p>` : '') +
    serverSection(view) +
    listenerSection(view) +
    (overview
      ? `<h2>Config and folders</h2>` +
        scope(app, null, overview.core) +
        overview.profiles.map((each) => scope(app, each.name, each)).join('')
      : problem
        ? ''
        : '<p class="muted">Reading the app…</p>') +
    `<div class="actions">${button({ type: 'refresh' }, 'Refresh', { icon: 'refresh', quiet: true })}</div>`
  )
}

const MARKS: Record<Status, [IconName | null, string]> = {
  idle: [null, 'not run'],
  running: ['loading', 'running'],
  passed: ['pass', 'passed'],
  failed: ['error', 'failed'],
}

function mark(status: Status): string {
  const [name, said] = MARKS[status]
  return `<span class="mark ${status}" title="${said}" aria-label="${said}">${name ? icon(name) : ''}</span>`
}

function devPage({ branch, projects, checkingAll, setup }: View): string {
  const sections = projects.map(({ project, version, checks, dev }) => {
    const rows = checks.map(
      ({ id, label, status }) =>
        `<li>${mark(status)}<span class="name">${escape(label)}</span>` +
        button({ type: 'check', id }, `Run ${label.toLowerCase()} of ${project}`, {
          icon: 'play',
          bare: true,
          quiet: true,
          disabled: status === 'running' || checkingAll,
        }) +
        `</li>`,
    )
    const servers = dev.map(
      ({ id, label, running, hasLog }) =>
        `<li><span class="mark"><span class="dot ${running ? 'running' : 'stopped'}"></span></span>` +
        `<span class="name">${escape(label)}</span>` +
        button(
          { type: 'dev', id, action: running ? 'stop' : 'start' },
          `${running ? 'Stop' : 'Start'} ${label.toLowerCase()}`,
          { icon: running ? 'debug-stop' : 'play', bare: true, quiet: true },
        ) +
        button({ type: 'dev', id, action: 'log' }, `Log of ${label.toLowerCase()}`, {
          icon: 'output',
          bare: true,
          quiet: true,
          disabled: !hasLog,
        }) +
        `</li>`,
    )
    return (
      `<h2>${project} <span class="muted">${escape(version)}</span></h2>` +
      `<ul class="rows">${rows.join('')}${servers.join('')}</ul>` +
      `<div class="actions">` +
      button({ type: 'terminal', project }, `Terminal in ${project}`, {
        icon: 'terminal',
        quiet: true,
      }) +
      `</div>`
    )
  })
  const steps = (Object.keys(SETUP) as (keyof typeof SETUP)[]).map((id) => {
    const label = id === 'check' ? SETUP[id].label : `${SETUP[id].label}…`
    const text = id === 'package' ? 'Package and install the extension…' : label
    const status = setup[id] ?? 'idle'
    return (
      `<li>${mark(status)}` +
      button({ type: 'setup', id }, text, { quiet: true, disabled: status === 'running' }) +
      `</li>`
    )
  })
  return (
    (branch ? `<p>${icon('git-branch')} <strong>${escape(branch)}</strong></p>` : '') +
    `<div class="actions">` +
    button({ type: 'checkAll' }, 'Run all checks', { icon: 'run-all', disabled: checkingAll }) +
    `</div>` +
    sections.join('') +
    `<h2>Setup</h2><ul class="rows">${steps.join('')}</ul>`
  )
}

function settingsPage({ theme }: View): string {
  const changes = theme.length
    ? `<ul class="changes">${theme.map((each) => `<li>${escape(describeChange(each))}</li>`).join('')}</ul>`
    : '<p class="muted">Your settings already match the workspace.</p>'
  return (
    `<h2>Colour theme</h2>` +
    `<p>Copy this workspace’s colour theme to your own settings, so that other windows use it.</p>` +
    changes +
    `<div class="actions">` +
    button({ type: 'theme' }, 'Copy the theme…', { disabled: theme.length === 0 }) +
    `</div>`
  )
}

export const TABS = ['solitude', 'multitude', 'dev', 'settings'] as const

export function render(view: View): string {
  const tabs = TABS.map(
    (tab) =>
      `<button role="tab" data-tab="${tab}">${tab[0]?.toUpperCase()}${tab.slice(1)}</button>`,
  )
  const pages: Record<(typeof TABS)[number], string> = {
    solitude: '',
    multitude: '',
    dev: devPage(view),
    settings: settingsPage(view),
  }
  for (const app of APPS) {
    const found = view.apps.find((each) => each.app === app)
    pages[app] = found ? appPage(found) : ''
  }
  return (
    `<nav role="tablist">${tabs.join('')}</nav>` +
    TABS.map((tab) => `<section role="tabpanel" data-page="${tab}">${pages[tab]}</section>`).join('')
  )
}
