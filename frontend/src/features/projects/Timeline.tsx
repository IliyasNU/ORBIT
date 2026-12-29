import { Crosshair, FlagCheckered, X } from '@phosphor-icons/react'
import { type CSSProperties, memo, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { isDraft, keyOf, useSaveMilestone } from '@/api/projects'
import { useToggleTask, useUpdateTask } from '@/api/tasks'
import type { Task } from '@/api/types'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { isoDay, toDate, useFormat } from '@/lib/format'
import { useNow } from '@/lib/now'
import { DatePicker, Empty, IconButton, OrbitRing, Segmented, toast, useCompact } from '@/ui'
import { useOpenTask } from '../tasks/TaskRow'
import { drag, type Spot } from './gesture'
import { Mark } from './MapNode'
import { widthOf } from './measure'
import { group, isOpen, type State, stateOf } from './model'
import type { ViewProps } from './Project'
import { stepOf, StepMenu } from './StepMenu'
import { dayOf, isoOf, monthsAround, pack, weekday } from './timeScale'

/** Pixels per day. */
const SCALE = { weeks: 30, months: 10 }
const RANGE = [6, 44] as const
const HEAD = 36
type Kind = 'due' | 'start' | 'stage' | 'new'
type Held = { key: string; kind: Kind; day: number | null }
type Item = { task: Task; state: State; due: number | null; start: number | null; plan: number | null; at: number; from: number }

/** Every place is a number of days times `--d`, so that zooming changes a single value and nothing renders on the way. */
const x = (days: number, shift = 0) => `calc(var(--d) * ${days}${shift ? ` + ${shift}px` : ''})`

const datesOf = (task: Task) => {
  const live = isOpen(task)
  return { due: task.due_date ? dayOf(task.due_date) : null, start: live && task.start_date ? dayOf(task.start_date) : null, plan: live && task.next_block ? dayOf(isoDay(toDate(task.next_block))) : null }
}

export function Timeline({ project, milestones, all, tasks, filter }: ViewProps) {
  const t = useT()
  const f = useFormat()
  const now = useNow()
  const compact = useCompact()
  const today = dayOf(isoDay(now))
  const { open, show } = useOpenTask()
  const update = useUpdateTask()
  const save = useSaveMilestone(project.id)
  const toggle = useToggleTask()
  const scroller = useRef<HTMLDivElement>(null)
  const plane = useRef<HTMLDivElement>(null)
  const tray = useRef<HTMLElement>(null)
  const ghost = useRef<HTMLDivElement>(null)
  const spot = useRef<Spot>({ x: 0, y: 0 })
  const [held, setHeld] = useState<Held | null>(null)
  const [hidden, setHidden] = useState(() => localStorage.getItem('orbit.timeline.tray') === 'hidden')
  const row = compact ? 40 : 32
  const longest = compact ? 190 : 250

  // --- what lies where

  const byId = useMemo(() => new Map(all.map((task) => [task.id, task])), [all])
  const known = useMemo(() => [...all.flatMap((task) => Object.values(datesOf(task))), ...milestones.map((m) => (m.due_date ? dayOf(m.due_date) : null)), project.due_date ? dayOf(project.due_date) : null].filter((d) => d !== null), [all, milestones, project.due_date])
  const months = useMemo(() => monthsAround(known, today), [known, today])
  const first = months[0]!.from
  const days = months.reduce((sum, m) => sum + m.days, 0)

  const saved = `orbit.project.${project.id}.scale`
  const [scale, setScale] = useState(() => Number(localStorage.getItem(saved)) || (known.length && Math.max(...known) - Math.min(...known) > 70 ? SCALE.months : SCALE.weeks))
  const live = useRef(scale)
  const dense = scale >= 20

  const lanes = useMemo(() => group(tasks, milestones)
    .filter((g) => !g.milestone || !filter.milestones.length || filter.milestones.includes(g.milestone.id))
    .map((g) => {
      const items = g.tasks.flatMap((task): Item[] => {
        const { due, start, plan } = datesOf(task)
        const at = due ?? plan ?? start
        return at === null ? [] : [{ task, state: stateOf(task, byId), due, start, plan, at, from: Math.min(at, start ?? at, plan ?? at) }]
      }).sort((a, b) => a.at - b.at || a.task.position - b.task.position)
      const { row: rows, rows: count } = pack(items.map((i) => ({ id: i.task.id, from: i.from * scale - 10, to: i.at * scale + 20 + Math.min(longest, widthOf(i.task.title)) })), 22)
      return { ...g, items, rows, count }
    })
    .filter((g) => g.milestone || g.items.length > 0), [tasks, milestones, filter.milestones, byId, scale, longest])
  const undated = useMemo(() => tasks.filter((task) => isOpen(task) && Object.values(datesOf(task)).every((d) => d === null)), [tasks])
  const nothing = known.length === 0

  // --- moving around

  const apply = useCallback((d: number, day: number, px: number) => {
    const el = scroller.current
    if (!el) return
    live.current = d
    el.style.setProperty('--d', `${d}px`)
    el.scrollLeft = day * d - px
  }, [])
  const flight = useRef(0)
  const zoomTo = (to: number) => {
    const el = scroller.current!
    cancelAnimationFrame(flight.current)
    const from = live.current
    const sun = (today - first + 0.5) * from - el.scrollLeft
    const px = sun > 0 && sun < el.clientWidth ? sun : el.clientWidth / 2
    const day = (el.scrollLeft + px) / from
    localStorage.setItem(saved, String(to))
    setScale(to)
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) { apply(to, day, px); return }
    const began = performance.now()
    const step = (time: number) => {
      const p = Math.min(1, Math.max(0, (time - began) / 280))
      apply(from * (to / from) ** (1 - (1 - p) ** 3), day, px)
      if (p < 1) flight.current = requestAnimationFrame(step)
    }
    flight.current = requestAnimationFrame(step)
  }
  /** Past the names of the stages, so that the line of the present stays whole. */
  const toToday = (smooth = true) => {
    const el = scroller.current!
    el.scrollTo({ left: (today - first + 0.5) * live.current - Math.min(el.clientWidth / 2, Math.max(el.clientWidth * 0.3, 260)), behavior: smooth ? 'smooth' : 'auto' })
  }
  // biome-ignore lint: only when the page opens; later the place belongs to the user
  useLayoutEffect(() => { scroller.current!.style.setProperty('--d', `${live.current}px`); toToday(false) }, [])
  useEffect(() => {
    const el = scroller.current!
    let idle: ReturnType<typeof setTimeout>
    const wheel = (e: WheelEvent) => {
      if (e.ctrlKey || e.metaKey) {
        e.preventDefault()
        const px = e.clientX - el.getBoundingClientRect().left
        const d = Math.min(RANGE[1], Math.max(RANGE[0], live.current * Math.exp(-Math.min(60, Math.max(-60, e.deltaY)) * 0.008)))
        apply(d, (el.scrollLeft + px) / live.current, px)
        clearTimeout(idle)
        idle = setTimeout(() => { setScale(live.current); localStorage.setItem(saved, String(live.current)) }, 130)
      } else if (!e.deltaX && !e.shiftKey && el.scrollHeight <= el.clientHeight + 2) { e.preventDefault(); el.scrollLeft += e.deltaY * (e.deltaMode === 1 ? 18 : 1) }
    }
    el.addEventListener('wheel', wheel, { passive: false })
    return () => { clearTimeout(idle); cancelAnimationFrame(flight.current); el.removeEventListener('wheel', wheel) }
  }, [apply, saved])

  const reveal = (id: string) => scroller.current?.querySelector(`[data-mark="${id}"]`)?.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: 'smooth' })
  // biome-ignore lint: follow the choice only
  useEffect(() => { if (!open) return; const timer = setTimeout(() => reveal(open), 80); return () => clearTimeout(timer) }, [open])

  // --- moving dates

  const put = (key: string, kind: Kind, day: number | null) => {
    const iso = day === null ? null : isoOf(day)
    const text = iso === null ? t.dates.noDate : kind === 'start' ? `${t.tasks.start}: ${f.day(iso)}` : t.projects.timeline.dueSet(f.day(iso))
    const id = `date-${key}`
    if (kind === 'stage') {
      const before = milestones.find((m) => m.id === key)?.due_date ?? null
      if (before === iso) return
      save.mutate({ id: key, due_date: iso })
      toast.undo(text, () => save.mutate({ id: key, due_date: before }), undefined, id)
      return
    }
    const task = byId.get(key)
    if (!task) return
    const field = kind === 'start' ? 'start_date' : 'due_date'
    if (task[field] === iso) return
    const before = { [field]: task[field], due_time: task.due_time }
    update.mutate({ id: key, [field]: iso, ...(field === 'due_date' && !iso && { due_time: null }) })
    toast.undo(text, () => update.mutate({ id: key, ...before }), undefined, id)
    if (kind === 'new') setTimeout(() => reveal(key), 120)
  }
  /** The place in the hand stays until the change has arrived in the data, so nothing jumps back in between. */
  const settle = (key: string, kind: Kind, day: number | null) => { put(key, kind, day); setTimeout(() => setHeld((h) => (h?.key === key ? null : h)), 60) }

  const float = () => {
    const [g, el, p] = [ghost.current, scroller.current, plane.current]
    if (!g || !el || !p) return
    const day = held?.kind === 'new' ? held.day : null
    const left = day === null ? spot.current.x : p.getBoundingClientRect().left + (day - first + 0.5) * live.current
    g.style.transform = `translate3d(${left}px,${spot.current.y}px,0)`
  }
  useLayoutEffect(float)

  const grab = (e: React.PointerEvent, key: string, kind: Kind, from: number, low = Number.NEGATIVE_INFINITY, high = Number.POSITIVE_INFINITY) => {
    const el = scroller.current!
    const dayAt = (px: number) => first + Math.floor((px - plane.current!.getBoundingClientRect().left) / live.current)
    const off = kind === 'new' ? 0 : dayAt(e.clientX) - from
    let last: number | null | undefined
    let frame = 0
    const over = (r: DOMRect | undefined) => !!r && spot.current.x >= r.left && spot.current.x <= r.right && spot.current.y >= r.top && spot.current.y <= r.bottom
    const follow = () => {
      const inside = kind === 'new' ? over(el.getBoundingClientRect()) : !(kind === 'due' && over(tray.current?.getBoundingClientRect()))
      const day = inside ? Math.min(high, Math.max(low, dayAt(spot.current.x) - off)) : null
      if (day !== last) { last = day; setHeld({ key, kind, day }) }
      float()
    }
    const roll = () => {
      frame = requestAnimationFrame(roll)
      const r = el.getBoundingClientRect()
      if (kind === 'new' && !over(r)) return
      const [l, rt] = [r.left + 56 - spot.current.x, spot.current.x - (r.right - 56)]
      const by = l > 0 ? -Math.min(16, 2 + l / 4) : rt > 0 ? Math.min(16, 2 + rt / 4) : 0
      if (by) { el.scrollLeft += by; follow() }
    }
    drag(e, {
      start: () => { document.documentElement.style.cursor = 'grabbing'; frame = requestAnimationFrame(roll) },
      move: (at) => { spot.current = at; follow() },
      end: (commit) => {
        cancelAnimationFrame(frame)
        document.documentElement.style.cursor = ''
        if (commit && last !== undefined && !(kind === 'new' && last === null)) settle(key, kind, last)
        else setHeld(null)
      },
    })
  }
  const pan = (e: React.PointerEvent) => {
    if (e.pointerType !== 'mouse' || (e.target as HTMLElement).closest('[data-step],[data-stage],button')) return
    const el = scroller.current!
    const [left, top] = [el.scrollLeft, el.scrollTop]
    drag(e, { start: () => { document.documentElement.style.cursor = 'grabbing' }, move: (at, from) => { el.scrollLeft = left - at.x + from.x; el.scrollTop = top - at.y + from.y }, end: () => { document.documentElement.style.cursor = '' } })
  }

  const pending = useRef<{ timer: ReturnType<typeof setTimeout>; run: () => void } | null>(null)
  /** Several presses are one change. */
  const nudge = (key: string, kind: Kind, from: number, by: number) => {
    const day = (held?.key === key && held.day !== null ? held.day : from) + by
    setHeld({ key, kind, day })
    clearTimeout(pending.current?.timer)
    const run = () => { pending.current = null; settle(key, kind, day) }
    pending.current = { run, timer: setTimeout(run, 500) }
  }
  useEffect(() => () => { if (pending.current) { clearTimeout(pending.current.timer); pending.current.run() } }, [])

  const items = useMemo(() => new Map(lanes.flatMap((g) => g.items.map((i) => [i.task.id, i]))), [lanes])
  const onKeyDown = (e: React.KeyboardEvent) => {
    const el = e.target as HTMLElement
    if (e.metaKey || e.ctrlKey || e.altKey) return
    const by = (e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0) * (e.shiftKey ? 7 : 1)
    const stage = milestones.find((m) => m.id === el.dataset.stage)
    const item = items.get(el.dataset.mark ?? '')
    if (by && (stage || item)) {
      e.preventDefault()
      if (stage) nudge(stage.id, 'stage', stage.due_date ? dayOf(stage.due_date) : today, by)
      else if (item && !isDraft(item.task.id)) nudge(item.task.id, 'due', item.at, by)
      return
    }
    const down = e.code === 'ArrowDown' || e.code === 'KeyJ' ? 1 : e.code === 'ArrowUp' || e.code === 'KeyK' ? -1 : 0
    if (down && (stage || item)) {
      e.preventDefault()
      const marks = [...plane.current!.querySelectorAll<HTMLElement>('[data-mark],[data-stage]')]
      marks[marks.indexOf(el) + down]?.focus()
    } else if (item && e.key === 'Enter') show(item.task.id)
    else if (item && e.key === ' ') { e.preventDefault(); toggle(item.task, isOpen(item.task)) }
  }

  // --- picture

  const ticks = useMemo(() => Array.from({ length: days }, (_, i) => first + i).filter((d) => dense || d === today || (weekday(d) === 1 && Math.abs(d - today) * scale > 24)), [days, first, dense, today, scale])
  const lines = useMemo(() => (dense ? Array.from({ length: days }, (_, i) => first + i).filter((d) => weekday(d) === 1 && d !== first) : months.slice(1).map((m) => m.from)), [dense, days, first, months])
  const minutes = (now.getHours() * 60 + now.getMinutes()) / 1440
  const newcomer = held?.kind === 'new' ? byId.get(held.key) : undefined
  const trayShown = undated.length > 0 && !hidden && !(open && !compact)
  const setTray = (on: boolean) => { setHidden(!on); localStorage.setItem('orbit.timeline.tray', on ? 'shown' : 'hidden') }

  return (
    <StepMenu project={project} milestones={milestones} all={all}>
      <div className="flex min-h-0 flex-1 border-t border-line max-md:flex-col">
        <div className="relative flex min-h-0 min-w-0 flex-1 flex-col">
          <div
            ref={scroller} onPointerDown={pan} onKeyDown={onKeyDown} className="min-h-0 flex-1 overflow-auto overscroll-contain scroll-p-24 scroll-pr-72"
            onClick={(e) => { const id = stepOf(e.target); if (id && !isDraft(id)) show(open === id ? null : id); else if (open && !(e.target as HTMLElement).closest('[data-stage]')) show(null) }}
          >
            <div ref={plane} className="relative min-h-full pb-20" style={{ width: x(days) }}>
              <div className="sticky top-0 z-20 h-14 border-b border-line bg-canvas">
                {months.map((m) => (
                  <div key={m.from} className="absolute inset-y-0" style={{ left: x(m.from - first), width: x(m.days) }}>
                    <span className="sticky left-4 inline-block whitespace-nowrap pr-4 pt-2 text-sm font-medium md:left-5">{f.month(isoOf(m.from)).replace(isoOf(m.from).startsWith(String(now.getFullYear())) ? / \d+$/ : /^$/, '')}</span>
                  </div>
                ))}
                {ticks.map((d) => (
                  <span key={d} className={cx('absolute bottom-1.5 -translate-x-1/2 text-xs tabular-nums', d === today ? 'font-medium text-sun-ink' : dense && weekday(d) > 5 ? 'text-ink-4' : 'text-ink-3')} style={{ left: x(d - first + 0.5) }}>{Number(isoOf(d).slice(8))}</span>
                ))}
                {held && held.day !== null && <span className="absolute bottom-1 z-10 -translate-x-1/2 whitespace-nowrap rounded-md bg-ink px-1.5 py-0.5 text-xs font-medium text-inverse tabular-nums" style={{ left: x(held.day - first + 0.5) }}>{f.dayShort(isoOf(held.day))}</span>}
              </div>
              <div className="pointer-events-none absolute inset-x-0 bottom-0 top-14" aria-hidden>
                {lines.map((d) => <span key={d} className="absolute inset-y-0 w-px bg-line" style={{ left: x(d - first) }} />)}
                {project.due_date && <span className="absolute inset-y-0 w-px bg-ink-4" style={{ left: x(dayOf(project.due_date) - first + 0.5) }} />}
                {held && held.day !== null && <span className="absolute inset-y-0 w-px bg-ink-3" style={{ left: x(held.day - first + 0.5) }} />}
                <span className="absolute inset-y-0 w-px bg-sun" style={{ left: x(today - first + minutes) }}><span className="absolute -left-1 -top-1 size-2.25 rounded-full bg-sun ring-2 ring-canvas" /></span>
              </div>
              {project.due_date && <span title={t.projects.until(f.day(project.due_date))} className="absolute top-15 z-10 -translate-x-1/2 bg-canvas p-1 text-ink-3" style={{ left: x(dayOf(project.due_date) - first + 0.5) }}><FlagCheckered size={14} /></span>}
              <div className="pt-3">
                {lanes.map((g, lane) => {
                  const m = g.milestone
                  const lifted = held?.kind === 'stage' && held.key === m?.id
                  const at = lifted ? held.day : m?.due_date ? dayOf(m.due_date) : null
                  const mine = all.filter((task) => task.milestone_id === g.id && task.status !== 'dropped')
                  const done = mine.filter((task) => task.status === 'done').length
                  const top = milestones.length > 0 ? HEAD : 0
                  return (
                    <section key={m ? keyOf(m.id) : 'none'} className="relative transition-[height] duration-200 ease-out" style={{ height: top + g.count * row + (g.count ? 16 : 4) }}>
                      {at !== null && g.count > 0 && <span aria-hidden className="absolute w-px bg-hue-line" style={{ left: x(at - first + 0.5), top: HEAD / 2 + 10, bottom: 12 }} />}
                      {milestones.length > 0 && (
                        <div className="relative h-9">
                          {m && at !== null && (
                            <DatePicker value={m.due_date} onChange={(due) => put(m.id, 'stage', due ? dayOf(due) : null)}>
                              <button
                                type="button" data-stage={m.id} aria-label={`${m.title}, ${f.day(isoOf(at))}. ${t.projects.timeline.keys}`} onPointerDown={(e) => { if (!isDraft(m.id)) grab(e, m.id, 'stage', at) }}
                                className={cx('group/flag absolute top-1/2 size-0 select-none outline-none [-webkit-touch-callout:none]', lifted ? 'z-20 cursor-grabbing' : 'cursor-grab')} style={{ left: x(at - first + 0.5) }}
                              >
                                <span className="absolute -left-4.5 -top-4.5 size-9 rounded-full" />
                                <span className="absolute -left-2.75 -top-2.75 rounded-full bg-canvas p-px transition-transform group-hover/flag:scale-110 group-focus-visible/flag:shadow-[0_0_0_2px_var(--ink)]"><OrbitRing size={20} value={mine.length ? done / mine.length : null} /></span>
                                <span className={cx('absolute left-3.5 h-7 w-max -translate-y-1/2 items-center gap-1.5 rounded-md bg-raised px-2 text-sm shadow-pop', lifted ? 'flex' : 'hidden')}><span className="font-medium">{m.title}</span><span className="text-ink-3 tabular-nums">{f.dayShort(isoOf(at))}</span></span>
                              </button>
                            </DatePicker>
                          )}
                          <div className="sticky left-4 z-10 flex h-9 w-max max-w-80 items-center gap-2 bg-canvas pr-3 md:left-5">
                            {m ? (
                              <>
                                <button
                                  type="button" title={m.title} className="min-w-0 truncate font-medium"
                                  onClick={() => { if (at !== null) scroller.current!.scrollTo({ left: (at - first) * live.current - scroller.current!.clientWidth * 0.5, behavior: 'smooth' }) }}
                                >{m.title}</button>
                                <span className="shrink-0 text-sm text-ink-3 tabular-nums">{mine.length > 0 && t.projects.progress(done, mine.length)}{at !== null && `${mine.length ? ' · ' : ''}${f.dayShort(isoOf(at))}`}</span>
                                {at === null && !isDraft(m.id) && <DatePicker value={null} onChange={(due) => due && put(m.id, 'stage', dayOf(due))}><button type="button" className="-ml-1 shrink-0 rounded-sm px-1 text-sm text-ink-4 hover:bg-hover hover:text-ink aria-expanded:bg-active">{t.dates.noDate}</button></DatePicker>}
                              </>
                            ) : <span className="text-ink-3">{t.projects.noMilestone}</span>}
                          </div>
                        </div>
                      )}
                      {g.items.map((item, i) => {
                        const mine = held?.key === item.task.id ? held : null
                        const kind: Kind = item.due === null && item.plan === null ? 'start' : 'due'
                        const place = mine?.kind === 'due' && mine.day !== null ? mine.day : item.at
                        const start = mine?.kind === 'start' && mine.day !== null ? mine.day : item.start
                        return (
                          <Bar
                            key={keyOf(item.task.id)} item={item} at={(kind === 'start' ? (start ?? place) : place) - first} start={start === null ? null : start - first} plan={item.plan === null ? null : item.plan - first} dot={item.due === null && !(mine?.kind === 'due')}
                            top={top + (g.rows.get(item.task.id) ?? 0) * row + row / 2} held={!!mine && mine.day !== null} fading={!!mine && mine.day === null} date={f.dayShort(isoOf(mine?.day ?? place))} open={open === item.task.id} tab={lane === 0 && i === 0} longest={longest}
                            onGrab={(e, end) => { if (!isDraft(item.task.id)) grab(e, item.task.id, end === 'start' ? 'start' : kind, end === 'start' ? item.start! : item.at, kind === 'due' && end === 'due' ? (item.start ?? undefined) : undefined, end === 'start' ? (item.due ?? undefined) : undefined) }}
                          />
                        )
                      })}
                    </section>
                  )
                })}
              </div>
            </div>
          </div>
          {nothing && <div className="pointer-events-none absolute inset-x-0 top-[24%]"><Empty title={t.projects.timeline.empty} text={t.projects.timeline.emptyText} className="py-0!" /></div>}
          <div className="absolute bottom-3 right-4 flex items-center gap-1 rounded-lg bg-raised p-0.5 pr-1 shadow-lift md:right-5">
            <Segmented size="sm" label={t.projects.views.timeline} value={dense ? 'weeks' : 'months'} onChange={(v) => zoomTo(SCALE[v])} options={[{ value: 'weeks', label: t.projects.timeline.weeks }, { value: 'months', label: t.projects.timeline.months }]} className="bg-transparent" />
            <IconButton icon={Crosshair} size="sm" label={t.projects.timeline.today} tooltipSide="top" onClick={() => toToday()} />
          </div>
          {undated.length > 0 && !trayShown && !open && <button type="button" onClick={() => setTray(true)} className="absolute bottom-3 left-4 flex h-8 items-center gap-1.5 rounded-lg bg-raised px-3 text-sm text-ink-2 shadow-lift hover:text-ink md:left-5 touch:h-10">{t.projects.timeline.undated}<span className="text-ink-3 tabular-nums">{undated.length}</span></button>}
        </div>
        {trayShown && (
          <aside
            ref={tray} aria-label={t.projects.timeline.undated} onClick={(e) => { const id = stepOf(e.target); if (id && !isDraft(id)) show(open === id ? null : id) }}
            onPointerDown={(e) => { const id = stepOf(e.target); if (id && !isDraft(id)) grab(e, id, 'new', today) }} onKeyDown={(e) => { const id = (e.target as HTMLElement).dataset.step; if (id && e.key === 'Enter') show(id) }}
            className={cx('flex shrink-0 flex-col transition-colors max-md:order-first max-md:border-b md:w-66 md:border-l', held?.kind === 'due' && held.day === null && 'bg-hover')}
          >
            <div className="flex h-9 shrink-0 items-center gap-1.5 pl-4 pr-2 md:h-14">
              <span className="font-medium">{t.projects.timeline.undated}</span><span className="flex-1 text-ink-3 tabular-nums">{undated.length}</span>
              <IconButton icon={X} size="sm" label={t.common.close} onClick={(e) => { e.stopPropagation(); setTray(false) }} />
            </div>
            <p className="px-4 pb-2 text-sm text-ink-3 max-md:hidden">{t.projects.timeline.undatedHint}</p>
            <div className="scroll-area flex min-h-0 gap-1.5 px-3 pb-2.5 max-md:no-scrollbar md:flex-1 md:flex-col md:gap-0 md:px-2 md:pb-6">
              {undated.map((task) => (
                <div
                  key={keyOf(task.id)} data-step={task.id} role="button" tabIndex={0} aria-label={task.title}
                  className={cx('flex shrink-0 cursor-grab select-none items-start gap-2 rounded-lg px-2 py-1.5 outline-offset-[-2px] transition-[background-color,opacity] [-webkit-touch-callout:none] hover:bg-hover max-md:h-10 max-md:items-center max-md:bg-raised max-md:px-3 max-md:shadow-lift', held?.key === task.id && 'opacity-35')}
                >
                  <Mark bare state={stateOf(task, byId)} size={16} className="mt-0.5 shrink-0 max-md:mt-0" /><span className="line-clamp-2 min-w-0 text-sm max-md:line-clamp-none max-md:max-w-56 max-md:truncate">{task.title}</span>
                </div>
              ))}
            </div>
          </aside>
        )}
      </div>
      {newcomer && (
        <div ref={ghost} data-hue={project.color} className="pointer-events-none fixed left-0 top-0 z-100">
          <Mark bare state={stateOf(newcomer, byId)} size={18} className="absolute -left-2.25 -top-2.25" />
          <span className="absolute left-4 flex h-8 w-max max-w-72 -translate-y-1/2 items-center gap-1.5 rounded-lg bg-raised px-2.5 text-sm shadow-pop"><span className="truncate">{newcomer.title}</span>{held?.day != null && <span className="shrink-0 text-ink-3 tabular-nums">{f.dayShort(isoOf(held.day))}</span>}</span>
        </div>
      )}
    </StepMenu>
  )
}

/** A task in time: the ring stands on its due date, the line leads to it from the day it can start, the dot is planned work. */
const Bar = memo(function Bar({ item, at, start, plan, dot, top, held, fading, date, open, tab, longest, onGrab }: {
  item: Item; at: number; start: number | null; plan: number | null; dot: boolean; top: number; held: boolean; fading: boolean; date: string; open: boolean; tab: boolean; longest: number; onGrab: (e: React.PointerEvent, end: 'due' | 'start') => void
}) {
  const t = useT()
  const { task, state } = item
  const from = Math.min(at, start ?? at, plan ?? at)
  const closed = !isOpen(task)
  return (
    <div
      data-step={task.id} data-mark={task.id} role="button" tabIndex={tab ? 0 : -1} aria-label={`${task.title}, ${date}. ${t.projects.timeline.keys}`} onPointerDown={(e) => onGrab(e, 'due')}
      className={cx('group/mark absolute size-0 select-none outline-none transition-[top,opacity] duration-200 ease-out [-webkit-touch-callout:none]', held ? 'z-10 cursor-grabbing' : 'cursor-grab hover:z-10', fading && 'opacity-40')} style={{ left: x(at + 0.5), top }}
    >
      {from < at && <span className={cx('absolute right-0 h-0.5 -translate-y-1/2 rounded-full', state === 'waiting' ? 'bg-line-strong' : 'bg-hue-line')} style={{ width: x(at - from) }} />}
      {plan !== null && !(dot && plan === at) && <span className="absolute size-2 -translate-y-1/2 translate-x-1/2 rounded-full bg-hue ring-2 ring-canvas" style={{ right: x(at - plan) }} />}
      {start !== null && start < at && (
        <span onPointerDown={(e) => { e.stopPropagation(); onGrab(e, 'start') }} className="absolute grid size-6 -translate-y-1/2 translate-x-1/2 cursor-ew-resize place-items-center" style={{ right: x(at - start) }}><span className="h-2.5 w-0.75 rounded-full bg-hue transition-transform hover:scale-125" /></span>
      )}
      <span className="absolute -left-4 -top-4 size-8 rounded-full" />
      {dot ? <span className="absolute -left-1.5 -top-1.5 size-3 rounded-full border-2 border-canvas bg-hue" /> : <Mark bare state={state} size={18} className="absolute -left-2.25 -top-2.25 transition-transform group-hover/mark:scale-110" />}
      <span
        style={{ maxWidth: held ? undefined : longest + 12 }}
        className={cx(
          'absolute left-3.25 flex h-7 w-max -translate-y-1/2 items-center gap-1.5 rounded-md px-1.5 text-sm group-hover/mark:max-w-none! group-focus-visible/mark:shadow-[inset_0_0_0_2px_var(--ink)]',
          held ? 'bg-raised shadow-pop' : open ? 'bg-[linear-gradient(var(--active),var(--active)),var(--canvas)]' : 'bg-canvas group-hover/mark:bg-[linear-gradient(var(--hover),var(--hover)),var(--canvas)]',
          closed ? 'text-ink-3' : state === 'waiting' ? 'text-ink-2' : 'text-ink',
        )}
      >
        <span className={cx('truncate', task.status === 'dropped' && 'line-through')}>{task.title}</span><span className={cx('shrink-0 text-ink-3 tabular-nums', held ? '' : 'hidden group-hover/mark:inline group-focus-visible/mark:inline')}>{date}</span>
      </span>
    </div>
  )
}, (a, b) => a.item === b.item && a.at === b.at && a.start === b.start && a.plan === b.plan && a.dot === b.dot && a.top === b.top && a.held === b.held && a.fading === b.fading && a.date === b.date && a.open === b.open && a.tab === b.tab && a.longest === b.longest)

export function TimelineSkeleton() {
  return (
    <div aria-busy="true" className="min-h-0 flex-1 overflow-hidden border-t border-line">
      <div className="h-14 border-b border-line px-4 pt-3 md:px-5"><div className="skeleton h-3 w-20" /></div>
      <div className="flex flex-col gap-4 px-4 pt-7 md:px-5">
        {[12, 24, 20, 38, 46, 42, 58].map((left, i) => (
          // biome-ignore lint: static placeholder rows
          <div key={i} className="flex items-center gap-2.5" style={{ marginLeft: `${left}%` } as CSSProperties}><span className="skeleton size-4.5 shrink-0 rounded-full!" /><span className="skeleton h-3 w-40" /></div>
        ))}
      </div>
    </div>
  )
}
