import { describe, expect, it } from 'vitest'
import { dayOf, isoOf, monthsAround, pack, weekday } from './timeScale'

describe('days', () => {
  it('go back and forth without shifting', () => {
    for (const iso of ['2027-01-01', '2027-02-28', '2027-03-28', '2027-10-31', '2028-02-29']) expect(isoOf(dayOf(iso))).toBe(iso)
    expect(dayOf('2027-03-29') - dayOf('2027-03-27')).toBe(2)
  })
  it('know their weekday', () => {
    expect([weekday(dayOf('2027-02-01')), weekday(dayOf('2027-02-03')), weekday(dayOf('2027-02-07'))]).toEqual([1, 3, 7])
    expect(weekday(dayOf('1969-12-29'))).toBe(1)
  })
  it('are covered by whole months with room on both sides', () => {
    const today = dayOf('2027-02-03')
    const months = monthsAround([dayOf('2026-11-20'), dayOf('2027-12-01')], today)
    expect(isoOf(months[0]!.from)).toBe('2026-10-01')
    expect(months[0]!.days).toBe(31)
    for (let i = 1; i < months.length; i++) expect(months[i]!.from).toBe(months[i - 1]!.from + months[i - 1]!.days)
    expect(months.at(-1)!.from + months.at(-1)!.days).toBeGreaterThan(dayOf('2027-12-01') + 119)
  })
})

describe('pack', () => {
  it('uses as few rows as possible and keeps the distance', () => {
    const { row, rows } = pack([{ id: 'a', from: 0, to: 100 }, { id: 'b', from: 50, to: 150 }, { id: 'c', from: 116, to: 200 }, { id: 'd', from: 110, to: 120 }], 16)
    expect(rows).toBe(3)
    expect([row.get('a'), row.get('b'), row.get('d'), row.get('c')]).toEqual([0, 1, 2, 0])
  })
  it('does not depend on the order of the input', () => {
    const items = Array.from({ length: 40 }, (_, i) => ({ id: String(i), from: (i * 37) % 90, to: ((i * 37) % 90) + 20 }))
    expect([...pack(items, 4).row].sort()).toEqual([...pack([...items].reverse(), 4).row].sort())
    const { row } = pack(items, 4)
    for (const a of items) for (const b of items) if (a !== b && row.get(a.id) === row.get(b.id)) expect(a.to + 4 <= b.from || b.to + 4 <= a.from).toBe(true)
  })
  it('accepts nothing', () => expect(pack([], 4)).toEqual({ row: new Map(), rows: 0 }))
})
