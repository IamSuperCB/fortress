import { isValidElement, memo, useMemo, useRef, type ReactNode } from 'react'
import ReactMarkdown, { type Components } from 'react-markdown'
import remarkGfm from 'remark-gfm'

import { target } from './links.ts'
import { Mermaid } from './Mermaid.tsx'
import { NoteImage } from './NoteImage.tsx'

interface Part {
  type: string
  value?: string
  children?: Part[]
}

/** What holds blocks, so HTML in it stands on lines of its own. */
const BLOCKS = new Set(['root', 'blockquote', 'listItem', 'footnoteDefinition'])

/**
 * The Rich editor writes an empty line as a `<br />` with nothing beside it, shown here as the
 * line it stands for. Any other HTML stays text.
 */
function emptyLines() {
  return function show(node: Part) {
    node.children?.forEach((child, index, all) => {
      const lone = child.type === 'html' && /^<br\s*\/?>$/i.test(child.value!.trim())
      if (!lone) show(child)
      else if (BLOCKS.has(node.type))
        all[index] = { type: 'paragraph', children: [{ type: 'break' }] }
      else if (all.length === 1) all[index] = { type: 'break' }
    })
  }
}

const PLUGINS = [remarkGfm, emptyLines]

/** A note as it reads. HTML written in it is not turned into elements. */
export const Preview = memo(function Preview({
  content,
  from,
  loadImage,
  onOpen,
}: {
  content: string
  /** The note's path, which its links start from. */
  from: string
  loadImage: (path: string) => Promise<Blob>
  onOpen: (path: string) => void
}) {
  // The list gives a new `onOpen` each time it draws. Were `components` to change with it, every
  // picture and diagram would be fetched and drawn again.
  const open = useRef(onOpen)
  open.current = onOpen
  const components = useMemo<Components>(
    () => ({
      a({ href = '', id, children }) {
        if (href.startsWith('#')) {
          // Within the page. The address after `#` says which page this is, so it stays.
          return (
            <a
              href={href}
              id={id}
              onClick={(event) => {
                event.preventDefault()
                document.getElementById(href.slice(1))?.scrollIntoView()
              }}
            >
              {children}
            </a>
          )
        }
        const to = target(from, href)
        if (to.kind === 'external') {
          return (
            <a href={to.address} target="_blank" rel="noopener noreferrer">
              {children}
            </a>
          )
        }
        if (to.kind === 'note') {
          return (
            <button className="link" onClick={() => open.current(to.path)}>
              {children}
            </button>
          )
        }
        return <span title={href}>{children}</span>
      },
      img({ src, alt = '' }) {
        const to = target(from, typeof src === 'string' ? src : '')
        if (to.kind === 'file') {
          return <NoteImage key={to.path} path={to.path} alt={alt} load={loadImage} />
        }
        // A picture fetched from elsewhere would tell its server who opened the note.
        return <span className="muted">[picture not shown: {alt || 'from elsewhere'}]</span>
      },
      pre({ children }) {
        if (isValidElement<{ className?: string; children?: ReactNode }>(children)) {
          if (children.props.className === 'language-mermaid') {
            return <Mermaid chart={String(children.props.children ?? '')} />
          }
        }
        return <pre>{children}</pre>
      },
    }),
    [from, loadImage],
  )
  return (
    <div className="preview">
      <ReactMarkdown remarkPlugins={PLUGINS} components={components}>
        {content}
      </ReactMarkdown>
    </div>
  )
})
