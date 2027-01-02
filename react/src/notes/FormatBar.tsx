/**
 * The bar above the Rich editor: what the cursor is in, pressed in, and a press away from being
 * something else.
 */
import { useId, useRef, useState, type KeyboardEvent } from 'react'

import { BLOCKS, type Action, type Format } from './format.ts'

const BLOCK_NAMES: Record<Format['block'], string> = {
  paragraph: 'Paragraph',
  h1: 'Heading 1',
  h2: 'Heading 2',
  h3: 'Heading 3',
  h4: 'Heading 4',
  h5: 'Heading 5',
  h6: 'Heading 6',
  codeBlock: 'Code block',
}

interface Button {
  action: Action
  name: string
  /** What the button shows. */
  text: string
  /** The editor's own shortcut, without the Ctrl or Command key. */
  keys?: string
}

const GROUPS: Button[][] = [
  [
    { action: 'bold', name: 'Bold', text: 'B', keys: 'B' },
    { action: 'italic', name: 'Italic', text: 'I', keys: 'I' },
    { action: 'strikethrough', name: 'Strikethrough', text: 'S', keys: 'Alt+X' },
    { action: 'code', name: 'Inline code', text: '<>', keys: 'E' },
  ],
  [
    { action: 'bullet', name: 'Bullet list', text: '• List', keys: 'Alt+8' },
    { action: 'ordered', name: 'Numbered list', text: '1. List', keys: 'Alt+7' },
    { action: 'task', name: 'Task list', text: '☐ Tasks' },
    { action: 'quote', name: 'Quote', text: 'Quote', keys: 'Shift+B' },
  ],
  [
    { action: 'link', name: 'Link', text: 'Link' },
    { action: 'table', name: 'Table', text: 'Table' },
    { action: 'codeBlock', name: 'Code block', text: 'Code block', keys: 'Alt+C' },
    { action: 'divider', name: 'Divider', text: 'Divider' },
  ],
]

/** Offered for a code block, the one the preview draws first. Any other name can be typed. */
const LANGUAGES = [
  'mermaid',
  'bash',
  'c',
  'cpp',
  'csharp',
  'css',
  'diff',
  'dockerfile',
  'go',
  'html',
  'ini',
  'java',
  'javascript',
  'json',
  'kotlin',
  'markdown',
  'powershell',
  'python',
  'rust',
  'sql',
  'text',
  'toml',
  'typescript',
  'xml',
  'yaml',
]

const MODIFIER = /Mac/.test(globalThis.navigator?.platform ?? '') ? '⌘' : 'Ctrl+'

/** A key that steps a closed list on to another of its choices. */
function steps({ key, altKey, ctrlKey, metaKey }: KeyboardEvent): boolean {
  if (altKey || ctrlKey || metaKey) return false // Alt+Down opens the list
  // A letter goes to the next choice that starts with it. A space opens the list.
  return /^(Arrow|Page)|^(Home|End)$/.test(key) || (key.length === 1 && key !== ' ')
}

/**
 * The list of block styles. Keys that step through it while it is closed only show a style: it is
 * asked for with Enter, or by going on to something else. A pick from the open list is at once.
 */
function BlockStyle({
  format,
  disabled,
  apply,
  leave,
}: {
  format: Format
  disabled: boolean
  apply: (action: Action, left?: boolean) => void
  leave: () => void
}) {
  /** The style stepped to and not yet asked for. */
  const [shown, setShown] = useState<Action | null>(null)
  // Beside the state, as moving the focus calls back here before the next draw.
  const held = useRef<Action | null>(null)
  const stepping = useRef(false)
  const hold = (action: Action | null) => {
    held.current = action
    setShown(action)
  }
  function take(left?: boolean) {
    const action = held.current
    hold(null)
    if (action && action !== format.block) apply(action, left)
  }

  return (
    <select
      aria-label="Block style"
      title={`Block style (${MODIFIER}Alt+0 for a paragraph, 1 to 6 for a heading)`}
      value={shown ?? format.block}
      disabled={disabled}
      onChange={(event) => {
        hold(event.target.value as Action)
        if (!stepping.current) take()
      }}
      onMouseDown={() => (stepping.current = false)}
      onKeyUp={() => (stepping.current = false)}
      onKeyDown={(event) => {
        stepping.current = steps(event)
        if (stepping.current || !held.current) return
        if (event.key === 'Enter' || event.key === 'Escape') {
          event.preventDefault()
          if (event.key === 'Enter') take()
          else hold(null)
          leave()
        } else if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 's') {
          take(true) // before the key goes on up to where the note is saved
        }
      }}
      onBlur={(event) => {
        stepping.current = false
        // Where the window is left, the box keeps the focus and nothing else was gone to.
        if (event.target !== document.activeElement) take(true)
      }}
    >
      {BLOCKS.map((block) => (
        <option key={block} value={block} disabled={format.off.includes(block)}>
          {BLOCK_NAMES[block]}
        </option>
      ))}
      {/* Chosen with its own button, and only named here. Always there, so that the list is
          as wide in a code block as out of one. */}
      <option value="codeBlock" disabled hidden={format.block !== 'codeBlock'}>
        {BLOCK_NAMES.codeBlock}
      </option>
    </select>
  )
}

export function FormatBar({
  format,
  disabled,
  apply,
  name,
  settle,
  leave,
}: {
  format: Format
  disabled: boolean
  apply: (action: Action, left?: boolean) => void
  /** Name the language of the code block at the cursor. */
  name: (language: string) => void
  /** The language box has been left. */
  settle: () => void
  /** Go back from one of the bar's boxes to the text. */
  leave: () => void
}) {
  const offered = useId()
  return (
    <div className="format-bar" role="group" aria-label="Formatting">
      <BlockStyle format={format} disabled={disabled} apply={apply} leave={leave} />
      {GROUPS.map((buttons, group) => {
        // Code takes no mark, so in a code block the box for its language lies over those. They
        // still take up their room, hidden, so the bar wraps as it did and the text stays put.
        const covered = group === 0 && format.language !== null
        return (
          <span
            className={covered ? 'format-group format-covered' : 'format-group'}
            key={buttons[0]?.action}
          >
            {buttons.map(({ action, name: label, text, keys }) => (
              <button
                key={action}
                type="button"
                className={`format-${action}`}
                aria-label={label}
                aria-pressed={format.on.includes(action)}
                title={keys ? `${label} (${MODIFIER}${keys})` : label}
                disabled={disabled || format.off.includes(action)}
                // The press keeps the cursor and the selection where they are.
                onMouseDown={(event) => event.preventDefault()}
                onClick={() => apply(action)}
              >
                {text}
              </button>
            ))}
            {covered && (
              <input
                className="format-language"
                aria-label="Code language"
                title="Code language: pick one or type its name, or leave it empty"
                placeholder="language"
                list={offered}
                value={format.language ?? ''}
                // Not disabled while a note is saved, which would take the focus from it.
                readOnly={disabled}
                autoComplete="off"
                autoCapitalize="off"
                spellCheck={false}
                // So that typing, or a pick from the list, replaces the name.
                onFocus={(event) => event.target.select()}
                onChange={(event) => name(event.target.value)}
                onBlur={settle}
                onKeyDown={(event) => {
                  const back = event.key === 'Enter' || event.key === 'Escape'
                  // A fence takes no space and no backtick. Dropped only once typed, one would
                  // send the cursor to the end of the box.
                  if (!back && event.key !== ' ' && event.key !== '`') return
                  event.preventDefault()
                  if (back) leave()
                }}
              />
            )}
          </span>
        )
      })}
      <datalist id={offered}>
        {LANGUAGES.map((language) => (
          <option key={language} value={language} />
        ))}
      </datalist>
    </div>
  )
}
