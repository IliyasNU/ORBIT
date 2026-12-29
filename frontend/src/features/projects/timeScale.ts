/** Arithmetic of the timeline. Days are whole numbers since 1970, so neither time zones nor clock changes can move them. */
const DAY = 86_400_000
export const dayOf = (iso: string) => Math.round(Date.parse(`${iso.slice(0, 10)}T00:00:00Z`) / DAY)
export const isoOf = (day: number) => new Date(day * DAY).toISOString().slice(0, 10)
/** Monday is 1, Sunday is 7. */
export const weekday = (day: number) => ((day + 3) % 7 + 7) % 7 + 1

export type Month = { from: number; days: number }

/** Whole months around everything that has a date, with room to put things later. */
export function monthsAround(days: readonly number[], today: number): Month[] {
  const low = new Date(Math.min(today - 42, ...days.map((d) => d - 21)) * DAY)
  const high = Math.max(today + 240, ...days.map((d) => d + 120))
  const out: Month[] = []
  for (let y = low.getUTCFullYear(), m = low.getUTCMonth(); ; m++) {
    const from = Date.UTC(y, m, 1) / DAY
    if (from > high) return out
    out.push({ from, days: Date.UTC(y, m + 1, 1) / DAY - from })
  }
}

export type Extent = { id: string; from: number; to: number }
/** Rows for things that lie along a line: everything takes the first row that is free where it lies, earlier things first. */
export function pack(items: readonly Extent[], gap: number): { row: Map<string, number>; rows: number } {
  const ends: number[] = []
  const row = new Map<string, number>()
  for (const x of [...items].sort((a, b) => a.from - b.from || a.to - b.to || (a.id < b.id ? -1 : 1))) {
    const free = ends.findIndex((end) => end + gap <= x.from)
    const r = free < 0 ? ends.length : free
    ends[r] = x.to
    row.set(x.id, r)
  }
  return { row, rows: ends.length }
}
