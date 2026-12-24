import { merge } from './WeekWindows'

test('overlapping and touching windows become one', () => {
  expect(merge([{ from: 600, to: 720 }, { from: 540, to: 600 }, { from: 900, to: 960 }])).toEqual([{ from: 540, to: 720 }, { from: 900, to: 960 }])
})
test('slivers disappear', () => expect(merge([{ from: 600, to: 610 }])).toEqual([]))
