import {
  ArrowCounterClockwise, ArrowDown, ArrowUp, CaretRight, Check, DotsThree, Minus, MinusCircle, Pause, Plus, Trash,
} from '@phosphor-icons/react'
import { differenceInCalendarDays } from 'date-fns'
import { AnimatePresence } from 'motion/react'
import * as motion from 'motion/react-m'
import { type ReactNode, useEffect, useRef, useState } from 'react'
import { type GoalPatch, goalProgress, useDeleteGoal, useUpdateGoal } from '@/api/rhythm'
import type { Goal } from '@/api/types'
import { useAreas } from '@/app/session'
import { useT } from '@/i18n'
import { useAutosave } from '@/lib/autosave'
import { cx } from '@/lib/cx'
import { toDate, useFormat } from '@/lib/format'
import { row } from '@/lib/motion'
import { useToday } from '@/lib/now'
import { Button, ContextMenu, DatePicker, IconButton, InlineEdit, Menu, type MenuEntry, OrbitRing, PropertyButton, TaskCheck, TextArea, toast } from '@/ui'
import { QuietInput } from '../tasks/TaskPanel'
import { focusRow } from '../tasks/TaskRow'
import { GoalLinks } from './GoalLinks'
import { NumberInput, parseNumber } from './NumberInput'

const RING = 26

/** One press moves by something noticeable: 1 book, 0,5 km, 1 000 ₸ of a million. */
function stepOf(g: Goal) {
  const whole = [g.start_value, g.current_value, g.target_value ?? 0].every(Number.isInteger)
  const span = Math.abs((g.target_value ?? 0) - g.start_value)
  return Math.max(whole ? 1 : 0.5, span ? 10 ** (Math.floor(Math.log10(span)) - 2) : 1)
}

export function useGoalStatus() {
  const t = useT()
  const update = useUpdateGoal()
  return (goal: Goal, status: Goal['status']) => {
    update.mutate({ id: goal.id, status })
    toast.undo(t.goals.changed[status], () => update.mutate({ id: goal.id, status: goal.status }), goal.title)
  }
}

export function GoalRow({ goal, open, onOpen, onShift }: { goal: Goal; open: boolean; onOpen: (open: boolean) => void; onShift?: (delta: number) => void }) {
  const t = useT()
  const f = useFormat()
  const g = t.goals
  const today = useToday()
  const area = useAreas().find((a) => a.id === goal.area_id)
  const update = useUpdateGoal()
  const remove = useDeleteGoal()
  const setStatus = useGoalStatus()
  const [reached, setReached] = useState(false)
  const head = useRef<HTMLDivElement>(null)
  const active = goal.status === 'active'
  const progress = goalProgress(goal)
  const patch = (p: GoalPatch) => update.mutate({ id: goal.id, ...p })
  const numeric = goal.metric === 'number' && goal.target_value !== null
  const step = stepOf(goal)
  const nudge = (delta: number) => patch({ current_value: Math.round((goal.current_value + delta) * 100) / 100 })
  const past = goal.target_date !== null && differenceInCalendarDays(toDate(goal.target_date), today) < 0
  const value = numeric ? g.value(f.number(goal.current_value, 2), f.number(goal.target_value!, 2), goal.unit) : progress !== null ? f.percent(progress * 100) : ''
  const why = goal.why.split('\n').find((x) => x.trim())
  // The ring closes before the row leaves, so that reaching a goal is a moment and not a disappearance.
  const finish = () => { setReached(true); setTimeout(() => setStatus(goal, 'done'), 950) }

  // Focus may be anywhere, even on a control that has just disappeared, so the window listens.
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape' || e.defaultPrevented || new URLSearchParams(location.search).has('task')) return
      if (document.querySelector('[role=dialog][data-state=open],[role=menu][data-state=open],[role=listbox]')) return
      onOpen(false)
      head.current?.focus()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  const menu: MenuEntry[] = [
    ...(active
      ? [{ icon: Check, label: g.finish, onSelect: finish }, { icon: Pause, label: g.pause, onSelect: () => setStatus(goal, 'paused') }, { icon: MinusCircle, label: g.letGo, onSelect: () => setStatus(goal, 'dropped') }]
      : [{ icon: ArrowCounterClockwise, label: g.resume, onSelect: () => setStatus(goal, 'active') }]),
    { type: 'separator' },
    onShift && { icon: ArrowUp, label: g.up, shortcut: 'alt+↑', onSelect: () => onShift(-1) },
    onShift && { icon: ArrowDown, label: g.down, shortcut: 'alt+↓', onSelect: () => onShift(1) },
    onShift && { type: 'separator' },
    { icon: Trash, label: t.common.delete, danger: true, onSelect: () => remove.mutate(goal) },
  ]

  return (
    <div>
      <ContextMenu items={menu}>
        <div
          ref={head} data-row data-hue={area?.color} tabIndex={0} aria-current={open || undefined} aria-label={goal.title} onClick={() => onOpen(!open)}
          onKeyDown={(e) => {
            if (e.target !== e.currentTarget) return
            if (e.altKey && (e.code === 'ArrowUp' || e.code === 'ArrowDown') && onShift) { e.preventDefault(); onShift(e.code === 'ArrowUp' ? -1 : 1) }
            else if (e.code === 'ArrowDown' || e.code === 'ArrowUp') { e.preventDefault(); focusRow(e.currentTarget, e.code === 'ArrowDown' ? 1 : -1) }
            else if (e.code === 'Enter' || e.code === 'Space') { e.preventDefault(); onOpen(!open) }
            else if (numeric && active && (e.key === '+' || e.key === '=' || e.key === '-')) { e.preventDefault(); nudge(e.key === '-' ? -step : step) }
            else if (e.code === 'Backspace' || e.code === 'Delete') { e.preventDefault(); remove.mutate(goal) }
          }}
          className={cx('group/row relative -mx-2 flex min-h-13 items-start gap-3.5 rounded-lg px-2 py-2 outline-offset-[-2px] transition-colors', !open && 'hover:bg-hover')}
        >
          <span className="pt-1.25">
            {reached || goal.status === 'done' ? <Reached animate={reached} /> : goal.status === 'dropped' ? <span className="grid size-6.5 place-items-center"><TaskCheck dropped done={false} disabled size={22} label={g.status.dropped} /></span>
              : <OrbitRing size={RING} stroke={2.5} value={progress} title={progress === null ? g.notMeasured : f.percent(progress * 100)} className={cx(goal.status === 'paused' && 'opacity-50')} />}
          </span>
          {/* The same two lines are read when closed and edited when open, so nothing moves between the states. */}
          <div className={cx('min-w-0 flex-1 transition-[padding] duration-180', open || why ? '-mt-px' : goal.target_date ? '-mt-px md:mt-0 md:pt-2' : 'pt-2')} onClick={(e) => open && e.stopPropagation()} data-nodrag={open || undefined}>
            {open ? <InlineEdit value={goal.title} label={t.common.title} onSave={(title) => patch({ title })} className="font-medium" />
              : <div className={cx('truncate font-medium max-md:line-clamp-2 max-md:whitespace-normal', !active && 'font-normal text-ink-2')}>{goal.title}</div>}
            {open ? <Why goal={goal} onSave={(v) => patch({ why: v })} /> : (
              <div className="truncate text-sm text-ink-3">{goal.target_date && active && <span className="md:hidden">{(past ? g.untilPast : g.until)(f.dayShort(goal.target_date))}{why && ' · '}</span>}{why}</div>
            )}
          </div>
          <div className="flex h-9 shrink-0 items-center gap-3.5 text-sm tabular-nums">
            {!active ? <span className="text-ink-3">{g.status[goal.status]}</span> : (
              <>
                <span className="w-20 text-right text-ink-3 max-md:hidden">{!open && goal.target_date && f.dayShort(goal.target_date)}</span>
                <span className={cx('flex items-center justify-end gap-1 md:min-w-34', open && 'max-md:hidden')}>
                  {numeric && !open && (
                    <span className="flex opacity-0 transition-opacity focus-within:opacity-100 group-hover/row:opacity-100 touch:opacity-100" onClick={(e) => e.stopPropagation()}>
                      <IconButton icon={Minus} size="sm" label={g.less} onClick={() => nudge(-step)} className="max-md:hidden" />
                      <IconButton icon={Plus} size="sm" label={g.more} onClick={() => nudge(step)} />
                    </span>
                  )}
                  <span className="text-right text-ink-2 max-md:hidden" aria-live="polite">{value}</span>
                  <span className="text-ink-2 md:hidden">{numeric ? `${f.number(goal.current_value, 2)} / ${f.number(goal.target_value!, 2)}` : value}</span>
                </span>
              </>
            )}
            <CaretRight size={11} weight="bold" className={cx('shrink-0 text-ink-4 transition-transform', open && 'rotate-90')} />
          </div>
          <Menu items={menu}>
            <IconButton icon={DotsThree} size="sm" weight="bold" label={t.common.more} onClick={(e) => e.stopPropagation()} className="absolute! -right-6.5 top-3.5 opacity-0 focus-visible:opacity-100 aria-expanded:opacity-100 group-hover/row:opacity-100 max-md:hidden" />
          </Menu>
        </div>
      </ContextMenu>
      <AnimatePresence initial={false}>
        {open && (
          <motion.div {...row} className="overflow-y-clip" data-nodrag>
            <Details goal={goal} patch={patch} nudge={(x) => nudge(x * step)} actions={
              active ? (
                <>
                  <Button size="sm" variant="ghost" icon={Check} onClick={finish}>{g.finish}</Button>
                  <Button size="sm" variant="ghost" icon={Pause} onClick={() => setStatus(goal, 'paused')}>{g.pause}</Button>
                  <Button size="sm" variant="ghost" icon={MinusCircle} onClick={() => setStatus(goal, 'dropped')}>{g.letGo}</Button>
                </>
              ) : <Button size="sm" variant="ghost" icon={ArrowCounterClockwise} onClick={() => setStatus(goal, 'active')}>{g.resume}</Button>
            } onDelete={() => remove.mutate(goal)} />
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}

function Why({ goal, onSave }: { goal: Goal; onSave: (v: string) => void }) {
  const t = useT()
  const why = useAutosave(goal.why, onSave)
  return <TextArea plain value={why.draft} onChange={(e) => why.set(e.target.value)} onBlur={why.flush} placeholder={t.goals.whyHint} aria-label={t.goals.whyHint} maxRows={12} className="text-sm text-ink-3 focus:text-ink-2 max-md:leading-5.5" />
}

/** As wide as its text, so that numbers read as a sentence. */
const fit = 'field-sizing-content w-auto! min-w-8 max-w-40 px-1.5! text-sm! text-ink'

function Details({ goal, patch, nudge, actions, onDelete }: { goal: Goal; patch: (p: GoalPatch) => void; nudge: (times: number) => void; actions: ReactNode; onDelete: () => void }) {
  const t = useT()
  const f = useFormat()
  const g = t.goals
  const areas = useAreas()
  const area = areas.find((a) => a.id === goal.area_id)
  const box = useRef<HTMLDivElement>(null)
  const guess = goal.metric === 'linked' && !goal.links?.length ? numberIn(goal.title) : null
  useEffect(() => { box.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' }) }, [])
  const number = (key: 'start_value' | 'current_value' | 'target_value', label: string) => (
    <NumberInput value={goal[key]} label={label} onSave={(n) => n !== null && patch({ [key]: n })} className="text-sm! text-ink" />
  )
  return (
    <div ref={box} className="scroll-mb-6 pb-5 pl-10 pt-1">
      <div className="flex flex-wrap items-center gap-x-3 text-sm">
        <Menu align="start" items={[{ type: 'check', label: g.noArea, checked: !area, onSelect: () => patch({ area_id: null }) }, { type: 'separator' }, ...areas.map((a): MenuEntry => ({ type: 'check', label: a.name, hue: a.color, checked: a.id === goal.area_id, onSelect: () => patch({ area_id: a.id }) }))]}>
          <PropertyButton empty={!area}>{area && <span data-hue={area.color} className="size-2 shrink-0 rounded-full bg-hue" />}<span className="truncate">{area?.name ?? g.noArea}</span></PropertyButton>
        </Menu>
        <DatePicker value={goal.target_date} onChange={(d) => patch({ target_date: d })}>
          <PropertyButton empty={!goal.target_date}>{goal.target_date ? g.until(f.day(goal.target_date)) : g.noDate}</PropertyButton>
        </DatePicker>
        <Menu align="start" items={(['linked', 'number'] as const).map((m): MenuEntry => ({ type: 'check', label: m === 'linked' ? g.byLinks : g.byNumber, checked: goal.metric === m, onSelect: () => patch({ metric: m, ...(m === 'number' && goal.target_value === null ? { target_value: numberIn(goal.title)?.target ?? 10 } : {}) }) }))}>
          <PropertyButton aria-label={g.measure}>{goal.metric === 'linked' ? g.byLinks : g.byNumber}</PropertyButton>
        </Menu>
        {guess && <button type="button" onClick={() => patch({ metric: 'number', target_value: guess.target, unit: guess.unit })} className="proposal h-7 rounded-md px-2 text-sm text-ink-2 hover:bg-hover hover:text-ink touch:h-9">{g.countAs(f.number(guess.target, 2), guess.unit)}</button>}
      </div>
      {goal.metric === 'number' && (
        <div className="mt-1 flex flex-wrap items-center text-sm text-ink-3">
          <span className="mr-1">{g.now}</span>
          <IconButton icon={Minus} size="sm" label={g.less} onClick={() => nudge(-1)} />
          {number('current_value', g.now)}
          <IconButton icon={Plus} size="sm" label={g.more} onClick={() => nudge(1)} />
          <span className="ml-1.5 mr-0.5">{t.tasks.scoreOf}</span>
          {number('target_value', g.target)}
          <QuietInput value={goal.unit} label={g.unit} placeholder={g.unitHint} onSave={(unit) => patch({ unit: unit.slice(0, 30) })} className={cx(fit, '-ml-1')} />
          <span className="flex items-center"><span className="ml-2">{g.from}</span>{number('start_value', g.from)}</span>
        </div>
      )}
      <GoalLinks goal={goal} />
      <div className="-ml-2.5 mt-3 flex flex-wrap items-center gap-1">
        {actions}
        <Button size="sm" variant="ghost" icon={Trash} onClick={onDelete} className="md:hidden">{t.common.delete}</Button>
      </div>
    </div>
  )
}

/** «Прочитать 12 книг» already says how to measure it. */
function numberIn(title: string): { target: number; unit: string } | null {
  const m = title.match(/(?<![\p{L}\d])(\d[\d\s\u00a0]*(?:[.,]\d+)?)\s*(%|\p{L}+)?/u)
  const target = m && parseNumber(m[1]!)
  if (!target || (Number.isInteger(target) && target > 1990 && target < 2100)) return null
  return { target, unit: m[2] && !/^(за|в|до|к|на|и|из|for|in|by|to|and|of|per)$/i.test(m[2]) ? m[2] : '' }
}

/** The same lap and glow as a finished task, a size larger. */
function Reached({ animate }: { animate: boolean }) {
  return (
    <svg width={RING} height={RING} viewBox="0 0 20 20" fill="none" aria-hidden className="overflow-visible">
      <circle cx="10" cy="10" r="8.1" strokeWidth="1.7" className="stroke-sun" />
      {animate && <g className="check-orbit"><circle cx="10" cy="1.9" r="2.1" className="fill-sun" /></g>}
      <circle cx="10" cy="10" r="8.7" className={cx('fill-sun', animate && 'check-fill')} />
      <path d="m6.3 10.3 2.5 2.4 4.9-5.2" stroke="#2b1c00" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" className={cx(animate && 'check-mark')} />
    </svg>
  )
}
