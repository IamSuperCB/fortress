import { api } from '../../api.ts'
import { Loadable } from '../../Loadable.tsx'
import { useApiResource } from '../../useApiResource.ts'
import { Actions, Send } from './Actions.tsx'
import { DataTable, type Column } from './DataTable.tsx'
import {
  address,
  counted,
  shownDate,
  type Series,
  type StudyDetail,
  type Table,
  type Tell,
} from './state.ts'
import { Trail } from './Trail.tsx'

/** A study: its series. */
export function StudyView({
  profile,
  uid,
  others,
  tell,
  table,
}: {
  profile: string
  uid: string
  others: string[]
  tell: Tell
  table: Table
}) {
  const params = { profile, study_uid: uid }
  const { sort, descending, page, size, late } = table
  const query = { sort, descending, page, size }
  const found = useApiResource(
    `study ${profile} ${uid} ${JSON.stringify(query)} ${late}`,
    () => api<StudyDetail>('archiveStudy', { params, query }),
    `study ${profile} ${uid}`,
  )
  const here = { profile, study: uid }
  const columns: Column<Series>[] = [
    {
      key: 'number',
      label: 'Series',
      cell: (each) => (
        <a href={address({ ...here, series: each.series_uid })}>{each.number || '(no number)'}</a>
      ),
    },
    { key: 'modality', label: 'Modality', cell: (each) => each.modality },
    { key: 'description', label: 'Description', cell: (each) => each.description },
    { key: 'instances', label: 'Instances', cell: (each) => each.instances },
  ]
  return (
    <>
      <Trail
        steps={[
          { label: 'Studies', to: { profile } },
          { label: found.data?.study.patient_name || 'Study' },
        ]}
      />
      <Loadable resource={found}>
        {({ study, series, total, page }) => (
          <>
            <p className="muted">
              {[
                study.patient_id,
                shownDate(study.study_date),
                study.description,
                counted(study.instances, 'instance'),
              ]
                .filter(Boolean)
                .join(' · ')}
            </p>
            <Actions
              profile={profile}
              what="study"
              instances={study.instances}
              params={params}
              download="archiveStudyZip"
              file={`${uid}.zip`}
              remove="archiveStudyDelete"
              onRemoved={({ removed, failed }) => {
                const text = `Deleted ${counted(removed, 'instance')}.`
                if (!failed) return tell(text, { profile })
                tell(`${text} ${failed} couldn’t be deleted.`, here)
                found.reload()
              }}
            />
            <Send
              profile={profile}
              others={others}
              study={uid}
              instances={study.instances}
              onSent={(text, allGone) => {
                tell(text, allGone ? { profile } : here)
                if (!allGone) found.reload()
              }}
            />
            <DataTable
              columns={columns}
              rows={series}
              rowKey={(each) => each.series_uid}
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
