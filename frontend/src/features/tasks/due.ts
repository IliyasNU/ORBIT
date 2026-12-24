import { addDays, differenceInCalendarDays } from 'date-fns'
import type { Task } from '@/api/types'
import type { Dictionary } from '@/i18n'
import { type Formatter, isoDay, startOfWeek, toDate } from '@/lib/format'

export function dueLabel(task: Pick<Task, 'due_date' | 'due_time'>, f: Formatter, today: Date): string | null {
  if (!task.due_date) return null
  const day = f.relativeDay(task.due_date, today)
  return task.due_time ? `${day}, ${task.due_time.slice(0, 5)}` : day
}

/** Homework has a deadline, an errand has its day. Only errands can choose. */
export const isErrand = (task: Pick<Task, 'kind' | 'course_id' | 'project_id' | 'parent_id'>) => task.kind === 'task' && !task.course_id && !task.project_id && !task.parent_id

export type DueGroup = 'decide' | 'today' | 'tomorrow' | 'week' | 'nextWeek' | 'later' | 'none'

export function dueGroup(task: Pick<Task, 'due_date'>, today: Date, first: 1 | 7): DueGroup {
  if (!task.due_date) return 'none'
  const day = toDate(task.due_date)
  const diff = differenceInCalendarDays(day, today)
  if (diff < 0) return 'decide'
  if (diff === 0) return 'today'
  if (diff === 1) return 'tomorrow'
  const end = addDays(startOfWeek(today, first), 7)
  if (day < end) return 'week'
  return day < addDays(end, 7) ? 'nextWeek' : 'later'
}

export function quickDates(today: Date, t: Dictionary): [string, string][] {
  const weekday = today.getDay() || 7
  return [
    [t.dates.today, isoDay(today)],
    [t.dates.tomorrow, isoDay(addDays(today, 1))],
    ...(weekday < 6 ? [[t.dates.weekend, isoDay(addDays(today, 6 - weekday))] as [string, string]] : []),
    [t.dates.nextWeek, isoDay(addDays(today, 8 - weekday))],
  ]
}
