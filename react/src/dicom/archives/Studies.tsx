import { useEffect, useState } from 'react'

import { api } from '../../api.ts'
import { Loadable } from '../../Loadable.tsx'
import { Notice } from '../../Notice.tsx'
import { useApiResource } from '../../useApiResource.ts'
import { DataTable, type Column } from './DataTable.tsx'
import {
  address,
  counted,
  shownDate,
  type Search,
  type Studies as Found,
  type Study,
  type Table,
} from './state.ts'

const BOXES: [keyof Search, string][] = [
  ['patient_name', 'Patient name'],
  ['patient_id', 'Patient ID'],
  ['accession_number', 'Accession number'],
  ['modality', 'Modality'],
  ['date', 'Study date'],
]

/** A value once it has stopped changing: what is typed is sent after it, not at each letter. */
function useSettled<T>(value: T): T {
  const [settled, setSettled] = useState(value)
  useEffect(() => {
    const timer = setTimeout(() => setSettled(value), 250)
    return () => clearTimeout(timer)
  }, [value])
  return settled
}

/** The studies of a profile's archive, a page at a time. */
export function Studies({
  profile,
  search,
  onSearch,
  table,
}: {
  profile: string
  search: Search
  onSearch: (search: Search) => void
  table: Table
}) {
  const { sort, descending, page, size, late } = table
  const body = { ...useSettled(search), sort, descending, page, size }
  const found = useApiResource(
    `studies ${profile} ${JSON.stringify(body)} ${late}`,
    // In the body: a patient's name in an address would be kept by logs.
    () => api<Found>('archiveStudies', { params: { profile }, body }),
    `studies ${profile}`,
  )
  const columns: Column<Study>[] = [
    {
      key: 'patient_name',
      label: 'Patient',
      cell: (study) => (
        <a href={address({ profile, study: study.study_uid })}>
          {study.patient_name || '(no name)'}
        </a>
      ),
    },
    { key: 'patient_id', label: 'ID', cell: (study) => study.patient_id },
    { key: 'accession_number', label: 'Accession', cell: (study) => study.accession_number },
    { key: 'study_date', label: 'Date', cell: (study) => shownDate(study.study_date) },
    { key: 'description', label: 'Description', cell: (study) => study.description },
    { key: 'modalities', label: 'Modalities', cell: (study) => study.modalities.join(', ') },
    { key: 'series', label: 'Series', cell: (study) => study.series },
    { key: 'instances', label: 'Instances', cell: (study) => study.instances },
  ]
  return (
    <Loadable resource={found}>
      {({ studies, total, all, page, left_out }) => (
        <>
          {left_out > 0 && (
            <Notice kind="warning">
              {counted(left_out, 'file')} of the archive can’t be listed: unreadable, or without a
              study or series UID.
            </Notice>
          )}
          {all === 0 ? (
            <p className="muted">The archive of {profile} holds no study.</p>
          ) : (
            <>
              <div className="adding">
                {BOXES.map(([name, label]) => (
                  <input
                    key={name}
                    aria-label={label}
                    placeholder={label}
                    maxLength={200}
                    value={search[name]}
                    onChange={(event) => onSearch({ ...search, [name]: event.target.value })}
                  />
                ))}
              </div>
              <DataTable
                columns={columns}
                rows={studies}
                rowKey={(study) => study.study_uid}
                table={table}
                total={total}
                page={page}
                waiting={found.waiting}
              />
              {total === 0 && <p className="muted">No study matches.</p>}
            </>
          )}
        </>
      )}
    </Loadable>
  )
}
