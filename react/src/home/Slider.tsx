import { useLayoutEffect, useRef, useState } from 'react'

/** A slider in percent that asks only where it is let go, and not all the way there. */
export function Slider({
  label,
  min,
  value,
  onSet,
}: {
  /** What it sets, such as "Brightness of Desk". */
  label: string
  min: number
  value: number
  onSet: (value: number) => void
}) {
  const input = useRef<HTMLInputElement>(null)
  const held = useRef(false)
  const [shown, setShown] = useState(value)
  const ask = useRef(onSet)
  ask.current = onSet
  const told = useRef(value)
  told.current = value
  /** The field as last set or asked. Read back, as a narrower range makes 0 read as 1. */
  const put = useRef('')

  function take(value: number) {
    input.current!.value = String(value)
    put.current = input.current!.value
    setShown(value)
  }

  // Both as the page is drawn: done a moment later, the first would undo a value put in between.
  // What the hub says moves the slider, but not from under a finger.
  useLayoutEffect(() => {
    if (!held.current) take(value)
  }, [value])

  useLayoutEffect(() => {
    const field = input.current!
    // React's `onChange` is the page's `input` event, sent all the way along a drag. The page's
    // own `change` is sent once, at the end of it.
    const letGo = () => {
      held.current = false
      // Nothing moved is waiting to be asked any more.
      put.current = field.value
      ask.current(Number(field.value))
    }
    field.addEventListener('change', letGo)
    return () => field.removeEventListener('change', letGo)
  }, [])

  const release = () => {
    held.current = false
    // Not moved, or moved back: nothing will be asked, and what the hub said meanwhile counts.
    // Moved: the page's `change` asks for it, and may come after this.
    if (input.current!.value === put.current) take(told.current)
  }
  return (
    <>
      <input
        ref={input}
        type="range"
        min={min}
        max={100}
        defaultValue={value}
        aria-label={label}
        onChange={(event) => setShown(Number(event.target.value))}
        onPointerDown={() => (held.current = true)}
        onPointerUp={release}
        onPointerCancel={release}
        onBlur={release}
      />
      <span className="percent">{shown}%</span>
    </>
  )
}
