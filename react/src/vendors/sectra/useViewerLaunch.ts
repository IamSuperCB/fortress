/** Launching from a list into the viewer tab, for the worklists and the teaching files, which
 * share the tab and the choice to reuse it. Both outlive the page. */
import { useState } from 'react'

import { api } from '../../api.ts'
import { useAction } from '../../useAction.ts'
import { useLateAnswers } from '../../useLateAnswers.ts'
import { fallbackUrl, isOpenable, launchBody, type LaunchForm } from './launch.ts'
import { createViewer, isBlank, showInTab } from './viewer.ts'

const takeViewerTab = createViewer((address, target) => window.open(address, target))
let reuseChoice = true
/** Counts launches from whichever page, and which of them last took the reused tab. */
let launches = 0
let lastReusing = 0

export function useViewerLaunch(profile: string) {
  const [reuse, setReuse] = useState(reuseChoice)
  /** A URL no tab opened for. */
  const [blocked, setBlocked] = useState('')
  const { busy, problem, run, clear } = useAction(() => {})
  // What a launch would leave on the page, once that is no longer about what is shown.
  const leftOnPage = useLateAnswers()

  function launch(form: LaunchForm) {
    void run(async () => {
      const tab = takeViewerTab(reuse) // still in the click: nothing has been awaited
      setBlocked('')
      const mine = ++launches
      if (reuse) lastReusing = mine
      const stillShown = leftOnPage.asking()
      // A later launch has the reused tab: this one must not bring its patient back to it.
      const overtaken = () => reuse && mine !== lastReusing
      try {
        const body = launchBody(form, fallbackUrl(profile, window.location.origin))
        const made = await api<{ url: string }>('sectraLaunch', { params: { profile }, body })
        if (overtaken()) return
        if (!isOpenable(made.url)) throw new Error('The launch URL is not an http or https one.')
        if (tab) await showInTab(tab, made.url)
        // The link stays on the page, so only where it was asked for and is still about.
        else if (mine === launches && stillShown()) setBlocked(made.url)
      } catch (error) {
        if (overtaken()) return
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
      leftOnPage.drop()
      setBlocked('')
      clear()
    },
  }
}

export type Viewer = ReturnType<typeof useViewerLaunch>
