import type { ReactNode } from 'react'

import { pageNumbers, ROWS, type Table } from './state.ts'

export interface Column<Row> {
  /** What the server sorts by. */
  key: string
  label: string
  cell: (row: Row) => ReactNode
}

/** A page of a list, sorted by the column whose heading was clicked, with its other pages. */
export function DataTable<Row>({
  columns,
  rows,
  rowKey,
  table,
  total,
  page,
  waiting,
}: {
  columns: Column<Row>[]
  rows: Row[]
  rowKey: (row: Row, index: number) => string | number
  table: Table
  /** Of the whole list. */
  total: number
  /** The one `rows` are of: the last, where one past it was asked for. */
  page: number
  waiting: boolean
}) {
  return (
    <>
      <div className="wide">
        <table className="list" aria-busy={waiting}>
          <thead>
            <tr>
              {columns.map(({ key, label }) => {
                const sorted = table.sort === key
                const way = table.descending ? 'descending' : 'ascending'
                return (
                  <th key={key} aria-sort={sorted ? way : undefined}>
                    <button type="button" className="link" onClick={() => table.onSort(key)}>
                      {label}
                      {sorted && <span aria-hidden="true">{table.descending ? ' ▼' : ' ▲'}</span>}
                    </button>
                  </th>
                )
              })}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, index) => (
              <tr key={rowKey(row, index)}>
                {columns.map((column) => (
                  <td key={column.key}>{column.cell(row)}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Pager table={table} total={total} page={page} />
    </>
  )
}

/** How many rows a page has, and the pages to go to. Nothing where one page always holds all. */
function Pager({ table, total, page }: { table: Table; total: number; page: number }) {
  if (total <= ROWS[0]!) return null
  const pages = Math.ceil(total / table.size)
  return (
    <div className="pager">
      <label>
        Rows{' '}
        <select value={table.size} onChange={(event) => table.onSize(Number(event.target.value))}>
          {ROWS.map((rows) => (
            <option key={rows}>{rows}</option>
          ))}
        </select>
      </label>
      <div role="group" aria-label="Pages">
        <button
          type="button"
          aria-label="Previous page"
          disabled={page <= 1}
          onClick={() => table.onPage(page - 1)}
        >
          ‹
        </button>
        {pageNumbers(page, pages).map((number, index) =>
          number === null ? (
            <span key={`gap ${index}`}>…</span>
          ) : (
            <button
              type="button"
              key={number}
              aria-current={number === page ? 'page' : undefined}
              onClick={() => table.onPage(number)}
            >
              {number}
            </button>
          ),
        )}
        <button
          type="button"
          aria-label="Next page"
          disabled={page >= pages}
          onClick={() => table.onPage(page + 1)}
        >
          ›
        </button>
      </div>
    </div>
  )
}
