/** Just enough of a document for the sidebar's own script to run in, for the tests. */
import { runInNewContext } from 'node:vm'

const ENTITIES: Record<string, string> = { amp: '&', lt: '<', gt: '>', quot: '"', '#39': "'" }
const unescape = (text: string) =>
  text.replace(/&(amp|lt|gt|quot|#39);/g, (_, name) => ENTITIES[name] as string)

export class Element {
  readonly tag: string
  readonly attributes: Record<string, string>
  readonly dataset: Record<string, string> = {}
  readonly parent: Element | null
  readonly children: Element[] = []
  hidden = false
  disabled: boolean
  private readonly owner: Page

  constructor(owner: Page, parent: Element | null, tag: string, written: string) {
    this.owner = owner
    this.parent = parent
    this.tag = tag
    this.attributes = {}
    for (const [, name = '', value] of written.matchAll(/([\w-]+)(?:="([^"]*)")?/g)) {
      this.attributes[name] = unescape(value ?? '')
      if (name.startsWith('data-')) this.dataset[name.slice(5)] = unescape(value ?? '')
    }
    this.disabled = 'disabled' in this.attributes
  }

  private matches(selector: string): boolean {
    if (selector === '[hidden]') return this.hidden
    const attribute = /^\[([\w-]+)\]$/.exec(selector)?.[1]
    return attribute ? attribute in this.attributes : this.tag === selector
  }

  querySelectorAll(selector: string): Element[] {
    return this.children.flatMap((child) => [
      ...(child.matches(selector) ? [child] : []),
      ...child.querySelectorAll(selector),
    ])
  }

  closest(selector: string): Element | null {
    return this.matches(selector) ? this : (this.parent?.closest(selector) ?? null)
  }

  setAttribute(name: string, value: string): void {
    this.attributes[name] = value
  }

  focus(): void {
    this.owner.focused = this
  }
}

export class Page {
  root: Element = new Element(this, null, 'div', '')
  focused: Element | null = null
  scrollTop = 0
  /** What the script sent to the extension, and what it keeps between visits. */
  readonly posted: unknown[] = []
  state: unknown
  private message: (event: { data: unknown }) => void = () => {}
  private click: (event: { target: Element }) => void = () => {}

  /** Run the script of `html`, with `state` kept from before. */
  constructor(html: string, state?: unknown) {
    this.state = state
    const script = /<script[^>]*>([\s\S]*)<\/script>/.exec(html)?.[1] ?? ''
    // Copied, so that what is sent compares as plain objects of this context.
    const copy = (value: unknown) => JSON.parse(JSON.stringify(value)) as unknown
    const page = this
    const root = {
      set innerHTML(html: string) {
        page.draw(html)
      },
      querySelectorAll: (selector: string) => page.root.querySelectorAll(selector),
      addEventListener: (_: string, listener: typeof page.click) => (page.click = listener),
    }
    runInNewContext(script, {
      acquireVsCodeApi: () => ({
        postMessage: (value: unknown) => void page.posted.push(copy(value)),
        getState: () => page.state,
        setState: (value: unknown) => (page.state = copy(value)),
      }),
      document: {
        getElementById: () => root,
        get activeElement() {
          return page.focused
        },
        scrollingElement: page,
      },
      window: {
        addEventListener: (_: string, listener: typeof page.message) => (page.message = listener),
      },
    })
  }

  /** New content, which loses the focus and the place, as a new page would. */
  private draw(html: string): void {
    this.root = new Element(this, null, 'div', '')
    this.focused = null
    this.scrollTop = 0
    let inside = this.root
    for (const [, closing, tag = '', written = ''] of html.matchAll(/<(\/?)(\w+)([^>]*)>/g)) {
      if (closing) {
        // A shape in an icon closes itself, and was never opened here.
        if (inside.tag === tag) inside = inside.parent ?? this.root
        continue
      }
      const element = new Element(this, inside, tag, written)
      inside.children.push(element)
      if (!written.endsWith('/')) inside = element
    }
  }

  receive(data: unknown): void {
    this.message({ data })
  }

  press(element: Element): void {
    this.click({ target: element })
  }

  /** The names of the pages that are shown. */
  shown(): string[] {
    return this.root
      .querySelectorAll('[data-page]')
      .filter((each) => !each.hidden)
      .map((each) => each.dataset.page as string)
  }

  button(label: string): Element {
    const found = this.root
      .querySelectorAll('button')
      .find((each) => each.attributes['aria-label'] === label)
    if (!found) throw new Error(`no button says ${label}`)
    return found
  }

  tab(name: string): Element {
    const found = this.root.querySelectorAll('[data-tab]').find((each) => each.dataset.tab === name)
    if (!found) throw new Error(`no tab is ${name}`)
    return found
  }
}
