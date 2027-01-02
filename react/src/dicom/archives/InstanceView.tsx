import { useCallback, useState } from 'react'

import { api } from '../../api.ts'
import { Loadable } from '../../Loadable.tsx'
import { NoteImage } from '../../notes/NoteImage.tsx'
import { useApiResource } from '../../useApiResource.ts'
import { Actions } from './Actions.tsx'
import { DataTable, type Column } from './DataTable.tsx'
import {
  seriesName,
  type Fail,
  type Line,
  type SeriesDetail,
  type Table,
  type Tags,
  type Tell,
} from './state.ts'
import { Trail } from './Trail.tsx'

/** A frame of an image, with the others a step away. */
function Picture({ profile, uid, frames }: { profile: string; uid: string; frames: number }) {
  const [frame, setFrame] = useState(0)
  const load = useCallback(
    (frame: string) =>
      api<Blob>('archiveImage', {
        params: { profile, instance_uid: uid },
        query: { frame },
        as: 'blob',
      }),
    [profile, uid],
  )
  const show = (next: number) => setFrame(Math.min(Math.max(next, 0), frames - 1))
  return (
    <div className="picture">
      {frames > 1 && (
        <div className="actions">
          <button onClick={() => show(frame - 1)} disabled={frame === 0}>
            Previous
          </button>
          <label>
            Frame{' '}
            <input
              type="number"
              min={1}
              max={frames}
              value={frame + 1}
              onChange={(event) => show((Number(event.target.value) || 1) - 1)}
            />{' '}
            of {frames}
          </label>
          <button onClick={() => show(frame + 1)} disabled={frame === frames - 1}>
            Next
          </button>
        </div>
      )}
      <NoteImage path={String(frame)} alt="The image" load={load} />
    </div>
  )
}

const TAG_COLUMNS: Column<Line>[] = [
  {
    key: 'tag',
    label: 'Tag',
    cell: (line) => <span style={{ paddingLeft: `${line.depth}rem` }}>{line.tag}</span>,
  },
  { key: 'name', label: 'Name', cell: (line) => line.name },
  { key: 'vr', label: 'VR', cell: (line) => line.vr },
  { key: 'value', label: 'Value', cell: (line) => line.value },
]

/** A page of an instance's elements. */
function Elements({ profile, uid, table }: { profile: string; uid: string; table: Table }) {
  const { sort, descending, page, size } = table
  const query = { sort, descending, page, size }
  const found = useApiResource(
    `tags ${profile} ${uid} ${JSON.stringify(query)}`,
    () => api<Tags>('archiveInstanceTags', { params: { profile, instance_uid: uid }, query }),
    `tags ${profile} ${uid}`,
  )
  return (
    <Loadable resource={found}>
      {({ lines, total, page }) => (
        <DataTable
          columns={TAG_COLUMNS}
          rows={lines}
          rowKey={(_, index) => index}
          table={table}
          total={total}
          page={page}
          waiting={found.waiting}
        />
      )}
    </Loadable>
  )
}

/** An instance: its image and what it says. */
export function InstanceView({
  profile,
  study,
  series,
  uid,
  tell,
  fail,
  table,
}: {
  profile: string
  study: string
  series: string
  uid: string
  tell: Tell
  fail: Fail
  /** Of the DICOM tags. */
  table: Table
}) {
  const params = { profile, instance_uid: uid }
  const found = useApiResource(`instance ${profile} ${uid}`, () =>
    api<{ frames: number }>('archiveInstance', { params }),
  )
  // For the way back up, and where to go once this is deleted.
  const within = useApiResource(`series ${profile} ${study} ${series}`, () =>
    api<SeriesDetail>('archiveSeries', {
      params: { profile, study_uid: study, series_uid: series },
      query: { size: 1 },
    }),
  )
  const above = () => {
    const left = within.data
    if (left && left.series.instances > 1) return { profile, study, series }
    return left && left.study.series > 1 ? { profile, study } : { profile }
  }
  return (
    <>
      <Trail
        steps={[
          { label: 'Studies', to: { profile } },
          { label: within.data?.study.patient_name || 'Study', to: { profile, study } },
          { label: seriesName(within.data?.series), to: { profile, study, series } },
          { label: uid },
        ]}
      />
      <Loadable resource={found}>
        {({ frames }) => (
          <>
            <Actions
              fail={fail}
              profile={profile}
              what="instance"
              instances={1}
              params={params}
              download="archiveFile"
              file={`${uid}.dcm`}
              remove="archiveInstanceDelete"
              onRemoved={({ failed }) => {
                if (!failed) return tell('Deleted the instance.', above())
                tell('It couldn’t be deleted.', { profile, study, series, instance: uid })
              }}
            />
            {frames > 0 ? (
              <Picture profile={profile} uid={uid} frames={frames} />
            ) : (
              <p className="muted">This instance holds no image.</p>
            )}
            <h3>DICOM tags</h3>
            <Elements profile={profile} uid={uid} table={table} />
          </>
        )}
      </Loadable>
    </>
  )
}
