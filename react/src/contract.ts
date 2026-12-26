import contract from './contract.json' with { type: 'json' }

/** Every endpoint this build calls, by name. No path is written anywhere else. */
export const endpoints = contract

export type EndpointName = keyof typeof contract
export type Params = Record<string, string>
export type Query = Record<string, string | number | boolean | string[] | null | undefined>

/** The address of an endpoint. A `null` or `undefined` in the query is left out. */
export function url(name: EndpointName, params: Params = {}, query: Query = {}): string {
  const path = contract[name].path.replace(/\{(\w+)\}/g, (_, key: string) => {
    const value = params[key]
    if (value === undefined) throw new Error(`${name} needs ${key}`)
    return encodeURIComponent(value)
  })
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(query)) {
    if (value === null || value === undefined) continue
    for (const each of Array.isArray(value) ? value : [value]) search.append(key, String(each))
  }
  const text = search.toString()
  return text ? `${path}?${text}` : path
}

export function methodOf(name: EndpointName): string {
  return contract[name].method
}
