import { useEffect, useState, useSyncExternalStore } from 'react'

import { api } from './api.ts'
import { session } from './auth.ts'
import { ErrorBoundary } from './ErrorBoundary.tsx'
import { SYSTEMS } from './home/systems.ts'
import { caseDrafts } from './informatics/caseDrafts.ts'
import { Loadable } from './Loadable.tsx'
import { Notice } from './Notice.tsx'
import { clearDrafts, hasDrafts, LEAVING, userDrafts } from './notes/drafts.ts'
import { Login } from './pages/core/auth/Login.tsx'
import { Config } from './pages/core/Config.tsx'
import { Archives } from './pages/core/dicom/Archives.tsx'
import { Scp } from './pages/core/dicom/Scp.tsx'
import { Dicom } from './pages/core/Dicom.tsx'
import { Health } from './pages/core/Health.tsx'
import { Rooms } from './pages/core/home/Rooms.tsx'
import { Home } from './pages/core/Home.tsx'
import { Studies } from './pages/core/informatics/Studies.tsx'
import { Teaching } from './pages/core/informatics/Teaching.tsx'
import { Worklists } from './pages/core/informatics/Worklists.tsx'
import { Informatics } from './pages/core/Informatics.tsx'
import { Notes } from './pages/core/Notes.tsx'
import { OsInfo } from './pages/core/OsInfo.tsx'
import { Paths } from './pages/core/Paths.tsx'
import { Settings } from './pages/core/Settings.tsx'
import { Config as ProfileConfig } from './pages/profiles/Config.tsx'
import { Notes as ProfileNotes } from './pages/profiles/Notes.tsx'
import { Paths as ProfilePaths } from './pages/profiles/Paths.tsx'
import { Caseta } from './pages/vendors/lutron/Caseta.tsx'
import { Hue } from './pages/vendors/philips/Hue.tsx'
import { Launch } from './pages/vendors/sectra/Launch.tsx'
import { Status } from './pages/vendors/sectra/Status.tsx'
import { Validate } from './pages/vendors/sectra/Validate.tsx'
import { pickProfile, rememberedProfile, rememberProfile } from './profile.ts'
import { ProfilePicker } from './ProfilePicker.tsx'
import { formatRoute, PAGES, SUBPAGES, type Route } from './route.ts'
import { SyncBanner } from './SyncBanner.tsx'
import { SyncStatusLine } from './SyncStatusLine.tsx'
import { ThemeSwitch } from './ThemeSwitch.tsx'
import { pageTitle } from './title.ts'
import { useApiResource, type Resource } from './useApiResource.ts'
import { goTo, useRoute } from './useRoute.ts'
import type { Vendors } from './vendors/types.ts'
import { VendorOff } from './vendors/VendorOff.tsx'

interface Principal {
  subject: string
  method: string
  display: string
}

const NAMES: Record<string, string> = {
  health: 'Health',
  settings: 'Settings',
  os: 'OS',
  paths: 'Paths',
  config: 'Config',
  notes: 'Notes',
  dicom: 'DICOM',
  scp: 'SCP',
  archives: 'Archives',
  informatics: 'Informatics',
  worklists: 'Worklists',
  teaching: 'Teaching files',
  studies: 'Find studies',
  home: 'Home Automation',
  ...Object.fromEntries(Object.entries(SYSTEMS).map(([page, { title }]) => [page, title])),
  lutron: 'Lutron Caséta',
  philips: 'Philips Hue',
  sectra: 'Sectra',
  launch: 'Launch',
  validate: 'Validate',
}

/** The pages under a page that are offered to the server's own account only. */
const OWNER_ONLY = ['studies']

/** Whether a page is of one profile: the one in its address, else the one picked. */
function ofProfile({ section, page, sub }: Omit<Route, 'params'>): boolean {
  if (section === 'profile' || section === 'vendors') return true
  return page === 'informatics' || page === 'home' || sub === 'archives'
}

export function App() {
  const { tokens, ended } = useSyncExternalStore(session.subscribe, session.get)

  // Closing the tab loses what was typed and not saved, so the browser asks first. Asked here and
  // not only while signed in: the text is still in the tab after a session has ended.
  useEffect(() => {
    const ask = (event: BeforeUnloadEvent) => {
      // Told from here: an editor's own `beforeunload` listener would be called after this one.
      window.dispatchEvent(new window.Event(LEAVING))
      if (hasDrafts(sessionStorage) || caseDrafts.any()) event.preventDefault()
    }
    window.addEventListener('beforeunload', ask)
    return () => window.removeEventListener('beforeunload', ask)
  }, [])

  return tokens ? <SignedIn /> : <Login ended={ended} />
}

/** End the session, asking first if that would lose text. */
async function signOut(user: string | undefined) {
  const notes = user !== undefined && userDrafts(sessionStorage, user).length > 0
  const cases = user !== undefined && caseDrafts.any(user)
  if (user && (notes || cases)) {
    const what = !cases
      ? 'unsaved text in notes'
      : notes
        ? 'unsaved text in notes and in a teaching case'
        : 'an unsaved teaching case'
    if (!window.confirm(`You have ${what}. Sign out and discard it?`)) return
    clearDrafts(sessionStorage, user)
    caseDrafts.forgetUser(user)
  }
  const tokens = session.get().tokens
  session.clear()
  window.location.hash = ''
  if (tokens) {
    // Gone from this tab whatever the server answers.
    await api('logout', { body: { refresh_token: tokens.refresh_token } }).catch(() => {})
  }
}

function SignedIn() {
  const route = useRoute()
  const who = useApiResource('principal', () => api<Principal>('principal'))
  const health = useApiResource('health', () =>
    api<{ app: string; version: string }>('health'),
  )
  const profiles = useApiResource('profiles', () => api<{ names: string[] }>('profiles'))
  const [remembered, setRemembered] = useState(rememberedProfile)
  const names = profiles.data?.names ?? []
  // The address wins, so that a reload shows the profile it showed.
  const asked = ofProfile(route) ? route.params.profile : undefined
  const profile = asked && names.includes(asked) ? asked : pickProfile(remembered, names)
  const user = who.data?.subject
  // What the chosen profile has switched on, which decides what the sidebar offers.
  const vendors = useApiResource(`vendors:${profile ?? ''}`, () =>
    profile
      ? api<Vendors>('vendors', { params: { profile } })
      : Promise.resolve({ enabled: [], owner: false }),
  )
  const offered = PAGES.vendors.filter((name) => vendors.data?.enabled.includes(name))
  const shown = route.sub ? [route.page, route.sub] : [route.page]
  const label = shown.map((each) => NAMES[each] ?? each).join(' ')

  useEffect(() => {
    document.title = pageTitle(label)
  }, [label])

  function choose(name: string) {
    rememberProfile(name)
    setRemembered(name)
    // What was shown of the other profile is left behind: its study, say, or its note.
    if (ofProfile(route)) goTo({ ...route, params: { profile: name } })
  }

  const link = (section: Route['section'], page: string, sub?: string) => (
    <a
      href={formatRoute({
        section,
        page,
        sub,
        params: ofProfile({ section, page, sub }) && profile ? { profile } : {},
      })}
      aria-current={
        route.section === section && route.page === page && route.sub === sub ? 'page' : undefined
      }
    >
      {NAMES[sub ?? page]}
    </a>
  )

  const links = (section: Route['section'], pages: readonly string[] = PAGES[section]) => (
    <ul>
      {pages.map((page) => (
        <li key={page}>
          {link(section, page)}
          {SUBPAGES[page] && (
            <ul>
              {SUBPAGES[page]
                .filter((sub) => vendors.data?.owner || !OWNER_ONLY.includes(sub))
                .map((sub) => (
                  <li key={sub}>{link(section, page, sub)}</li>
                ))}
            </ul>
          )}
        </li>
      ))}
    </ul>
  )

  return (
    <div className="app">
      <header className="top">
        <strong>{health.data?.app ?? 'iamsupercb'}</strong>
        <span className="muted">{health.data?.version}</span>
        <span className="spacer" />
        {who.data && (
          <span title={who.data.subject}>
            {who.data.display} <span className="muted">({who.data.method})</span>
          </span>
        )}
        <ThemeSwitch />
        <button onClick={() => void signOut(user)}>Sign out</button>
      </header>
      <SyncBanner />
      <div className="body">
        <nav>
          <h2>Core</h2>
          {links('core')}
          <h2>Profile</h2>
          {profile && <ProfilePicker names={names} chosen={profile} onChoose={choose} />}
          {links('profile')}
          {offered.length > 0 && (
            <>
              <h2>Vendors</h2>
              {links('vendors', offered)}
            </>
          )}
          {vendors.error && <p className="problem">Vendors: {vendors.error}</p>}
        </nav>
        <main>
          <ErrorBoundary key={`${route.section}/${route.page}/${route.sub ?? ''}`}>
            <Loadable resource={who}>
              {(principal) => (
                <Page
                  app={health.data?.app ?? 'solitude'}
                  route={route}
                  user={principal.subject}
                  profile={profile}
                  vendors={vendors}
                />
              )}
            </Loadable>
          </ErrorBoundary>
        </main>
      </div>
      <footer>
        <SyncStatusLine />
      </footer>
    </div>
  )
}

function Page({
  app,
  route,
  user,
  profile,
  vendors,
}: {
  app: string
  route: Route
  user: string
  profile: string | null
  vendors: Resource<Vendors>
}) {
  if (route.section === 'vendors') {
    if (!profile) return <p className="muted">Loading the profiles…</p>
    return (
      <Loadable resource={vendors}>
        {(found) => (
          <OfVendor
            key={profile}
            app={app}
            profile={profile}
            page={route.page}
            sub={route.sub}
            vendors={found}
          />
        )}
      </Loadable>
    )
  }
  if (route.section === 'profile') {
    if (!profile) return <p className="muted">Loading the profiles…</p>
    if (route.page === 'paths') return <ProfilePaths profile={profile} />
    if (route.page === 'config') return <ProfileConfig profile={profile} />
    return <ProfileNotes profile={profile} user={user} route={route} />
  }
  switch (route.page) {
    case 'settings':
      return <Settings />
    case 'os':
      return <OsInfo />
    case 'paths':
      return <Paths />
    case 'config':
      return <Config />
    case 'notes':
      return <Notes user={user} route={route} />
    case 'dicom':
      if (route.sub === 'scp') return <Scp />
      if (route.sub !== 'archives') return <Dicom />
      if (!profile) return <p className="muted">Loading the profiles…</p>
      return <Archives key={profile} profile={profile} params={route.params} />
    case 'informatics':
      if (!profile) return <p className="muted">Loading the profiles…</p>
      return (
        <Loadable resource={vendors}>
          {(found) => (
            <OfInformatics
              key={profile}
              app={app}
              user={user}
              profile={profile}
              sub={route.sub}
              vendors={found}
            />
          )}
        </Loadable>
      )
    case 'home':
      if (!profile) return <p className="muted">Loading the profiles…</p>
      return (
        <Loadable resource={vendors}>
          {({ enabled }) => {
            if (!route.sub) return <Home key={profile} profile={profile} enabled={enabled} />
            const at = { app, profile, enabled, system: SYSTEMS[route.sub]! }
            return <Rooms key={`${profile}/${route.sub}`} {...at} />
          }}
        </Loadable>
      )
    default:
      return <Health />
  }
}

/** A page of Informatics, made anew for another profile, so nothing typed or said carries
 * over. */
function OfInformatics({
  app,
  user,
  profile,
  sub,
  vendors: { enabled, owner },
}: {
  app: string
  user: string
  profile: string
  sub: string | undefined
  vendors: Vendors
}) {
  if (sub === 'worklists') {
    return <Worklists app={app} profile={profile} owner={owner} enabled={enabled} />
  }
  if (sub === 'teaching') {
    return <Teaching app={app} user={user} profile={profile} enabled={enabled} />
  }
  if (sub === 'studies') {
    // The server refuses anyone else; this says so before a form is filled in.
    if (!owner) return <Notice>Only the server’s own account can search the archive.</Notice>
    return <Studies profile={profile} />
  }
  return <Informatics profile={profile} owner={owner} />
}

/** A vendor's page, made anew for another profile, as those of Informatics are. */
function OfVendor({
  app,
  profile,
  page,
  sub,
  vendors: { enabled, owner },
}: {
  /** The command that switches it on. */
  app: string
  profile: string
  page: string
  sub: string | undefined
  vendors: Vendors
}) {
  if (!enabled.includes(page)) {
    return <VendorOff app={app} profile={profile} vendor={page} enabled={enabled} />
  }
  if (page === 'lutron') return <Caseta profile={profile} owner={owner} />
  if (page === 'philips') return <Hue profile={profile} owner={owner} />
  if (sub === 'launch') return <Launch profile={profile} owner={owner} />
  if (sub === 'validate') return <Validate profile={profile} />
  return <Status profile={profile} owner={owner} />
}
