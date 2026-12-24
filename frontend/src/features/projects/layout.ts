/**
 * Layered layout of a roadmap, a pure function.
 *
 * Milestones are bands that follow each other along the reading direction. Inside a band a step stands one layer after the
 * steps it depends on. Links that skip layers reserve a place in every layer they pass, so they never run through a step.
 * Steps are ordered to avoid crossings, then lines are straightened as far as the distances allow. The same input always
 * gives the same picture, and the order of the project is only left when that saves a crossing.
 */
export type Direction = 'right' | 'down'
/** `lines` is the height of the label. It depends on the title alone, so finishing a step never moves the others. */
export type LayoutStep = { id: string; band: string | null; deps: readonly string[]; order: number; lines?: number }
export type Point = readonly [number, number]
export type MapNode = { id: string; x: number; y: number; layer: number; band: number; room: number }
export type MapEdge = { id: string; from: string; to: string; points: Point[]; back: boolean }
export type MapBand = { id: string | null; from: number; to: number }
export type MapLayout = { nodes: MapNode[]; edges: MapEdge[]; bands: MapBand[]; width: number; height: number }

type Metrics = { layer: number; band: number; side: number; nodeNode: number; nodeLine: number; lineNode: number; lineLine: number; line: number; most: (n: number) => number; label: number }
/** Labels hang below the steps when the map runs to the right and stand beside them when it runs down. */
export const METRICS: Record<Direction, Metrics> = {
  right: { layer: 184, band: 64, side: 92, nodeNode: 74, nodeLine: 50, lineNode: 34, lineLine: 16, line: 17, most: (n) => Math.max(4, Math.ceil(Math.sqrt(n) * 1.15)), label: 144 },
  down: { layer: 86, band: 60, side: 73, nodeNode: 168, nodeLine: 152, lineNode: 28, lineLine: 14, line: 0, most: () => 2, label: 272 },
}

type Item = { step?: string; lines?: number; layer: number; order: number; up: number[]; down: number[] }

export function layoutMap(steps: readonly LayoutStep[], bands: readonly (string | null)[], direction: Direction = 'right'): MapLayout {
  const m = METRICS[direction]
  const sorted = [...steps].sort((a, b) => a.order - b.order || (a.id < b.id ? -1 : 1))
  const known = new Map(sorted.map((s) => [s.id, s]))
  const deps = new Map(sorted.map((s) => [s.id, [...new Set(s.deps)].filter((d) => d !== s.id && known.has(d))]))
  const bandOf = (s: LayoutStep) => Math.max(0, bands.indexOf(s.band))

  // Layers. Bands without steps still take one, so an empty milestone has a place on the map.
  const layer = new Map<string, number>()
  const spans: { first: number; count: number }[] = []
  let first = 0
  bands.forEach((_, b) => {
    const count = place(sorted.filter((s) => bandOf(s) === b), deps, layer, first, m)
    spans.push({ first, count: Math.max(1, count) })
    first += Math.max(1, count)
  })

  // Steps and the points where long links pass through layers. Links from one step share them until they part.
  const items: Item[] = sorted.map((s) => ({ step: s.id, lines: s.lines ?? 2, layer: layer.get(s.id)!, order: s.order, up: [], down: [] }))
  const index = new Map(sorted.map((s, i) => [s.id, i]))
  const passes = new Map<string, number>()
  const join = (a: number, b: number) => { if (!items[a]!.down.includes(b)) { items[a]!.down.push(b); items[b]!.up.push(a) } }
  const routes: { from: string; to: string; via: number[]; back: boolean }[] = []
  for (const s of sorted) {
    for (const d of deps.get(s.id)!) {
      const back = layer.get(d)! >= layer.get(s.id)!
      const [a, b] = back ? [s.id, d] : [d, s.id]
      const via: number[] = []
      let at = index.get(a)!
      for (let l = layer.get(a)! + 1; l < layer.get(b)!; l++) {
        const key = `${back ? `${b}<` : ''}${a}@${l}`
        if (!passes.has(key)) { passes.set(key, items.length); items.push({ layer: l, order: known.get(a)!.order, up: [], down: [] }) }
        const p = passes.get(key)!
        join(at, p)
        via.push(p)
        at = p
      }
      if (layer.get(a)! < layer.get(b)!) join(at, index.get(b)!)
      routes.push({ from: d, to: s.id, via, back })
    }
  }

  const layers: number[][] = Array.from({ length: first }, () => [])
  items.forEach((it, i) => layers[it.layer]!.push(i))
  const rows = untangle(items, layers)
  const across = straighten(items, rows, m)

  const along: number[] = []
  let u = m.side
  spans.forEach((s, b) => { for (let i = 0; i < s.count; i++) { if (along.length) u += m.layer + (i === 0 && b > 0 ? m.band : 0); along.push(u) } })
  const low = across.length ? Math.min(...across) : 0
  const at = (l: number, i: number): Point => (direction === 'right' ? [along[l]!, across[i]! - low] : [across[i]! - low, along[l]!])

  const nodes: MapNode[] = sorted.map((s, i) => {
    const row = rows[items[i]!.layer]!
    const next = row[row.indexOf(i) + 1]
    const [x, y] = at(items[i]!.layer, i)
    return { id: s.id, x, y, layer: items[i]!.layer, band: bandOf(s), room: direction === 'right' || next === undefined ? m.label : Math.min(m.label, across[next]! - across[i]! - 48) }
  })
  const edges: MapEdge[] = routes.map((r) => {
    const [a, b] = r.back ? [r.to, r.from] : [r.from, r.to]
    const line = [index.get(a)!, ...r.via, index.get(b)!].map((i) => at(items[i]!.layer, i))
    return { id: `${r.from}>${r.to}`, from: r.from, to: r.to, points: line, back: r.back }
  })
  const end = (along.at(-1) ?? m.side) + m.side
  const wide = across.length ? Math.max(...across) - low : 0
  return {
    nodes, edges, width: direction === 'right' ? end : wide, height: direction === 'right' ? wide : end,
    bands: spans.map((s, b) => ({
      id: bands[b]!,
      from: b === 0 ? 0 : (along[s.first - 1]! + along[s.first]!) / 2,
      to: b === spans.length - 1 ? end : (along[s.first + s.count - 1]! + along[s.first + s.count]!) / 2,
    })),
  }
}

/** Gives every step of a band the earliest layer after its prerequisites that still has room. Returns the number of layers. */
function place(rows: LayoutStep[], deps: Map<string, string[]>, layer: Map<string, number>, first: number, m: Metrics): number {
  const inside = new Set(rows.map((s) => s.id))
  const most = m.most(rows.length)
  const load: number[] = []
  let left = rows
  while (left.length) {
    const ready = left.filter((s) => deps.get(s.id)!.every((d) => !inside.has(d) || layer.has(d)))
    // The server refuses circles; should one arrive anyway, the map must still be drawn.
    for (const s of ready.length ? ready : left.slice(0, 1)) {
      let l = Math.max(0, ...deps.get(s.id)!.filter((d) => inside.has(d) && layer.has(d)).map((d) => layer.get(d)! - first + 1))
      while ((load[l] ?? 0) >= most) l++
      load[l] = (load[l] ?? 0) + 1
      layer.set(s.id, first + l)
    }
    left = left.filter((s) => !layer.has(s.id))
  }
  for (let l = 0; l < load.length; l++) load[l] ??= 0
  return load.length
}

const mean = (xs: number[]) => xs.reduce((a, b) => a + b, 0) / xs.length

/** Orders every layer so that few links cross: barycentres back and forth, then swaps of neighbours. */
function untangle(items: Item[], layers: number[][]): number[][] {
  const alone = (i: number) => !items[i]!.up.length && !items[i]!.down.length
  let rows = layers.map((l) => [...l].sort((a, b) => Number(alone(a)) - Number(alone(b)) || items[a]!.order - items[b]!.order || a - b))
  const place: number[] = items.map(() => 0)
  const note = (row: number[]) => row.forEach((i, k) => { place[i] = k })
  rows.forEach(note)
  let best = rows
  let fewest = crossings(items, rows, place)
  for (let round = 0; round < 10 && fewest > 0; round++) {
    const down = round % 2 === 0
    rows = rows.map((r) => [...r])
    for (let n = 1; n < rows.length; n++) {
      const l = down ? n : rows.length - 1 - n
      const value = new Map(rows[l]!.map((i, k) => { const near = down ? items[i]!.up : items[i]!.down; return [i, near.length ? mean(near.map((x) => place[x]!)) : alone(i) ? Number.POSITIVE_INFINITY : k] }))
      rows[l]!.sort((a, b) => { const [x, y] = [value.get(a)!, value.get(b)!]; return x === y ? place[a]! - place[b]! : x - y })
      note(rows[l]!)
    }
    for (let again = true, k = 0; again && k < 4; k++) {
      again = false
      for (const row of rows) {
        for (let i = 1; i < row.length; i++) {
          const [a, b] = [row[i - 1]!, row[i]!]
          if (between(items, place, b, a) < between(items, place, a, b)) { row[i - 1] = b; row[i] = a; note(row); again = true }
        }
      }
    }
    const count = crossings(items, rows, place)
    if (count < fewest) { fewest = count; best = rows }
  }
  best.forEach(note)
  return best
}

/** Crossings between the links of two neighbours when `a` stands before `b`. */
function between(items: Item[], place: number[], a: number, b: number): number {
  let n = 0
  for (const side of ['up', 'down'] as const) for (const x of items[a]![side]) for (const y of items[b]![side]) if (place[x]! > place[y]!) n++
  return n
}
function crossings(items: Item[], rows: number[][], place: number[]): number {
  let total = 0
  for (const row of rows) {
    const ends = row.flatMap((i) => items[i]!.down.map((x) => place[x]!).sort((a, b) => a - b))
    for (let i = 0; i < ends.length; i++) for (let j = i + 1; j < ends.length; j++) if (ends[i]! > ends[j]!) total++
  }
  return total
}

/** Distances across the layers: every step wants to stand level with its neighbours, long links more than short ones. */
function straighten(items: Item[], rows: number[][], m: Metrics): number[] {
  const at: number[] = items.map(() => 0)
  const line = (i: number) => items[i]!.step === undefined
  const gap = (a: number, b: number) => (line(a) ? (line(b) ? m.lineLine : m.lineNode) : (line(b) ? m.nodeLine : m.nodeNode) + (items[a]!.lines ?? 0) * m.line)
  const pull = (a: number, b: number) => (line(a) && line(b) ? 8 : line(a) || line(b) ? 3 : 1)
  const alone = (i: number) => !items[i]!.up.length && !items[i]!.down.length
  for (const row of rows) row.forEach((i, k) => { at[i] = k ? at[row[k - 1]!]! + gap(row[k - 1]!, i) : 0 })
  const linked = items.map((_, i) => i).filter((i) => !alone(i))
  for (let round = 0; round < 22; round++) {
    const forward = round % 2 === 0
    const both = round >= 12
    const top = linked.length ? Math.min(...linked.map((i) => at[i]!)) : 0
    for (let n = 0; n < rows.length; n++) {
      const row = rows[forward ? n : rows.length - 1 - n]!
      const wish: number[] = []
      const weight: number[] = []
      for (const i of row) {
        const near = both ? [...items[i]!.up, ...items[i]!.down] : forward ? items[i]!.up : items[i]!.down
        const force = near.reduce((s, x) => s + pull(i, x), 0)
        wish.push(near.length ? near.reduce((s, x) => s + pull(i, x) * at[x]!, 0) / force : alone(i) ? top : at[i]!)
        weight.push(force || (alone(i) ? 0.001 : 0.05))
      }
      spread(wish, weight, row.map((i, k) => (k ? gap(row[k - 1]!, i) : 0))).forEach((v, k) => { at[row[k]!] = v })
    }
  }
  return at.map((v) => Math.round(v * 2) / 2)
}

/** The positions closest to the wishes that keep order and distances (pool adjacent violators). */
export function spread(wish: number[], weight: number[], gap: number[]): number[] {
  const offset: number[] = []
  let sum = 0
  for (const g of gap) { sum += g; offset.push(sum) }
  const pools: { value: number; weight: number; size: number }[] = []
  wish.forEach((w, i) => {
    let pool = { value: w - offset[i]!, weight: weight[i]!, size: 1 }
    for (let last = pools.at(-1); last && last.value > pool.value; last = pools.at(-1)) {
      pools.pop()
      const total = last.weight + pool.weight
      pool = { value: (last.value * last.weight + pool.value * pool.weight) / total, weight: total, size: last.size + pool.size }
    }
    pools.push(pool)
  })
  return pools.flatMap((p) => Array.from({ length: p.size }, () => p.value)).map((v, i) => v + offset[i]!)
}

/** Draws a link: level through every layer, changing sides only in the free space between two of them. */
export function trace(points: Point[], direction: Direction, start: number, end: number): string {
  const bend = direction === 'right' ? 76 : 46
  const p = points.map(([x, y]) => (direction === 'right' ? [x, y] : [y, x]) as [number, number])
  const out = (u: number, v: number) => (direction === 'right' ? `${round(u)} ${round(v)}` : `${round(v)} ${round(u)}`)
  let d = `M${out(p[0]![0] + start, p[0]![1])}`
  for (let i = 1; i < p.length; i++) {
    const [[u1, v1], [u2, v2]] = [p[i - 1]!, p[i]!]
    if (Math.abs(v1 - v2) < 0.75) continue
    const mid = (u1 + u2) / 2
    const half = Math.min(bend / 2, (u2 - u1) / 2 - 14)
    d += `L${out(mid - half, v1)}C${out(mid, v1)} ${out(mid, v2)} ${out(mid + half, v2)}`
  }
  const last = p.at(-1)!
  return `${d}L${out(last[0] - end, last[1])}`
}
const round = (n: number) => Math.round(n * 10) / 10

/** The middle of a link, for the button that removes it. */
export function middle(points: Point[]): Point {
  const i = Math.floor((points.length - 1) / 2)
  const [a, b] = [points[i]!, points[i + 1] ?? points[i]!]
  return [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]
}
