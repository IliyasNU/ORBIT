import { addDays, addMonths, differenceInCalendarDays, startOfDay, startOfMonth } from 'date-fns'

export const SNAP = 15
export const HOUR = 52
export const PX = HOUR / 60

export type Segment<T> = { item: T; key: string; day: number; from: number; to: number; column: number; columns: number; head: boolean; tail: boolean }

type Timed = { key: string; start: Date; end: Date }

/** Splits items at midnight and gives overlapping ones side-by-side columns, like any good paper planner. */
export function layout<T extends Timed>(items: T[], first: Date, days: number): Segment<T>[] {
  const out: Segment<T>[] = []
  for (const item of items) {
    let day = differenceInCalendarDays(item.start, first)
    const last = differenceInCalendarDays(new Date(item.end.getTime() - 1), first)
    for (; day <= last; day++) {
      if (day < 0 || day >= days) continue
      const midnight = startOfDay(addDays(first, day)).getTime()
      const from = Math.max(0, (item.start.getTime() - midnight) / 60000)
      const to = Math.min(1440, (item.end.getTime() - midnight) / 60000)
      out.push({ item, key: item.key, day, from, to, column: 0, columns: 1, head: item.start.getTime() >= midnight, tail: item.end.getTime() <= midnight + 1440 * 60000 })
    }
  }
  for (let d = 0; d < days; d++) {
    const rows = out.filter((s) => s.day === d).sort((a, b) => a.from - b.from || b.to - a.to)
    let cluster: Segment<T>[] = []
    let until = -1
    const close = () => {
      const columns = Math.max(1, ...cluster.map((s) => s.column + 1))
      for (const s of cluster) s.columns = columns
      cluster = []
    }
    for (const s of rows) {
      if (s.from >= until) close()
      const taken = new Set(cluster.filter((c) => c.to > s.from).map((c) => c.column))
      while (taken.has(s.column)) s.column++
      cluster.push(s)
      until = Math.max(until, s.to)
    }
    close()
  }
  return out
}

export const snap = (min: number, step = SNAP) => Math.round(min / step) * step
export const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v))
export const atMinute = (first: Date, day: number, min: number) => new Date(startOfDay(addDays(first, day)).getTime() + min * 60000)

/** Rows of a month: from the week of its first day through the week of its last. */
export const weeksOf = (month: Date, first: Date) => Math.ceil(differenceInCalendarDays(startOfMonth(addMonths(month, 1)), first) / 7)
