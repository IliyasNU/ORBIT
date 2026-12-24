import { X } from '@phosphor-icons/react'
import { useRef, useState } from 'react'
import type { Preferences } from '@/api/types'
import { usePrefs } from '@/app/session'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { useFormat } from '@/lib/format'
import { useWidth } from '@/lib/size'

export type Windows = Preferences['planning']['windows']
type Day = keyof Windows
type Range = { from: number; to: number }

const STEP = 30
const mins = (v: string) => { const [h = 0, m = 0] = v.split(':').map(Number); return h * 60 + m }
const clock = (v: number) => (v >= 1440 ? '23:59' : `${String(Math.floor(v / 60)).padStart(2, '0')}:${String(v % 60).padStart(2, '0')}`)
const short = (v: number) => (v % 60 ? clock(v).replace(/^0/, '') : String(v / 60))
const snap = (v: number) => Math.round(v / STEP) * STEP

export function merge(rows: Range[]): Range[] {
  const out: Range[] = []
  for (const r of [...rows].filter((x) => x.to - x.from >= STEP).sort((a, b) => a.from - b.from)) {
    const last = out.at(-1)
    if (last && r.from <= last.to) last.to = Math.max(last.to, r.to)
    else out.push({ ...r })
  }
  return out
}

/** The week as seven lines from waking to sleep. Time for focused work is drawn, moved and stretched directly. */
export function WeekWindows({ value, wake, sleep, onChange }: { value: Windows; wake: string; sleep: string; onChange: (w: Windows) => void }) {
  const t = useT()
  const f = useFormat()
  const first = usePrefs().week_start
  const [track, width] = useWidth()
  const lo = Math.floor(mins(wake) / 60) * 60
  const hi = mins(sleep) <= mins(wake) ? 1440 : Math.min(1440, Math.ceil(mins(sleep) / 60) * 60)
  const px = width / (hi - lo)
  const [drag, setDrag] = useState<{ day: Day; index: number; rows: Range[] } | null>(null)
  const live = useRef<typeof drag>(null)
  const rows = (day: Day): Range[] => (drag?.day === day ? drag.rows : value[day]!.map((w) => ({ from: mins(w.start), to: w.end.startsWith('23:59') ? 1440 : mins(w.end) })))
  const save = (day: Day, next: Range[]) => onChange({ ...value, [day]: merge(next).map((r) => ({ start: clock(r.from), end: clock(r.to) })) })

  const begin = (e: React.PointerEvent, day: Day, mode: 'new' | 'move' | 'from' | 'to', index: number) => {
    if (e.button !== 0) return
    e.preventDefault()
    e.stopPropagation()
    const box = track.current!.getBoundingClientRect()
    const at = (x: number) => Math.min(hi, Math.max(lo, lo + (x - box.left) / px))
    const start = at(e.clientX)
    const base = rows(day)
    const from0 = mode === 'new' ? Math.min(hi - STEP, Math.floor(start / STEP) * STEP) : base[index]!.from
    const to0 = mode === 'new' ? from0 + STEP * 2 : base[index]!.to
    const current = mode === 'new' ? [...base, { from: from0, to: Math.min(hi, to0) }] : base
    const k = mode === 'new' ? current.length - 1 : index
    const set = (r: Range) => { live.current = { day, index: k, rows: current.map((x, n) => (n === k ? r : x)) }; setDrag(live.current) }
    set(current[k]!)
    const move = (ev: PointerEvent) => {
      const p = at(ev.clientX)
      if (mode === 'move') {
        const size = to0 - from0
        const next = Math.min(hi - size, Math.max(lo, snap(from0 + p - start)))
        set({ from: next, to: next + size })
      } else if (mode === 'from') set({ from: Math.min(to0 - STEP, snap(p)), to: to0 })
      else set({ from: from0, to: Math.max(from0 + STEP, snap(p)) })
    }
    const up = () => {
      window.removeEventListener('pointermove', move)
      window.removeEventListener('pointerup', up)
      if (live.current) save(day, live.current.rows)
      live.current = null
      setDrag(null)
    }
    window.addEventListener('pointermove', move)
    window.addEventListener('pointerup', up)
  }
  const onKey = (e: React.KeyboardEvent, day: Day, k: number) => {
    const all = rows(day)
    const r = all[k]!
    const delta = e.key === 'ArrowRight' ? STEP : e.key === 'ArrowLeft' ? -STEP : 0
    if (delta) {
      e.preventDefault()
      const next = e.shiftKey ? { from: r.from, to: Math.min(hi, Math.max(r.from + STEP, r.to + delta)) } : r.from + delta >= lo && r.to + delta <= hi ? { from: r.from + delta, to: r.to + delta } : r
      save(day, all.map((x, n) => (n === k ? next : x)))
    } else if (e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); save(day, all.filter((_, n) => n !== k)) }
  }

  const order = first === 7 ? [7, 1, 2, 3, 4, 5, 6] : [1, 2, 3, 4, 5, 6, 7]
  const hours: number[] = []
  for (let h = Math.ceil(lo / 180) * 180; h <= hi; h += 180) hours.push(h)
  return (
    <div className="select-none">
      <div className="ml-9 relative h-5" ref={track}>
        {width > 0 && hours.map((h) => <span key={h} className="absolute -translate-x-1/2 text-xs text-ink-3 tabular-nums" style={{ left: (h - lo) * px }}>{h / 60}</span>)}
      </div>
      {order.map((n) => {
        const day = String(n) as Day
        const list = rows(day)
        return (
          <div key={day} className="flex items-center">
            <span className={cx('w-9 text-sm', n > 5 ? 'text-ink-3' : 'text-ink-2')}>{f.weekdayShort(new Date(2024, 0, n))}</span>
            <div onPointerDown={(e) => begin(e, day, 'new', 0)} className="relative h-8 flex-1 touch-pan-y touch:h-10">
              <span className="pointer-events-none absolute inset-x-0 top-1/2 h-px bg-line-strong" />
              {!list.length && <span className="pointer-events-none absolute left-0 top-1/2 -translate-y-1/2 bg-canvas pr-2 text-sm text-ink-3">{t.settings.rhythm.free}</span>}
              {list.map((r, k) => {
                const active = drag?.day === day && drag.index === k
                return (
                  // biome-ignore lint: windows are positional
                  <div key={k} className={cx('group/w absolute inset-y-1', active && 'z-10')} style={{ left: (r.from - lo) * px, width: (r.to - r.from) * px }}>
                    <div
                      role="slider" tabIndex={0} aria-label={`${f.weekday(new Date(2024, 0, n))} ${clock(r.from)}–${clock(r.to)}`} aria-valuemin={lo} aria-valuemax={hi} aria-valuenow={r.from} aria-valuetext={`${clock(r.from)}–${clock(r.to)}`}
                      onPointerDown={(e) => { e.currentTarget.focus({ preventScroll: true }); begin(e, day, 'move', k) }} onKeyDown={(e) => onKey(e, day, k)}
                      className={cx('absolute inset-0 flex items-center justify-center rounded-md bg-[color-mix(in_oklab,var(--ink)_9%,var(--canvas))] text-xs text-ink-2 tabular-nums outline-offset-1 transition-colors group-hover/w:bg-[color-mix(in_oklab,var(--ink)_14%,var(--canvas))] dark:bg-[color-mix(in_oklab,var(--ink)_15%,var(--canvas))] dark:group-hover/w:bg-[color-mix(in_oklab,var(--ink)_21%,var(--canvas))]', active && 'bg-ink! text-inverse')}
                    >
                      <span onPointerDown={(e) => begin(e, day, 'from', k)} className="absolute inset-y-0 -left-1 w-3 cursor-ew-resize touch:-left-3 touch:w-6" />
                      {(r.to - r.from) * px > 34 && <span className={cx('pointer-events-none', (r.to - r.from) * px < 130 && 'touch:group-focus-within/w:opacity-0')}>{(r.to - r.from) * px > 96 ? `${clock(r.from)}–${clock(r.to)}` : `${short(r.from)}–${short(r.to)}`}</span>}
                      <span onPointerDown={(e) => begin(e, day, 'to', k)} className="absolute inset-y-0 -right-1 w-3 cursor-ew-resize touch:-right-3 touch:w-6" />
                    </div>
                    {(r.to - r.from) * px > 44 && (
                      <button type="button" aria-label={t.settings.rhythm.removeWindow} onPointerDown={(e) => e.stopPropagation()} onClick={() => save(day, list.filter((_, x) => x !== k))} className="absolute right-2 top-1/2 z-10 grid size-5 -translate-y-1/2 place-items-center rounded-full opacity-0 hover:bg-ink/15 focus-visible:opacity-100 group-hover/w:opacity-100 touch:right-1/2 touch:hidden touch:size-8 touch:translate-x-1/2 touch:group-focus-within/w:grid touch:group-focus-within/w:opacity-100"><X size={11} weight="bold" /></button>
                    )}
                  </div>
                )
              })}
            </div>
          </div>
        )
      })}
    </div>
  )
}
