import type { EventItem } from '@/api/types'
import { concernsSeries, endless, eventBody, type EventForm, spanOf } from './eventForm'

const moment = (day: number, h: number, m = 0) => new Date(2027, 0, day, h, m)
const event = (start: Date, end: Date, more: Partial<EventItem> = {}) => ({
  id: 'e', occurrence: start.toISOString(), title: 'Лекция', kind: 'class', start_at: start.toISOString(), end_at: end.toISOString(), all_day: false, recurring: true,
  rrule: 'FREQ=MONTHLY;BYMONTHDAY=25', location: '101', notes: 'Сегодня тест', busy: true, course_id: 'c1', project_id: null, ...more,
}) as EventItem
const form = (more: Partial<EventForm> = {}): EventForm => ({ title: 'Лекция', day: '2027-01-25', from: '10:00', to: '11:15', allDay: false, kind: 'class', where: '101', notes: 'Сегодня тест', busy: true, context: 'course:c1', ...more })
const lecture = event(moment(25, 10), moment(25, 11, 15))

test('only what was changed is sent, so that the words of one day do not become those of a series', () => {
  expect(eventBody(form(), lecture)).toEqual({})
  expect(eventBody(form({ where: ' 205 ' }), lecture)).toEqual({ location: '205' })
  expect(Object.keys(eventBody(form({ from: '12:00', to: '13:15' }), lecture))).toEqual(['start_at', 'end_at'])
  expect(eventBody(form({ rule: null }), lecture)).toEqual({ rrule: null })
  expect(eventBody(form({ context: 'project:p1' }), lecture)).toEqual({ course_id: null, project_id: 'p1' })
})

test('a new event is sent whole', () => {
  expect(eventBody(form({ rule: 'FREQ=DAILY' }))).toMatchObject({ title: 'Лекция', location: '101', kind: 'class', busy: true, all_day: false, course_id: 'c1', project_id: null, rrule: 'FREQ=DAILY' })
})

test('what lasts for days keeps its days', () => {
  const trip = event(moment(25, 0), moment(28, 0), { all_day: true })
  expect(eventBody(form({ allDay: true }), trip)).toEqual({})
  expect(spanOf({ day: '2027-01-26', from: '', to: '', allDay: true }, trip)).toEqual([moment(26, 0), moment(29, 0)])
  // One day of the year has an hour more; it is still the same day.
  const longer = event(moment(25, 0), new Date(2027, 0, 26, 0, 59), { all_day: true })
  expect(eventBody(form({ allDay: true, title: 'Отдых' }), longer)).toEqual({ title: 'Отдых' })
  const night = event(moment(25, 22), moment(26, 6))
  expect(eventBody(form({ from: '22:00', to: '06:00' }), night)).toEqual({})
  const hike = event(moment(25, 20), moment(27, 10))
  expect(eventBody(form({ from: '20:00', to: '10:00' }), hike)).toEqual({})
  expect(spanOf({ day: '2027-01-25', from: '21:00', to: '10:00', allDay: false }, hike)).toEqual([moment(25, 21), moment(27, 10)])
})

test('one day cannot have a rhythm or a kind of its own', () => {
  expect(concernsSeries({ location: '205', notes: '' })).toBe(false)
  expect(concernsSeries({ kind: 'meeting' })).toBe(true)
  expect(concernsSeries({ rrule: null })).toBe(true)
})

test('another last day leaves the rest of the rule as it is', () => {
  expect(endless('FREQ=MONTHLY;BYDAY=3MO;UNTIL=20270430T185959Z')).toBe('FREQ=MONTHLY;BYDAY=3MO')
  expect(endless('FREQ=WEEKLY;COUNT=4;BYDAY=MO')).toBe('FREQ=WEEKLY;BYDAY=MO')
})
