import { formatRoute } from '../../route.ts'

/** What there is under DICOM. */
export function Dicom() {
  const to = (sub: string) => formatRoute({ section: 'core', page: 'dicom', sub, params: {} })
  return (
    <section>
      <h2>DICOM</h2>
      <div className="card">
        <h3>
          <a href={to('scp')}>SCP</a>
        </h3>
        <p>
          The listener that other DICOM systems send to and query: whether it is on, its settings
          and its AE titles.
        </p>
      </div>
      <div className="card">
        <h3>
          <a href={to('archives')}>Archives</a>
        </h3>
        <p>
          What the chosen profile’s archive holds: look at its studies and images, download, copy,
          move and delete.
        </p>
      </div>
    </section>
  )
}
