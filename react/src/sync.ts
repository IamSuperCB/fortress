/** Whether this tab has fallen behind the server. Nothing here touches the browser. */

export interface Endpoint {
  method: string
  path: string
}

export type ContractStatus = 'unchecked' | 'in-step' | 'drifted' | 'unreachable'

/** The endpoints this build calls that the server's OpenAPI document no longer offers. */
export function missingEndpoints(
  contract: Record<string, Endpoint>,
  openapi: unknown,
): string[] {
  const paths = (openapi as { paths?: Record<string, object> } | null)?.paths ?? {}
  return Object.values(contract)
    .filter(({ method, path }) => !(method.toLowerCase() in (paths[path] ?? {})))
    .map(({ method, path }) => `${method} ${path}`)
    .sort()
}

/** `missing` is `null` until the server has been asked. */
export function contractStatus(missing: string[] | null, reachable: boolean): ContractStatus {
  if (!reachable) return 'unreachable'
  if (missing === null) return 'unchecked'
  return missing.length ? 'drifted' : 'in-step'
}

/** The files under `assets/` a page names, which are called after their content. */
export function assetFingerprint(html: string): string {
  return [...new Set(html.match(/\/assets\/[^"'\s)<>]+/g) ?? [])].sort().join(' ')
}

/** Whether the server now serves another build. A development server names no assets. */
export function isStale(loaded: string, served: string): boolean {
  return loaded !== '' && served !== '' && loaded !== served
}
