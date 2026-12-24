import { type LayoutStep, layoutMap, type MapLayout, METRICS, spread, trace } from './layout'

const step = (id: string, band: string | null, ...deps: string[]): LayoutStep => ({ id, band, deps, order: Number.parseInt(id.replace(/\D/g, ''), 10) || id.charCodeAt(0) })
const byColumn = (l: MapLayout) => [...new Set(l.nodes.map((n) => n.x))].map((x) => l.nodes.filter((n) => n.x === x))
const at = (l: MapLayout, id: string) => l.nodes.find((n) => n.id === id)!

/** Links that cross between two neighbouring layers, counted from the drawn points. */
function crossings(l: MapLayout): number {
  const parts = new Map<string, [number, number, number, number]>()
  for (const e of l.edges) for (let i = 1; i < e.points.length; i++) { const p = [...e.points[i - 1]!, ...e.points[i]!] as [number, number, number, number]; parts.set(p.join(), p) }
  const all = [...parts.values()]
  let n = 0
  for (const a of all) for (const b of all) if (a !== b && a[0] === b[0] && a[2] === b[2] && a[1] < b[1] && a[3] > b[3]) n++
  return n
}

test('a chain becomes one straight line in reading order', () => {
  const l = layoutMap([step('1', 'a'), step('2', 'a', '1'), step('3', 'b', '2'), step('4', 'b', '3')], ['a', 'b'])
  expect(new Set(l.nodes.map((n) => n.y)).size).toBe(1)
  expect(l.nodes.map((n) => n.x)).toEqual(l.nodes.map((n) => n.x).toSorted((a, b) => a - b))
  expect(trace(l.edges[0]!.points, 'right', 12, 12)).toMatch(/^M[\d.]+ 0L[\d.]+ 0$/)
})

test('milestones follow each other and never share a layer', () => {
  const l = layoutMap([step('1', 'a'), step('2', 'b'), step('3', 'c'), step('4', 'a', '1')], ['a', 'b', 'c'])
  const xs = (b: number) => l.nodes.filter((n) => n.band === b).map((n) => n.x)
  expect(Math.max(...xs(0))).toBeLessThan(l.bands[0]!.to)
  expect(Math.min(...xs(1))).toBeGreaterThan(l.bands[1]!.from)
  expect(l.bands[0]!.to).toBe(l.bands[1]!.from)
  expect(l.bands[1]!.to).toBe(l.bands[2]!.from)
})

test('an empty milestone keeps its place', () => {
  const l = layoutMap([step('1', 'a'), step('2', 'c', '1')], ['a', 'b', 'c'])
  expect(l.bands[1]!.to - l.bands[1]!.from).toBeGreaterThan(100)
  expect(at(l, '2').x).toBeGreaterThan(l.bands[1]!.to)
})

test('a step stands after everything it depends on', () => {
  const l = layoutMap([step('1', 'a'), step('2', 'a', '1'), step('3', 'a', '1'), step('4', 'a', '2', '3'), step('5', 'a', '4', '1')], ['a'])
  for (const e of l.edges) expect(at(l, e.from).x).toBeLessThan(at(l, e.to).x)
})

test('two parallel ways are symmetrical around the step they start from', () => {
  const l = layoutMap([step('1', 'a'), step('2', 'a', '1'), step('3', 'a', '1'), step('4', 'a', '2', '3')], ['a'])
  expect(at(l, '2').y + at(l, '3').y).toBeCloseTo(2 * at(l, '1').y, 0)
  expect(at(l, '4').y).toBeCloseTo(at(l, '1').y, 0)
})

test('crossings that can be avoided are avoided', () => {
  const l = layoutMap([step('1', 'a'), step('2', 'a'), step('3', 'a'), step('4', 'b', '3'), step('5', 'b', '2'), step('6', 'b', '1')], ['a', 'b'])
  expect(crossings(l)).toBe(0)
})

test('a long link does not run through the steps between its ends', () => {
  const l = layoutMap([step('1', 'a'), step('2', 'a', '1'), step('3', 'a', '2'), step('4', 'a', '3', '1')], ['a'])
  const long = l.edges.find((e) => e.from === '1' && e.to === '4')!
  expect(long.points).toHaveLength(4)
  for (const [x, y] of long.points.slice(1, -1)) for (const n of l.nodes) if (n.x === x) expect(Math.abs(n.y - y)).toBeGreaterThanOrEqual(METRICS.right.lineNode - 0.5)
})

test('a milestone that contradicts the links is drawn as a way back', () => {
  const l = layoutMap([step('1', 'b'), step('2', 'a', '1')], ['a', 'b'])
  expect(l.edges[0]).toMatchObject({ from: '1', to: '2', back: true })
  expect(at(l, '2').x).toBeLessThan(at(l, '1').x)
})

test('steps without links fill several short columns instead of one endless one', () => {
  const l = layoutMap(Array.from({ length: 30 }, (_, i) => step(String(i + 1), 'a')), ['a'])
  expect(Math.max(...byColumn(l).map((c) => c.length))).toBeLessThanOrEqual(7)
  // Reading order stays: down the first column, then the next one.
  expect(at(l, '1').x).toBe(at(l, '2').x)
  expect(at(l, '1').y).toBeLessThan(at(l, '2').y)
})

test('unknown, repeated and circular links do not break the map', () => {
  const l = layoutMap([step('1', 'a', '2', 'gone', '1'), step('2', 'a', '1', '1')], ['a'])
  expect(l.nodes).toHaveLength(2)
  expect(l.nodes.every((n) => Number.isFinite(n.x) && Number.isFinite(n.y))).toBe(true)
})

test('on phones the map runs down and at most two steps stand side by side', () => {
  const l = layoutMap([step('1', 'a'), step('2', 'a'), step('3', 'a'), step('4', 'b', '1')], ['a', 'b'], 'down')
  expect(at(l, '4').y).toBeGreaterThan(at(l, '1').y)
  expect(at(l, '3').y).toBeGreaterThan(at(l, '1').y)
  expect(l.nodes.every((n) => n.room >= 100)).toBe(true)
  expect(l.width).toBeLessThan(230)
})

test('neighbours in a layer always keep their distance', () => {
  let seed = 7
  const random = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647 }
  const steps = Array.from({ length: 150 }, (_, i) => step(String(i + 1), `m${Math.floor(i / 30)}`, ...Array.from({ length: Math.floor(random() * 3) }, () => String(Math.max(1, i - Math.floor(random() * 9)))).filter((d) => Number(d) <= i)))
  const bands = ['m0', 'm1', 'm2', 'm3', 'm4']
  const started = performance.now()
  const l = layoutMap(steps, bands)
  expect(performance.now() - started).toBeLessThan(400)
  for (const row of byColumn(l)) {
    const ys = row.map((n) => n.y).sort((a, b) => a - b)
    for (let i = 1; i < ys.length; i++) expect(ys[i]! - ys[i - 1]!).toBeGreaterThanOrEqual(METRICS.right.nodeNode - 1)
  }
  expect(layoutMap([...steps].reverse(), bands)).toEqual(l)
})

test('spread moves as little as the distances allow', () => {
  expect(spread([0, 0], [1, 1], [0, 10])).toEqual([-5, 5])
  expect(spread([0, 50, 60], [1, 1, 1], [0, 10, 10])).toEqual([0, 50, 60])
  expect(spread([0, 0], [1, 1000], [0, 10])[1]).toBeCloseTo(0, 1)
})

it('leaves more room under longer labels', () => {
  const low = (lines: number) => {
    const map = layoutMap([{ id: 'a', band: null, deps: [], order: 1 }, { id: 'b', band: null, deps: ['a'], order: 2, lines }, { id: 'c', band: null, deps: ['a'], order: 3, lines: 1 }], [null])
    const [b, c] = ['b', 'c'].map((id) => map.nodes.find((n) => n.id === id)!)
    return c!.y - b!.y
  }
  expect(low(3) - low(1)).toBe(2 * METRICS.right.line)
})
