import { useEffect, useState, useSyncExternalStore } from 'react'

import { api } from './api.ts'
import { session } from './auth.ts'
import { ErrorBoundary } from './ErrorBoundary.tsx'
import { Loadable } from './Loadable.tsx'
import { clearDrafts, hasDrafts, LEAVING, userDrafts } from './notes/drafts.ts'
import { Login } from './pages/core/auth/Login.tsx'
import { Config } from './pages/core/Config.tsx'
import { Dicom } from './pages/core/Dicom.tsx'
import { Health } from './pages/core/Health.tsx'
import { Notes } from './pages/core/Notes.tsx'
import { OsInfo } from './pages/core/OsInfo.tsx'
import { Paths } from './pages/core/Paths.tsx'
import { Settings } from './pages/core/Settings.tsx'
import { Config as ProfileConfig } from './pages/profiles/Config.tsx'
import { Notes as ProfileNotes } from './pages/profiles/Notes.tsx'
import { Paths as ProfilePaths } from './pages/profiles/Paths.tsx'
import { pickProfile, rememberedProfile, rememberProfile } from './profile.ts'
import { ProfilePicker } from './ProfilePicker.tsx'
import { formatRoute, PAGES, type Route } from './route.ts'
import { SyncBanner } from './SyncBanner.tsx'
import { SyncStatusLine } from './SyncStatusLine.tsx'
import { ThemeSwitch } from './ThemeSwitch.tsx'
import { pageTitle } from './title.ts'
import { useApiResource } from './useApiResource.ts'
import { goTo, useRoute } from './useRoute.ts'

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
}

export function App() {
  const { tokens, ended } = useSyncExternalStore(session.subscribe, session.get)

  // Closing the tab loses what was typed and not saved, so the browser asks first. Asked here and
  // not only while signed in: the text is still in the tab after a session has ended.
  useEffect(() => {
    const ask = (event: BeforeUnloadEvent) => {
      // Told from here: an editor's own `beforeunload` listener would be called after this one.
      window.dispatchEvent(new window.Event(LEAVING))
      if (hasDrafts(sessionStorage)) event.preventDefault()
    }
    window.addEventListener('beforeunload', ask)
    return () => window.removeEventListener('beforeunload', ask)
  }, [])

  return tokens ? <SignedIn /> : <Login ended={ended} />
}

/** End the session, asking first if that would lose text. */
async function signOut(user: string | undefined) {
  if (user && userDrafts(sessionStorage, user).length) {
    if (!window.confirm('You have unsaved text in notes. Sign out and discard it?')) return
    clearDrafts(sessionStorage, user)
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
  const asked = route.section === 'profile' ? route.params.profile : undefined
  const profile = asked && names.includes(asked) ? asked : pickProfile(remembered, names)
  const user = who.data?.subject
  const label = NAMES[route.page] ?? route.page

  useEffect(() => {
    document.title = pageTitle(label)
  }, [label])

  function choose(name: string) {
    rememberProfile(name)
    setRemembered(name)
    if (route.section === 'profile') goTo({ ...route, params: { profile: name } })
  }

  const links = (section: Route['section']) => (
    <ul>
      {PAGES[section].map((page) => (
        <li key={page}>
          <a
            href={formatRoute({
              section,
              page,
              params: section === 'profile' && profile ? { profile } : {},
            })}
            aria-current={route.section === section && route.page === page ? 'page' : undefined}
          >
            {NAMES[page]}
          </a>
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
        </nav>
        <main>
          <ErrorBoundary key={`${route.section}/${route.page}`}>
            <Loadable resource={who}>
              {(principal) => (
                <Page route={route} user={principal.subject} profile={profile} />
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
  route,
  user,
  profile,
}: {
  route: Route
  user: string
  profile: string | null
}) {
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
      return <Dicom />
    default:
      return <Health />
  }
}
