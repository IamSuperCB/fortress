/** The tab a study is opened in from a list. Nothing here touches the browser by itself.
 *
 * With "Reuse the viewer tab" every launch goes to one tab. A browser lets a page send another
 * site's tab elsewhere only while the two stay linked (the page is the tab's opener), so a reused
 * tab keeps that link: the viewer's page could send this app's tab somewhere else, though it can
 * read nothing of it. Without reuse each launch is a new tab with the link cut. */

/** The window name the reused tab is found by after this app is reloaded. */
export const VIEWER_NAME = 'iamsupercb-sectra-viewer'

/** What is used of a window. A browser's has it all. */
export interface ViewerTab {
  readonly closed: boolean
  opener: unknown
  location: { href: string; replace(url: string): void }
  focus(): void
  close(): void
}

export type OpenTab = (url: string, target: string) => ViewerTab | null

/** Gives the tab to launch into, or null if the browser would not open one. Call what it gives
 * in the click, before anything is awaited: a tab opened later is blocked as a popup. */
export function createViewer(open: OpenTab): (reuse: boolean) => ViewerTab | null {
  let kept: ViewerTab | null = null
  return (reuse) => {
    if (!reuse) {
      const tab = open('', '_blank')
      if (tab) tab.opener = null
      return tab
    }
    if (!kept || kept.closed) kept = open('', VIEWER_NAME)
    return kept
  }
}

/** Whether the tab shows nothing. Another site's address can't be read, so that isn't blank. */
export function isBlank(tab: ViewerTab): boolean {
  try {
    return tab.location.href === 'about:blank'
  } catch {
    return false
  }
}

const sleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms))

/** How often, and how many times, to look whether a tab has been emptied. */
const CHECK_MS = 50
const CHECKS = 60

/** Send the tab to an address as a fresh load, and bring it forward. A viewer's route is after
 * the `#` of its address, so going straight from one study to the next could leave the loaded
 * page where it is: a tab that shows something is emptied first. */
export async function showInTab(
  tab: ViewerTab,
  url: string,
  wait: (ms: number) => Promise<void> = sleep,
): Promise<void> {
  if (!isBlank(tab)) {
    tab.location.replace('about:blank')
    for (let check = 0; check < CHECKS && !isBlank(tab); check += 1) await wait(CHECK_MS)
  }
  tab.location.replace(url)
  tab.focus()
}
