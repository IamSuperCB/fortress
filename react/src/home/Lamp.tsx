import { Slider } from './Slider.tsx'
import type { Change, Light } from './types.ts'

/** One line of a room or a light: its name, how bright it is, and whether it is on. */
export function Lamp({
  lamp: { name, on, brightness },
  heading = false,
  onChange,
}: {
  lamp: Light
  /** The line that heads a room. */
  heading?: boolean
  onChange: (change: Change) => void
}) {
  return (
    <div className="lamp">
      {heading ? <h4>{name}</h4> : <span>{name}</span>}
      {brightness !== null && (
        <Slider
          label={`Brightness of ${name}`}
          min={1}
          value={brightness}
          onSet={(brightness) => onChange({ brightness })}
        />
      )}
      <button
        type="button"
        role="switch"
        aria-checked={on}
        aria-label={name}
        onClick={() => onChange({ on: !on })}
      >
        {on ? 'On' : 'Off'}
      </button>
    </div>
  )
}
