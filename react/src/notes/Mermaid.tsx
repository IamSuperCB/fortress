import { useEffect, useState, useSyncExternalStore } from 'react'

import { messageOf } from '../api.ts'
import { currentTheme, subscribeTheme } from '../theme.ts'
import { mermaidConfig, svgAddress } from './diagram.ts'

let drawn = 0

export function Mermaid({ chart }: { chart: string }) {
  const theme = useSyncExternalStore(subscribeTheme, currentTheme)
  const [shown, setShown] = useState<{ address?: string; problem?: string }>({})

  useEffect(() => {
    let current = true
    const draw = async () => {
      // Large, so loaded only for a note that has a diagram.
      const { default: mermaid } = await import('mermaid')
      mermaid.initialize(mermaidConfig(theme))
      drawn += 1
      const { svg } = await mermaid.render(`diagram-${drawn}`, chart)
      return svgAddress(svg)
    }
    draw().then(
      (address) => current && setShown({ address }),
      (error) => current && setShown({ problem: messageOf(error) }),
    )
    return () => {
      current = false
    }
  }, [chart, theme])

  if (shown.problem) {
    return (
      <figure>
        <pre>{chart}</pre>
        <figcaption className="problem">The diagram can’t be drawn: {shown.problem}</figcaption>
      </figure>
    )
  }
  if (!shown.address) return <p className="muted">Drawing the diagram…</p>
  return (
    <img
      className="diagram"
      src={shown.address}
      alt="Diagram"
      onError={() => setShown({ problem: 'its picture can’t be shown' })}
    />
  )
}
