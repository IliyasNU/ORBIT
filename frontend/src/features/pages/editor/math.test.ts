import { expect, test } from 'vitest'
import { formulas } from './math'

const read = (text: string) => formulas(text).map((x) => [x.tex, x.display, text.slice(x.from, x.to)])

test('formulas between dollar signs', () => {
  expect(read('Закон Кулона: $F = k q_1 q_2 / r^2$.')).toEqual([['F = k q_1 q_2 / r^2', false, '$F = k q_1 q_2 / r^2$']])
  expect(read('$$\n\\int_0^1 x\\,dx\n$$')).toEqual([['\\int_0^1 x\\,dx', true, '$$\n\\int_0^1 x\\,dx\n$$']])
  expect(read('$a$ и $b$').map((x) => x[0])).toEqual(['a', 'b'])
})

test('money is not mathematics', () => {
  for (const text of ['$5 and $10', 'costs $5, maybe $7', '$5/$10', 'a $ b $ c', '$$', '$ $', 'Билет 50$, отель 100$ за ночь', '20$/час или 150$/день', 'в US$, не в A$.']) expect(read(text)).toEqual([])
})
