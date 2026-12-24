import { ArrowDown, ArrowUp, DotsThree, Pause, PencilSimple, Play, Trash } from '@phosphor-icons/react'
import { addDays, addWeeks, isSameDay } from 'date-fns'
import { useMemo } from 'react'
import { useDeleteHabit, useMarkHabit, useUpdateHabit } from '@/api/rhythm'
import type { Habit } from '@/api/types'
import { usePrefs } from '@/app/session'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { isoDay, startOfWeek, useFormat } from '@/lib/format'
import { useToday } from '@/lib/now'
import { ContextMenu, Glyph, IconButton, Menu, type MenuEntry, OrbitRing, TaskCheck, Tooltip } from '@/ui'
import { focusRow } from '../tasks/TaskRow'

const WEEKS = 8
export const targetOf = (h: Habit) => h.weekdays.length || h.per_week
/** Wide rows are a small table; in a narrow column the days move under the title and carry their own names. */
const days = 'grid grid-cols-7 @[600px]:w-49 @[600px]:shrink-0'
const weeks = 'flex shrink-0 justify-end @[600px]:w-42'

export function HabitsHeader() {
  const t = useT()
  const f = useFormat()
  const today = useToday()
  const start = startOfWeek(today, usePrefs().week_start)
  return (
    <div className="hidden items-center gap-6 text-xs text-ink-3 @[600px]:flex" aria-hidden>
      <div className={days}>{Array.from({ length: 7 }, (_, i) => { const d = addDays(start, i); return <span key={i} className={cx('text-center', isSameDay(d, today) && 'font-medium text-sun-ink')}>{f.weekdayShort(d).slice(0, 2)}</span> })}</div>
      <div className={weeks}>{t.goals.eightWeeks}</div>
    </div>
  )
}

export function HabitRow({ habit: h, onEdit, onShift, lit }: { habit: Habit; onEdit: () => void; onShift?: (delta: number) => void; lit?: boolean }) {
  const t = useT()
  const f = useFormat()
  const g = t.goals
  const today = useToday()
  const first = usePrefs().week_start
  const mark = useMarkHabit()
  const update = useUpdateHabit()
  const remove = useDeleteHabit()
  const start = startOfWeek(today, first)
  const now = isoDay(today)
  const done = h.days?.[now] === 'done'
  const target = targetOf(h)
  const week = Array.from({ length: 7 }, (_, i) => addDays(start, i))
  const count = week.filter((d) => h.days?.[isoDay(d)] === 'done').length
  const toggle = (day: string, on: boolean) => mark.mutate({ id: h.id, day, done: on })
  const history = useMemo(() => Array.from({ length: WEEKS }, (_, i) => { const from = addWeeks(start, i - WEEKS + 1); return { from, data: h.weeks?.find((w) => w.week === isoDay(from)) } }), [h.weeks, +start])

  const menu: MenuEntry[] = [
    { icon: PencilSimple, label: t.common.edit, onSelect: onEdit },
    { icon: h.paused ? Play : Pause, label: h.paused ? g.resume : g.pause, onSelect: () => update.mutate({ id: h.id, paused: !h.paused }) },
    { type: 'separator' },
    onShift && { icon: ArrowUp, label: g.up, shortcut: 'alt+↑', onSelect: () => onShift(-1) },
    onShift && { icon: ArrowDown, label: g.down, shortcut: 'alt+↓', onSelect: () => onShift(1) },
    onShift && { type: 'separator' },
    { icon: Trash, label: t.common.delete, danger: true, onSelect: () => remove.mutate(h) },
  ]

  return (
    <ContextMenu items={menu}>
      <div
        data-row data-habit={h.id} data-hue={h.color} tabIndex={0} aria-label={h.title} onClick={onEdit}
        onKeyDown={(e) => {
          if (e.target !== e.currentTarget) return
          if (e.altKey && (e.code === 'ArrowUp' || e.code === 'ArrowDown') && onShift) { e.preventDefault(); onShift(e.code === 'ArrowUp' ? -1 : 1) }
          else if (e.code === 'ArrowDown' || e.code === 'ArrowUp') { e.preventDefault(); focusRow(e.currentTarget, e.code === 'ArrowDown' ? 1 : -1) }
          else if (e.code === 'Enter') onEdit()
          else if (e.code === 'Space') { e.preventDefault(); toggle(now, !done) }
          else if (e.code === 'Backspace' || e.code === 'Delete') { e.preventDefault(); remove.mutate(h) }
        }}
        className="group/row relative -mx-2 rounded-lg px-2 py-2 outline-offset-[-2px] transition-colors hover:bg-hover @[600px]:flex @[600px]:min-h-13 @[600px]:items-center @[600px]:gap-6"
      >
        {lit && <span aria-hidden className="pointer-events-none absolute inset-0 animate-[leave_900ms_1400ms_ease-in_forwards] rounded-lg bg-active" />}
        <div className="flex min-w-0 flex-1 items-center gap-3.5">
          <span className="grid w-6.5 shrink-0 place-items-center max-[600px]:self-start max-[600px]:pt-0.5"><TaskCheck size={20} done={done} label={`${h.title}, ${t.dates.today.toLowerCase()}`} onChange={(d) => toggle(now, d)} /></span>
          <div className="min-w-0 flex-1">
            <div className="flex min-w-0 items-center gap-1.5">{h.icon && <Glyph name={h.icon} size={15} className="text-hue" />}<span className="truncate font-medium">{h.title}</span></div>
            <div className="flex items-center justify-between gap-2 text-sm text-ink-3 tabular-nums"><span className="truncate">{g.week(count, target)}</span><Weeks history={history} className="@[600px]:hidden" size={12} /></div>
          </div>
        </div>
        <div className={cx(days, 'pl-9 max-[600px]:mt-1 @[600px]:pl-0')} role="group" aria-label={g.thisWeek}>
          {week.map((d) => {
            const key = isoDay(d)
            const on = h.days?.[key] === 'done'
            const future = key > now
            const isNow = key === now
            const expected = h.weekdays.includes(d.getDay() || 7)
            return (
              <button
                key={key} type="button" role="checkbox" aria-checked={on} aria-label={g.day(h.title, f.full(d))} disabled={future} onClick={(e) => { e.stopPropagation(); toggle(key, !on) }}
                className="group/day grid h-10 place-items-center rounded-full outline-offset-[-2px] @[600px]:h-8"
              >
                <span
                  className={cx(
                    'grid size-8 place-items-center rounded-full text-xs transition-[background-color,box-shadow,transform] duration-150 @[600px]:size-4.5 @[600px]:text-[0px]',
                    on ? 'bg-hue-ink font-medium text-canvas group-active/day:scale-90 @[600px]:bg-hue'  // on a phone the circle carries a letter that has to be read
                      : isNow ? 'text-ink-2 shadow-[inset_0_0_0_1.5px_var(--hue)] group-hover/day:bg-hue-soft'
                      : future ? cx('text-ink-4', expected && 'shadow-[inset_0_0_0_1px_var(--line)]')
                      : cx('text-ink-3 group-hover/day:shadow-[inset_0_0_0_1.5px_var(--hue-line)]', expected && 'shadow-[inset_0_0_0_1px_var(--line-strong)]'),
                  )}
                >
                  <span className="@[600px]:hidden">{f.weekdayShort(d).slice(0, 2)}</span>
                  {!on && !isNow && !expected && <span className={cx('hidden size-1.25 rounded-full @[600px]:block', future ? 'bg-line' : 'bg-line-strong group-hover/day:opacity-0')} />}
                </span>
              </button>
            )
          })}
        </div>
        <Weeks history={history} className="hidden @[600px]:flex" size={14} />
        <Menu items={menu}>
          <IconButton icon={DotsThree} size="sm" weight="bold" label={t.common.more} onClick={(e) => e.stopPropagation()} className="absolute! -right-6.5 top-3.5 opacity-0 focus-visible:opacity-100 aria-expanded:opacity-100 group-hover/row:opacity-100 max-md:hidden" />
        </Menu>
      </div>
    </ContextMenu>
  )
}

/** Eight weeks as eight small orbits. A quiet week is an empty orbit, nothing more. */
function Weeks({ history, className, size }: { history: { from: Date; data?: { done: number; target: number } }[]; className?: string; size: number }) {
  const t = useT()
  const f = useFormat()
  const say = (x: (typeof history)[number]) => (x.data?.done ? t.goals.weekOf(f.span(x.from, addDays(x.from, 6)), x.data.done, x.data.target) : t.goals.quiet(f.span(x.from, addDays(x.from, 6))))
  return (
    <div className={cx(weeks, className)} role="img" aria-label={history.filter((x) => x.data).map(say).join('; ')}>
      {history.map((x, i) => {
        const now = i === history.length - 1
        return (
          <Tooltip key={+x.from} side="top" label={x.data && say(x)}>
            <span className="grid place-items-center" style={{ width: size + 7, height: size + 8 }}>{x.data && <OrbitRing size={now && size > 12 ? 16 : size} stroke={size > 12 ? 2 : 1.75} value={Math.min(1, x.data.done / x.data.target)} />}</span>
          </Tooltip>
        )
      })}
    </div>
  )
}
