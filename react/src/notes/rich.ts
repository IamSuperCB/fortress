/**
 * The Rich editor: Milkdown, told to keep the text it was given, so that what was not edited is
 * not rewritten. It is assembled from the parts used, without the picture block, which would put
 * a zoom ratio in a picture's alternative text.
 */
import { CrepeBuilder } from '@milkdown/crepe/builder'
import { blockEdit } from '@milkdown/crepe/feature/block-edit'
import { cursor as dropCursor } from '@milkdown/crepe/feature/cursor'
import { linkTooltip } from '@milkdown/crepe/feature/link-tooltip'
import { listItem } from '@milkdown/crepe/feature/list-item'
import { placeholder } from '@milkdown/crepe/feature/placeholder'
import { table } from '@milkdown/crepe/feature/table'
import { toolbar } from '@milkdown/crepe/feature/toolbar'
import { editorViewCtx, editorViewOptionsCtx, schemaCtx } from '@milkdown/kit/core'
import type { Ctx } from '@milkdown/kit/ctx'
import { listenerConfigCtx, listenerCtx } from '@milkdown/kit/plugin/listener'
import { uploadConfig } from '@milkdown/kit/plugin/upload'
import { imageSchema } from '@milkdown/kit/preset/commonmark'
import { DOMSerializer, type Schema } from '@milkdown/kit/prose/model'
import { Plugin, PluginKey, Selection, type EditorState } from '@milkdown/kit/prose/state'
import { Decoration, DecorationSet } from '@milkdown/kit/prose/view'
import { $prose, $view } from '@milkdown/kit/utils'

import { isPicture, lonePicture } from './clipboard.ts'
import {
  commandFor,
  formatAt,
  holdRules,
  keepWhole,
  nameLanguage,
  replaceInlineCode,
  UNPLACED,
  type Action,
  type Format,
} from './format.ts'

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
  /** Which Markdown the cursor is in, each time that changes. */
  onFormat?: (format: Format) => void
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
  /**
   * Change the Markdown at the cursor and put the cursor back in the editor, or, with the focus
   * `left` for something else, let it stay there and report the change at once. With no cursor put
   * yet, it is the end of the note that changes. Nothing happens while the editor takes no edits.
   */
  apply: (action: Action, left?: boolean) => void
  /**
   * Name the language of the code block the cursor is in, `''` for none, without taking the focus.
   * Nothing happens outside one, or while the editor takes no edits.
   */
  setLanguage: (language: string) => void
  /** Put the cursor back in the editor. */
  focus: () => void
  setReadOnly: (readOnly: boolean) => void
  /**
   * Other text has taken this editor's place: take nothing more from it, though it is up until
   * `destroy`. A picture still on its way goes to `late`.
   */
  retire: () => void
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

/** What stands where a picture will be. */
function onItsWay(): HTMLElement {
  const mark = document.createElement('span')
  mark.textContent = 'Upload in progress...'
  return mark
}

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
      props: {
        decorations(state) {
          const places = [...(PLACES.getState(state)?.values() ?? [])]
          const end = state.doc.content.size
          return DecorationSet.create(
            state.doc,
            places.map((at) => Decoration.widget(at ?? end, onItsWay)),
          )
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
  /** What `onFormat` was last told. */
  let told = JSON.stringify(UNPLACED)

  function tell(ctx: Ctx, state: EditorState) {
    if (gone || !options.onFormat) return
    const format = pointed ? formatAt(ctx, state) : UNPLACED
    const now = JSON.stringify(format)
    if (now === told) return
    told = now
    options.onFormat(format)
  }

  const watchFormat = $prose(
    (ctx) => new Plugin({ view: () => ({ update: (view) => tell(ctx, view.state) }) }),
  )

  /** Remember, for each picture about to be uploaded, where it is to go. */
  function mark(asked: symbol[], where?: number) {
    if (!made || gone) return
    crepe.editor.action((ctx) => {
      const view = ctx.get(editorViewCtx)
      const at = where ?? (pointed ? view.state.selection.to : null)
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

  /** Attach pictures, one after the other, at `where` or else where the cursor is now. */
  async function attach(files: File[], where?: number): Promise<void> {
    // Asked now, as the cursor may be anywhere once an upload ends.
    const asked = files.map((file) => ({ file, id: Symbol() }))
    mark(
      asked.map(({ id }) => id),
      where,
    )
    for (const { file, id } of asked) {
      const picture = await options.upload(file)
      // An editor that is still being made takes it once it is there.
      await ready.catch(() => {})
      if (made && !gone) put(id, picture)
      else if (picture) options.late(picture)
    }
  }

  crepe
    .addFeature(toolbar)
    .addFeature(linkTooltip)
    .addFeature(listItem)
    .addFeature(table)
    // The handles beside a block and the "/" menu, which offers only what is switched on here.
    .addFeature(blockEdit, { blockHandle: { getOffset: () => 8 } })
    .addFeature(placeholder, { text: 'Type / for blocks' })
    // The line showing where a dragged block will land. The cursor stays the browser's own.
    .addFeature(dropCursor, { virtual: false })
  crepe.editor
    .config((ctx) => {
      const debounce = options.content.length > LARGE ? 1000 : 200
      ctx.update(listenerConfigCtx, (was) => ({ ...was, debounce }))
      // Pictures are taken below, before the library's own upload, which forgets one if the
      // text around its place is replaced meanwhile. What reaches it is no picture, and its
      // default would write an address of this tab's memory for one.
      ctx.update(uploadConfig.key, (was) => ({ ...was, uploader: async () => [] }))
      // "Copy image" puts a file and HTML there, and the HTML points at the other site. Office
      // apps put a picture of what they copy beside its HTML, so a pasted file is taken only
      // when the HTML is nothing but a picture, or is not there.
      ctx.update(editorViewOptionsCtx, (was) => ({
        ...was,
        handleDOMEvents: {
          ...was.handleDOMEvents,
          focus: (view) => {
            pointed = true
            tell(ctx, view.state)
            return false
          },
          // A browser adds a picture's file to its drag, which the library would upload again
          // where it is dropped. Without the file, the picture is moved.
          dragstart: (_, { dataTransfer }) => {
            dataTransfer?.items.clear()
            return false
          },
        },
        handleKeyDown: keepWhole,
        handlePaste: (_, { clipboardData }) => {
          pointed = true
          const files = Array.from(clipboardData?.files ?? []).filter(isPicture)
          const html = clipboardData?.getData('text/html') ?? ''
          if (!files.length || (html && !lonePicture(html))) return false
          void attach(files)
          return true
        },
        handleDrop: (view, event, _, moved) => {
          const files = Array.from(event.dataTransfer?.files ?? []).filter(isPicture)
          if (moved || !files.length) return false
          pointed = true
          void attach(files, view.posAtCoords({ left: event.clientX, top: event.clientY })?.pos)
          return true
        },
      }))
    })
    .use(keepPlaces)
    .use(pictureView(options.show))
    .use(watchFormat)
  /** Report what is waiting. The library does nothing when nothing is. */
  const flush = () => {
    if (made && !gone) crepe.editor.action((ctx) => ctx.get(listenerCtx).flush())
  }
  crepe.on((listener) => {
    // The pause that one which was retired is waiting out can still end.
    listener.markdownUpdated((_, markdown) => {
      if (!gone) options.onChange(markdown)
    })
    // A button beside the editor, as "Done" is, then knows of what was typed before it.
    listener.blur(flush)
  })

  const ready = crepe.create().then(() => {
    made = true
    crepe.editor.action((ctx) => {
      const schema = ctx.get(schemaCtx)
      makeApart(schema)
      // Says which node is a line break, so that a block changed to or from code keeps its
      // lines. The library leaves it unsaid, and then runs them together.
      schema.linebreakReplacement = schema.nodes.hardbreak ?? null
      holdRules(ctx)
      replaceInlineCode(ctx)
    })
    crepe.setReadonly(readOnly)
  })

  return {
    ready,
    markdown: () => (made && !gone ? crepe.getMarkdown() : options.content),
    flush,
    add: (file) => attach([file]),
    apply(action, left) {
      if (!made || gone || readOnly) return
      crepe.editor.action((ctx) => {
        const view = ctx.get(editorViewCtx)
        // As a picture does: with no cursor put yet, at the end.
        if (!pointed) view.dispatch(view.state.tr.setSelection(Selection.atEnd(view.state.doc)))
        pointed = true
        if (!left) view.focus()
        commandFor(ctx, action)(view.state, view.dispatch, view)
      })
      if (left) flush()
    },
    setLanguage(language) {
      if (!made || gone || readOnly || !pointed) return
      crepe.editor.action((ctx) => {
        const view = ctx.get(editorViewCtx)
        nameLanguage(ctx, language)(view.state, view.dispatch, view)
      })
    },
    focus() {
      if (made && !gone) crepe.editor.action((ctx) => ctx.get(editorViewCtx).focus())
    },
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
    retire() {
      gone = true
    },
    async destroy() {
      gone = true
      // One that is still being made is taken down once it is there.
      await ready.catch(() => {})
      await crepe.destroy()
    },
  }
}
