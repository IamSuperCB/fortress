/** What a paste holds, as far as both editors judge it alike. */

export const isPicture = (file: File) => file.type.startsWith('image/')

/** Whether the HTML is one picture and nothing to read, as "Copy image" puts beside the file. */
export function lonePicture(html: string): boolean {
  const { body } = new DOMParser().parseFromString(html, 'text/html')
  return body.querySelectorAll('img').length === 1 && !body.textContent?.trim()
}
