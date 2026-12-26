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
import { editorViewCtx } from '@milkdown/kit/core'
import { uploadConfig } from '@milkdown/kit/plugin/upload'
import { imageSchema } from '@milkdown/kit/preset/commonmark'
import { $view } from '@milkdown/kit/utils'

export interface Picture {
  src: string
  alt: string
}

export interface RichOptions {
  content: string
  /** The address that shows a picture the note names. */
  show: (src: string) => string | Promise<string>
  /** Attach a picture to the note, or give `null` when it could not be. */
  upload: (file: File) => Promise<Picture | null>
  /** The note after an edit, a moment after the typing stops. */
  onChange: (markdown: string) => void
}

export interface Rich {
  ready: Promise<void>
  /** The note as the editor holds it now. */
  markdown: () => string
  /** Attach a picture and put it where the cursor is. */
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

export function createRich(root: HTMLElement, options: RichOptions): Rich {
  const crepe = new CrepeBuilder({ root, defaultValue: options.content, preserveSource: true })
  crepe.addFeature(toolbar).addFeature(linkTooltip).addFeature(listItem).addFeature(table)
  crepe.editor
    .config((ctx) => {
      // Pasted and dropped pictures: the default would write an address of this tab's memory.
      ctx.update(uploadConfig.key, (was) => ({
        ...was,
        uploader: async (files, schema) => {
          const nodes = []
          for (const file of Array.from(files)) {
            if (!file.type.startsWith('image/')) continue
            const picture = await options.upload(file)
            const node = picture && schema.nodes.image?.createAndFill({ ...picture })
            if (node) nodes.push(node)
          }
          return nodes
        },
      }))
    })
    .use(pictureView(options.show))
  crepe.on((listener) => listener.markdownUpdated((_, markdown) => options.onChange(markdown)))

  let made = false
  let gone = false
  let readOnly = false
  const ready = crepe.create().then(() => {
    made = true
    crepe.setReadonly(readOnly)
  })

  return {
    ready,
    markdown: () => (made && !gone ? crepe.getMarkdown() : options.content),
    async add(file) {
      const picture = await options.upload(file)
      if (!picture || !made || gone) return
      crepe.editor.action((ctx) => {
        const view = ctx.get(editorViewCtx)
        const node = imageSchema.type(ctx).createAndFill({ ...picture })
        if (node) view.dispatch(view.state.tr.replaceSelectionWith(node, false))
      })
    },
    setReadOnly(next) {
      readOnly = next
      if (made && !gone) crepe.setReadonly(next)
    },
    async destroy() {
      gone = true
      // One that is still being made is taken down once it is there.
      await ready.catch(() => {})
      await crepe.destroy()
    },
  }
}
