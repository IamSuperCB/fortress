/** Have the browser save what was fetched or made. */
export function save(data: Blob, name: string) {
  const address = URL.createObjectURL(data)
  const link = document.createElement('a')
  link.href = address
  link.download = name
  link.click()
  // Not at once: the browser may not have taken it up yet.
  setTimeout(() => URL.revokeObjectURL(address), 1000)
}
