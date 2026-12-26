import { useEffect, useImperativeHandle, useRef, useState, type Ref } from 'react'
import '@milkdown/crepe/theme/common/prosemirror.css'
import '@milkdown/crepe/theme/common/reset.css'
import '@milkdown/crepe/theme/common/link-tooltip.css'
import '@milkdown/crepe/theme/common/list-item.css'
import '@milkdown/crepe/theme/common/table.css'
import '@milkdown/crepe/theme/common/toolbar.css'

import { target } from './links.ts'
import { createRich, type Picture, type Rich } from './rich.ts'

export interface RichHandle {
  /** The note as the editor holds it, ahead of what it has reported. */
  markdown: () => string
  add: (file: File) => Promise<void>
}

const NOT_SHOWN = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(
  '<svg xmlns="http://www.w3.org/2000/svg" width="150" height="24">' +
    '<text x="2" y="16" font-size="13" fill="#888">[picture not shown]</text></svg>',
)}`

export default function RichEditor({
  ref,
  content,
  from,
  readOnly,
  loadImage,
  upload,
  onChange,
}: {
  ref: Ref<RichHandle>
  content: string
  /** The note's path, which its pictures start from. */
  from: string
  readOnly: boolean
  loadImage: (path: string) => Promise<Blob>
  upload: (file: File) => Promise<Picture | null>
  onChange: (markdown: string) => void
}) {
  const root = useRef<HTMLDivElement>(null)
  const editor = useRef<Rich | null>(null)
  /** The text that this editor and the note's view last agreed on. */
  const known = useRef(content)
  const replaced = useRef(false)
  const [generation, setGeneration] = useState(0)
  const [failed, setFailed] = useState<unknown>(null)
  const latest = useRef({ loadImage, upload, onChange })
  latest.current = { loadImage, upload, onChange }

  // Text that changed from outside, as by discarding, starts the editor over.
  useEffect(() => {
    if (content === known.current) return
    known.current = content
    replaced.current = true
    setGeneration((was) => was + 1)
  }, [content])

  useEffect(() => {
    const host = (root.current as HTMLDivElement).appendChild(document.createElement('div'))
    const pictures: string[] = []
    const shown = new Map<string, Promise<string>>()
    const fetched = async (path: string) => {
      try {
        const address = URL.createObjectURL(await latest.current.loadImage(path))
        pictures.push(address)
        return address
      } catch {
        return NOT_SHOWN
      }
    }
    const report = (markdown: string) => {
      if (markdown === known.current) return
      known.current = markdown
      latest.current.onChange(markdown)
    }
    const made = createRich(host, {
      content: known.current,
      show(src) {
        const to = target(from, src)
        // A picture fetched from elsewhere would tell its server who opened the note.
        if (to.kind !== 'file') return NOT_SHOWN
        const found = shown.get(to.path) ?? fetched(to.path)
        shown.set(to.path, found)
        return found
      },
      upload: (file) => latest.current.upload(file),
      onChange: report,
    })
    made.ready.catch(setFailed)
    editor.current = made
    replaced.current = false
    return () => {
      // What it has not reported yet is kept, unless other text took its place.
      if (!replaced.current) report(made.markdown())
      void made.destroy().finally(() => host.remove())
      for (const address of pictures) URL.revokeObjectURL(address)
    }
  }, [generation, from])

  useEffect(() => editor.current?.setReadOnly(readOnly), [readOnly, generation])

  useImperativeHandle(
    ref,
    () => ({
      markdown: () => editor.current?.markdown() ?? known.current,
      add: async (file) => editor.current?.add(file),
    }),
    [],
  )

  // For the boundary above, which offers the plain editor instead.
  if (failed) throw failed
  return <div className="rich" ref={root} />
}
