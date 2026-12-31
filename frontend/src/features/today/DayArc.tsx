import { useLayoutEffect, useMemo, useRef, useState } from 'react'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { useFormat } from '@/lib/format'
import { useNow } from '@/lib/now'
import { Tooltip } from '@/ui'

export type ArcItem = { id: string; title: string; start: Date; end: Date; hue?: string; kind: 'event' | 'block'; done?: boolean }

const minutes = (hhmm: string) => { const [h = 0, m = 0] = hhmm.split(':').map(Number); return h * 60 + m }

/**
 * The day as a shallow arc from waking to sleep. Commitments are solid, focus blocks are hollow, the sun stands at
 * the present moment and what lies behind it fades.
 */
export function DayArc({ items, day, wake, sleep, onPick }: { items: ArcItem[]; day: Date; wake: string; sleep: string; onPick?: (id: string) => void }) {
  const t = useT()
  const f = useFormat()
  const now = useNow()
  const box = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)
  useLayoutEffect(() => {
    const el = box.current
    if (!el) return
    const measure = () => setWidth(el.clientWidth)
    measure()
    const watch = new ResizeObserver(measure)
    watch.observe(el)
    return () => watch.disconnect()
  }, [])

  const base = new Date(day).setHours(0, 0, 0, 0)
  const toMin = (d: Date) => (d.getTime() - base) / 60000
  const { from, to } = useMemo(() => {
    let a = minutes(wake)
    let b = minutes(sleep)
    if (b <= a) b += 1440
    for (const i of items) {
      a = Math.min(a, Math.floor(toMin(i.start) / 60) * 60)
      b = Math.max(b, Math.min(1560, Math.ceil(toMin(i.end) / 60) * 60))
    }
    return { from: a, to: b }
    // biome-ignore lint: toMin only depends on the day
  }, [items, wake, sleep, base])

  const pad = 14
  const w = Math.max(0, width - pad * 2)
  const rise = Math.min(58, Math.max(30, w * 0.075))
  const radius = (w * w) / (8 * rise) + rise / 2
  const half = Math.asin(Math.min(1, w / 2 / radius))
  const top = 16
  const point = (min: number, offset = 0) => {
    const angle = -half + 2 * half * ((min - from) / (to - from))
    return { x: pad + w / 2 + (radius + offset) * Math.sin(angle), y: top + radius - (radius + offset) * Math.cos(angle) }
  }
  const arc = (a: number, b: number) => {
    const p = point(Math.max(a, from))
    const q = point(Math.min(b, to))
    return `M${p.x} ${p.y}A${radius} ${radius} 0 0 1 ${q.x} ${q.y}`
  }
  const at = toMin(now)
  const present = at >= from && at <= to
  const height = top + rise + 30
  const step = w < 480 ? 240 : w < 700 ? 180 : 120
  const ticks: number[] = []
  for (let m = Math.ceil(from / step) * step; m <= to; m += step) ticks.push(m)
  const perMinute = w / (to - from)

  return (
    <div ref={box} className="relative -mx-3.5" style={{ height }}>
      {width > 0 && (
        <svg width={width} height={height} role="img" aria-label={t.today.wakeToSleep} className="block overflow-visible">
          <path d={arc(from, to)} fill="none" stroke="var(--line-strong)" strokeWidth={1.25} strokeLinecap="round" />
          {ticks.map((m) => {
            const p = point(m, -17)
            const label = `${Math.floor((m % 1440) / 60)}`
            return <text key={m} x={p.x} y={p.y + 4} textAnchor="middle" className="fill-ink-3 text-[11px] tabular-nums">{label}</text>
          })}
          {items.map((i) => {
            const a = Math.max(from, toMin(i.start))
            const b = Math.min(to, toMin(i.end))
            if (b <= a) return null
            // Round caps add half the stroke on both sides, so the path is shortened to keep true length.
            const cap = 4.5 / perMinute
            const short = b - a <= cap * 2
            const d = short ? arc((a + b) / 2 - 0.01, (a + b) / 2 + 0.01) : arc(a + cap, b - cap)
            const past = toMin(i.end) <= at
            return (
              <Tooltip key={i.id} side="top" label={<span><span className="font-medium">{i.title}</span><span className="ml-2 opacity-70 tabular-nums">{f.range(i.start, i.end)}</span></span>}>
                <g data-item={`${i.kind === 'event' ? 'e' : 'b'}${i.id}`} data-hue={i.hue ?? 'slate'} onClick={() => onPick?.(i.id)} className={cx('transition-opacity', past && 'opacity-35 hover:opacity-70')}>
                  <path d={d} fill="none" stroke="transparent" strokeWidth={26} strokeLinecap="round" />
                  <path d={d} fill="none" stroke="var(--canvas)" strokeWidth={12} strokeLinecap="round" />
                  <path d={d} fill="none" stroke="var(--hue)" strokeWidth={9} strokeLinecap="round" />
                  {i.kind === 'block' && !i.done && <path d={d} fill="none" stroke="var(--hue-soft)" strokeWidth={5.5} strokeLinecap="round" />}
                </g>
              </Tooltip>
            )
          })}
          {present && (
            <g className="pointer-events-none">
              <circle cx={point(at).x} cy={point(at).y} r={9.5} fill="var(--canvas)" />
              <circle cx={point(at).x} cy={point(at).y} r={6.5} fill="var(--sun)" />
            </g>
          )}
        </svg>
      )}
    </div>
  )
}
