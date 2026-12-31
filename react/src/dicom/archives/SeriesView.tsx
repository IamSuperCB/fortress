import { api } from '../../api.ts'
import { Loadable } from '../../Loadable.tsx'
import { useApiResource } from '../../useApiResource.ts'
import { Actions, Send } from './Actions.tsx'
import { DataTable, type Column } from './DataTable.tsx'
import {
  address,
  counted,
  seriesName,
  type Instance,
  type SeriesDetail,
  type Table,
  type Tell,
} from './state.ts'
import { Trail } from './Trail.tsx'

/** A series: its instances. */
export function SeriesView({
  profile,
  study,
  uid,
  others,
  tell,
  table,
}: {
  profile: string
  study: string
  uid: string
  others: string[]
  tell: Tell
  table: Table
}) {
  const params = { profile, study_uid: study, series_uid: uid }
  const { sort, descending, page, size, late } = table
  const query = { sort, descending, page, size }
  const found = useApiResource(
    `series ${profile} ${study} ${uid} ${JSON.stringify(query)} ${late}`,
    () => api<SeriesDetail>('archiveSeries', { params, query }),
    `series ${profile} ${study} ${uid}`,
  )
  const here = { profile, study, series: uid }
  const columns: Column<Instance>[] = [
    { key: 'number', label: 'Number', cell: (each) => each.number },
    {
      key: 'instance_uid',
      label: 'SOP Instance UID',
      cell: (each) => (
        <a href={address({ ...here, instance: each.instance_uid })}>{each.instance_uid}</a>
      ),
    },
  ]
  // The study goes with its last series.
  const above = () => (found.data && found.data.study.series > 1 ? { profile, study } : { profile })
  return (
    <>
      <Trail
        steps={[
          { label: 'Studies', to: { profile } },
          { label: found.data?.study.patient_name || 'Study', to: { profile, study } },
          { label: seriesName(found.data?.series) },
        ]}
      />
      <Loadable resource={found}>
        {({ series, instances, total, page }) => (
          <>
            <p className="muted">
              {[series.modality, series.description, counted(series.instances, 'instance')]
                .filter(Boolean)
                .join(' · ')}
            </p>
            <Actions
              profile={profile}
              what="series"
              instances={series.instances}
              params={params}
              download="archiveSeriesZip"
              file={`${uid}.zip`}
              remove="archiveSeriesDelete"
              onRemoved={({ removed, failed }) => {
                const text = `Deleted ${counted(removed, 'instance')}.`
                if (!failed) return tell(text, above())
                tell(`${text} ${failed} couldn’t be deleted.`, here)
                found.reload()
              }}
            />
            <Send
              profile={profile}
              others={others}
              study={study}
              series={uid}
              instances={series.instances}
              onSent={(text, allGone) => {
                tell(text, allGone ? above() : here)
                if (!allGone) found.reload()
              }}
            />
            <DataTable
              columns={columns}
              rows={instances}
              rowKey={(each) => each.instance_uid}
              table={table}
              total={total}
              page={page}
              waiting={found.waiting}
            />
          </>
        )}
      </Loadable>
    </>
  )
}
