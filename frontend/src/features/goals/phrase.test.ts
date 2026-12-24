import { expect, test } from 'vitest'
import { readRhythm as read } from './phrase'

test('a rhythm the way people say it', () => {
  expect(read('Казахский по будням')).toEqual({ title: 'Казахский', weekdays: [1, 2, 3, 4, 5] })
  expect(read('Зал пн ср пт в 7:30')).toEqual({ title: 'Зал', weekdays: [1, 3, 5], time: '07:30' })
  expect(read('Английские слова каждый день 15 мин утром')).toEqual({ title: 'Английские слова', perWeek: 7, minutes: 15, window: 'morning' })
  expect(read('Бег 3 раза в неделю по полчаса')).toEqual({ title: 'Бег', perWeek: 3, minutes: 30 })
  expect(read('Бассейн по вторникам и четвергам вечером')).toEqual({ title: 'Бассейн', weekdays: [2, 4], window: 'evening' })
  expect(read('Чтение перед сном')).toEqual({ title: 'Чтение перед сном', window: 'evening' })
  expect(read('Gym twice a week for 60 minutes')).toEqual({ title: 'Gym', perWeek: 2, minutes: 60 })
  expect(read('Stretching on weekdays at 7 am')).toEqual({ title: 'Stretching', weekdays: [1, 2, 3, 4, 5], time: '07:00' })
})

test('ordinary words stay words', () => {
  for (const title of ['Читать 20 минут тишины?', 'Дневник', 'Среда обитания', 'Sun salutation', '10 отжиманий', 'Вода', 'Раз и навсегда', 'Sunday']) expect(read(title).title.length).toBeGreaterThan(0)
  expect(read('Дневник')).toEqual({ title: 'Дневник' })
  expect(read('10 отжиманий')).toEqual({ title: '10 отжиманий' })
})
