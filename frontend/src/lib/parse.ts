import { addDays, addMonths, addWeeks, isValid } from 'date-fns'
import { isoDay } from './format'

const WEEKDAYS: [RegExp, number][] = [
  [/(?<![а-яёa-z])(пн|понедельник\w*|mon(day)?)(?![а-яёa-z])/i, 1],
  [/(?<![а-яёa-z])(вт|вторник\w*|tue(sday)?)(?![а-яёa-z])/i, 2],
  [/(?<![а-яёa-z])(ср|сред[ауыеой]+|wed(nesday)?)(?![а-яёa-z])/i, 3],
  [/(?<![а-яёa-z])(чт|четверг[ау]?|thu(rsday)?)(?![а-яёa-z])/i, 4],
  [/(?<![а-яёa-z])(пт|пятниц[ауые]+|fri(day)?)(?![а-яёa-z])/i, 5],
  [/(?<![а-яёa-z])(сб|суббот[ауые]+|sat(urday)?)(?![а-яёa-z])/i, 6],
  [/(?<![а-яёa-z])(вс|воскресень[еяю]|sun(day)?)(?![а-яёa-z])/i, 7],
]
const MONTHS = [
  /янв|jan/i, /фев|feb/i, /мар|mar/i, /апр|apr/i, /ма[йяе]|may/i, /июн|jun/i, /июл|jul/i, /авг|aug/i, /сен|sep/i, /окт|oct/i, /ноя|nov/i, /дек|dec/i,
]

/** A small forgiving parser for the date field; the capture bar uses the richer one on the server. */
export function parseDay(input: string, today: Date): string | null {
  const s = input.toLowerCase().trim()
  if (!s) return null
  const iso = s.match(/(\d{4})-(\d{1,2})-(\d{1,2})/)
  if (iso) return build(+iso[1]!, +iso[2]!, +iso[3]!)
  if (/послезавтра/.test(s)) return isoDay(addDays(today, 2))
  if (/завтра|tomorrow|tmr/.test(s)) return isoDay(addDays(today, 1))
  if (/сегодня|today/.test(s)) return isoDay(today)
  const rel = s.match(/(?:через|in)\s+(\d+)?\s*(д|н|м|day|week|month)/)
  if (rel) {
    const n = Number(rel[1] ?? 1)
    const unit = rel[2]!
    return isoDay(unit === 'м' || unit === 'month' ? addMonths(today, n) : unit === 'н' || unit === 'week' ? addWeeks(today, n) : addDays(today, n))
  }
  const dotted = s.match(/(?<!\d)(\d{1,2})[./](\d{1,2})(?:[./](\d{2,4}))?(?!\d)/)
  if (dotted) return withYear(+dotted[1]!, +dotted[2]!, dotted[3], today)
  const month = MONTHS.findIndex((m) => m.test(s))
  const day = s.match(/(?<!\d)(\d{1,2})(?!\d|:)/)
  if (month >= 0 && day) return withYear(+day[1]!, month + 1, s.match(/\b(20\d{2})\b/)?.[1], today)
  for (const [re, target] of WEEKDAYS) {
    if (re.test(s)) return isoDay(addDays(today, ((target - (today.getDay() || 7) + 7) % 7) || 7))
  }
  if (/^\d{1,2}$/.test(s)) {
    const n = +s
    const base = n >= today.getDate() ? today : addMonths(today, 1)
    return build(base.getFullYear(), base.getMonth() + 1, n)
  }
  return null
}

function withYear(d: number, m: number, year: string | undefined, today: Date): string | null {
  if (year) return build(year.length === 2 ? 2000 + +year : +year, m, d)
  const here = build(today.getFullYear(), m, d)
  // "12 января" typed in December means the coming January.
  return here && here < isoDay(addMonths(today, -3)) ? build(today.getFullYear() + 1, m, d) : here
}

function build(y: number, m: number, d: number): string | null {
  const date = new Date(y, m - 1, d)
  return isValid(date) && date.getMonth() === m - 1 && date.getDate() === d ? isoDay(date) : null
}

/** With `loose`, a bare "9" or "930" is a time; otherwise only unmistakable times count. */
export function parseTime(input: string, loose = false): string | null {
  const s = input.toLowerCase().trim()
  const m =
    s.match(/(?<!\d)(\d{1,2}):(\d{2})\s*(am|pm)?/) ?? s.match(/(?<!\d)(\d{1,2})()\s*(am|pm)\b/) ??
    (loose ? (s.match(/^(\d{1,2})[.\s-]?(\d{2})$/) ?? s.match(/^(\d{1,2})()$/)) : null)
  if (!m) return null
  let h = +m[1]!
  const min = +(m[2] || 0)
  if (m[3] === 'pm' && h < 12) h += 12
  if (m[3] === 'am' && h === 12) h = 0
  return h < 24 && min < 60 ? `${String(h).padStart(2, '0')}:${String(min).padStart(2, '0')}` : null
}

export function parseDuration(input: string): number | null {
  const s = input.toLowerCase().replace(',', '.').trim()
  const clock = s.match(/^(\d{1,2}):(\d{2})$/)
  if (clock) return +clock[1]! * 60 + +clock[2]!
  const h = s.match(/(\d+(?:\.\d+)?)\s*(?:ч|h)/)
  const m = s.match(/(\d+)\s*(?:м|m)/)
  if (h || m) return Math.round((h ? +h[1]! * 60 : 0) + (m ? +m[1]! : 0))
  const n = Number(s)
  if (!Number.isFinite(n) || n <= 0) return null
  return Math.round(n <= 8 ? n * 60 : n)
}
