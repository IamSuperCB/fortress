/** Which editor notes open in, remembered between visits. Plain until chosen otherwise. */

export type EditorChoice = 'plain' | 'rich'

export const EDITOR_KEY = 'iamsupercb.editor'

/** Only Markdown opens in the Rich editor, which would put Markdown's escapes into plain text. */
export function offersRich(path: string): boolean {
  return /\.md$/i.test(path)
}

export function editorChoice(): EditorChoice {
  try {
    return localStorage.getItem(EDITOR_KEY) === 'rich' ? 'rich' : 'plain'
  } catch {
    return 'plain'
  }
}

export function chooseEditor(choice: EditorChoice): void {
  try {
    localStorage.setItem(EDITOR_KEY, choice)
  } catch {
    // Chosen again next time.
  }
}
