import { ArrowsClockwise, Check, PushPin } from '@phosphor-icons/react'
import { addDays, isSameDay } from 'date-fns'
import { type ReactNode, useImperativeHandle, useLayoutEffect, useMemo, useRef, useState } from 'react'
import type { Task } from '@/api/types'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { isoDay, useFormat } from '@/lib/format'
import { useNow } from '@/lib/now'
import { OrbitRing, Tooltip } from '@/ui'
import { atMinute, clamp, HOUR, layout, PX, snap } from './layout'
import type { Item } from './model'

type Drag = { key: string; mode: 'move' | 'resize' | 'create' | 'drop'; day: number; from: number; to: number; title: string; hue: string; moved: boolean; item?: Item; task?: Task }
export type GridHandle = { startTaskDrag: (task: Task, hue: string, e: React.PointerEvent) => void; slotAt: (x: number, y: number) => Slot }
export type Slot = { start: Date; end: Date }

const GUTTER = 52

export function TimeGrid({
  first, days, items, allDay, loads, scrollTo, onPick, onMove, onCreate, onDropTask, selected, popover, ghost, ref,
}: {
  first: Date; days: number; items: Item[]; allDay: (day: string) => ReactNode; loads?: Map<string, { focus: number; capacity: number }>; scrollTo: number
  onPick: (item: Item, el: HTMLElement) => void; onMove: (item: Item, slot: Slot) => void; onCreate: (slot: Slot, el: HTMLElement) => void
  onDropTask: (task: Task, slot: Slot) => void; selected?: string | null; popover?: ReactNode; ghost?: Slot | null; ref?: React.Ref<GridHandle>
}) {
  const t = useT()
  const f = useFormat()
  const now = useNow()
  const scroller = useRef<HTMLDivElement>(null)
  const plane = useRef<HTMLDivElement>(null)
  const [drag, setDrag] = useState<Drag | null>(null)
  const live = useRef<Drag | null>(null)
  const segments = useMemo(() => layout(items, first, days), [items, first, days])

  // biome-ignore lint: scroll only when the grid opens or its period changes
  useLayoutEffect(() => { scroller.current?.scrollTo({ top: Math.max(0, scrollTo * PX - 12) }) }, [scrollTo, days])

  const locate = (x: number, y: number) => {
    const box = plane.current!.getBoundingClientRect()
    return { day: clamp(Math.floor(((x - box.left) / box.width) * days), 0, days - 1), min: clamp((y - box.top) / PX, 0, 1440), inside: x >= box.left && x <= box.right && y >= scroller.current!.getBoundingClientRect().top }
  }

  /** One pointer gesture for moving, resizing, creating and dropping. Touch needs a short hold so that scrolling still works. */
  const begin = (e: React.PointerEvent, make: (at: { day: number; min: number }) => Omit<Drag, 'moved'>, update: (d: Drag, at: { day: number; min: number }) => Drag, done: (d: Drag) => void) => {
    // On a Mac, a click with Ctrl is the one that opens the menu.
    if (e.button !== 0 || e.ctrlKey) return
    const start = { x: e.clientX, y: e.clientY }
    const touch = e.pointerType !== 'mouse'
    let active = false
    let point = start
    let frame = 0
    const activate = () => {
      active = true
      live.current = { ...make(locate(start.x, start.y)), moved: true }
      setDrag(live.current)
      document.body.style.userSelect = 'none'
      if (touch) navigator.vibrate?.(8)
      loop()
    }
    const apply = () => {
      if (!live.current) return
      const next = update(live.current, locate(point.x, point.y))
      if (next.day !== live.current.day || next.from !== live.current.from || next.to !== live.current.to) { live.current = next; setDrag(next) }
    }
    const loop = () => {
      const box = scroller.current?.getBoundingClientRect()
      if (box && active) {
        const speed = point.y < box.top + 36 ? -8 : point.y > box.bottom - 36 ? 8 : 0
        if (speed) { scroller.current!.scrollTop += speed; apply() }
      }
      frame = requestAnimationFrame(loop)
    }
    const hold = touch ? setTimeout(activate, 260) : undefined
    const move = (ev: PointerEvent) => {
      point = { x: ev.clientX, y: ev.clientY }
      const far = Math.hypot(point.x - start.x, point.y - start.y) > 4
      if (!active) {
        if (touch) { if (far) finish(false); return }
        if (far) activate()
        return
      }
      apply()
    }
    const finish = (commit: boolean) => {
      clearTimeout(hold)
      cancelAnimationFrame(frame)
      window.removeEventListener('pointermove', move)
      window.removeEventListener('pointerup', up)
      window.removeEventListener('pointercancel', cancel)
      window.removeEventListener('keydown', esc, true)
      window.removeEventListener('touchmove', block)
      document.body.style.userSelect = ''
      const result = live.current
      live.current = null
      setDrag(null)
      if (active) {
        // The click that ends a drag, finished or cancelled, must not open the item.
        const swallow = (ev: Event) => { ev.stopPropagation(); ev.preventDefault() }
        window.addEventListener('click', swallow, { capture: true, once: true })
        window.addEventListener('pointerdown', () => window.removeEventListener('click', swallow, true), { capture: true, once: true })
      }
      if (commit && active && result) done(result)
    }
    const up = () => finish(true)
    const cancel = () => finish(false)
    const esc = (ev: KeyboardEvent) => { if (ev.key === 'Escape') { ev.stopPropagation(); finish(false) } }
    const block = (ev: TouchEvent) => { if (active) ev.preventDefault() }
    window.addEventListener('pointermove', move)
    window.addEventListener('pointerup', up)
    window.addEventListener('pointercancel', cancel)
    window.addEventListener('keydown', esc, true)
    window.addEventListener('touchmove', block, { passive: false })
  }

  const moveItem = (e: React.PointerEvent, item: Item, day: number, from: number, to: number) => {
    if (!item.movable) return
    let grab = 0
    begin(e,
      (at) => { grab = at.min - from; return { key: item.key, mode: 'move', day, from, to, title: item.title, hue: item.hue, item } },
      (d, at) => { const size = d.to - d.from; const start = clamp(snap(at.min - grab), 0, 1440 - size); return { ...d, day: at.day, from: start, to: start + size } },
      (d) => { if (d.day !== day || d.from !== from) onMove(item, { start: atMinute(first, d.day, d.from), end: atMinute(first, d.day, d.to) }) })
  }
  const resizeItem = (e: React.PointerEvent, item: Item, day: number, from: number, to: number) => {
    e.stopPropagation()
    begin(e,
      () => ({ key: item.key, mode: 'resize', day, from, to, title: item.title, hue: item.hue, item }),
      (d, at) => ({ ...d, to: Math.max(from + SHORT, snap(at.min)) }),
      (d) => { if (d.to !== to) onMove(item, { start: item.start, end: atMinute(first, d.day, d.to) }) })
  }
  const createAt = (e: React.PointerEvent) => {
    if (e.target !== e.currentTarget) return
    const el = e.currentTarget as HTMLElement
    begin(e,
      (at) => { const from = snap(at.min - 7); return { key: 'new', mode: 'create', day: at.day, from, to: from + 60, title: '', hue: 'slate' } },
      (d, at) => ({ ...d, to: Math.max(d.from + SHORT, snap(at.min)) }),
      (d) => onCreate({ start: atMinute(first, d.day, d.from), end: atMinute(first, d.day, d.to) }, el))
  }
  useImperativeHandle(ref, () => ({
    slotAt(x, y) {
      const at = locate(x, y)
      const from = clamp(snap(at.min - 7), 0, 1380)
      return { start: atMinute(first, at.day, from), end: atMinute(first, at.day, from + 60) }
    },
    startTaskDrag(task, hue, e) {
      const size = clamp(task.expected_min - task.spent_min - (task.planned_min ?? 0), 30, 90)
      begin(e,
        (at) => ({ key: 'drop', mode: 'drop', day: at.day, from: snap(at.min), to: snap(at.min) + size, title: task.title, hue, task }),
        (d, at) => { const start = clamp(snap(at.min - 10), 0, 1440 - size); return { ...d, day: at.day, from: start, to: start + size } },
        (d) => onDropTask(task, { start: atMinute(first, d.day, d.from), end: atMinute(first, d.day, d.to) }))
    },
  }))

  const cell = 100 / days
  const today = Math.round((+new Date(now).setHours(12) - +new Date(first).setHours(12)) / 86_400_000)
  const nowMin = now.getHours() * 60 + now.getMinutes()
  const dragged = drag && drag.moved ? drag : null

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div ref={scroller} className="scroll-area min-h-0 flex-1 [scrollbar-gutter:stable]">
        <div className="sticky top-0 z-20 flex border-b border-line bg-canvas/95 backdrop-blur-sm">
          <div className="shrink-0" style={{ width: GUTTER }} />
          <div className="grid min-w-0 flex-1" style={{ gridTemplateColumns: `repeat(${days}, minmax(0, 1fr))` }}>
            {Array.from({ length: days }, (_, i) => {
              const d = addDays(first, i)
              const key = isoDay(d)
              const load = loads?.get(key)
              const isToday = isSameDay(d, now)
              return (
                <div key={key} className={cx('min-w-0 px-1 pb-1.5 pt-1', i > 0 && 'border-l border-line')}>
                  {days > 1 && (
                    <div className="flex h-8 items-center gap-1.5 px-1">
                      <span className={cx('text-sm', isToday ? 'text-ink' : 'text-ink-3')}>{f.weekdayShort(d)}</span>
                      <span className={cx('text-section tabular-nums', isToday && 'relative text-sun-ink')}>{d.getDate()}</span>
                      <span className="flex-1" />
                      {load && load.capacity > 0 && (
                        <Tooltip label={t.plan.focusLoad(f.duration(load.focus), f.duration(load.capacity))}><span className="opacity-70"><OrbitRing size={15} stroke={1.75} value={load.focus / load.capacity} /></span></Tooltip>
                      )}
                    </div>
                  )}
                  <div className="flex min-h-1 flex-col gap-0.5">{allDay(key)}</div>
                </div>
              )
            })}
          </div>
        </div>
        <div className="relative flex" style={{ height: 24 * HOUR }}>
          <div className="relative shrink-0 select-none" style={{ width: GUTTER }}>
            {Array.from({ length: 23 }, (_, h) => (
              <span key={h} className={cx('absolute right-2.5 -translate-y-1/2 text-xs text-ink-3 tabular-nums', today >= 0 && today < days && Math.abs(nowMin - (h + 1) * 60) < 16 && 'opacity-0')} style={{ top: (h + 1) * HOUR }}>{h + 1}:00</span>
            ))}
            {today >= 0 && today < days && <span className="absolute right-2.5 -translate-y-1/2 text-xs font-medium text-sun-ink tabular-nums" style={{ top: nowMin * PX }}>{f.time(now)}</span>}
          </div>
          <div ref={plane} data-ground className="relative min-w-0 flex-1" onPointerDown={createAt}>
            <div className="pointer-events-none absolute inset-0" style={{ backgroundImage: `repeating-linear-gradient(to bottom, var(--line) 0 1px, transparent 1px ${HOUR}px)` }} />
            {Array.from({ length: days }, (_, i) => i > 0 && <div key={i} className="pointer-events-none absolute inset-y-0 w-px bg-line" style={{ left: `${i * cell}%` }} />)}

            {segments.map((s) => {
              const active = dragged?.key === s.key
              const box = active ? { day: dragged.day, from: dragged.from, to: dragged.to, column: 0, columns: 1 } : s
              return (
                <ItemView
                  key={s.key + s.day} item={s.item} height={(box.to - box.from) * PX - 2} dragging={active} selected={selected === s.key} now={now}
                  label={active ? f.range(atMinute(first, box.day, box.from), atMinute(first, box.day, box.to)) : f.range(s.item.start, s.item.end)}
                  style={{ top: box.from * PX + 1, height: Math.max(16, (box.to - box.from) * PX - 2), left: `calc(${(box.day + box.column / box.columns) * cell}% + 3px)`, width: `calc(${cell / box.columns}% - 6px)` }}
                  onPointerDown={(e) => moveItem(e, s.item, s.day, s.from, s.to)} onResize={s.tail && s.item.movable ? (e) => resizeItem(e, s.item, s.day, s.from, s.to) : undefined}
                  onPick={(el) => onPick(s.item, el)}
                />
              )
            })}

            {dragged && (dragged.mode === 'create' || dragged.mode === 'drop') && <Preview drag={dragged} cell={cell} label={f.range(atMinute(first, dragged.day, dragged.from), atMinute(first, dragged.day, dragged.to))} />}
            {ghost && !dragged && (() => {
              const day = Math.floor((+ghost.start - +first) / 86_400_000)
              const from = ghost.start.getHours() * 60 + ghost.start.getMinutes()
              return <Preview drag={{ key: 'ghost', mode: 'create', day, from, to: from + (+ghost.end - +ghost.start) / 60000, title: '', hue: 'slate', moved: true }} cell={cell} label={f.range(ghost.start, ghost.end)}>{popover}</Preview>
            })()}
            {today >= 0 && today < days && (
              <div className="pointer-events-none absolute z-10 flex -translate-y-1/2 items-center" style={{ top: nowMin * PX, left: `calc(${today * cell}% - 4px)`, width: `calc(${cell}% + 4px)` }}>
                <span className="size-2.25 shrink-0 rounded-full bg-sun ring-2 ring-canvas" /><span className="h-px flex-1 bg-sun" />
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}

const SHORT = 15

function Preview({ drag, cell, label, children }: { drag: Drag; cell: number; label: string; children?: ReactNode }) {
  return (
    <div
      data-hue={drag.hue} className={cx('absolute z-20 overflow-visible rounded-md bg-hue-soft px-2 py-1 text-xs text-hue-ink shadow-[inset_0_0_0_1.5px_var(--hue)]', !children && 'pointer-events-none')}
      style={{ top: drag.from * PX + 1, height: (drag.to - drag.from) * PX - 2, left: `calc(${drag.day * cell}% + 3px)`, width: `calc(${cell}% - 6px)` }}
    >
      {drag.title && <div className="truncate font-medium">{drag.title}</div>}
      <div className="truncate tabular-nums">{label}</div>
      {children}
    </div>
  )
}

function ItemView({
  item, label, style, height, dragging, selected, now, onPointerDown, onResize, onPick,
}: {
  item: Item; label: string; style: React.CSSProperties; height: number; dragging: boolean; selected: boolean; now: Date
  onPointerDown: (e: React.PointerEvent) => void; onResize?: (e: React.PointerEvent) => void; onPick: (el: HTMLElement) => void
}) {
  const t = useT()
  const ref = useRef<HTMLDivElement>(null)
  const { block, draft, event } = item
  const past = item.end <= now
  const done = block?.status === 'done'
  const skipped = block?.status === 'skipped'
  const place = [item.detail, event?.location].filter(Boolean).join(' · ')
  const compact = height < 36
  const [start] = label.split('–')
  // Whole lines only: whatever does not fit disappears completely instead of being cut in half.
  const tight = height < 44
  const lines = Math.max(1, Math.floor((height - (tight ? 4 : 7)) / 16))
  return (
    <div
      ref={ref} data-hue={item.hue} data-item={item.key} role="button" tabIndex={0} aria-label={[item.title, `${label}${place && !compact ? ` · ${place}` : ''}`].join(' ')} style={style}
      onPointerDown={onPointerDown} onClick={() => onPick(ref.current!)}
      onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onPick(ref.current!) } }}
      className={cx(
        'group/item @container absolute select-none overflow-hidden rounded-md text-xs leading-4 hyphens-auto [overflow-wrap:anywhere] outline-offset-1 [-webkit-touch-callout:none]',
        dragging ? 'z-30 shadow-pop transition-[top,left,height] duration-75' : 'transition-[box-shadow,opacity]',
        item.type === 'event' && 'bg-hue-soft pl-2.75 text-hue-ink hover:shadow-[inset_0_0_0_1px_var(--hue-line)]',
        item.type === 'block' && 'bg-canvas pl-2 text-ink shadow-[inset_0_0_0_1px_var(--hue-line)] hover:shadow-[inset_0_0_0_1px_var(--hue)]',
        item.type === 'draft' && 'border-[1.5px] border-dashed border-(--hue) bg-canvas pl-1.5 text-ink hover:bg-hue-soft',
        selected && 'shadow-[inset_0_0_0_1.5px_var(--hue)]!', !dragging && (past || done) && 'opacity-55 hover:opacity-100', skipped && 'opacity-40',
        compact ? 'flex items-center gap-1.5 pr-1' : tight ? 'pr-1.5 pt-0.5' : 'pr-1.5 pt-1',
      )}
    >
      {item.type === 'event' && <span className="absolute inset-y-0.75 left-0.75 w-0.75 rounded-full bg-hue" />}
      <div className={cx(compact ? 'contents' : 'overflow-hidden')} style={compact ? undefined : { maxHeight: lines * 16 }}>
      <span className={cx('font-medium', compact || lines === 1 ? 'block truncate' : lines > 3 ? 'line-clamp-3' : 'line-clamp-2', !compact && '@max-[44px]:block @max-[44px]:truncate', skipped && 'line-through')}>
        {done && <Check size={11} weight="bold" className="mr-1 inline align-[-1px]" />}
        {draft?.change === 'moved' && <ArrowsClockwise size={11} className="mr-1 inline align-[-1px] text-ink-3" />}
        {item.title}
      </span>
      <span className={cx('tabular-nums', item.type === 'event' ? '' : 'text-ink-3', compact ? 'shrink-0' : 'block truncate')}>{compact ? start : <><span className="@max-[44px]:hidden">{label}</span><span className="hidden @max-[44px]:inline">{start}</span></>}{!compact && place && <span className="@max-[150px]:hidden"> · {place}</span>}</span>
      {!compact && place && lines > 3 && <span className="hidden truncate @max-[150px]:block">{place}</span>}
      </div>
      {block?.pinned && !compact && !done && <PushPin size={11} className="absolute bottom-1.5 right-1.5 text-ink-4" aria-label={t.plan.pinned} />}
      {onResize && <span onPointerDown={onResize} className="absolute inset-x-0 bottom-0 h-1.75 cursor-ns-resize touch:hidden" />}
    </div>
  )
}
