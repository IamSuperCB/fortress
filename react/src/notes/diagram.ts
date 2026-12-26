/** Drawing a Mermaid diagram of a note, which anyone who shares it may have written. */
import type { Theme } from '../theme.ts'

/** Keys a diagram's own directives can't change: mermaid's, and `themeCSS`, which adds styles. */
const LOCKED = [
  'secure',
  'securityLevel',
  'startOnLoad',
  'maxTextSize',
  'suppressErrorRendering',
  'maxEdges',
  'themeCSS',
]

export function mermaidConfig(theme: Theme) {
  return {
    startOnLoad: false,
    securityLevel: 'strict' as const,
    secure: LOCKED,
    suppressErrorRendering: true,
    // Plain SVG text: HTML labels don't survive being shown as a picture.
    htmlLabels: false,
    flowchart: { htmlLabels: false },
    theme: theme === 'dark' ? ('dark' as const) : ('default' as const),
  }
}

/**
 * The SVG as a picture needs it: well-formed on its own, and with a size, taken from its view
 * box.
 */
export function pictureSvg(svg: string): string {
  return svg.replace(/<svg\b[^>]*>/, (tag) => {
    let root = tag
    // A diagram with a link uses `xlink:` without saying what it is, which is not XML.
    if (svg.includes('xlink:') && !root.includes('xmlns:xlink=')) {
      root = root.replace('<svg', '<svg xmlns:xlink="http://www.w3.org/1999/xlink"')
    }
    const box = /\sviewBox="\s*\S+\s+\S+\s+([\d.]+)\s+([\d.]+)\s*"/.exec(root)
    if (!box) return root
    root = root.replace(/\s(width|height)="[^"]*"/g, '').replace(/max-width:\s*[\d.]+px;?/, '')
    return root.replace('<svg', `<svg width="${box[1]}" height="${box[2]}"`)
  })
}

/** An address that holds the picture: shown in an `img`, it can run and load nothing. */
export function svgAddress(svg: string): string {
  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(pictureSvg(svg))}`
}
