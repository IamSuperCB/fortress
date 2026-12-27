import assert from 'node:assert/strict'
import test from 'node:test'

import { icon, SHAPES, type IconName } from './icons.ts'

/** How far a path reaches, control points and all. */
function reach(path: string) {
  const x: number[] = []
  const y: number[] = []
  let command = ''
  let taken = 0
  for (const token of path.match(/[A-Za-z]|-?\d*\.?\d+/g) ?? []) {
    if (/[A-Za-z]/.test(token)) {
      // A shape drawn with other commands would need them read here.
      assert.match(token, /^[MLCHVZ]$/)
      command = token
      taken = 0
    } else if (command === 'H') x.push(Number(token))
    else if (command === 'V') y.push(Number(token))
    else (taken++ % 2 === 0 ? x : y).push(Number(token))
  }
  return { left: Math.min(...x), right: Math.max(...x), top: Math.min(...y), bottom: Math.max(...y) }
}

test('every icon is drawn inside its box', () => {
  for (const name of Object.keys(SHAPES) as IconName[]) {
    const svg = icon(name)
    const box = /viewBox="([^"]+)"/.exec(svg)?.[1] ?? ''
    const [left = 0, top = 0, width = 0, height = 0] = box.split(' ').map(Number)
    for (const [, path = ''] of svg.matchAll(/ d="([^"]+)"/g)) {
      const found = reach(path)
      // Codicons' own curves overshoot by a few thousandths.
      const inside =
        found.left >= left - 0.01 &&
        found.top >= top - 0.01 &&
        found.right <= left + width + 0.01 &&
        found.bottom <= top + height + 0.01
      assert.ok(inside, `${name} reaches ${JSON.stringify(found)}, outside ${box}`)
    }
  }
})
