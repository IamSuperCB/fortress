/**
 * What the Rich editor's formatting bar shows and does: which Markdown the cursor is in, and the
 * commands that change it. They are the editor's own, as its menus and shortcuts use them, except
 * where one of those would lose text.
 */
import { toggleLinkCommand } from '@milkdown/kit/component/link-tooltip'
import { commandsCtx } from '@milkdown/kit/core'
import type { Ctx } from '@milkdown/kit/ctx'
import {
  codeBlockSchema,
  headingSchema,
  hrSchema,
  linkSchema,
  paragraphSchema,
  toggleBlockquoteCommand,
  toggleBulletListCommand,
  toggleEmphasisCommand,
  toggleInlineCodeCommand,
  toggleOrderedListCommand,
  toggleStrongCommand,
} from '@milkdown/kit/preset/commonmark'
import {
  createTable,
  getGfmFormat,
  toggleStrikethroughCommand,
  toggleTaskListCommand,
} from '@milkdown/kit/preset/gfm'
import { setBlockType } from '@milkdown/kit/prose/commands'
import type { Node } from '@milkdown/kit/prose/model'
import {
  NodeSelection,
  Selection,
  TextSelection,
  type Command,
  type EditorState,
} from '@milkdown/kit/prose/state'
import type { $Command } from '@milkdown/kit/utils'

export const BLOCKS = ['paragraph', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6'] as const

const ACTIONS = [
  ...BLOCKS,
  'bold',
  'italic',
  'strikethrough',
  'code',
  'bullet',
  'ordered',
  'task',
  'quote',
  'link',
  'table',
  'codeBlock',
  'divider',
] as const

export type Action = (typeof ACTIONS)[number]

export interface Format {
  /** What the block at the cursor is. */
  block: (typeof BLOCKS)[number] | 'codeBlock'
  /** What holds at the cursor. */
  on: Action[]
  /** What can't be done there. */
  off: Action[]
  /** The language of the code block the cursor is in, `''` for none, `null` outside one. */
  language: string | null
}

/** Before the cursor is put anywhere. */
export const UNPLACED: Format = { block: 'paragraph', on: [], off: [], language: null }

/** The code block the selection is all in, or that is selected whole. */
function codeAt(ctx: Ctx, { selection }: EditorState) {
  const type = codeBlockSchema.type(ctx)
  if (selection instanceof NodeSelection) {
    const { node, from } = selection
    return node.type === type ? { node, pos: from } : null
  }
  const { $from, $to } = selection
  return $from.parent.type === type && $from.sameParent($to)
    ? { node: $from.parent, pos: $from.before() }
    : null
}

/** Name the language of the code block at the cursor. A fence takes no space and no backtick. */
export function nameLanguage(ctx: Ctx, language: string): Command {
  return (state, dispatch) => {
    const code = codeAt(ctx, state)
    if (!code) return false
    const named = language.replace(/[\s`]/g, '')
    dispatch?.(state.tr.setNodeAttribute(code.pos, 'language', named))
    return true
  }
}

export function formatAt(ctx: Ctx, state: EditorState): Format {
  const at = getGfmFormat(ctx, state)
  const block =
    at.headingLevel !== null
      ? (`h${at.headingLevel}` as Format['block'])
      : at.block === codeBlockSchema.type(ctx).name
        ? 'codeBlock'
        : 'paragraph'
  const holds: [boolean, Action][] = [
    [at.strong, 'bold'],
    [at.emphasis, 'italic'],
    [at.strikethrough, 'strikethrough'],
    [at.inlineCode, 'code'],
    [at.link !== null, 'link'],
    [at.list === 'bullet', 'bullet'],
    [at.list === 'ordered', 'ordered'],
    [at.list === 'task', 'task'],
    [at.blockquote, 'quote'],
    [block === 'codeBlock', 'codeBlock'],
  ]
  return {
    block,
    on: holds.filter(([is]) => is).map(([, action]) => action),
    // A command asked without a way to make the change says only whether it could.
    off: ACTIONS.filter((action) => action !== block && !commandFor(ctx, action)(state)),
    language: (codeAt(ctx, state)?.node.attrs.language as string | undefined) ?? null,
  }
}

export function commandFor(ctx: Ctx, action: Action): Command {
  const own = <T>({ key }: $Command<T>) => ctx.get(commandsCtx).get(key)()
  switch (action) {
    case 'paragraph':
      return setBlockType(paragraphSchema.type(ctx))
    case 'h1':
    case 'h2':
    case 'h3':
    case 'h4':
    case 'h5':
    case 'h6':
      return setBlockType(headingSchema.type(ctx), { level: Number(action[1]) })
    case 'bold':
      return own(toggleStrongCommand)
    case 'italic':
      return own(toggleEmphasisCommand)
    case 'strikethrough':
      return own(toggleStrikethroughCommand)
    case 'code':
      // The editor's own says it can mark text of a code block, which takes no mark.
      return (state, dispatch, view) =>
        !state.selection.$from.parent.type.spec.code &&
        own(toggleInlineCodeCommand)(state, dispatch, view)
    case 'bullet':
      return own(toggleBulletListCommand)
    case 'ordered':
      return own(toggleOrderedListCommand)
    case 'task':
      return own(toggleTaskListCommand)
    case 'quote':
      return own(toggleBlockquoteCommand)
    case 'link':
      return link(ctx)
    case 'codeBlock':
      return codeBlock(ctx)
    case 'table':
      return table(ctx)
    case 'divider':
      return divider(ctx)
  }
}

/** Take the link at the cursor off, or ask for the address to link the selected text to. */
function link(ctx: Ctx): Command {
  return (state, dispatch) => {
    const type = linkSchema.type(ctx)
    const { empty, $from } = state.selection
    // A block selected whole is around the selection, which starts in no text.
    if ($from.parent.inlineContent && !$from.parent.type.allowsMarkType(type)) return false
    if (!empty) return dispatch ? ctx.get(commandsCtx).call(toggleLinkCommand.key) : true
    const at = getGfmFormat(ctx, state).link
    if (!at) return false
    dispatch?.(state.tr.removeMark(at.from, at.to, type))
    return true
  }
}

/** Whether a block holds nothing a code block would drop, as it would a picture. */
function onlyText(block: Node): boolean {
  let plain = true
  block.forEach((child) => {
    plain &&= child.isText || child.type.name === 'hardbreak'
  })
  return block.isTextblock && plain
}

/** Make the blocks at the cursor one code block, or a code block a paragraph of the same lines. */
function codeBlock(ctx: Ctx): Command {
  return (state, dispatch) => {
    const type = codeBlockSchema.type(ctx)
    if (codeAt(ctx, state)) return setBlockType(paragraphSchema.type(ctx))(state, dispatch)
    const { $from, $to } = state.selection
    const range = $from.blockRange($to)
    if (!range || !range.parent.canReplaceWith(range.startIndex, range.endIndex, type)) return false
    const lines: string[] = []
    for (let index = range.startIndex; index < range.endIndex; index += 1) {
      const block = range.parent.child(index)
      if (!onlyText(block)) return false
      lines.push(block.textBetween(0, block.content.size))
    }
    const text = lines.join('\n')
    const made = type.create(null, text ? state.schema.text(text) : null)
    const tr = state.tr.replaceWith(range.start, range.end, made)
    const end = TextSelection.create(tr.doc, range.start + 1 + text.length)
    dispatch?.(tr.setSelection(end).scrollIntoView())
    return true
  }
}

/**
 * Put `node` after the block the cursor is in, or in its place when that is an empty line, so that
 * nothing selected is replaced. `null` when nothing around the cursor can hold it.
 */
function insert(state: EditorState, node: Node) {
  const { $to } = state.selection
  // With a block selected, as a divider can be, this is between blocks already.
  if (!$to.parent.inlineContent) {
    if (!$to.parent.canReplaceWith($to.index(), $to.index(), node.type)) return null
    return { tr: state.tr.insert($to.pos, node), at: $to.pos }
  }
  for (let depth = $to.depth; depth > 0; depth -= 1) {
    const parent = $to.node(depth - 1)
    const index = $to.index(depth - 1)
    const blank = $to.node(depth).type.name === 'paragraph' && !$to.node(depth).content.size
    if (blank && parent.canReplaceWith(index, index + 1, node.type)) {
      const at = $to.before(depth)
      return { tr: state.tr.replaceWith(at, $to.after(depth), node), at }
    }
    if (parent.canReplaceWith(index + 1, index + 1, node.type)) {
      const at = $to.after(depth)
      return { tr: state.tr.insert(at, node), at }
    }
  }
  return null
}

/** A table of three by three, with the cursor in its first cell. */
function table(ctx: Ctx): Command {
  return (state, dispatch) => {
    const made = insert(state, createTable(ctx, 3, 3))
    if (!made) return false
    const first = TextSelection.near(made.tr.doc.resolve(made.at + 1))
    dispatch?.(made.tr.setSelection(first).scrollIntoView())
    return true
  }
}

/** A divider, with the cursor where the text goes on after it: on a new line when nothing does. */
function divider(ctx: Ctx): Command {
  return (state, dispatch) => {
    const rule = hrSchema.type(ctx).create()
    const made = insert(state, rule)
    if (!made) return false
    const { tr } = made
    const after = made.at + rule.nodeSize
    const next = () => Selection.findFrom(tr.doc.resolve(after), 1, true)
    if (!next()) tr.insert(after, paragraphSchema.type(ctx).create())
    dispatch?.(tr.setSelection(next()!).scrollIntoView())
    return true
  }
}
