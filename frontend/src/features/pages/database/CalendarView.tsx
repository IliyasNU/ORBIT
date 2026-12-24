import { CaretLeft, CaretRight, Plus, SidebarSimple } from '@phosphor-icons/react'
import { addDays, addMonths, endOfMonth, isSameDay, isSameMonth, startOfMonth } from 'date-fns'
import { type PointerEvent, type ReactNode, useImperativeHandle, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import type { Row, Values } from '@/api/pages'
import { usePrefs } from '@/app/session'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { isoDay, startOfWeek, useFormat } from '@/lib/format'
import { useToday } from '@/lib/now'
import { Button, ContextMenu, IconButton, Popover, Skeleton, useCompact } from '@/ui'
import { Needs } from './BoardView'
import { drag } from './drag'
import { useRowMenu, type ViewProps } from './lines'
import { optionOf } from './logic'

const STRIP = 'orbit.calendar.undated'

/** A month of entries. The ones without a day wait at the side and can be dragged into it. */
export function CalendarView(props: ViewProps) {
  const { db, schema, view, rows, pending, opened, open, add, handle } = props
  const t = useT()
  const f = useFormat()
  const compact = useCompact()
  const today = useToday()
  const first = usePrefs().week_start
  const by = schema.properties.find((p) => p.id === view.group && p.type === 'date')
  const colour = useMemo(() => schema.properties.find((p) => p.type === 'select' && !view.hidden.includes(p.id)), [schema, view.hidden])
  const [month, setMonth] = useState(() => startOfMonth(today))
  const [day, setDay] = useState(() => isoDay(today))
  const [strip, setStrip] = useState(() => (localStorage.getItem(STRIP) ?? (innerWidth < 1280 ? 'hidden' : 'shown')) !== 'hidden')
  const [menuRow, setMenuRow] = useState<string | null>(null)
  const [carried, setCarried] = useState<{ row: Row; width: number; over: string | null } | null>(null)
  const [fit, setFit] = useState(4)
  const grid = useRef<HTMLDivElement>(null)
  const ghost = useRef<HTMLDivElement>(null)
  const rowMenu = useRowMenu(props)

  const start = startOfWeek(month, first)
  const weeks = Math.ceil((Math.round((+endOfMonth(month) - +start) / 86_400_000) + 0) / 7)
  const { days, undated } = useMemo(() => {
    const days = new Map<string, Row[]>()
    const undated: Row[] = []
    for (const r of rows) {
      const v = by && r.properties[by.id]
      if (typeof v !== 'string' || !v) undated.push(r)
      else { const key = v.slice(0, 10); const list = days.get(key); if (list) list.push(r); else days.set(key, [r]) }
    }
    if (by) for (const list of days.values()) list.sort((a, b) => String(a.properties[by.id]).localeCompare(String(b.properties[by.id])))
    return { days, undated }
  }, [rows, by])

  useLayoutEffect(() => {
    const el = grid.current
    if (!el) return
    const watch = new ResizeObserver(() => setFit(Math.max(1, Math.floor((el.clientHeight / weeks - 33) / 24))))
    watch.observe(el)
    return () => watch.disconnect()
  }, [weeks, compact, pending])

  const addOn = (date: string | null) => open(add(by && date ? { [by.id]: date } : ({} as Values)), true)
  useImperativeHandle(handle, () => ({ add: () => addOn(compact ? day : isSameMonth(today, month) ? isoDay(today) : isoDay(month)) }))
  if (!by) {
    return <div className="flex-1"><Needs view="calendar" title={t.databases.calendarNeeds} text={t.databases.calendarNeedsText} action={t.databases.addDate} onAction={() => { const id = db.addProp('date', t.databases.types.date); void db.patchView(view.id, { group: id }) }} /></div>
  }

  const timeOf = (r: Row) => String(r.properties[by.id] ?? '').slice(11, 16)
  const hueOf = (r: Row) => optionOf(colour, r.properties[colour?.id ?? ''])?.color
  const setOn = (r: Row, to: string | null) => void db.set(r.key, by.id, to ? to + (timeOf(r) ? `T${timeOf(r)}` : '') : null)
  const grab = (e: PointerEvent<HTMLElement>, row: Row) => {
    const box = e.currentTarget.getBoundingClientRect()
    const hold = { x: Math.min(e.clientX - box.left, 150), y: e.clientY - box.top }
    const own = String(row.properties[by.id] ?? '').slice(0, 10) || 'none'
    let over: string | null = null
    drag(e, {
      start: () => flushSync(() => setCarried({ row, width: Math.min(box.width, 180), over })),
      move(p) {
        if (ghost.current) ghost.current.style.transform = `translate(${p.x - hold.x}px, ${p.y - hold.y}px)`
        const next = document.elementFromPoint(p.x, p.y)?.closest<HTMLElement>('[data-day]')?.dataset.day ?? null
        if (next !== over) { over = next; setCarried({ row, width: Math.min(box.width, 180), over }) }
      },
      end(done) { flushSync(() => { setCarried(null); if (done && over && over !== own) setOn(row, over === 'none' ? null : over) }) },
    })
  }
  const chip = (r: Row, wide?: boolean) => {
    const hue = hueOf(r)
    const time = timeOf(r)
    return (
      <button
        key={r.key} type="button" data-key={r.key} data-hue={hue} title={r.title || t.common.untitled} onPointerDown={(e) => grab(e, r)} onClick={(e) => { e.stopPropagation(); open(opened === r.key ? null : r.key) }}
        className={cx('mb-0.5 flex h-5.5 w-full min-w-0 touch-manipulation select-none items-center gap-1.5 rounded-sm px-1.5 text-left text-sm outline-offset-[-2px] transition-opacity', hue ? 'bg-hue-soft text-hue-ink' : 'bg-active text-ink', carried?.row.key === r.key && 'opacity-35', opened === r.key && 'shadow-[inset_0_0_0_1.5px_currentColor]', wide && 'h-7! px-2!')}
      >
        {time && <span className="shrink-0 tabular-nums opacity-75">{time}</span>}<span className="truncate">{r.title || t.common.untitled}</span>
      </button>
    )
  }
  const head = (
    <div className="flex h-11 shrink-0 items-center gap-1 px-4 md:px-10">
      <h2 className="mr-1 min-w-36 text-section">{f.month(month)}</h2>
      <IconButton icon={CaretLeft} label={t.common.prevMonth} onClick={() => setMonth(addMonths(month, -1))} />
      <IconButton icon={CaretRight} label={t.common.nextMonth} onClick={() => setMonth(addMonths(month, 1))} />
      <Button size="sm" variant="ghost" disabled={isSameMonth(month, today) && (!compact || day === isoDay(today))} onClick={() => { setMonth(startOfMonth(today)); setDay(isoDay(today)) }}>{t.databases.today}</Button>
      <span className="flex-1" />
      {!compact && undated.length > 0 && (
        <Button size="sm" variant="ghost" aria-expanded={strip} onClick={() => { setStrip(!strip); localStorage.setItem(STRIP, strip ? 'hidden' : 'shown') }}><SidebarSimple size={16} className="-scale-x-100" />{t.databases.undated}<span className="text-ink-3 tabular-nums">{undated.length}</span></Button>
      )}
    </div>
  )

  if (compact) {
    const list = days.get(day) ?? []
    const line = (r: Row): ReactNode => (
      <button key={r.key} type="button" data-hue={hueOf(r) ?? 'slate'} onClick={() => open(r.key)} className="flex min-h-11 w-full items-center gap-3 rounded-lg px-2 text-left active:bg-hover">
        <span className="size-2 shrink-0 rounded-full bg-hue" /><span className="min-w-0 flex-1 truncate">{r.title || t.common.untitled}</span>{timeOf(r) && <span className="text-sm text-ink-3 tabular-nums">{timeOf(r)}</span>}
      </button>
    )
    return (
      <div className="min-h-0 flex-1 overflow-y-auto pb-6">
        {head}
        <div className="grid grid-cols-7 px-2">
          {Array.from({ length: 7 }, (_, i) => <span key={i} className="pb-1 text-center text-xs text-ink-3">{f.weekdayShort(addDays(start, i))}</span>)}
          {Array.from({ length: weeks * 7 }, (_, i) => {
            const d = addDays(start, i)
            const key = isoDay(d)
            const on = key === day
            return (
              <button key={key} type="button" aria-label={f.full(d)} aria-pressed={on} onClick={() => { setDay(key); if (!isSameMonth(d, month)) setMonth(startOfMonth(d)) }} className="flex h-12 flex-col items-center gap-1 pt-0.5">
                <span className={cx('grid size-8 place-items-center rounded-full tabular-nums transition-colors', on ? 'bg-ink font-medium text-inverse' : !isSameMonth(d, month) ? 'text-ink-4' : isSameDay(d, today) && 'font-semibold text-sun-ink')}>{d.getDate()}</span>
                <span className="flex h-1.5 gap-0.75">{days.get(key)?.slice(0, 3).map((r) => <span key={r.key} data-hue={hueOf(r) ?? 'slate'} className="size-1.5 rounded-full bg-hue" />)}</span>
              </button>
            )
          })}
        </div>
        <div className="mt-2 border-t border-line px-2 pt-3">
          <h3 className="mb-1 px-2 text-section">{f.full(day)}</h3>
          {pending ? <Skeleton className="mx-2 my-3 h-3 w-1/2" /> : list.length ? list.map(line) : <p className="px-2 py-1.5 text-ink-3">{t.databases.nothingOnDay}</p>}
          <button type="button" onClick={() => addOn(day)} className="flex min-h-11 w-full items-center gap-2.5 rounded-lg px-1.5 text-ink-3 active:bg-hover"><Plus size={14} />{t.databases.addOnDay}</button>
          {undated.length > 0 && <><h3 className="mb-1 mt-5 px-2 text-section">{t.databases.undated}<span className="ml-1.5 font-normal text-ink-3 tabular-nums">{undated.length}</span></h3>{undated.map(line)}</>}
        </div>
      </div>
    )
  }

  return (
    <ContextMenu items={rowMenu(menuRow)}>
      <div className="flex min-h-0 flex-1 flex-col" onContextMenuCapture={(e) => { const key = (e.target as Element).closest<HTMLElement>('[data-key]')?.dataset.key; if (key) setMenuRow(key); else e.stopPropagation() }}>
        {head}
        <div className="flex min-h-0 flex-1 border-t border-line">
          <div className="flex min-w-0 flex-1 flex-col md:pl-8">
            <div className="grid shrink-0 grid-cols-7 border-b border-line">{Array.from({ length: 7 }, (_, i) => <span key={i} className="px-2 py-1.5 text-sm text-ink-3">{f.weekdayShort(addDays(start, i))}</span>)}</div>
            <div ref={grid} className="grid min-h-0 flex-1 grid-cols-7" style={{ gridTemplateRows: `repeat(${weeks}, minmax(0, 1fr))` }}>
              {Array.from({ length: weeks * 7 }, (_, i) => {
                const d = addDays(start, i)
                const key = isoDay(d)
                const list = days.get(key) ?? []
                const cut = list.length > fit ? Math.max(0, fit - 1) : fit
                return (
                  <div key={key} data-day={key} onDoubleClick={() => addOn(key)} className={cx('group/day relative min-w-0 overflow-hidden border-line p-1 transition-colors', i % 7 > 0 && 'border-l', i >= 7 && 'border-t', carried?.over === key && 'bg-hover')}>
                    <div className="flex h-6 items-center justify-between pl-1">
                      <span className={cx('text-sm tabular-nums', !isSameMonth(d, month) ? 'text-ink-4' : isSameDay(d, today) ? 'font-semibold text-sun-ink' : 'text-ink-2')}>{d.getDate()}</span>
                      <button type="button" aria-label={`${t.databases.addOnDay}: ${f.full(d)}`} onClick={() => addOn(key)} className="grid size-6 place-items-center rounded-md text-ink-3 opacity-0 hover:bg-hover hover:text-ink focus-visible:opacity-100 group-hover/day:opacity-100"><Plus size={13} /></button>
                    </div>
                    {!pending && list.slice(0, cut).map((r) => chip(r))}
                    {list.length > cut && (
                      <Popover className="w-64 p-2" trigger={<button type="button" className="h-5 rounded-sm px-1.5 text-xs text-ink-3 hover:bg-hover hover:text-ink aria-expanded:bg-active">{t.databases.more(list.length - cut)}</button>}>
                        <div className="px-1 pb-2 pt-0.5 font-medium">{f.full(d)}</div>
                        <div className="scroll-area max-h-72">{list.map((r) => chip(r, true))}</div>
                      </Popover>
                    )}
                  </div>
                )
              })}
            </div>
          </div>
          {strip && undated.length > 0 && (
            <aside data-day="none" aria-label={t.databases.undated} className={cx('flex w-58 shrink-0 flex-col border-l border-line transition-colors', carried?.over === 'none' && 'bg-hover')}>
              <p className="px-3 py-1.5 text-sm text-ink-3">{t.databases.undatedHint}</p>
              <div className="scroll-area min-h-0 flex-1 px-2 pb-4">{undated.slice(0, 200).map((r) => chip(r, true))}</div>
            </aside>
          )}
        </div>
        {carried && <div ref={ghost} data-hue={hueOf(carried.row)} style={{ width: carried.width }} className="pointer-events-none fixed left-0 top-0 z-90 rounded-md bg-raised p-0.5 shadow-pop"><div className={cx('flex h-6 items-center rounded-sm px-1.5 text-sm', hueOf(carried.row) ? 'bg-hue-soft text-hue-ink' : 'bg-active text-ink')}><span className="truncate">{carried.row.title || t.common.untitled}</span></div></div>}
      </div>
    </ContextMenu>
  )
}
