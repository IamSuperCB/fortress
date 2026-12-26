import { useEffect, useState } from 'react'

import { messageOf } from '../api.ts'

/** A picture of a note, which is fetched with the token and shown from memory. */
export function NoteImage({
  path,
  alt,
  load,
}: {
  path: string
  alt: string
  load: (path: string) => Promise<Blob>
}) {
  const [shown, setShown] = useState<{ address?: string; problem?: string }>({})

  useEffect(() => {
    let current = true
    let address = ''
    load(path).then(
      (picture) => {
        if (!current) return
        address = URL.createObjectURL(picture)
        setShown({ address })
      },
      (error) => current && setShown({ problem: messageOf(error) }),
    )
    return () => {
      current = false
      if (address) URL.revokeObjectURL(address)
    }
  }, [path, load])

  if (shown.problem) {
    return (
      <span className="muted">
        [{alt || path}: {shown.problem}]
      </span>
    )
  }
  return shown.address ? <img src={shown.address} alt={alt} /> : <span className="muted">…</span>
}
