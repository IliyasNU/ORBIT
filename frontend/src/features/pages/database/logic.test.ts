import { describe, expect, it } from 'vitest'
import type { Filter, Row, Schema, Value } from '@/api/pages'
import { address, freeName, fromTsv, gapIn, glides, groupRows, holdPlace, linesOf, moved, nextHue, passes, placeIn, plain, presets, rangeOf, readNumber, readValue, shiftOf, shortUrl, step, toTsv, visibleRows } from './logic'

const schema: Schema = {
  properties: [
    { id: 'stage', name: 'Этап', type: 'select', options: [{ id: 'new', name: 'Новое', color: 'blue' }, { id: 'done', name: 'Готово', color: 'green' }] },
    { id: 'tags', name: 'Темы', type: 'multi_select', options: [{ id: 'a', name: 'Алгебра', color: 'blue' }, { id: 'b', name: 'Базы', color: 'teal' }] },
    { id: 'n', name: 'Оценка', type: 'number', options: [] }, { id: 'on', name: 'Когда', type: 'date', options: [] },
    { id: 'ok', name: 'Есть', type: 'checkbox', options: [] }, { id: 'who', name: 'Кто', type: 'text', options: [] },
  ],
}
const row = (id: string, title: string, properties: Record<string, Value> = {}): Row => ({ id, key: id, title, icon: '', properties, position: 0, has_content: false, created_at: '2027-02-01T20:30:00Z', updated_at: '2027-02-02T10:00:00Z' })
const rows = [
  row('1', 'Глава 10', { stage: 'done', n: 5, on: '2027-02-03', tags: ['b'], ok: true, who: 'Ёжик' }),
  row('2', 'Глава 9', { stage: 'new', n: 12, on: '2027-02-01T10:30', tags: ['a', 'b'] }),
  row('3', 'Введение', {}),
]
const ids = (list: Row[]) => list.map((r) => r.id).join('')
const today = '2027-02-03'
const filter = (f: Partial<Filter> & { prop: string; op: Filter['op'] }) => ids(visibleRows(rows, schema, { filters: [{ value: null, ...f }], sort: [] }, today))
const sort = (prop: string, dir: 'asc' | 'desc' = 'asc') => ids(visibleRows(rows, schema, { filters: [], sort: [{ prop, dir }] }, today))

describe('filters', () => {
  it('compares every kind of value', () => {
    expect(filter({ prop: 'stage', op: 'is', value: 'done' })).toBe('1')
    expect(filter({ prop: 'stage', op: 'is', value: ['done', 'new'] })).toBe('12')
    expect(filter({ prop: 'stage', op: 'is_not', value: 'done' })).toBe('23')
    expect(filter({ prop: 'tags', op: 'contains', value: ['a'] })).toBe('2')
    expect(filter({ prop: 'tags', op: 'not_contains', value: 'b' })).toBe('3')
    expect(filter({ prop: 'n', op: 'gt', value: 5 })).toBe('2')
    expect(filter({ prop: 'n', op: 'is_not', value: 5 })).toBe('23')
    expect(filter({ prop: 'on', op: 'lte', value: 'today' })).toBe('12')
    expect(filter({ prop: 'on', op: 'is', value: '2027-02-01' })).toBe('2')
    expect(filter({ prop: 'ok', op: 'is', value: false })).toBe('23')
    expect(filter({ prop: 'who', op: 'contains', value: 'еж' })).toBe('1')
    expect(filter({ prop: 'title', op: 'contains', value: 'глава' })).toBe('12')
    expect(filter({ prop: 'n', op: 'empty' })).toBe('3')
    expect(filter({ prop: 'n', op: 'not_empty' })).toBe('12')
  })
  it('ignores unfinished conditions and unknown properties', () => {
    expect(filter({ prop: 'stage', op: 'is', value: [] })).toBe('123')
    expect(filter({ prop: 'gone', op: 'is', value: 'x' })).toBe('123')
  })
  it('compares moments of change by day', () => {
    expect(passes(rows[0]!, { prop: 'updated_at', op: 'lt', value: '2027-02-05' }, 'date', today)).toBe(true)
  })
  it('searches in titles, options and text', () => {
    expect(ids(visibleRows(rows, schema, { filters: [], sort: [] }, today, 'базы алг'))).toBe('2')
    expect(ids(visibleRows(rows, schema, { filters: [], sort: [] }, today, 'ежик'))).toBe('1')
  })
  it('fills a new row so that it stays visible', () => {
    expect(presets({ filters: [{ prop: 'stage', op: 'is', value: ['new'] }, { prop: 'on', op: 'lte', value: 'today' }, { prop: 'n', op: 'empty', value: null }] }, schema, today)).toEqual({ stage: 'new', on: today })
  })
})

describe('sorting and groups', () => {
  it('sorts by meaning and keeps empty values last', () => {
    expect(sort('title')).toBe('321')
    expect(sort('title', 'desc')).toBe('123')
    expect(sort('n')).toBe('123')
    expect(sort('n', 'desc')).toBe('213')
    expect(sort('stage')).toBe('213')
    expect(sort('on')).toBe('213')
    expect(sort('ok', 'desc')).toBe('123')
  })
  it('groups by option with an unsorted group first', () => {
    expect(groupRows(rows, schema.properties[0]).map((g) => [g.key, ids(g.rows)])).toEqual([['none', '3'], ['new', '2'], ['done', '1']])
    expect(groupRows(rows, schema.properties[4]).map((g) => [g.key, ids(g.rows)])).toEqual([['false', '23'], ['true', '1']])
    expect(groupRows(rows, undefined)[0]!.rows).toHaveLength(3)
  })
})

describe('values', () => {
  it('reads numbers as people write them', () => {
    expect(['1 234,5', '1,234.5', '1.234,5', '−3', '12 %', '1,5', 'abc', '1,234,567'].map(readNumber)).toEqual([1234.5, 1234.5, 1234.5, -3, 12, 1.5, null, 1234567])
  })
  it('turns pasted text into values and back', () => {
    const [stage, tags, n, , ok] = schema.properties
    expect(readValue(stage!, 'готово')).toBe('done')
    expect(readValue(stage!, 'нет такого')).toBeUndefined()
    expect(readValue(tags!, 'Базы, алгебра')).toEqual(['b', 'a'])
    expect(readValue(n!, '3,5')).toBe(3.5)
    expect(readValue(ok!, 'да')).toBe(true)
    expect(plain(tags, ['a', 'b'])).toBe('Алгебра, Базы')
  })
  it('reads dates and addresses the way people write them', () => {
    const on = schema.properties[3]!
    const day = new Date(2027, 1, 3)
    expect(readValue(on, '2027-02-05', day)).toBe('2027-02-05')
    expect(readValue(on, '2027-02-05T14:30', day)).toBe('2027-02-05T14:30')
    expect(readValue(on, plain(on, '2027-02-05T14:30'), day)).toBe('2027-02-05T14:30')
    expect(readValue(on, '15.02', day)).toBe('2027-02-15')
    expect(readValue(on, '15.02.2027 9:05', day)).toBe('2027-02-15T09:05')
    expect(readValue(on, 'потом', day)).toBeUndefined()
    expect(address('kaspi.kz/job')).toBe('https://kaspi.kz/job')
    expect(address('hr@kaspi.kz')).toBe('mailto:hr@kaspi.kz')
    expect(address('http://a.b')).toBe('http://a.b')
    expect(shortUrl('https://www.hh.kz/vacancy/1/')).toBe('hh.kz/vacancy/1')
  })
  it('offers the least used colour', () => {
    expect(nextHue([])).toBe('blue')
    expect(nextHue(['blue', 'orange', 'blue'])).toBe('teal')
  })
})

describe('geometry', () => {
  it('moves items', () => {
    expect(moved(['a', 'b', 'c'], 0, 2)).toEqual(['b', 'a', 'c'])
    expect(moved(['a', 'b', 'c'], 2, 0)).toEqual(['c', 'a', 'b'])
    expect(moved(['a', 'b', 'c'], 1, 1)).toEqual(['a', 'b', 'c'])
  })
  it('walks between cells', () => {
    expect(step({ row: 0, col: 0 }, 'ArrowUp', 3, 4)).toEqual({ row: 0, col: 0 })
    expect(step({ row: 0, col: 3 }, 'Tab', 3, 4)).toEqual({ row: 1, col: 0 })
    expect(step({ row: 2, col: 3 }, 'Tab', 3, 4)).toBeNull()
    expect(step({ row: 1, col: 0 }, 'BackTab', 3, 4)).toEqual({ row: 0, col: 3 })
    expect(step({ row: 1, col: 1 }, 'Enter', 3, 4)).toEqual({ row: 2, col: 1 })
  })
})

describe('order that does not jump', () => {
  const byId = (order: string) => [...order].map((id) => rows[Number(id) - 1]!)
  it('keeps the row being edited where it was', () => {
    expect(ids(holdPlace(byId('231'), ['1', '2', '3'], rows[0]))).toBe('123')
    expect(ids(holdPlace(byId('13'), ['1', '2', '3'], rows[1]))).toBe('123')
    expect(ids(holdPlace(byId('13'), ['1', '3'], rows[1]))).toBe('13')
    expect(ids(holdPlace(byId('12'), ['3', '1', '2'], rows[2]))).toBe('312')
  })
  it('glides only for small changes', () => {
    const many = Array.from({ length: 100 }, (_, i) => String(i))
    expect(glides(many, many.filter((k) => k !== '7'))).toBe(true)
    expect(glides(many, ['new', ...many])).toBe(true)
    expect(glides(many, moved(many, 3, 60))).toBe(true)
    expect(glides(many, moved(many, 60, 3))).toBe(true)
    expect(glides(many, [...many].reverse())).toBe(false)
    expect(glides(many, many.slice(50))).toBe(false)
    expect(glides([], many)).toBe(false)
  })
})

describe('lines', () => {
  const size = { row: 36, group: 40, add: 30 }
  const flat = linesOf(groupRows(rows, undefined), false, new Set(), size)
  const grouped = linesOf(groupRows(rows, schema.properties[0]), true, new Set(['new']), size)
  const names = (l: typeof flat) => l.lines.map((x) => `${x.key}@${x.at}`)
  it('lays out rows and groups', () => {
    expect(names(flat)).toEqual(['1@0', '2@36', '3@72', 'add all@108'])
    expect(flat.height).toBe(138)
    expect(names(grouped)).toEqual(['group none@0', '3@40', 'add none@76', 'group new@106', 'group done@146', '1@186', 'add done@222'])
  })
  it('draws only lines near the visible part', () => {
    const { lines } = linesOf([{ key: 'all', option: null, value: null, rows: Array.from({ length: 1000 }, (_, i) => row(String(i), '')) }], false, new Set(), size)
    expect(rangeOf(lines, 0, 360, 8)).toEqual([0, 20])
    expect(rangeOf(lines, 3600, 360, 8)).toEqual([92, 120])
    expect(rangeOf(lines, 99_999, 360, 8)).toEqual([992, 1001])
    expect(rangeOf([], 0, 360)).toEqual([0, 0])
  })
  it('finds the place of a dragged row', () => {
    expect([-5, 10, 20, 70, 100, 999].map((y) => gapIn(flat.lines, y))).toEqual([0, 0, 1, 2, 3, 3])
    expect(placeIn(flat.lines, 0, 3)).toMatchObject({ after: '3' })
    expect(placeIn(flat.lines, 2, 0)).toMatchObject({ before: '1' })
    expect(placeIn(grouped.lines, 1, 6)).toMatchObject({ after: '1', group: { key: 'done' } })
    expect(placeIn(grouped.lines, 1, 5)).toMatchObject({ before: '1', group: { key: 'done' } })
    expect(placeIn(grouped.lines, 5, 1)).toMatchObject({ before: '3', group: { key: 'none' } })
    expect(placeIn(grouped.lines, 5, 4)).toBeNull()
    expect([0, 1, 2, 3].map((i) => shiftOf(i, 0, 3, 36))).toEqual([0, -36, -36, 0])
    expect([0, 1, 2, 3].map((i) => shiftOf(i, 2, 0, 36))).toEqual([36, 36, 0, 0])
  })
})

describe('clipboard', () => {
  it('copies and reads cells with line breaks, tabs and quotes', () => {
    const cells = [['Глава «1»', 'две\nстроки'], ['say "hi"', 'a\tb'], ['', '5']]
    expect(fromTsv(toTsv(cells))).toEqual(cells)
    expect(fromTsv('a\tb\r\nc\td\r\n')).toEqual([['a', 'b'], ['c', 'd']])
    expect(fromTsv('"Hello" world')).toEqual([['"Hello" world']])
  })
  it('finds a free name', () => {
    expect(freeName('Дата', ['Текст', 'дата'])).toBe('Дата 2')
    expect(freeName('Дата', [])).toBe('Дата')
  })
})
