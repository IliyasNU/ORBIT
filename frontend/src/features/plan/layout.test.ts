import { splitTitle } from './model'
import { startOfWeek } from '@/lib/format'
import { layout, weeksOf } from './layout'

const first = new Date(2027, 1, 1)
const item = (key: string, day: number, h1: number, h2: number) => ({ key, start: new Date(2027, 1, 1 + day, 0, h1 * 60), end: new Date(2027, 1, 1 + day, 0, h2 * 60) })

test('items that do not overlap use the full width', () => {
  const s = layout([item('a', 0, 9, 10), item('b', 0, 10, 11)], first, 7)
  expect(s.map((x) => [x.column, x.columns])).toEqual([[0, 1], [0, 1]])
})

test('overlapping items share the width and free columns are reused', () => {
  const s = layout([item('a', 0, 9, 12), item('b', 0, 9, 10), item('c', 0, 10, 11), item('d', 0, 13, 14)], first, 7)
  const by = Object.fromEntries(s.map((x) => [x.key, [x.column, x.columns]]))
  expect(by).toEqual({ a: [0, 2], b: [1, 2], c: [1, 2], d: [0, 1] })
})

test('an item across midnight is drawn on both days', () => {
  const s = layout([item('n', 1, 23, 25)], first, 7)
  expect(s.map((x) => [x.day, x.from, x.to, x.head, x.tail])).toEqual([[1, 1380, 1440, true, false], [2, 0, 60, false, true]])
})

test('days outside of the range are skipped', () => {
  expect(layout([item('x', -1, 9, 10), item('y', 8, 9, 10)], first, 7)).toEqual([])
})

test('a class shows what it is about apart from its course', () => {
  expect(splitTitle('Физика II · практика', { title: 'Физика II', name: 'Физика II' })).toEqual(['Физика II', 'практика'])
  expect(splitTitle('Физика II', { title: 'Физика II', name: 'Физика' })).toEqual(['Физика'])
  expect(splitTitle('Консультация', { title: 'Физика II', name: 'Физика II' })).toEqual(['Консультация'])
})

test('a month has a row for each of its days', () => {
  const weeks = (year: number, month: number, start: 1 | 7) => { const d = new Date(year, month - 1, 10); return weeksOf(d, startOfWeek(new Date(year, month - 1, 1), start)) }
  expect(weeks(2027, 2, 1)).toBe(4) // Monday to Sunday exactly
  expect(weeks(2027, 5, 1)).toBe(6) // 31 May is a Monday
  expect(weeks(2027, 5, 7)).toBe(6)
  expect(weeks(2027, 3, 1)).toBe(5)
})
