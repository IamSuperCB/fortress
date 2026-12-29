import { address, type Place } from './state.ts'

/** The way back up from what is shown. */
export function Trail({ steps }: { steps: { label: string; to?: Place }[] }) {
  return (
    <p className="trail">
      {steps.map(({ label, to }, index) => (
        <span key={index}>
          {index > 0 && ' / '}
          {to ? <a href={address(to)}>{label}</a> : label}
        </span>
      ))}
    </p>
  )
}
