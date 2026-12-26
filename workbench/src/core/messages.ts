/** What the page may ask of the extension. Anything else is ignored. */
import { CHECKS, DEV, PROJECTS, SETUP, type Project } from './actions.ts'
import { APPS, type App } from './overview.ts'

export const SERVER_ACTIONS = ['start', 'stop', 'restart', 'log', 'web', 'docs'] as const

export type Message =
  | { type: 'ready' | 'refresh' | 'checkAll' | 'theme' }
  | { type: 'server'; app: App; action: (typeof SERVER_ACTIONS)[number] }
  | { type: 'document'; app: App; profile: string | null; name: string }
  | { type: 'folder'; app: App; profile: string | null; kind: 'config' | 'ephemeral' }
  | { type: 'check'; id: string }
  | { type: 'dev'; id: string; action: 'start' | 'stop' | 'log' }
  | { type: 'setup'; id: keyof typeof SETUP }
  | { type: 'terminal'; project: Project }

const among = (values: readonly unknown[], value: unknown) => values.includes(value)

/** The message, if it is one of those above. */
export function parseMessage(value: unknown): Message | null {
  if (value === null || typeof value !== 'object') return null
  const sent = value as Record<string, unknown>
  const profile = sent.profile === null || typeof sent.profile === 'string'
  const good = (() => {
    switch (sent.type) {
      case 'ready':
      case 'refresh':
      case 'checkAll':
      case 'theme':
        return true
      case 'server':
        return among(APPS, sent.app) && among(SERVER_ACTIONS, sent.action)
      case 'document':
        return among(APPS, sent.app) && profile && typeof sent.name === 'string'
      case 'folder':
        return among(APPS, sent.app) && profile && among(['config', 'ephemeral'], sent.kind)
      case 'check':
        return CHECKS.some((each) => each.id === sent.id)
      case 'dev':
        return (
          DEV.some((each) => each.id === sent.id) && among(['start', 'stop', 'log'], sent.action)
        )
      case 'setup':
        return among(Object.keys(SETUP), sent.id)
      case 'terminal':
        return among(PROJECTS, sent.project)
      default:
        return false
    }
  })()
  return good ? (sent as unknown as Message) : null
}
