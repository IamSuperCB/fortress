import { useEffect, useState, type FormEvent } from 'react'

import { api, messageOf } from '../../../api.ts'
import { session, type Tokens } from '../../../auth.ts'
import { url } from '../../../contract.ts'
import { Loadable } from '../../../Loadable.tsx'
import { Notice } from '../../../Notice.tsx'
import { useApiResource } from '../../../useApiResource.ts'

interface Method {
  id: string
  enabled: boolean
  available: boolean
  username: string | null
  reason: string | null
}

const REFUSED: Record<string, string> = {
  forbidden: 'That Microsoft account may not sign in here.',
  failed: 'Microsoft sign-in did not work. Try again.',
}

let returned: Promise<string> | null = null

/** Finish a sign-in that came back from Microsoft, once, and give what went wrong. */
function finishMicrosoftSignIn(): Promise<string> {
  returned ??= (async () => {
    const query = new URLSearchParams(window.location.search)
    const code = query.get('code')
    const refused = query.get('auth_error')
    if (!code && !refused) return ''
    window.history.replaceState(null, '', window.location.pathname + window.location.hash)
    if (!code) return REFUSED[refused as string] ?? REFUSED.failed!
    try {
      session.set(await api<Tokens>('tokenExchange', { body: { code } }))
      return ''
    } catch (error) {
      return messageOf(error)
    }
  })().finally(() => {
    // Told once: coming back to this page after signing out has nothing to report.
    returned = null
  })
  return returned
}

export function Login({ ended }: { ended: boolean }) {
  const methods = useApiResource('authMethods', () => api<Method[]>('authMethods'))
  const [password, setPassword] = useState('')
  const [problem, setProblem] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    void finishMicrosoftSignIn().then(setProblem)
  }, [])

  async function signIn(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setProblem('')
    try {
      session.set(await api<Tokens>('passwordToken', { body: { password } }))
    } catch (error) {
      setProblem(messageOf(error))
      setBusy(false)
    }
  }

  return (
    <main className="login">
      <h1>iamsupercb</h1>
      {ended && !problem && <Notice kind="warning">Your session has ended. Sign in again.</Notice>}
      {problem && <Notice kind="error">{problem}</Notice>}
      <Loadable resource={methods}>
        {(found) => {
          const byPassword = found.find((method) => method.id === 'os_user')
          const microsoft = found.find((method) => method.id === 'msal')
          const usable = byPassword?.enabled && byPassword.available
          return (
            <>
              {usable && (
                <form onSubmit={signIn}>
                  <label>
                    Password of <strong>{byPassword.username}</strong>, the account the server
                    runs as
                    <input
                      type="password"
                      autoComplete="current-password"
                      autoFocus
                      required
                      value={password}
                      onChange={(event) => setPassword(event.target.value)}
                    />
                  </label>
                  <button type="submit" disabled={busy}>
                    Sign in
                  </button>
                </form>
              )}
              {microsoft?.enabled && microsoft.available && (
                <p>
                  <a className="button" href={url('msalLogin')}>
                    Sign in with Microsoft
                  </a>
                </p>
              )}
              {!usable && !(microsoft?.enabled && microsoft.available) && (
                <Notice kind="warning">
                  There is no way to sign in from a browser. {byPassword?.reason}
                </Notice>
              )}
            </>
          )
        }}
      </Loadable>
    </main>
  )
}
