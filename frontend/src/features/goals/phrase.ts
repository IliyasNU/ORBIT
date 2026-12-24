export type Rhythm = { title: string; perWeek?: number; weekdays?: number[]; minutes?: number; window?: 'morning' | 'day' | 'evening'; time?: string }

const L = '(?<![\\p{L}\\d])'
const R = '(?![\\p{L}\\d])'
const re = (body: string) => new RegExp(`${L}(?:${body})${R}`, 'iu')
const NUMBERS: Record<string, number> = { один: 1, раз: 1, два: 2, дважды: 2, три: 3, трижды: 3, четыре: 4, пять: 5, шесть: 6, once: 1, twice: 2, two: 2, three: 3, four: 4, five: 5, six: 6 }
const DAYS = [
  'понедельник(?:ам|а|и)?|пн|mondays?|mon', 'вторник(?:ам|а|и)?|вт|tuesdays?|tues?', 'сред(?:ам|а|у|ы)|ср|wednesdays?|wed', 'четверг(?:ам|а|и)?|чт|thursdays?|thu(?:rs?)?',
  'пятниц(?:ам|а|у|ы)|пт|fridays?|fri', 'суббот(?:ам|а|у|ы)|сб|saturdays?|sat', 'воскресень(?:ям|е|я)|вс|sundays?|sun',
]
const DAY = DAYS.join('|')
const LIST = re(`(?:по|в|во|каждую|каждый|каждое|on|every)?\\s*(?:(?:${DAY})\\.?(?:\\s*(?:,|и|and|&|/|\\+)\\s*|\\s+)?)+`)

/** «Казахский по будням 20 мин», "Gym mon wed fri 7pm": the rhythm written the way people say it. */
export function readRhythm(text: string): Rhythm {
  let rest = ` ${text.trim()} `
  const out: Rhythm = { title: text.trim() }
  const take = (pattern: RegExp, use: (m: RegExpMatchArray) => boolean | void) => {
    const m = rest.match(pattern)
    if (m && use(m) !== false) rest = `${rest.slice(0, m.index)} ${rest.slice(m.index! + m[0].length)}`
  }
  take(re('каждый\\s+день|ежедневно|every\\s*day|daily'), () => { out.perWeek = 7 })
  take(re('(?:по|в)\\s+будн(?:ям|и|ие\\s+дни)|(?:on\\s+)?weekdays'), () => { out.weekdays = [1, 2, 3, 4, 5] })
  take(re('(?:по|в|на)\\s+выходны(?:м|е|х)|(?:on\\s+)?weekends'), () => { out.weekdays = [6, 7] })
  take(re('(\\d|один|два|три|четыре|пять|шесть)\\s+раза?\\s+в\\s+неделю|(дважды|трижды|раз)\\s+в\\s+неделю|(once|twice)\\s+a\\s+week|(\\d|two|three|four|five|six)\\s*(?:x|times)\\s*(?:a|per)?\\s*week'), (m) => {
    const word = (m.slice(1).find(Boolean) ?? '').toLowerCase()
    const n = NUMBERS[word] ?? Number(word)
    if (n < 1 || n > 7) return false
    out.perWeek = n
  })
  if (!out.weekdays && !out.perWeek) {
    take(LIST, (m) => {
      const days = DAYS.flatMap((d, i) => (re(d).test(m[0]) ? [i + 1] : []))
      if (!days.length) return false
      out.weekdays = days
    })
  }
  take(re('(?:по\\s+|на\\s+|for\\s+)?(\\d{1,3})\\s*(?:минут[аыу]?|мин\\.?|minutes?|mins?|m)'), (m) => { out.minutes = Number(m[1]) })
  if (!out.minutes) take(re('(?:по\\s+)?полчаса|half\\s+an\\s+hour'), () => { out.minutes = 30 })
  if (!out.minutes) take(re('(?:по\\s+)?(?:(\\d)\\s*(?:час(?:а|ов)?|ч|hours?|h)|час(?:у|ик)?|an?\\s+hour)'), (m) => { out.minutes = Number(m[1] ?? 1) * 60 })
  take(/(?<![\p{L}\d])(?:в|at)\s+(\d{1,2})(?:[:.](\d\d))?\s*(утра|вечера|дня|am|pm)?(?![\p{L}\d:])/iu, (m) => {
    let hour = Number(m[1])
    if (/вечера|дня|pm/i.test(m[3] ?? '') && hour < 12) hour += 12
    if (hour > 23 || (!m[2] && !m[3])) return false
    out.time = `${String(hour).padStart(2, '0')}:${m[2] ?? '00'}`
  })
  if (!out.time) {
    take(re('(?:каждое\\s+)?утро|утром|по\\s+утрам|с\\s+утра|in\\s+the\\s+mornings?|every\\s+morning'), () => { out.window = 'morning' })
    if (!out.window) take(re('дн[её]м|после\\s+обеда|in\\s+the\\s+afternoons?'), () => { out.window = 'day' })
    if (!out.window) take(re('вечером|по\\s+вечерам|in\\s+the\\s+evenings?|every\\s+(?:evening|night)'), () => { out.window = 'evening' })
    if (!out.window && re('перед\\s+сном|before\\s+bed').test(rest)) out.window = 'evening' // stays in the title: it is part of the habit
  }
  const title = rest.replace(/\s+/g, ' ').replace(/^[\s,;:—–-]+|[\s,;:—–-]+$/g, '')
  if (title) out.title = title
  return out
}
