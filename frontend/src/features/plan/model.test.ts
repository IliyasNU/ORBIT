import { expect, test } from 'vitest'
import type { Block } from '@/api/types'
import { buildItems } from './model'

const block = (kind: string) => ({ id: kind, title: 'Quiz 1', kind, status: 'planned', start_at: '2026-12-29T10:30:00Z', end_at: '2026-12-29T12:00:00Z' }) as unknown as Block

test('time planned for a quiz does not look like the quiz itself', () => {
  const items = buildItems([], [block('quiz'), block('exam'), block('reading')], null, () => 'blue', undefined, (x) => `Подготовка: ${x}`)
  expect(items.map((i) => i.title)).toEqual(['Подготовка: Quiz 1', 'Подготовка: Quiz 1', 'Quiz 1'])
})
