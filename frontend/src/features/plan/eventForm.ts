import { addDays, differenceInCalendarDays, isSameDay } from 'date-fns'
import type { EventIn, EventItem } from '@/api/types'
import { isoMoment, isoTime } from '@/lib/format'

export interface EventForm {
  title: string
  day: string
  from: string
  to: string
  allDay: boolean
  kind: string
  where: string
  notes: string
  busy: boolean
  /** "course:…" or "project:…" */
  context: string | null
  /** Left out while nobody has touched how the event repeats. */
  rule?: string | null
}

const at = (day: string, time: string) => new Date(`${day}T${time}`)
const overnight = (from: string, to: string) => (to <= from ? 1 : 0)

export const contextKey = (e: { course_id?: string | null; project_id?: string | null }) => (e.course_id ? `course:${e.course_id}` : e.project_id ? `project:${e.project_id}` : null)

/** The form shows one date and two times. An event that lasts for several days keeps its days. */
export function spanOf(form: Pick<EventForm, 'day' | 'from' | 'to' | 'allDay'>, event?: EventItem): [Date, Date] {
  const days = event ? differenceInCalendarDays(new Date(event.end_at), new Date(event.start_at)) : 0
  if (form.allDay) {
    const start = at(form.day, '00:00')
    return [start, addDays(start, event?.all_day ? Math.max(1, days) : 1)]
  }
  const more = event && !event.all_day ? days - overnight(isoTime(new Date(event.start_at)), isoTime(new Date(event.end_at))) : 0
  return [at(form.day, form.from), addDays(at(form.day, form.to), overnight(form.from, form.to) + more)]
}

/**
 * The body of a request: everything for a new event, and for an existing one only what was changed. A day of a series can have a time and
 * words of its own. Sent along with some other change, they would become those of the whole series.
 */
export function eventBody(form: EventForm, event?: EventItem): Partial<EventIn> {
  const words = { title: form.title.trim(), location: form.where.trim(), notes: form.notes, kind: form.kind, busy: form.busy, all_day: form.allDay }
  const out: Record<string, unknown> = Object.fromEntries(Object.entries(words).filter(([k, v]) => !event || v !== event[k as keyof typeof words]))
  const [start, end] = spanOf(form, event)
  // Whole days are the same when their dates are: a day of a clock change has 23 or 25 hours.
  const same = (a: Date, b: string) => (form.allDay && event?.all_day ? isSameDay(a, new Date(b)) : +a === +new Date(b))
  if (!event || !same(start, event.start_at) || !same(end, event.end_at)) Object.assign(out, { start_at: isoMoment(start), end_at: isoMoment(end) })
  if (!event || form.context !== contextKey(event)) {
    const [type, id] = form.context?.split(':') ?? []
    Object.assign(out, { course_id: type === 'course' ? id : null, project_id: type === 'project' ? id : null })
  }
  if (form.rule !== undefined) out.rrule = form.rule
  return out as Partial<EventIn>
}

/** The rhythm and the nature of an event belong to the whole series; one day cannot have them of its own. */
export const concernsSeries = (body: Partial<EventIn>) => ['rrule', 'kind', 'busy', 'all_day', 'course_id', 'project_id'].some((k) => k in body)

/** A rule without its end, which is all that somebody changes who only picks another last day. */
export const endless = (rule: string) => rule.replace(/;?(UNTIL|COUNT)=[^;]+/g, '')
