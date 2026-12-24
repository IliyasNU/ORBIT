/** Widths of labels, known before they are drawn, so that a picture can be laid out in one go. */
let pen: CanvasRenderingContext2D | null = null
const widths = new Map<string, number>()

export function widthOf(text: string): number {
  if (!widths.has(text)) {
    pen ??= document.createElement('canvas').getContext('2d')
    if (pen) pen.font = '13px "Golos Text Variable", system-ui'
    widths.set(text, pen?.measureText(text).width ?? text.length * 7)
  }
  return widths.get(text)!
}

/** How many lines a label takes in a column of the given width. */
export function linesOf(text: string, room: number, most: number): number {
  let lines = 1
  let used = 0
  for (const word of text.split(/\s+/)) {
    const w = widthOf(word)
    if (used && used + 4 + w > room) { lines++; used = 0 }
    used += (used ? 4 : 0) + w
    while (used > room) { lines++; used -= room }
  }
  return Math.min(most, lines)
}
