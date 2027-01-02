import { useState, type FormEvent } from 'react'

import { api } from '../../../api.ts'
import { Notice } from '../../../Notice.tsx'
import { useAction } from '../../../useAction.ts'
import { useLateAnswers } from '../../../useLateAnswers.ts'
import {
  canLaunch,
  EMPTY_LAUNCH,
  fallbackUrl,
  isOpenable,
  launchBody,
  QUERY_NAME,
  sealedValue,
  type LaunchForm,
} from '../../../vendors/sectra/launch.ts'
import { LaunchFields } from '../../../vendors/sectra/LaunchFields.tsx'
import type { Unsealed } from '../../../vendors/sectra/types.ts'

/** A sealed launch URL for a patient or an accession. The fields, the URL and what it unseals
 * to are patient identifiers: they live in this page alone, and a change to a field drops what
 * was made from it, also an answer still on its way. */
export function Launch({ profile, owner }: { profile: string; owner: boolean }) {
  const [form, setForm] = useState(EMPTY_LAUNCH)
  // An answer about the form or the URL as they were before a change is dropped.
  const answers = useLateAnswers()
  const [launched, setLaunched] = useState('')
  const [unsealed, setUnsealed] = useState<Unsealed>()
  const [copied, setCopied] = useState<boolean>()
  const making = useAction(() => {})
  const unsealing = useAction(() => {})

  function forget() {
    setLaunched('')
    setUnsealed(undefined)
    setCopied(undefined)
    making.clear()
    unsealing.clear()
  }

  function change(next: LaunchForm) {
    answers.drop()
    setForm(next)
    forget()
  }

  function make(event: FormEvent) {
    event.preventDefault()
    answers.drop() // also an unsealing still on its way for the old URL
    forget()
    void making.run(() =>
      answers.ask(
        () => {
          const body = launchBody(form, fallbackUrl(profile, window.location.origin))
          return api<{ url: string }>('sectraLaunch', { params: { profile }, body })
        },
        (made) => setLaunched(made.url),
      ),
    )
  }

  function unseal() {
    setUnsealed(undefined)
    void unsealing.run(() =>
      answers.ask(() => {
        const query = { [QUERY_NAME]: sealedValue(launched) }
        return api<Unsealed>('sectraUnseal', { params: { profile }, query })
      }, setUnsealed),
    )
  }

  async function copy() {
    const wanted = answers.asking()
    let done = true
    try {
      // There is no clipboard on a page that is neither https nor of this machine.
      await navigator.clipboard.writeText(launched)
    } catch {
      done = false
    }
    if (wanted()) setCopied(done)
  }

  return (
    <section>
      <h2>Sectra launch</h2>
      <p>
        Makes a sealed URL that opens a patient or an accession in the viewer
        {owner ? ' for a PACS user' : ', signed in as you'}. It starts with the profile’s{' '}
        <code>launch_url</code>, or with this server’s unseal route while that is blank, and holds
        the identifiers encrypted for a few minutes.
      </p>
      <p className="muted">
        Unsealing needs no sign-in: while the URL is young, anyone who has it and can reach this
        server can read what is in it.
      </p>
      <form className="card" aria-label="Sectra launch" onSubmit={make}>
        <LaunchFields form={form} owner={owner} onChange={change} />
        <button type="submit" disabled={making.busy || !canLaunch(form)}>
          Make launch URL
        </button>
      </form>
      {making.problem && <Notice kind="error">{making.problem}</Notice>}
      {launched && (
        <section aria-label="Launch URL">
          <input
            className="launch-url"
            readOnly
            aria-label="Launch URL"
            value={launched}
            onFocus={(event) => event.target.select()}
          />
          <div className="actions">
            <button type="button" onClick={() => void copy()}>
              Copy
            </button>
            {isOpenable(launched) && (
              <a className="button" href={launched} target="_blank" rel="noreferrer">
                Open
              </a>
            )}
            <button type="button" onClick={unseal} disabled={unsealing.busy}>
              Unseal
            </button>
            {copied !== undefined && (
              <span role="status">
                {copied ? 'Copied.' : 'Could not copy; select it instead.'}
              </span>
            )}
          </div>
        </section>
      )}
      {unsealing.problem && <Notice kind="error">{unsealing.problem}</Notice>}
      {unsealed && (
        <section aria-label="Unsealed query">
          <h3>Unsealed</h3>
          <pre>{JSON.stringify(unsealed, null, 2)}</pre>
        </section>
      )}
    </section>
  )
}
