function shown(value: unknown) {
  if (value === null || value === undefined || value === '') {
    return <span className="muted">not set</span>
  }
  if (typeof value === 'object') return <pre>{JSON.stringify(value, null, 2)}</pre>
  return <span>{String(value)}</span>
}

/** A table of an answer's fields. */
export function KeyValues({ values }: { values: object }) {
  return (
    <table className="key-values">
      <tbody>
        {Object.entries(values).map(([name, value]) => (
          <tr key={name}>
            <th scope="row">{name}</th>
            <td>{shown(value)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
