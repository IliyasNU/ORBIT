import { CalendarCheck, CaretLeft, CaretRight, ClockCounterClockwise, DotsThree, ListPlus, MagicWand, Plus, X } from '@phosphor-icons/react'
import { useQuery } from '@tanstack/react-query'
import { addDays, addMonths, addWeeks, isSameDay, startOfMonth } from 'date-fns'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router'
import { data, http } from '@/api/client'
import { undoProposal, useBlocks, useCreateBlock, useDraft, useEditDraft, useEvents, useMoveBlock, usePlanStatus, usePropose, useSaveEvent } from '@/api/planner'
import { useOpenTasks } from '@/api/tasks'
import type { EventItem, Task } from '@/api/types'
import { BarTitle, Page } from '@/app/Page'
import { useContextOf, usePrefs } from '@/app/session'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { isoDay, isoMoment, startOfWeek, toDate, useFormat } from '@/lib/format'
import { useHotkeys } from '@/lib/hotkeys'
import { useToday } from '@/lib/now'
import { useMediaQuery } from '@/lib/media'
import { useWidth } from '@/lib/size'
import { Button, IconButton, Menu, Popover, Segmented, toast, useCompact } from '@/ui'
import { useOpenTask } from '../tasks/TaskRow'
import { EventDialog } from './EventDialog'
import { ItemCard } from './ItemCard'
import { ItemMenu } from './ItemMenu'
import { buildItems, eventItem, eventKey, type Item } from './model'
import { MonthView } from './MonthView'
import { ProposalPanel } from './ProposalPanel'
import { type Scope, ScopeDialog } from './Scope'
import { TermView } from './TermView'
import { type GridHandle, type Slot, TimeGrid } from './TimeGrid'
import { useWaiting, Waiting } from './Waiting'

type View = 'day' | 'week' | 'month' | 'term'

export default function Plan() {
  const t = useT()
  const f = useFormat()
  const compact = useCompact()
  // A small tablet has no room for a sidebar, but it has for a week.
  const weekly = useMediaQuery('(min-width: 700px)')
  const [box, width] = useWidth()
  const prefs = usePrefs()
  const today = useToday()
  const [params, setParams] = useSearchParams()
  const { open: openTask, show } = useOpenTask()
  const contextOf = useContextOf()
  const raw = params.get('view') as View | null
  const view: View = compact && (!raw || (raw === 'week' && !weekly)) ? 'day' : (raw ?? 'week')
  const date = useMemo(() => (params.get('date') ? toDate(params.get('date')!) : today), [params, today])
  const go = useCallback((patch: { view?: View; date?: Date; event?: string }) => {
    setParams((p) => {
      const next = new URLSearchParams(p)
      if (patch.view) next.set('view', patch.view)
      if (patch.date) next.set('date', isoDay(patch.date))
      if (patch.event) next.set('event', patch.event)
      else next.delete('event')
      return next
    }, { replace: true })
  }, [setParams])

  const first = view === 'day' ? date : view === 'month' ? startOfWeek(startOfMonth(date), prefs.week_start) : startOfWeek(date, prefs.week_start)
  const days = view === 'day' ? 1 : view === 'month' ? 42 : 7
  // A day is read together with its week, so stepping through the days never waits.
  const from = view === 'day' ? startOfWeek(date, prefs.week_start) : first
  const range = [isoMoment(from), isoMoment(addDays(from, Math.max(7, days)))] as const
  const { data: events = [] } = useEvents(...range)
  const { data: blocks = [] } = useBlocks(...range)
  const { data: tasks = [] } = useOpenTasks()
  const { data: draft } = useDraft()
  const { data: status } = usePlanStatus()
  const waiting = useWaiting()

  const propose = usePropose()
  const moveBlock = useMoveBlock()
  const createBlock = useCreateBlock()
  const editDraft = useEditDraft()
  const saveEvent = useSaveEvent()

  const [picked, setPicked] = useState<{ item: Item; el: HTMLElement } | null>(null)
  const [dialog, setDialog] = useState<{ event?: EventItem; slot?: Slot } | null>(null)
  const [pending, setPending] = useState<{ item: Item; slot: Slot } | null>(null)
  const [side, setSide] = useState(false)
  const grid = useRef<GridHandle>(null)

  const hueOf = useCallback((x: { course_id?: string | null; project_id?: string | null; color?: string | null }, fallback: string) => contextOf(x)?.hue ?? x.color ?? fallback, [contextOf])
  const items = useMemo(() => buildItems(events, blocks, draft, hueOf, contextOf), [events, blocks, draft, hueOf, contextOf])
  const withMenu = useMemo(() => [...items, ...events.filter((e) => e.all_day).map((e) => eventItem(e, hueOf))], [items, events, hueOf])
  const loads = useMemo(() => new Map((draft?.days ?? []).map((d) => [d.day, { focus: d.focus, capacity: d.capacity }])), [draft])
  const dayLoads = useMemo(() => {
    if (draft) return loads
    const out = new Map<string, { focus: number; capacity: number }>()
    for (const i of items) {
      if (i.type !== 'block' || !i.block?.task_id) continue
      const key = isoDay(i.start)
      const row = out.get(key) ?? { focus: 0, capacity: prefs.planning.max_focus_min }
      row.focus += (+i.end - +i.start) / 60000
      out.set(key, row)
    }
    return out
  }, [draft, loads, items, prefs.planning.max_focus_min])

  // A link such as /plan?date=…&event=… opens the event right away.
  const wanted = params.get('event')
  useEffect(() => {
    if (!wanted) return
    // A class on two days a week is the same event twice, and the link means the one of its date.
    const mine = items.filter((i) => i.event?.id === wanted)
    const item = mine.find((i) => isSameDay(i.start, date)) ?? mine[0]
    const el = item && document.querySelector<HTMLElement>(`[data-item="${CSS.escape(item.key)}"]`)
    if (item && el) { el.scrollIntoView({ block: 'center' }); setPicked({ item, el }) }
  }, [wanted, items])

  const wantedProposal = params.get('proposal')
  const closeApplied = () => setParams((p) => { const n = new URLSearchParams(p); n.delete('proposal'); return n }, { replace: true })

  const step = (n: number) => go({ date: view === 'day' ? addDays(date, n) : view === 'month' ? addMonths(date, n) : addWeeks(date, n) })
  const build = (rebuild = false) => propose.mutate({ trigger: 'manual', rebuild })
  useHotkeys({
    arrowleft: () => step(-1), arrowright: () => step(1), t: () => go({ date: today }), d: () => go({ view: 'day' }), w: () => go({ view: 'week' }), m: () => go({ view: 'month' }), s: () => go({ view: 'term' }),
    n: () => setDialog({}), b: () => build(),
  })

  const onMove = (item: Item, slot: Slot) => {
    const body = { start_at: isoMoment(slot.start), end_at: isoMoment(slot.end) }
    if (item.block) moveBlock.mutate({ id: item.block.id, ...body })
    else if (item.draft && draft) editDraft.mutate({ id: draft.id, key: item.draft.key, ...body })
    else if (item.event?.recurring) setPending({ item, slot })
    else if (item.event) moveEvent(item.event, slot, 'all')
  }
  const moveEvent = ({ id, occurrence, recurring, start_at, end_at }: EventItem, slot: Slot, scope: Scope) => {
    // Moving back is a change of the same kind. Only for a day that had a time of its own it would be the wrong time for the others.
    const simple = !recurring || scope === 'this' || +new Date(start_at) === +new Date(occurrence)
    const onSuccess = (out: { id: string; occurrence?: string }) => {
      const back = () => saveEvent.mutate({ id: out.id, scope: scope === 'this' ? 'this' : 'all', occurrence: out.occurrence, start_at, end_at })
      if (simple) toast.undo(t.plan.event.movedTo(f.relativeDay(slot.start), f.range(slot.start, slot.end)), back, undefined, 'moved')
    }
    saveEvent.mutate({ id, scope, occurrence, start_at: isoMoment(slot.start), end_at: isoMoment(slot.end) }, { onSuccess })
  }
  const dropTask = (task: Task, slot: Slot) => createBlock.mutate({ task_id: task.id, title: '', start_at: isoMoment(slot.start), end_at: isoMoment(slot.end) })

  const wake = Number(prefs.planning.wake.slice(0, 2)) * 60
  const title = view === 'day' ? (compact ? f.dayShort(date) : f.full(date)) : view === 'term' ? t.plan.views.term : (compact ? f.monthOnly : f.month)(view === 'week' ? addDays(first, 3) : date)
  const actionLabel = status?.has_plan ? t.plan.repair : t.plan.build
  const views = (['day', 'week', 'month', 'term'] as View[]).filter((v) => v !== 'week' || !compact || weekly)
  // With a task opened beside it, or in a small window, the bar keeps the month and moves the rest into its menu.
  const tight = !compact && width > 0 && width < 880
  const small = compact || tight
  // The strip of days leads to other days on a phone; weeks and months get a line of their own for that.
  const paged = compact && (view === 'week' || view === 'month')

  return (
    <>
      <Page
        flush name={t.plan.title} title={!paged && <BarTitle>{title}</BarTitle>}
        actions={
          <>
            {!compact && view !== 'term' && <Pager t={t} short={tight} onStep={step} onToday={() => go({ date: today })} />}
            <Segmented size="sm" className={compact ? '-mx-1' : 'mx-1'} label={t.plan.title} value={view} onChange={(v) => go({ view: v })} options={views.map((v) => ({ value: v, label: t.plan.views[v] }))} />
            {!small && !draft && view !== 'term' && view !== 'month' && <IconButton icon={ListPlus} label={t.plan.unplannedTitle} active={side} onClick={() => setSide(!side)} />}
            {!small && <IconButton icon={Plus} label={t.plan.newEvent} shortcut="N" onClick={() => setDialog({})} />}
            {tight && !draft && <IconButton icon={MagicWand} label={actionLabel} active={!!status && status.suggestion !== 'none'} onClick={() => build()} />}
            {!draft && !small && <Button size="sm" variant={status && status.suggestion !== 'none' ? 'primary' : 'secondary'} busy={propose.isPending} onClick={() => build()} className={cx('ml-1 transition-opacity', !status && 'opacity-0')}>{actionLabel}</Button>}
            <Menu items={[
              compact && { icon: MagicWand, label: actionLabel, onSelect: () => build() },
              (tight || paged) && view !== 'term' && { icon: CalendarCheck, label: t.dates.today, onSelect: () => go({ date: today }) },
              small && { icon: Plus, label: t.plan.newEvent, onSelect: () => setDialog({}) },
              { icon: ClockCounterClockwise, label: t.plan.rebuild, onSelect: () => build(true) },
            ]}
            ><IconButton icon={DotsThree} weight="bold" label={t.common.more} /></Menu>
          </>
        }
      >
        {wantedProposal && !draft && <Applied id={wantedProposal} onClose={closeApplied} />}
        {paged && <div className="flex h-10 shrink-0 items-center justify-between pl-4 pr-2"><BarTitle>{f.month(date)}</BarTitle><Pager t={t} short onStep={step} onToday={() => go({ date: today })} /></div>}
        {compact && view === 'day' && <DayStrip date={date} onPick={(d) => go({ date: d })} />}
        <ItemMenu
          items={withMenu} proposalId={draft?.id} hold={view === 'month'}
          onOpen={(item) => { const el = document.querySelector<HTMLElement>(`[data-item="${CSS.escape(item.key)}"]`); if (el) setPicked({ item, el }) }}
          ground={(x, y) => [{ icon: Plus, label: t.plan.newEvent, onSelect: () => { if (grid.current) setDialog({ slot: grid.current.slotAt(x, y) }) } }]}
        >
        <div ref={box} className="flex min-h-0 flex-1">
          {view === 'term' ? <TermView onWeek={(d) => go({ view: compact ? 'day' : 'week', date: d })} /> : view === 'month' ? (
            <MonthView first={first} month={date} events={events} tasks={tasks} onDay={(d, event) => go({ view: 'day', date: d, event })} onTask={show} />
          ) : (
            <TimeGrid
              ref={grid} first={first} days={days} items={items} loads={dayLoads} scrollTo={Math.max(0, wake - 30)} selected={picked?.item.key} ghost={dialog?.slot ?? null}
              onPick={(item, el) => setPicked({ item, el })} onMove={onMove} onCreate={(slot) => setDialog({ slot })} onDropTask={dropTask}
              allDay={(day) => <AllDay day={day} events={events} tasks={tasks} onTask={show} />}
            />
          )}
          {side && !draft && !small && (view === 'week' || view === 'day') && <Waiting tasks={waiting} onClose={() => setSide(false)} onDrag={(task, hue, e) => grid.current?.startTaskDrag(task, hue, e)} />}
        </div>
        </ItemMenu>
      </Page>
      {draft && !openTask && view !== 'term' && <ProposalPanel proposal={draft} />}
      <Popover
        key={picked?.item.key} open={!!picked} onOpenChange={(o) => !o && setPicked(null)} side={beside(picked?.el) ? 'right' : 'bottom'} align="start" className="p-0"
        anchor={<span className="fixed" style={anchor(picked?.el)} />}
      >
        {picked && (
          <ItemCard
            item={items.find((i) => i.key === picked.item.key) ?? picked.item} proposalId={draft?.id} onClose={() => setPicked(null)} onOpenTask={show}
            onEdit={() => { setDialog({ event: picked.item.event }); setPicked(null) }}
          />
        )}
      </Popover>
      {dialog && <EventDialog event={dialog.event} slot={dialog.slot ?? { start: roundHour(date), end: new Date(+roundHour(date) + 3_600_000) }} onClose={() => setDialog(null)} />}
      {pending && (
        <ScopeDialog
          question={t.plan.event.scopeEdit} onClose={() => setPending(null)}
          onPick={(scope: Scope) => { moveEvent(pending.item.event!, pending.slot, scope); setPending(null) }}
        />
      )}
    </>
  )
}

const CARD = 320
/** In a narrow column the card stands next to what was picked. Where a block takes the whole width, on a phone or in the view of one day, there is no "next to". */
const beside = (el?: HTMLElement) => {
  const r = el?.getBoundingClientRect()
  return !r || window.innerWidth - r.right > CARD || r.left > CARD
}
const anchor = (el?: HTMLElement) => {
  const r = el?.getBoundingClientRect()
  // Below a block of several hours the card could end up outside of the screen, so it opens right under its first lines.
  return r ? { left: r.left, top: r.top, width: r.width, height: beside(el) ? r.height : Math.min(r.height, 52), pointerEvents: 'none' as const } : { display: 'none' }
}
function roundHour(day: Date) {
  const now = new Date()
  const d = new Date(day)
  d.setHours(isSameDay(day, now) ? Math.min(22, now.getHours() + 1) : 10, 0, 0, 0)
  return d
}

/** Where the notification about an automatic change leads: what happened, and the way back. */
function Applied({ id, onClose }: { id: string; onClose: () => void }) {
  const t = useT()
  const p = t.plan.proposal
  const { data: proposal } = useQuery({ queryKey: ['proposal', id], retry: false, queryFn: () => data(http.GET('/api/plan/proposals/{proposal_id}', { params: { path: { proposal_id: id } } })) })
  if (proposal?.status !== 'applied') return null
  const s = proposal.summary
  return (
    <div className="mx-4 mb-2 flex items-center gap-3 rounded-lg bg-sunken py-2 pl-4 pr-2 md:mx-5">
      <p className="min-w-0 flex-1"><span className="font-medium">{p.auto}</span> <span className="text-ink-2">{p.autoText(s.new, s.moved, s.removed?.length ?? 0)}</span></p>
      <Button size="sm" onClick={() => void undoProposal(id).then(onClose)}>{t.common.undo}</Button>
      <IconButton icon={X} size="sm" label={t.common.close} onClick={onClose} />
    </div>
  )
}

function Pager({ t, short, onStep, onToday }: { t: ReturnType<typeof useT>; short: boolean; onStep: (n: number) => void; onToday: () => void }) {
  return (
    <div className="flex items-center">
      <IconButton icon={CaretLeft} label={t.plan.prev} shortcut="←" onClick={() => onStep(-1)} />
      {!short && <Button size="sm" variant="ghost" onClick={onToday}>{t.dates.today}</Button>}
      <IconButton icon={CaretRight} label={t.plan.next} shortcut="→" onClick={() => onStep(1)} />
    </div>
  )
}

/** Two weeks of days to swipe through on a phone. */
function DayStrip({ date, onPick }: { date: Date; onPick: (d: Date) => void }) {
  const f = useFormat()
  const today = useToday()
  const first = usePrefs().week_start
  const start = startOfWeek(date, first)
  const strip = useRef<HTMLDivElement>(null)
  const week = isoDay(start)
  // biome-ignore lint: jump to the middle week whenever it changes
  useEffect(() => { const el = strip.current; if (el) el.scrollLeft = el.clientWidth }, [week])
  return (
    <div
      ref={strip} className="no-scrollbar flex shrink-0 snap-x snap-mandatory overflow-x-auto border-b border-line pb-2"
      onScrollEnd={(e) => { const i = Math.round(e.currentTarget.scrollLeft / e.currentTarget.clientWidth) - 1; if (i) onPick(addDays(date, i * 7)) }}
    >
      {[-7, 0, 7].map((offset) => (
        <div key={offset} className="grid w-full shrink-0 snap-center grid-cols-7 px-2">
          {Array.from({ length: 7 }, (_, i) => {
            const d = addDays(start, offset + i)
            const on = isSameDay(d, date)
            return (
              <button key={+d} type="button" onClick={() => onPick(d)} aria-label={f.full(d)} aria-pressed={on} className="flex flex-col items-center gap-1 py-1">
                <span className="text-xs text-ink-3">{f.weekdayShort(d)}</span>
                <span className={cx('grid size-9 place-items-center rounded-full text-[16px] tabular-nums', on ? 'bg-ink font-medium text-inverse' : isSameDay(d, today) && 'font-semibold text-sun-ink')}>{d.getDate()}</span>
              </button>
            )
          })}
        </div>
      ))}
    </div>
  )
}

function AllDay({ day, events, tasks, onTask }: { day: string; events: EventItem[]; tasks: Task[]; onTask: (id: string) => void }) {
  const contextOf = useContextOf()
  const t = useT()
  const [open, setOpen] = useState(false)
  const due = tasks.filter((x) => x.due_date === day && !events.some((e) => e.task_id === x.id))
  const all = events.filter((e) => e.all_day && isoDay(new Date(e.start_at)) <= day && isoDay(new Date(+new Date(e.end_at) - 1)) >= day)
  const rows = open ? due : due.slice(0, due.length > 3 ? 2 : 3)
  return (
    <>
      {all.map((e) => <div key={e.id + e.occurrence} data-item={eventKey(e)} data-hue={contextOf(e)?.hue ?? e.color ?? 'slate'} title={e.title} className="truncate rounded-sm bg-hue-soft px-1.5 py-0.5 text-xs text-hue-ink">{e.title}</div>)}
      {rows.map((x) => (
        <button key={x.id} type="button" data-task={x.id} data-hue={contextOf(x)?.hue ?? 'slate'} onClick={() => onTask(x.id)} title={`${t.tasks.due}: ${x.title}`} className="flex h-5 w-full min-w-0 items-center gap-1.5 rounded-sm px-1.5 text-left text-xs text-ink-2 hover:bg-hover hover:text-ink">
          <span className="size-1.75 shrink-0 rounded-full border-[1.5px] border-hue" /><span className="truncate">{x.title}</span>{x.due_time && <span className="ml-auto shrink-0 text-ink-3 tabular-nums">{x.due_time.slice(0, 5)}</span>}
        </button>
      ))}
      {!open && due.length > 3 && <button type="button" onClick={() => setOpen(true)} className="h-5 px-1.5 text-left text-xs text-ink-3 hover:text-ink">+{due.length - 2}</button>}
    </>
  )
}
