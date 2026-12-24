import {
  addDays, differenceInCalendarDays, format as dfFormat, isSameDay, isSameYear, parseISO, startOfDay,
} from 'date-fns'
import { enGB } from 'date-fns/locale/en-GB'
import { ru } from 'date-fns/locale/ru'
import { type Locale, useLocale, useLocaleStore } from '@/i18n'

const locales = { ru, en: enGB }
type Input = Date | string

/** "2027-01-18" is a calendar day, not a moment: never let it shift across timezones. */
export function toDate(value: Input): Date {
  return typeof value === 'string' ? parseISO(value) : value
}
export const isoDay = (d: Date) => dfFormat(d, 'yyyy-MM-dd')
export const isoTime = (d: Date) => dfFormat(d, 'HH:mm')
/** Local wall-clock moment with its offset, the form the API expects. */
export const isoMoment = (d: Date) => dfFormat(d, "yyyy-MM-dd'T'HH:mm:ssxxx")

const nbsp = '\u00a0'

export function formatter(locale: Locale) {
  const f = (d: Input, pattern: string) => dfFormat(toDate(d), pattern, { locale: locales[locale] })
  const isRu = locale === 'ru'
  const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1)

  return {
    locale,
    /** 18 января / 18 January; the year only when it is not the current one */
    day: (d: Input) => f(d, isSameYear(toDate(d), new Date()) ? 'd MMMM' : 'd MMMM yyyy'),
    /** 18 янв / 18 Jan */
    dayShort: (d: Input) => f(d, isSameYear(toDate(d), new Date()) ? 'd MMM' : 'd MMM yyyy').replace('.', ''),
    weekday: (d: Input) => f(d, 'EEEE'),
    weekdayShort: (d: Input) => cap(f(d, isRu ? 'EEEEEE' : 'EEE')),
    /** Понедельник, 18 января */
    full: (d: Input) => cap(f(d, 'EEEE, d MMMM')),
    month: (d: Input) => cap(f(d, 'LLLL yyyy')),
    monthOnly: (d: Input) => cap(f(d, 'LLLL')),
    monthShort: (d: Input) => cap(f(d, 'LLL')).replace('.', ''),
    time: (d: Input) => f(d, 'HH:mm'),
    range: (a: Input, b: Input) => `${f(a, 'HH:mm')}–${f(b, 'HH:mm')}`,
    /** 12–18 января, 28 января – 3 февраля */
    span(a: Input, b: Input) {
      const [x, y] = [toDate(a), toDate(b)]
      if (isSameDay(x, y)) return f(x, 'd MMMM')
      return x.getMonth() === y.getMonth() && x.getFullYear() === y.getFullYear()
        ? `${f(x, 'd')}–${f(y, 'd MMMM')}`
        : `${f(x, 'd MMMM')} – ${f(y, 'd MMMM')}`
    },
    /** Сегодня, завтра, пятница, 18 янв */
    relativeDay(d: Input, now: Date = new Date()) {
      const date = toDate(d)
      const diff = differenceInCalendarDays(date, now)
      if (diff === 0) return isRu ? 'Сегодня' : 'Today'
      if (diff === 1) return isRu ? 'Завтра' : 'Tomorrow'
      if (diff === -1) return isRu ? 'Вчера' : 'Yesterday'
      if (diff > 1 && diff < 7) return cap(f(date, 'EEEE'))
      return f(date, isSameYear(date, now) ? 'd MMM' : 'd MMM yyyy').replace('.', '')
    },
    /** 1 ч 30 мин */
    duration(min: number) {
      const m = Math.max(0, Math.round(min))
      const h = Math.floor(m / 60)
      const r = m % 60
      const H = isRu ? 'ч' : 'h'
      const M = isRu ? 'мин' : 'min'
      if (!h) return `${r}${nbsp}${M}`
      return r ? `${h}${nbsp}${H}${nbsp}${r}${nbsp}${M}` : `${h}${nbsp}${H}`
    },
    /** 1,5 ч, but 72 ч — for charts and totals where minutes are noise */
    hours(min: number) {
      const h = min >= 600 ? Math.round(min / 60) : Math.round(min / 30) / 2
      return `${h.toLocaleString(isRu ? 'ru-RU' : 'en-GB', { maximumFractionDigits: 1 })}${nbsp}${isRu ? 'ч' : 'h'}`
    },
    number: (n: number, digits = 0) =>
      n.toLocaleString(isRu ? 'ru-RU' : 'en-GB', { maximumFractionDigits: digits }),
    percent: (n: number) => `${Math.round(n)}${isRu ? nbsp : ''}%`,
    money: (n: number, currency: string) =>
      n.toLocaleString(isRu ? 'ru-RU' : 'en-GB', { style: 'currency', currency, maximumFractionDigits: n % 1 ? 2 : 0 }),
  }
}

export type Formatter = ReturnType<typeof formatter>
const cache = { ru: formatter('ru'), en: formatter('en') }
export const useFormat = (): Formatter => cache[useLocale()]
export const fmt = (): Formatter => cache[useLocaleStore.getState().locale]

export function startOfWeek(d: Date, first: 1 | 7 = 1): Date {
  const iso = d.getDay() || 7
  return startOfDay(addDays(d, -((iso - first + 7) % 7)))
}
export const minutesBetween = (a: Input, b: Input) => Math.round((toDate(b).getTime() - toDate(a).getTime()) / 60000)
