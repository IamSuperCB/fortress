/** A page that is one answer of the server, shown field by field. */
import { api } from './api.ts'
import type { EndpointName, Params } from './contract.ts'
import { KeyValues } from './KeyValues.tsx'
import { Loadable } from './Loadable.tsx'
import { useApiResource } from './useApiResource.ts'

export function Fields({
  title,
  endpoint,
  params = {},
}: {
  title: string
  endpoint: EndpointName
  params?: Params
}) {
  const answer = useApiResource(`${endpoint}:${JSON.stringify(params)}`, () =>
    api<object>(endpoint, { params }),
  )
  return (
    <section>
      <h2>{title}</h2>
      <Loadable resource={answer}>{(values) => <KeyValues values={values} />}</Loadable>
      <button onClick={answer.reload}>Refresh</button>
    </section>
  )
}
