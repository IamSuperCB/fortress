/**
 * The Rich editor: Milkdown, told to keep the text it was given, so that what was not edited is
 * not rewritten. It is assembled from the parts used, without the picture block, which would put
 * a zoom ratio in a picture's alternative text.
 */
import { CrepeBuilder } from '@milkdown/crepe/builder'
import { linkTooltip } from '@milkdown/crepe/feature/link-tooltip'
import { listItem } from '@milkdown/crepe/feature/list-item'
import { table } from '@milkdown/crepe/feature/table'
import { toolbar } from '@milkdown/crepe/feature/toolbar'
import { editorViewCtx, editorViewOptionsCtx, schemaCtx } from '@milkdown/kit/core'
import { listenerConfigCtx, listenerCtx } from '@milkdown/kit/plugin/listener'
import { uploadConfig } from '@milkdown/kit/plugin/upload'
import { imageSchema } from '@milkdown/kit/preset/commonmark'
import { DOMSerializer, type Schema } from '@milkdown/kit/prose/model'
import { Plugin, PluginKey } from '@milkdown/kit/prose/state'
import { $prose, $view } from '@milkdown/kit/utils'

import { isPicture, lonePicture } from './clipboard.ts'

export interface Picture {
  src: string
  alt: string
  /** The Markdown that names it, for when the editor can't put it in itself. */
  link: string
}

export interface RichOptions {
  content: string
  /** The address that shows a picture the note names. */
  show: (src: string) => string | Promise<string>
  /** Attach a picture to the note, or give `null` when it could not be. */
  upload: (file: File) => Promise<Picture | null>
  /** A picture attached after the editor was taken down, for whoever keeps the note to put in. */
  late: (picture: Picture) => void
  /** The note after an edit, a moment after the typing stops: longer for a large note. */
  onChange: (markdown: string) => void
}

export interface Rich {
  ready: Promise<void>
  /** The note as the editor holds it now. */
  markdown: () => string
  /** Call `onChange` now if an edit is still waiting for the typing to stop. Else do nothing. */
  flush: () => void
  /**
   * Attach a picture and put it where the cursor is as this is asked, or at the end if it was
   * never put anywhere.
   */
  add: (file: File) => Promise<void>
  setReadOnly: (readOnly: boolean) => void
  destroy: () => Promise<void>
}

/**
 * A picture of the note. Its element is given an address only once `show` has one: the address
 * the note names must not reach the page, which would fetch it. (The library's own picture
 * component sets it first and replaces it later.)
 */
function pictureView(show: RichOptions['show']) {
  return $view(imageSchema.node, () => (node) => {
    const dom = document.createElement('img')
    let named = ''
    const take = ({ src, alt, title }: Record<string, string>) => {
      dom.alt = alt ?? ''
      dom.title = title ?? ''
      if (src === named) return
      named = src ?? ''
      dom.removeAttribute('src')
      const asked = named
      void Promise.resolve(show(asked)).then((address) => {
        if (asked === named) dom.src = address
      })
    }
    take(node.attrs as Record<string, string>)
    return {
      dom,
      update(next) {
        if (next.type !== node.type) return false
        take(next.attrs as Record<string, string>)
        return true
      },
    }
  })
}

/** Writing out a note longer than this holds the page up, so it waits for a longer pause. */
const LARGE = 20_000

/**
 * The library turns pasted Markdown into elements on its way into the note. In the page's own
 * document a picture's element asks for its address as soon as it has one, so these are made in a
 * document apart, which asks for nothing.
 */
function makeApart(schema: Schema) {
  const serializer = DOMSerializer.fromSchema(schema)
  const apart = document.implementation.createHTMLDocument()
  const serialize = serializer.serializeFragment.bind(serializer)
  serializer.serializeFragment = (fragment, options, target) =>
    serialize(fragment, { document: apart, ...options }, target)
}

/**
 * Where pictures on their way are to go, in the order they were asked for. `null` is the end of
 * the note.
 */
type Places = Map<symbol, number | null>

const PLACES = new PluginKey<Places>('places')

/** Keeps each place after the text it was after, while the note changes around it. */
const keepPlaces = $prose(
  () =>
    new Plugin<Places>({
      key: PLACES,
      state: {
        init: () => new Map(),
        apply(tr, was) {
          const now: Places = new Map()
          for (const [id, at] of was) now.set(id, at === null ? null : tr.mapping.map(at, -1))
          const change = tr.getMeta(PLACES) as ((places: Places) => void) | undefined
          change?.(now)
          return now
        },
      },
    }),
)

export function createRich(root: HTMLElement, options: RichOptions): Rich {
  let made = false
  let gone = false
  let readOnly = false
  /** Whether the cursor was here when the editor last stopped taking edits. */
  let cursor = false
  /** Whether anyone has put the cursor anywhere. Until then, where it is says nothing. */
  let pointed = false
  const crepe = new CrepeBuilder({ root, defaultValue: options.content, preserveSource: true })

  /** Remember, for each picture about to be uploaded, where it was asked for. */
  function mark(asked: symbol[]) {
    if (!made || gone) return
    crepe.editor.action((ctx) => {
      const view = ctx.get(editorViewCtx)
      const at = pointed ? view.state.selection.to : null
      view.dispatch(
        view.state.tr.setMeta(PLACES, (places: Places) => {
          for (const id of asked) places.set(id, at)
        }),
      )
    })
  }

  /** Put a picture at the place remembered for it, replacing nothing. With none, only forget. */
  function put(id: symbol, picture: Picture | null) {
    crepe.editor.action((ctx) => {
      const view = ctx.get(editorViewCtx)
      const { doc, schema, tr } = view.state
      const asked = PLACES.getState(view.state)?.get(id) ?? null
      const node =
        picture && imageSchema.type(ctx).createAndFill({ src: picture.src, alt: picture.alt })
      // At the end, an empty last line takes it.
      const blank = doc.lastChild?.type.name === 'paragraph' && !doc.lastChild.content.size
      const at = asked ?? doc.content.size - (blank ? 1 : 0)
      let after = asked
      if (node) {
        const $at = doc.resolve(at)
        if ($at.parent.canReplaceWith($at.index(), $at.index(), node.type)) {
          tr.insert(at, node)
          after = at + node.nodeSize
        } else {
          // Between blocks, or in code, where no picture can be: a paragraph of its own.
          const outside = $at.parent.isTextblock ? $at.after() : at
          tr.insert(outside, schema.nodes.paragraph!.create(null, node))
          after = outside + 1 + node.nodeSize
        }
      }
      view.dispatch(
        tr.setMeta(PLACES, (places: Places) => {
          // Those asked for at the same place keep their order around this one.
          let later = false
          for (const [other, theirs] of places) {
            if (other === id) later = true
            else if (theirs !== asked) continue
            else if (later) places.set(other, after)
            // Not at the end any more, which is now after this one.
            else if (node && asked === null) places.set(other, at)
          }
          places.delete(id)
        }),
      )
    })
    // Told at once, so that the note counts as changed from then on.
    flush()
  }

  /** Attach pictures, one after the other, where the cursor is now. */
  async function attach(files: File[]): Promise<void> {
    // Asked now, as the cursor may be anywhere once an upload ends.
    const asked = files.map((file) => ({ file, id: Symbol() }))
    mark(asked.map(({ id }) => id))
    for (const { file, id } of asked) {
      const picture = await options.upload(file)
      // An editor that is still being made takes it once it is there.
      await ready.catch(() => {})
      if (made && !gone) put(id, picture)
      else if (picture) options.late(picture)
    }
  }

  crepe.addFeature(toolbar).addFeature(linkTooltip).addFeature(listItem).addFeature(table)
  crepe.editor
    .config((ctx) => {
      const debounce = options.content.length > LARGE ? 1000 : 200
      ctx.update(listenerConfigCtx, (was) => ({ ...was, debounce }))
      // Pasted and dropped pictures: the default would write an address of this tab's memory.
      ctx.update(uploadConfig.key, (was) => ({
        ...was,
        uploader: async (files, schema) => {
          const pictures: Picture[] = []
          for (const file of Array.from(files)) {
            if (!isPicture(file)) continue
            const picture = await options.upload(file)
            if (picture) pictures.push(picture)
          }
          if (gone) {
            pictures.forEach(options.late)
            // The library would write them into the editor that is gone: it is never told.
            return new Promise<never>(() => {})
          }
          // The library puts them in next: told at once, as with `put`.
          setTimeout(() => flush())
          return pictures.flatMap(
            ({ src, alt }) => schema.nodes.image?.createAndFill({ src, alt }) ?? [],
          )
        },
      }))
      // The library pastes HTML rather than a file beside it, and "Copy image" puts both there:
      // the HTML points at the other site. Office apps put a picture of what they copy beside
      // its HTML, so the file is taken only when the HTML is nothing but a picture. Asked here,
      // as this comes before the library's own handling of a paste.
      ctx.update(editorViewOptionsCtx, (was) => ({
        ...was,
        handleDOMEvents: {
          ...was.handleDOMEvents,
          focus: () => {
            pointed = true
            return false
          },
          // A browser adds a picture's file to its drag, which the library would upload again
          // where it is dropped. Without the file, the picture is moved.
          dragstart: (_, { dataTransfer }) => {
            dataTransfer?.items.clear()
            return false
          },
        },
        handlePaste: (_, { clipboardData }) => {
          pointed = true
          const files = Array.from(clipboardData?.files ?? []).filter(isPicture)
          if (!files.length || !lonePicture(clipboardData?.getData('text/html') ?? '')) return false
          void attach(files)
          return true
        },
      }))
    })
    .use(keepPlaces)
    .use(pictureView(options.show))
  /** Report what is waiting. The library does nothing when nothing is. */
  const flush = () => {
    if (made && !gone) crepe.editor.action((ctx) => ctx.get(listenerCtx).flush())
  }
  crepe.on((listener) => {
    listener.markdownUpdated((_, markdown) => options.onChange(markdown))
    // A button beside the editor, as "Done" is, then knows of what was typed before it.
    listener.blur(flush)
  })

  const ready = crepe.create().then(() => {
    made = true
    crepe.editor.action((ctx) => makeApart(ctx.get(schemaCtx)))
    crepe.setReadonly(readOnly)
  })

  return {
    ready,
    markdown: () => (made && !gone ? crepe.getMarkdown() : options.content),
    flush,
    add: (file) => attach([file]),
    setReadOnly(next) {
      const was = readOnly
      readOnly = next
      if (!made || gone) return
      crepe.editor.action((ctx) => {
        const view = ctx.get(editorViewCtx)
        // A browser takes the cursor out of what can't be edited, so it is put back after,
        // unless it has gone somewhere else meanwhile.
        if (next && !was) cursor = view.hasFocus()
        crepe.setReadonly(next)
        if (!next && was && cursor && document.activeElement === document.body) view.focus()
      })
    },
    async destroy() {
      gone = true
      // One that is still being made is taken down once it is there.
      await ready.catch(() => {})
      await crepe.destroy()
    },
  }
}
