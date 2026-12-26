export function ProfilePicker({
  names,
  chosen,
  onChoose,
}: {
  names: string[]
  chosen: string
  onChoose: (name: string) => void
}) {
  return (
    <select aria-label="Profile" value={chosen} onChange={(event) => onChoose(event.target.value)}>
      {names.map((name) => (
        <option key={name}>{name}</option>
      ))}
    </select>
  )
}
