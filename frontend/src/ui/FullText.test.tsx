import { act, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { FullText } from './FullText'

const LONG = 'Лабораторная работа № 1 «Исследование электростатического поля»'

beforeEach(() => {
  vi.useFakeTimers()
  // jsdom has no layout: everything with this class is cut.
  vi.spyOn(Element.prototype, 'scrollWidth', 'get').mockImplementation(function (this: Element) { return this.classList.contains('cut') ? 300 : 0 })
})
afterEach(() => { vi.useRealTimers(); vi.restoreAllMocks() })

const shown = () => document.querySelector('[data-fulltext]')?.textContent ?? null
const over = (el: Element) => { const e = new MouseEvent('pointerover', { bubbles: true }); Object.assign(e, { pointerType: 'mouse' }); fireEvent(el, e); act(() => { vi.advanceTimersByTime(500) }) }
const page = (row: React.ReactNode) => render(<>{row}<FullText /></>)

test('a name that is cut is shown in full, also when the pointer is on another part of its row', () => {
  page(<button type="button"><i data-testid="dot" /><span className="cut" style={{ textOverflow: 'ellipsis' }}>{LONG}</span></button>)
  over(screen.getByTestId('dot'))
  expect(shown()).toBe(LONG)
  fireEvent.pointerDown(document.body)
  expect(shown()).toBeNull()
})

test('nothing is repeated when the name is there as a whole', () => {
  page(<button type="button" data-full="Физика II"><span style={{ textOverflow: 'ellipsis' }}>Физика II</span></button>)
  over(screen.getByRole('button'))
  expect(shown()).toBeNull()
})

test('a short name is explained by the full one', () => {
  page(<a href="/x" data-full="Математический анализ II"><span>Матан</span></a>)
  over(screen.getByText('Матан'))
  expect(shown()).toBe('Математический анализ II')
})
