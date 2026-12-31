import { addDays, isSameMonth } from 'date-fns'
import { type ReactNode, useRef, useState } from 'react'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { toDate, useFormat } from '@/lib/format'
import { useToday } from '@/lib/now'
import { useWidth } from '@/lib/size'

/** The figures inside an answer are marked in the dictionary; here they become bold. */
export function Answer({ children }: { children: string }) {
  return <p className="max-w-155 text-[17px] leading-6.5 tracking-[-0.005em]">{children.split('\u2063').map((x, i) => (i % 2 ? <strong key={i} className="font-semibold">{x}</strong> : x))}</p>
}

export type Fact = { label: string; value: string; key?: ReactNode }

export function Tip({ x, y, width, title, rows, size = 208 }: { x: number; y: number; width: number; title: string; rows: Fact[]; size?: number }) {
  return (
    <div className="pointer-events-none absolute z-20 rounded-lg bg-raised p-3 text-sm shadow-pop" style={{ width: size, left: Math.min(Math.max(0, x - size / 2), Math.max(0, width - size)), top: y }}>
      <div className="font-medium">{title}</div>
      {rows.map((r) => <div key={r.label} className="mt-1 flex items-center gap-2 text-ink-2">{r.key}<span className="min-w-0 flex-1 truncate">{r.label}</span><span className="font-medium text-ink tabular-nums">{r.value}</span></div>)}
    </div>
  )
}

export const Legend = ({ items }: { items: { mark: ReactNode; label: string }[] }) => (
  <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-ink-2">{items.map((x) => <span key={x.label} className="flex items-center gap-1.5">{x.mark}{x.label}</span>)}</div>
)
export const Swatch = ({ className, color }: { className?: string; color?: string }) => <span className={cx('size-2.5 rounded-xs', className)} style={{ background: color }} />
export const Dash = () => <svg width="16" height="2" aria-hidden><path d="M0 1H16" stroke="var(--ink-3)" strokeWidth="1.5" strokeDasharray="5 3" /></svg>

/** The same numbers without the picture. */
export function Table({ head, rows }: { head: string[]; rows: (ReactNode | null)[][] }) {
  return (
    <div className="scroll-area -mx-4 px-4 md:mx-0 md:px-0">
      <table className="w-full text-sm tabular-nums">
        <thead className="text-ink-3"><tr className="border-b border-line">{head.map((h, i) => <th key={h} className={cx('whitespace-nowrap py-2 font-normal', i ? 'pl-4 text-right' : 'text-left')}><span className="inline-block first-letter:uppercase">{h}</span></th>)}</tr></thead>
        <tbody>
          {rows.map((r, k) => <tr key={k} className="border-b border-line last:border-0">{r.map((c, i) => <td key={i} className={cx('py-1.5', i ? 'whitespace-nowrap pl-4 text-right text-ink-2' : 'max-w-60 truncate first-letter:uppercase max-sm:max-w-36')}>{c}</td>)}</tr>)}
        </tbody>
      </table>
    </div>
  )
}

/** Opaque, so that the grid does not shine through the bars. */
export const TRACK = 'color-mix(in oklab, var(--ink) 19%, var(--canvas))'

export type Column = { week: string; bar: number; track?: number; limit?: number; strong?: boolean; facts: Fact[] }

const H = 150
const AXIS = 34

/** Weeks side by side. `track` is the whole the bar is a part of, `limit` a stepped line the bar should stay under. */
export function WeekColumns({ columns, label, limitName, onPick }: { columns: Column[]; label: string; limitName?: string; onPick?: (week: string) => void }) {
  const t = useT()
  const f = useFormat()
  const today = useToday()
  const [ref, width] = useWidth()
  const [hover, setHover] = useState<number | null>(null)
  const top = Math.max(...columns.map((c) => Math.max(c.bar, c.track ?? 0, c.limit ?? 0)), 60)
  const unit = [60, 120, 300, 600, 1200].find((u) => top / u <= 3.6) ?? 1800
  const max = Math.ceil(top / unit) * unit
  const y = (m: number) => H - (m / max) * H
  const step = Math.max(0, width - AXIS) / columns.length
  const bar = Math.min(24, step * 0.56)
  /** From `a` to `b` minutes; only the end of the whole column is round. */
  const shape = (x: number, a: number, b: number, end: boolean) => { const from = y(a) - (a ? 2 : 0); const h = Math.max(1, from - y(b)); const r = end ? Math.min(4, h) : 0; return `M${x} ${from}V${from - h + r}q0 ${-r} ${r} ${-r}h${bar - 2 * r}q${r} 0 ${r} ${r}V${from}Z` }
  const limited = columns.some((c) => c.limit !== undefined)
  const line = limited ? columns.map((c, i) => `${i ? 'L' : 'M'}${AXIS + i * step} ${y(c.limit ?? 0)}H${AXIS + (i + 1) * step}`).join('') : ''
  const most = Math.max(...columns.map((c) => c.limit ?? 0))
  const at = columns.findLastIndex((c) => c.limit === most)
  const shown = hover !== null ? columns[hover] : null
  const every = Math.ceil(52 / Math.max(1, step))
  return (
    <div ref={ref} className="relative" onPointerLeave={() => setHover(null)}>
      <div style={{ height: H + 42 }}>
        {width > 0 && (
          <svg width={width} height={H + 42} role="group" aria-label={label} className="block overflow-visible">
            <g transform="translate(0 16)">
              {Array.from({ length: max / unit + 1 }, (_, i) => i * unit).map((m) => (
                <g key={m}><line x1={AXIS} x2={width} y1={y(m)} y2={y(m)} stroke={m ? 'var(--line)' : 'var(--line-strong)'} /><text x={AXIS - 8} y={y(m) + 4} textAnchor="end" className="fill-ink-3 text-[12px] tabular-nums">{m === max ? f.hours(m) : m / 60}</text></g>
              ))}
              {columns.map((c, i) => {
                const x = AXIS + i * step + (step - bar) / 2
                const start = toDate(c.week)
                const now = today >= start && today < addDays(start, 7)
                const month = i === 0 || !isSameMonth(start, toDate(columns[i - 1]!.week))
                return (
                  <g
                    key={c.week} role={onPick ? 'button' : 'img'} tabIndex={0} aria-label={`${f.span(start, addDays(start, 6))}: ${c.facts.map((x) => `${x.label} ${x.value}`).join(', ')}`} className="outline-none"
                    onPointerEnter={() => setHover(i)} onFocus={() => setHover(i)} onBlur={() => setHover(null)} onClick={() => onPick?.(c.week)} onKeyDown={(e) => e.key === 'Enter' && onPick?.(c.week)}
                  >
                    <rect x={AXIS + i * step} y={-16} width={step} height={H + 42} rx={6} fill={hover === i ? 'var(--hover)' : 'transparent'} />
                    {c.bar > 0 && <path d={shape(x, 0, c.bar, c.bar >= (c.track ?? 0))} fill={c.strong ? 'var(--ink)' : 'var(--ink-4)'} />}
                    {!!c.track && c.track > c.bar && <path d={shape(x, c.bar, c.track, true)} fill={TRACK} />}
                    {(now || (step > 60 ? i % every === 0 : month)) && <text x={AXIS + i * step + step / 2} y={H + 18} textAnchor="middle" className={cx('text-[12px]', now ? 'fill-sun-ink font-medium' : 'fill-ink-3')}>{now ? t.insights.now : step > 60 ? f.dayShort(start).replace(/ \d{4}$/, '') : f.monthShort(start)}</text>}
                  </g>
                )
              })}
              {limited && <path d={line} fill="none" stroke="var(--ink-3)" strokeWidth={1.5} strokeDasharray="6 4" className="pointer-events-none" />}
              {limited && limitName && most > 0 && <text x={AXIS + (at + 1) * step} y={y(most) - 6} textAnchor="end" className="pointer-events-none fill-ink-2 text-[12px]">{limitName} {f.hours(most)}</text>}
            </g>
          </svg>
        )}
      </div>
      {shown && hover !== null && <Tip x={AXIS + (hover + 0.5) * step} y={H + 40} width={width} title={f.span(toDate(shown.week), addDays(toDate(shown.week), 6))} rows={shown.facts} />}
    </div>
  )
}

/** Weekdays by hours: the larger the dot, the more work happens then. The band marks the strongest part of the day. */
export function PunchCard({ hours, first, band, label }: { hours: number[][]; first: 1 | 7; band: [number, number] | null; label: string }) {
  const t = useT()
  const f = useFormat()
  const [ref, width] = useWidth()
  const [cell, setCell] = useState<[number, number] | null>(null)
  const svg = useRef<SVGSVGElement>(null)
  const order = first === 7 ? [6, 0, 1, 2, 3, 4, 5] : [0, 1, 2, 3, 4, 5, 6]
  const used = Array.from({ length: 24 }, (_, h) => h).filter((h) => hours.some((r) => r[h]))
  const from = Math.min(9, ...used)
  const to = Math.max(22, ...used.map((h) => h + 1))
  const count = to - from
  const left = 34
  const step = Math.max(0, width - left) / count
  const line = Math.min(30, Math.max(24, step))
  const max = Math.max(1, ...hours.flat())
  const biggest = Math.min(step, line) / 2 - 1.5
  const height = line * 7 + 22
  const day = (d: number) => f.weekday(new Date(2024, 0, d + 1))
  const range = (h: number) => `${h}:00–${h + 1}:00`
  const x = (h: number) => left + (h - from + 0.5) * step
  const move = (dx: number, dy: number) => setCell((c) => { const [r, h] = c ?? [0, from]; return [Math.min(6, Math.max(0, r + dy)), Math.min(to - 1, Math.max(from, h + dx))] })
  const value = cell ? hours[order[cell[0]]!]![cell[1]]! : 0
  return (
    <div ref={ref} className="relative" onPointerLeave={() => setCell(null)}>
      <div style={{ height }}>
        {width > 0 && (
          <svg
            ref={svg} width={width} height={height} role="img" tabIndex={0} aria-label={cell ? `${day(order[cell[0]]!)}, ${range(cell[1])}: ${value ? f.duration(value) : t.insights.focus.nothing}` : label} className="block overflow-visible rounded-lg outline-offset-4"
            onFocus={() => svg.current?.matches(':focus-visible') && setCell((c) => c ?? [0, from])} onBlur={() => setCell(null)}
            onKeyDown={(e) => { const d = ({ ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] } as Record<string, [number, number]>)[e.key]; if (d) { e.preventDefault(); move(...d) } }}
          >
            {band && band[0] < to && <rect x={left + (Math.max(from, band[0]) - from) * step} y={0} width={(Math.min(to, band[1]) - Math.max(from, band[0])) * step} height={line * 7} rx={8} fill="var(--sun-soft)" />}
            {order.map((d, r) => (
              <g key={d}>
                <text x={0} y={line * (r + 0.5) + 4} className="fill-ink-3 text-[12px]">{f.weekdayShort(new Date(2024, 0, d + 1)).slice(0, 2)}</text>
                {Array.from({ length: count }, (_, i) => from + i).map((h) => {
                  const m = hours[d]![h]!
                  const on = cell?.[0] === r && cell[1] === h
                  return (
                    <g key={h} onPointerEnter={() => setCell([r, h])}>
                      <rect x={x(h) - step / 2} y={line * r} width={step} height={line} fill="transparent" />
                      <circle cx={x(h)} cy={line * (r + 0.5)} r={m ? Math.max(2, biggest * Math.sqrt(m / max)) : 1} fill={m ? 'var(--ink)' : 'var(--line-strong)'} />
                      {on && <circle cx={x(h)} cy={line * (r + 0.5)} r={Math.max(6, biggest * Math.sqrt(m / max) + 3)} fill="none" stroke="var(--ink-3)" strokeWidth={1.5} />}
                    </g>
                  )
                })}
              </g>
            ))}
            {Array.from({ length: count + 1 }, (_, i) => from + i).filter((h) => h % 3 === 0).map((h) => <text key={h} x={left + (h - from) * step} y={line * 7 + 18} textAnchor="middle" className="fill-ink-3 text-[12px] tabular-nums">{h}</text>)}
          </svg>
        )}
      </div>
      {cell && <Tip x={x(cell[1])} y={line * (cell[0] + 1) + 6} width={width} size={176} title={`${f.weekdayShort(new Date(2024, 0, order[cell[0]]! + 1))}, ${range(cell[1])}`} rows={[{ label: t.insights.time.spent, value: value ? f.duration(value) : t.insights.focus.nothing }]} />}
    </div>
  )
}
