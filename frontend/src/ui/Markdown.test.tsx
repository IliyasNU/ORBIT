import { render, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { Markdown } from './Markdown'

const html = (text: string) => render(<MemoryRouter><Markdown text={text} /></MemoryRouter>).container

test('formats text and lists', () => {
  const c = html('**Сегодня** два дела:\n\n- `10:00` лекция\n- [задача](/tasks/1)\n\n1. раз\n2. два')
  expect(c.querySelector('strong')?.textContent).toBe('Сегодня')
  expect(c.querySelectorAll('li')).toHaveLength(4)
  expect(c.querySelector('a')?.getAttribute('href')).toBe('/tasks/1')
})

test('never renders HTML or unsafe links', () => {
  const c = html('<img src=x onerror=alert(1)> [x](javascript:alert(1)) [y](//evil.example)')
  expect(c.querySelector('img')).toBeNull()
  expect(c.querySelector('a')).toBeNull()
  expect(c.textContent).toContain('<img src=x')
})

test('draws formulas in the notations models use', async () => {
  const c = html('Сила $F = k_1 q_1 * q_2$ и \\(E = mc^2\\), билет за $5 или $10.\n\n$$\n\\int_0^1 x\\,dx\n$$\n\n\\[\na^2\n\\]\nдальше')
  await waitFor(() => expect(c.querySelectorAll('.katex')).toHaveLength(4))
  expect(c.querySelectorAll('.katex-display')).toHaveLength(2)
  expect(c.querySelector('em')).toBeNull()
  expect(c.textContent).toContain('билет за $5 или $10.')
  expect(c.textContent).toContain('дальше')
})

test('a formula at the beginning of a sentence, and unfinished ones', async () => {
  const c = html('$$x$$ это корень\n\\[y\\] тоже\n\n$$\nz + 1')
  await waitFor(() => expect(c.querySelectorAll('.katex')).toHaveLength(3))
  expect(c.textContent).toContain('это корень')
  expect(c.textContent).toContain('тоже')
  expect(html('$$').textContent).toBe('')
})

test('prices with the sign after the number stay text', () => {
  const c = html('Билет 50$, отель 100$ за ночь; сила $F$.')
  expect(c.textContent).toContain('Билет 50$, отель 100$ за ночь; сила ')
  expect(c.textContent).not.toContain('$F$')
})
