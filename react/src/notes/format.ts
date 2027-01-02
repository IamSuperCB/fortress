/**
 * What the Rich editor's formatting bar shows and does: which Markdown the cursor is in, and the
 * commands that change it. They are the editor's own, as its menus and shortcuts use them, except
 * where one of those would lose text.
 */
import { toggleLinkCommand } from '@milkdown/kit/component/link-tooltip'
import { commandsCtx, inputRulesCtx } from '@milkdown/kit/core'
import type { Ctx } from '@milkdown/kit/ctx'
import {
  codeBlockSchema,
  headingSchema,
  hrSchema,
  inlineCodeSchema,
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
import { keydownHandler } from '@milkdown/kit/prose/keymap'
import type { Node } from '@milkdown/kit/prose/model'
import {
  NodeSelection,
  Selection,
  TextSelection,
  type Command,
  type EditorState,
  type Transaction,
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
    case 'h6': {
      const level = Number(action[1])
      const set = setBlockType(headingSchema.type(ctx), { level })
      // The first two levels can be marked by a line under the text, which may then be several.
      return (state, dispatch) =>
        (level < 3 || !some(state, severalLines)) && set(state, dispatch)
    }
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

/** Whether any block of text at the selection is one that `is` says. */
function some({ doc, selection }: EditorState, is: (block: Node) => boolean): boolean {
  let found = false
  doc.nodesBetween(selection.from, selection.to, (node) => {
    if (node.isTextblock) found ||= is(node)
    return !node.isTextblock
  })
  return found
}

/** Whether it is of several lines, which a heading of the third level or below can't be. */
function severalLines(block: Node): boolean {
  let breaks = block.textContent.includes('\n')
  block.forEach((child) => {
    breaks ||= child.type.name === 'hardbreak'
  })
  return breaks
}

/** Whether it links to an address that its own text is not. */
function hidesAddress({ text, marks }: Node): boolean {
  const link = marks.find((mark) => mark.type.name === 'link')
  if (!link) return false
  const { href, title } = link.attrs as { href: string; title: string | null }
  return Boolean(title) || ![text, `http://${text}`, `mailto:${text}`].includes(href)
}

/** Whether a code block would drop any of it: a picture, or an address its text does not show. */
function dropsInCode(block: Node): boolean {
  let drops = false
  block.forEach((child) => {
    const line = child.type.name === 'hardbreak'
    drops ||= !(line || child.isText) || hidesAddress(child)
  })
  return drops
}

/**
 * The editor's own shortcuts change a block whatever it holds. Where that would lose some of it,
 * these take the key and do nothing, as the bar's buttons are greyed out there.
 */
export const keepWhole = keydownHandler({
  'Mod-Alt-c': (state) => some(state, dropsInCode),
  ...Object.fromEntries(
    [3, 4, 5, 6].map((level) => [
      `Mod-Alt-${level}`,
      (state: EditorState) => some(state, severalLines),
    ]),
  ),
})

/** Code is written as its text alone, so what is not text, as a picture or the break of a wrapped
 * line, is left out of it: marked as code, it would be written as nothing. */
function onlyTextAsCode(ctx: Ctx, tr: Transaction, from: number, to: number): Transaction {
  const code = inlineCodeSchema.type(ctx)
  tr.doc.nodesBetween(from, to, (node, pos) => {
    if (node.isInline && !node.isText) tr.removeMark(pos, pos + node.nodeSize, code)
  })
  return tr
}

/**
 * The library's inline code takes every other mark off, a link with its address too, and marks
 * what is not text. This stands in its place, for the bar's button, the shortcut and the button
 * over a selection.
 */
export function replaceInlineCode(ctx: Ctx): void {
  const commands = ctx.get(commandsCtx)
  const { key } = toggleInlineCodeCommand
  const own = commands.get(key)
  commands.create(key, () => (state, dispatch, view) => {
    const { from, to } = state.selection
    const kept = (tr: Transaction) => {
      state.doc.nodesBetween(from, to, (node, pos) => {
        const link = linkSchema.type(ctx).isInSet(node.marks)
        // An address that is all its text says goes into the code as that text.
        const whole = pos >= from && pos + node.nodeSize <= to
        if (link && (!whole || hidesAddress(node))) {
          tr.addMark(Math.max(pos, from), Math.min(pos + node.nodeSize, to), link)
        }
      })
      return onlyTextAsCode(ctx, tr, from, to)
    }
    return own()(state, dispatch && ((tr) => dispatch(kept(tr))), view)
  })
}

/** What a rule for typed Markdown does, which the library's types keep to itself. */
interface Rule {
  handler: (
    state: EditorState,
    match: RegExpMatchArray,
    start: number,
    end: number,
  ) => Transaction | null
}

/**
 * Typed Markdown, as `### ` or a code fence at the start of a block, changes the block whatever it
 * holds too. Where that would lose some of it, what was typed is left as text. Typed backticks make
 * code of text alone.
 */
export function holdRules(ctx: Ctx): void {
  for (const rule of ctx.get(inputRulesCtx) as unknown as Rule[]) {
    const { handler } = rule
    rule.handler = (state, match, start, end) => {
      const tr = handler(state, match, start, end)
      if (!tr) return tr
      const block = state.doc.resolve(start).parent
      const $made = tr.doc.resolve(tr.mapping.map(start, -1))
      const made = $made.parent
      const lost =
        made.type === codeBlockSchema.type(ctx)
          ? dropsInCode(block)
          : made.type === headingSchema.type(ctx) &&
            made.attrs.level > 2 &&
            severalLines(block)
      return lost ? null : onlyTextAsCode(ctx, tr, $made.start(), $made.end())
    }
  }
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
      if (!block.isTextblock || dropsInCode(block)) return false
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
