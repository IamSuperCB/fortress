/** Launching from a list into the viewer tab, for the study lists and the teaching files, which
 * share the tab and the choice to reuse it. Both outlive the page. */
import { useState } from 'react'

import { api } from '../../api.ts'
import { useAction } from '../../useAction.ts'
import { fallbackUrl, isOpenable, launchBody, type LaunchForm } from './launch.ts'
import { createViewer, isBlank, showInTab } from './viewer.ts'

const takeViewerTab = createViewer((address, target) => window.open(address, target))
let reuseChoice = true

export function useViewerLaunch(profile: string) {
  const [reuse, setReuse] = useState(reuseChoice)
  /** A URL no tab opened for. */
  const [blocked, setBlocked] = useState('')
  const { busy, problem, run, clear } = useAction(() => {})

  function launch(form: LaunchForm) {
    void run(async () => {
      const tab = takeViewerTab(reuse) // still in the click: nothing has been awaited
      setBlocked('')
      try {
        const body = launchBody(form, fallbackUrl(profile, window.location.origin))
        const made = await api<{ url: string }>('sectraLaunch', { params: { profile }, body })
        if (!isOpenable(made.url)) throw new Error('The launch URL is not an http or https one.')
        if (tab) await showInTab(tab, made.url)
        else setBlocked(made.url)
      } catch (error) {
        if (tab && isBlank(tab)) tab.close() // a study already on screen stays there
        throw error
      }
    })
  }

  return {
    launch,
    launching: busy,
    problem,
    blocked,
    reuse,
    chooseReuse(next: boolean) {
      reuseChoice = next
      setReuse(next)
    },
    /** Take back what the last launch left on the page. */
    dismiss() {
      setBlocked('')
      clear()
    },
  }
}

export type Viewer = ReturnType<typeof useViewerLaunch>
