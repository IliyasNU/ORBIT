import type { Dictionary } from '@/i18n'
import { type Formatter, toDate } from '@/lib/format'

const DAYS = ['MO', 'TU', 'WE', 'TH', 'FR', 'SA', 'SU'] as const
export const byDay = (iso: number) => DAYS[iso - 1]!

export function rruleDays(rule: string | null | undefined): number[] {
  const part = rule?.match(/BYDAY=([^;]+)/)?.[1]
  return part ? part.split(',').map((d) => DAYS.indexOf(d.slice(-2) as (typeof DAYS)[number]) + 1).filter((d) => d > 0) : []
}

export type RepeatKey = 'none' | 'daily' | 'weekdays' | 'weekly' | 'biweekly' | 'monthly' | 'custom'

export function repeatKey(rule: string | null | undefined): RepeatKey {
  if (!rule) return 'none'
  const clean = rule.replace(/;?(UNTIL|COUNT|WKST)=[^;]+/g, '')
  if (/^FREQ=DAILY$/.test(clean)) return 'daily'
  if (/FREQ=WEEKLY/.test(clean)) {
    const days = rruleDays(clean)
    if (/INTERVAL=2/.test(clean)) return days.length <= 1 ? 'biweekly' : 'custom'
    if (/INTERVAL=/.test(clean)) return 'custom'
    if (days.length === 5 && !days.includes(6) && !days.includes(7)) return 'weekdays'
    return days.length <= 1 ? 'weekly' : 'custom'
  }
  return /^FREQ=MONTHLY(;BYMONTHDAY=\d+)?$/.test(clean) ? 'monthly' : 'custom'
}

export function repeatRule(key: RepeatKey, day: string | null): string | null {
  const iso = day ? toDate(day).getDay() || 7 : null
  const by = iso ? `;BYDAY=${byDay(iso)}` : ''
  switch (key) {
    case 'daily': return 'FREQ=DAILY'
    case 'weekdays': return 'FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR'
    case 'weekly': return `FREQ=WEEKLY${by}`
    case 'biweekly': return `FREQ=WEEKLY;INTERVAL=2${by}`
    case 'monthly': return 'FREQ=MONTHLY'
    default: return null
  }
}

/** "Каждую неделю: Пн, Ср" */
export function describeRule(rule: string | null | undefined, t: Dictionary, f: Formatter): string {
  const key = repeatKey(rule)
  const days = rruleDays(rule)
  const names = days.map((d) => f.weekdayShort(new Date(2024, 0, d))).join(', ')
  if (key === 'none' || key === 'daily' || key === 'weekdays' || key === 'monthly') return t.tasks.repeatOptions[key]
  const base = /INTERVAL=2/.test(rule ?? '') ? t.tasks.repeatOptions.biweekly : /FREQ=WEEKLY/.test(rule ?? '') ? t.tasks.repeatOptions.weekly : t.tasks.repeatOptions.custom
  return names ? `${base}: ${names}` : base
}
