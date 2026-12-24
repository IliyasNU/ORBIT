import type { Filter, FilterOp, Prop, PropType, Row, Schema, SelectOption, Sort, Value, View } from '@/api/pages'
import { parseDay, parseTime } from '@/lib/parse'
import { HUES, type Hue } from '@/ui/Pickers'

export const newId = () => Math.random().toString(16).slice(2, 10).padEnd(8, '0')

/** Fewest used first, in palette order, so that neighbouring options stay easy to tell apart. */
export function nextHue(used: string[]): Hue {
  const count = (h: string) => used.filter((u) => u === h).length
  return [...HUES].filter((h) => h !== 'slate').sort((a, b) => count(a) - count(b) || HUES.indexOf(a) - HUES.indexOf(b))[0]!
}

// -- values ----------------------------------------------------------------------------------------------------

/** Properties every row has besides its own ones. */
export const BUILT_IN = ['title', 'created_at', 'updated_at'] as const
export type Kind = PropType | 'title'
export const kindOf = (schema: Schema, id: string): Kind | null =>
  id === 'title' ? 'title' : id === 'created_at' || id === 'updated_at' ? 'date' : (schema.properties.find((p) => p.id === id)?.type ?? null)
export const valueOf = (row: Row, id: string): Value =>
  id === 'title' ? row.title : id === 'created_at' || id === 'updated_at' ? row[id] : row.properties[id]
export const isEmpty = (v: Value) => v === null || v === undefined || v === '' || v === false || (Array.isArray(v) && !v.length)
export const optionOf = (prop: Prop | undefined, id: Value): SelectOption | undefined => prop?.options.find((o) => o.id === id)

/** Understands "1 234,5", "1,234.5" and "−3". */
export function readNumber(text: string): number | null {
  let s = text.replace(/[\s\u00a0\u202f']/g, '').replace(/[−–]/g, '-').replace(/[^\d.,+-]/g, '')
  if (!/\d/.test(s)) return null
  const comma = s.lastIndexOf(',')
  const dot = s.lastIndexOf('.')
  if (comma >= 0 && dot >= 0) s = comma > dot ? s.replace(/\./g, '').replace(',', '.') : s.replace(/,/g, '')
  else if (comma >= 0) s = s.split(',').length > 2 ? s.replace(/,/g, '') : s.replace(',', '.')
  const n = Number(s)
  return Number.isFinite(n) ? n : null
}

/** A cell as plain text: for copying and search. */
export function plain(prop: Prop | undefined, value: Value): string {
  if (value === null || value === undefined) return ''
  if (prop?.type === 'select') return optionOf(prop, value)?.name ?? ''
  if (Array.isArray(value)) return value.map((v) => optionOf(prop, v)?.name ?? '').filter(Boolean).join(', ')
  if (typeof value === 'boolean') return value ? '✓' : ''
  return prop?.type === 'date' ? String(value).replace('T', ' ') : String(value)
}

/** Text pasted into a cell as a value of its type; `undefined` when it does not fit. */
export function readValue(prop: Prop, text: string, today = new Date()): Value {
  const s = text.trim()
  if (!s) return null
  switch (prop.type) {
    case 'number': return readNumber(s) ?? undefined
    case 'checkbox': return /^(да|true|yes|1|x|х|✓|✔|\+)$/i.test(s) ? true : /^(нет|false|no|0|-)$/i.test(s) ? false : undefined
    case 'select': return prop.options.find((o) => same(o.name, s))?.id
    case 'multi_select': {
      const found = s.split(/[,;\n]/).map((x) => prop.options.find((o) => same(o.name, x))?.id).filter((x): x is string => !!x)
      return found.length ? [...new Set(found)] : undefined
    }
    case 'date': {
      const day = parseDay(s, today)
      const time = parseTime(s.replace(/\d{4}-\d{2}-\d{2}[T ]?/, ''))
      return day ? day + (time ? `T${time}` : '') : undefined
    }
    case 'url': return /\s/.test(s) ? undefined : address(s)
    default: return s
  }
}
/** People leave out the beginning of an address. */
export const address = (s: string) => (/^([a-z][a-z\d+.-]*:|\/)/i.test(s) ? s : /^[^\s@/]+@[^\s@]+\.[^\s@]+$/.test(s) ? `mailto:${s}` : `https://${s}`)
/** What is worth reading of an address. */
export const shortUrl = (url: string) => { try { return decodeURI(url).replace(/^(https?:\/\/(www\.)?|mailto:|tel:)/, '').replace(/\/$/, '') } catch { return url } }
const same = (a: string, b: string) => a.trim().toLowerCase() === b.trim().toLowerCase()

// -- filters, sorting, groups ----------------------------------------------------------------------------------

const TEXT_OPS: FilterOp[] = ['contains', 'not_contains', 'is', 'is_not', 'empty', 'not_empty']
export const OPS: Record<Kind, FilterOp[]> = {
  title: TEXT_OPS, text: TEXT_OPS, url: TEXT_OPS,
  number: ['is', 'is_not', 'gt', 'gte', 'lt', 'lte', 'empty', 'not_empty'],
  select: ['is', 'is_not', 'empty', 'not_empty'],
  multi_select: ['contains', 'not_contains', 'empty', 'not_empty'],
  date: ['is', 'lt', 'lte', 'gt', 'gte', 'empty', 'not_empty'],
  checkbox: ['is'],
}
export const needsValue = (op: FilterOp) => op !== 'empty' && op !== 'not_empty'
/** A condition without its value does not hide anything yet. */
export const isReady = (f: Filter) => !needsValue(f.op) || !(f.value === null || f.value === '' || (Array.isArray(f.value) && !f.value.length))

const fold = (s: unknown) => String(s ?? '').toLowerCase().replace(/ё/g, 'е')
const list = (v: Value | Filter['value']): string[] => (Array.isArray(v) ? v : v === null || v === undefined || v === '' ? [] : [String(v)])
/** Moments of creation are compared by the day they fall on here. */
const day = (v: Value) => {
  const s = String(v ?? '')
  if (/^\d{4}-\d{2}-\d{2}(T\d{2}:\d{2})?$/.test(s)) return s.slice(0, 10)
  const d = new Date(s)
  return Number.isNaN(+d) ? '' : `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

/** `today` replaces the word "today" in conditions, so that a view stays right tomorrow. */
export function passes(row: Row, f: Filter, kind: Kind, today: string): boolean {
  const v = valueOf(row, f.prop)
  if (f.op === 'empty') return isEmpty(v)
  if (f.op === 'not_empty') return !isEmpty(v)
  if (!isReady(f)) return true
  if (kind === 'checkbox') return (v === true) === (f.value === true || f.value === 'true')
  if (kind === 'select' || kind === 'multi_select') {
    const mine = list(v)
    const hit = list(f.value).some((x) => mine.includes(x))
    return f.op === 'is_not' || f.op === 'not_contains' ? !hit : hit
  }
  if (kind === 'number' || kind === 'date') {
    const empty = v === null || v === undefined || v === ''
    const a = kind === 'number' ? Number(v) : day(v)
    const b = kind === 'number' ? Number(f.value) : f.value === 'today' ? today : day(f.value as string)
    if (f.op === 'is_not') return empty || a !== b
    if (empty) return false
    return { is: a === b, gt: a > b, gte: a >= b, lt: a < b, lte: a <= b }[f.op as 'is'] ?? true
  }
  const [a, b] = [fold(v), fold(f.value)]
  return { is: a === b, is_not: a !== b, contains: a.includes(b), not_contains: !a.includes(b) }[f.op as 'is'] ?? true
}

const collator = new Intl.Collator(['ru', 'en'], { numeric: true, sensitivity: 'base' })

/** Empty values always come last, whatever the direction. */
function compare(a: Row, b: Row, s: Sort, schema: Schema, kind: Kind): number {
  const [x, y] = [valueOf(a, s.prop), valueOf(b, s.prop)]
  if (kind === 'checkbox') return (Number(x === true) - Number(y === true)) * (s.dir === 'asc' ? 1 : -1)
  if (isEmpty(x) || isEmpty(y)) return Number(isEmpty(x)) - Number(isEmpty(y))
  const prop = schema.properties.find((p) => p.id === s.prop)
  const order = (v: Value) => prop!.options.findIndex((o) => o.id === (Array.isArray(v) ? v[0] : v))
  const diff = kind === 'number' ? Number(x) - Number(y) : kind === 'select' || kind === 'multi_select' ? order(x) - order(y) : kind === 'date' ? (String(x) < String(y) ? -1 : String(x) > String(y) ? 1 : 0) : collator.compare(String(x), String(y))
  return s.dir === 'asc' ? diff : -diff
}

export function visibleRows(rows: Row[], schema: Schema, view: Pick<View, 'filters' | 'sort'>, today: string, search = ''): Row[] {
  const filters = view.filters.map((f) => [f, kindOf(schema, f.prop)] as const).filter(([, k]) => k)
  const sorts = view.sort.map((s) => [s, kindOf(schema, s.prop)] as const).filter(([, k]) => k)
  const words = fold(search).split(/\s+/).filter(Boolean)
  const out = rows.filter((r) => {
    if (!filters.every(([f, k]) => passes(r, f, k!, today))) return false
    if (!words.length) return true
    const text = fold([r.title, ...schema.properties.map((p) => plain(p, r.properties[p.id]))].join(' '))
    return words.every((w) => text.includes(w))
  })
  if (!sorts.length) return out
  return out.sort((a, b) => { for (const [s, k] of sorts) { const d = compare(a, b, s, schema, k!); if (d) return d } return 0 })
}

/** What a new row needs so that it does not vanish from the view it was added in. */
export function presets(view: Pick<View, 'filters'>, schema: Schema, today: string): Record<string, Value> {
  const out: Record<string, Value> = {}
  for (const f of view.filters) {
    const kind = kindOf(schema, f.prop)
    if (!isReady(f) || !needsValue(f.op) || (BUILT_IN as readonly string[]).includes(f.prop)) continue
    if (kind === 'select' && f.op === 'is') out[f.prop] = list(f.value)[0]
    else if (kind === 'multi_select' && f.op === 'contains') out[f.prop] = list(f.value).slice(0, 1)
    else if (kind === 'checkbox') out[f.prop] = f.value === true
    else if (kind === 'date' && (f.op === 'is' || f.op === 'lte' || f.op === 'gte')) out[f.prop] = f.value === 'today' ? today : (f.value as string)
    else if (kind === 'number' && f.op === 'is') out[f.prop] = Number(f.value)
    else if (kind === 'text' && f.op === 'is') out[f.prop] = f.value as string
  }
  return out
}

export type Group = { key: string; option: SelectOption | null; value: Value; rows: Row[] }

/** Groups in the order of options, rows without a value first, as on any board where new cards arrive unsorted. */
export function groupRows(rows: Row[], prop: Prop | undefined): Group[] {
  if (!prop) return [{ key: 'all', option: null, value: null, rows }]
  if (prop.type === 'checkbox') {
    return [false, true].map((v) => ({ key: String(v), option: null, value: v, rows: rows.filter((r) => (r.properties[prop.id] === true) === v) }))
  }
  const by = new Map<string, Row[]>(prop.options.map((o) => [o.id, []]))
  const none: Row[] = []
  for (const r of rows) (by.get(String(r.properties[prop.id] ?? '')) ?? none).push(r)
  return [{ key: 'none', option: null, value: null, rows: none }, ...prop.options.map((o) => ({ key: o.id, option: o, value: o.id, rows: by.get(o.id)! }))]
}

// -- order that does not jump ------------------------------------------------------------------------------------

/** Keeps the row someone is working in at its place even when its new values belong elsewhere. */
export function holdPlace(fresh: Row[], order: string[], row: Row | undefined): Row[] {
  const at = row ? order.indexOf(row.key) : -1
  if (!row || at < 0) return fresh
  const rest = fresh.filter((r) => r.key !== row.key)
  const place = new Map(rest.map((r, i) => [r.key, i]))
  let index = 0
  for (let i = at - 1; i >= 0; i--) {
    const p = place.get(order[i]!)
    if (p !== undefined) { index = p + 1; break }
  }
  return [...rest.slice(0, index), row, ...rest.slice(index)]
}

/** Whether two orders differ so little that rows may glide to their places. A new sorting must not make them fly about. */
export function glides(before: string[], after: string[]): boolean {
  const [a, b] = [new Set(before), new Set(after)]
  const [x, y] = [before.filter((k) => b.has(k)), after.filter((k) => a.has(k))]
  if (!x.length || before.length + after.length - 2 * x.length > 40) return false
  let from = 0
  let to = x.length
  while (from < to && x[from] === y[from]) from++
  while (to > from && x[to - 1] === y[to - 1]) to--
  const [p, q] = [x.slice(from, to), y.slice(from, to)]
  return p.slice(1).every((k, i) => k === q[i]) || q.slice(1).every((k, i) => k === p[i])
}

// -- lines of tables and lists ------------------------------------------------------------------------------------

export type Line = { key: string; at: number; size: number; group: Group } & ({ kind: 'group'; open: boolean } | { kind: 'row'; row: Row } | { kind: 'add' })

/** Everything that is drawn below the header, with its place. Groups without rows are left out. */
export function linesOf(groups: Group[], grouped: boolean, closed: ReadonlySet<string>, size: { row: number; group: number; add: number }): { lines: Line[]; height: number } {
  const lines: Line[] = []
  let at = 0
  const push = (line: Line) => { lines.push(line); at += line.size }
  for (const group of groups) {
    if (grouped && !group.rows.length) continue
    const open = !grouped || !closed.has(group.key)
    if (grouped) push({ kind: 'group', key: `group ${group.key}`, group, open, at, size: size.group })
    if (!open) continue
    for (const row of group.rows) push({ kind: 'row', key: row.key, row, group, at, size: size.row })
    if (size.add) push({ kind: 'add', key: `add ${group.key}`, group, at, size: size.add })
  }
  return { lines, height: at }
}

/** The lines to draw for the visible part, in steps, so that scrolling does not redraw for every line. */
export function rangeOf(lines: Line[], scroll: number, height: number, extra = 10, stepBy = 4): [number, number] {
  const first = (y: number) => {
    let [lo, hi] = [0, lines.length]
    while (lo < hi) { const mid = (lo + hi) >> 1; if (lines[mid]!.at + lines[mid]!.size <= y) lo = mid + 1; else hi = mid }
    return lo
  }
  const from = Math.floor(Math.max(0, first(scroll) - extra) / stepBy) * stepBy
  return [from, Math.min(lines.length, Math.ceil((first(scroll + height) + 1 + extra) / stepBy) * stepBy)]
}

/** The gap nearest to a height into which a row can be put; `from` is the line being dragged. */
export function gapIn(lines: Line[], y: number): number {
  let gap = lines.findIndex((l) => y < l.at + l.size / 2)
  if (gap < 0) gap = lines.length
  while (gap > 0 && lines[gap - 1]!.kind === 'add') gap--
  return lines[0]?.kind === 'group' ? Math.max(1, gap) : gap
}
/** How far a line steps aside while another one is dragged over it. */
export const shiftOf = (index: number, from: number, gap: number, size: number) => (index > from && index < gap ? -size : index >= gap && index < from ? size : 0)

/** Where a row dropped into a gap belongs. */
export function placeIn(lines: Line[], from: number, gap: number): { group: Group; before?: string; after?: string } | null {
  const near = (i: number, by: number) => lines[i === from ? i + by : i]
  const [above, below] = [near(gap - 1, -1), near(gap, 1)]
  if (below?.kind === 'row') return { group: below.group, before: below.key }
  if (above?.kind === 'row') return { group: above.group, after: above.key }
  return above?.kind === 'group' && above.open ? { group: above.group } : null
}

// -- clipboard -----------------------------------------------------------------------------------------------------

export const toTsv = (cells: string[][]) => cells.map((r) => r.map((c) => (/[\t\n"]/.test(c) ? `"${c.replace(/"/g, '""')}"` : c)).join('\t')).join('\n')

/** Cells copied from a spreadsheet; quotes count only when they surround a whole cell. */
export function fromTsv(text: string): string[][] {
  const s = text.replace(/\r\n?/g, '\n').replace(/\n$/, '')
  const cell = /"((?:[^"]|"")*)"(?=\t|\n|$)|[^\t\n]*/y
  const out: string[][] = [[]]
  for (let i = 0; i <= s.length; i = cell.lastIndex + 1) {
    cell.lastIndex = i
    const m = cell.exec(s)!
    out.at(-1)!.push(m[1] === undefined ? m[0] : m[1].replace(/""/g, '"'))
    if (s[cell.lastIndex] === '\n') out.push([])
  }
  return out
}

/** "Дата", "Дата 2" … */
export function freeName(wanted: string, taken: string[]): string {
  const used = new Set(taken.map((x) => x.toLowerCase()))
  for (let i = 1; ; i++) { const name = i === 1 ? wanted : `${wanted} ${i}`; if (!used.has(name.toLowerCase())) return name }
}

// -- geometry --------------------------------------------------------------------------------------------------

export function moved<T>(items: T[], from: number, to: number): T[] {
  const next = [...items]
  const [item] = next.splice(from, 1)
  if (item === undefined) return items
  next.splice(to > from ? to - 1 : to, 0, item)
  return next
}

export type Cell = { row: number; col: number }
/** Where the focus goes from a cell. Tab runs on to the next line, arrows stop at the edges. */
export function step(at: Cell, key: string, rows: number, cols: number): Cell | null {
  const inside = (row: number, col: number): Cell => ({ row: Math.max(0, Math.min(rows - 1, row)), col: Math.max(0, Math.min(cols - 1, col)) })
  switch (key) {
    case 'ArrowUp': return inside(at.row - 1, at.col)
    case 'ArrowDown': case 'Enter': return inside(at.row + 1, at.col)
    case 'ArrowLeft': return inside(at.row, at.col - 1)
    case 'ArrowRight': return inside(at.row, at.col + 1)
    case 'Home': return { row: at.row, col: 0 }
    case 'End': return { row: at.row, col: cols - 1 }
    case 'PageDown': return inside(at.row + 12, at.col)
    case 'PageUp': return inside(at.row - 12, at.col)
    case 'Tab': return at.col + 1 < cols ? inside(at.row, at.col + 1) : at.row + 1 < rows ? { row: at.row + 1, col: 0 } : null
    case 'BackTab': return at.col > 0 ? inside(at.row, at.col - 1) : at.row > 0 ? { row: at.row - 1, col: cols - 1 } : null
    default: return null
  }
}

export const WIDTHS: Record<Kind, number> = { title: 300, text: 200, url: 200, number: 110, select: 150, multi_select: 200, date: 130, checkbox: 110 }
export const MIN_WIDTH = 72
export const widthOf = (view: Pick<View, 'widths'>, id: string, kind: Kind) => Math.max(MIN_WIDTH, view.widths[id] ?? WIDTHS[kind])
