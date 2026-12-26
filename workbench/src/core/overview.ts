/** What an app holds and where, as its `overview` command says. It never signs in. */
import { existsSync } from 'node:fs'
import { join } from 'node:path'

import type { Run } from './processes.ts'

export const APPS = ['solitude', 'multitude'] as const
export type App = (typeof APPS)[number]

export interface Folders {
  config_dir: string
  ephemeral_dir: string
  documents: { name: string; file: string }[]
}

export interface ProfileFolders extends Folders {
  name: string
}

export type Server =
  | { host: string; port: number; tls_certfile: string; error: null }
  | { error: string }

export type DicomScp =
  | {
      enabled: boolean
      host: string
      port: number
      tls: boolean
      ae_titles: { ae_title: string; profile: string }[]
      error: null
    }
  | { error: string }

export interface Overview {
  app: App
  server: Server
  dicom_scp: DicomScp
  core: Folders
  profiles: ProfileFolders[]
}

export const NOT_INSTALLED = 'Python dependencies are not installed. See Dev, then Setup.'

type Fields = Record<string, unknown>

function object(value: unknown, what: string): Fields {
  if (value === null || typeof value !== 'object' || Array.isArray(value)) {
    throw new Error(`the overview has no ${what}`)
  }
  return value as Fields
}

function folders(value: unknown, what: string): Fields {
  const found = object(value, what)
  if (
    typeof found.config_dir !== 'string' ||
    typeof found.ephemeral_dir !== 'string' ||
    !Array.isArray(found.documents)
  ) {
    throw new Error(`the overview's ${what} is not complete`)
  }
  return found
}

/** The answer of `<app> overview`, checked for what the Workbench reads. */
export function parseOverview(text: string): Overview {
  let value: unknown
  try {
    value = JSON.parse(text)
  } catch {
    throw new Error('the overview is not JSON')
  }
  const found = object(value, 'content')
  if (!(APPS as readonly unknown[]).includes(found.app)) {
    throw new Error('the overview names no app')
  }
  for (const part of ['server', 'dicom_scp']) {
    const section = object(found[part], part)
    const complete = typeof section.host === 'string' && typeof section.port === 'number'
    if (typeof section.error !== 'string' && !complete) {
      throw new Error(`the overview's ${part} is not complete`)
    }
  }
  folders(found.core, 'core')
  if (!Array.isArray(found.profiles)) throw new Error('the overview has no profiles')
  for (const profile of found.profiles) folders(profile, 'profile')
  return found as unknown as Overview
}

/** Ask an app what it holds, without ever installing anything. */
export async function loadOverview(root: string, app: App, run: Run): Promise<Overview> {
  const python = join(root, 'python')
  if (!existsSync(join(python, '.venv'))) throw new Error(NOT_INSTALLED)
  const result = await run('uv', ['run', '--no-sync', app, 'overview'], python)
  if (result.code !== 0) {
    const said = result.stderr.trim().split('\n').at(-1)
    throw new Error(said || `${app} overview failed`)
  }
  return parseOverview(result.stdout)
}
