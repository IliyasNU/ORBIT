import { parseDay, parseDuration, parseTime } from './parse'

const today = new Date(2027, 0, 18) // Monday

test.each([
  ['сегодня', '2027-01-18'], ['завтра', '2027-01-19'], ['послезавтра', '2027-01-20'], ['пт', '2027-01-22'], ['в пятницу', '2027-01-22'],
  ['понедельник', '2027-01-25'], ['через 3 дня', '2027-01-21'], ['через неделю', '2027-01-25'], ['15.02', '2027-02-15'], ['15.02.2028', '2028-02-15'],
  ['5 марта', '2027-03-05'], ['Mar 5', '2027-03-05'], ['next fri', '2027-01-22'], ['tomorrow', '2027-01-19'], ['in 2 weeks', '2027-02-01'],
  ['20', '2027-01-20'], ['3', '2027-02-03'], ['31.02', null], ['ерунда', null], ['', null],
])('parseDay(%s)', (input, expected) => expect(parseDay(input, today)).toBe(expected))

test('dates typed in December mean the coming January', () => {
  expect(parseDay('12 января', new Date(2026, 11, 23))).toBe('2027-01-12')
})

test.each([
  ['9', '09:00'], ['930', '09:30'], ['9:30', '09:30'], ['9.30', '09:30'], ['18', '18:00'], ['6pm', '18:00'], ['12am', '00:00'], ['25', null], ['9:70', null],
])('parseTime(%s)', (input, expected) => expect(parseTime(input, true)).toBe(expected))

test('a bare number inside a date is not a time', () => expect(parseTime('15 марта')).toBeNull())

test.each([
  ['90', 90], ['1.5', 90], ['1,5ч', 90], ['1ч 30м', 90], ['2h', 120], ['45м', 45], ['1:15', 75], ['3', 180], ['x', null],
])('parseDuration(%s)', (input, expected) => expect(parseDuration(input)).toBe(expected))
