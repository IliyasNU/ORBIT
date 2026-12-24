import { render } from '@testing-library/react'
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
