/** The app's name, with the page's name in front when there is one. */
export function pageTitle(page?: string): string {
  return page ? `${page} · iamsupercb` : 'iamsupercb'
}
