/** A line each for a fan and a shade. */
import { Slider } from './Slider.tsx'
import type { Fan, Shade, Speed } from './types.ts'

const SPEEDS: [Speed, string][] = [
  ['off', 'Off'],
  ['low', 'Low'],
  ['medium', 'Medium'],
  ['medium-high', 'Medium high'],
  ['high', 'High'],
]

export function FanLine({
  fan: { name, speed },
  onSpeed,
}: {
  fan: Fan
  onSpeed: (speed: Speed) => void
}) {
  return (
    <div className="lamp">
      <span>{name}</span>
      <select
        aria-label={`Speed of ${name}`}
        value={speed ?? ''}
        onChange={(event) => onSpeed(event.target.value as Speed)}
      >
        {speed === null && (
          <option value="" disabled>
            Speed not told
          </option>
        )}
        {SPEEDS.map(([value, label]) => (
          <option key={value} value={value}>
            {label}
          </option>
        ))}
      </select>
    </div>
  )
}

export function ShadeLine({
  shade: { name, position },
  onMove,
  onStop,
}: {
  shade: Shade
  /** To this far open, in percent. */
  onMove: (position: number) => void
  onStop: () => void
}) {
  return (
    <div className="lamp">
      <span>{name}</span>
      {position !== null && (
        <Slider label={`Position of ${name}`} min={0} value={position} onSet={onMove} />
      )}
      <span className="buttons" role="group" aria-label={name}>
        <button type="button" onClick={() => onMove(100)}>
          Open
        </button>
        <button type="button" onClick={onStop}>
          Stop
        </button>
        <button type="button" onClick={() => onMove(0)}>
          Close
        </button>
      </span>
    </div>
  )
}
