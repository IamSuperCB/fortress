/** Stand-ins for the browser, for the tests. */

export class FakeStorage implements Storage {
  private readonly items = new Map<string, string>()
  /** Set to refuse writes, as a full storage does. */
  full = false

  get length() {
    return this.items.size
  }

  clear() {
    this.items.clear()
  }

  getItem(key: string) {
    return this.items.get(key) ?? null
  }

  key(index: number) {
    return [...this.items.keys()][index] ?? null
  }

  removeItem(key: string) {
    this.items.delete(key)
  }

  setItem(key: string, value: string) {
    if (this.full) throw new Error('QuotaExceededError')
    this.items.set(key, value)
  }
}
