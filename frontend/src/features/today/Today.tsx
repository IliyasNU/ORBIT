import { CalendarPlus, CaretRight, X } from '@phosphor-icons/react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { addDays } from 'date-fns'
import { type ReactNode, useMemo, useState } from 'react'
import { Navigate, useNavigate } from 'react-router'
import { data, http } from '@/api/client'
import { keys } from '@/api/keys'
import { usePropose, useTodayView } from '@/api/planner'
import { useBulkUpdate, useDropTask, useToggleTask, useUpdateTask } from '@/api/tasks'
import type { HabitToday, Task, Today as TodayData } from '@/api/types'
import { Page, PageTitle, Section } from '@/app/Page'
import { refresh } from '@/app/query'
import { savePrefs, useContextOf, useMe, usePrefs } from '@/app/session'
import { NotificationBell } from '@/features/notifications/Bell'
import { ItemMenu } from '@/features/plan/ItemMenu'
import { buildItems, eventItem, eventKey, splitTitle } from '@/features/plan/model'
import { InlineCapture } from '@/features/tasks/Capture'
import { TaskList } from '@/features/tasks/TaskList'
import { useOpenTask } from '@/features/tasks/TaskRow'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { isoDay, toDate, useFormat } from '@/lib/format'
import { useNetwork } from '@/lib/network'
import { useNow, useToday } from '@/lib/now'
import { Button, DatePicker, IconButton, Skeleton, TaskCheck, useCompact } from '@/ui'
import { Agenda, entries } from './Agenda'
import { DayArc } from './DayArc'

export default function Today() {
  const t = useT()
  const f = useFormat()
  const me = useMe()
  const today = useToday()
  const compact = useCompact()
  const offline = useNetwork((s) => s.offline)
  const { data: view } = useTodayView()

  if (me?.away_since && me.preferences.welcome_back) return <Navigate to="/back" replace />
  return (
    <Page name={t.today.title} width="wide" actions={compact && <NotificationBell />}>
      <div className="mx-auto max-w-220">
        <PageTitle>{f.full(offline && view ? toDate(view.day) : today)}</PageTitle>
        {view ? <Body view={view} /> : <Loading />}
      </div>
    </Page>
  )
}

function Loading() {
  return (
    <div className="mt-2 space-y-4" aria-busy="true">
      <Skeleton className="h-4 w-72" /><Skeleton className="mt-6 h-20 w-full" />
      {[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-11 w-full" />)}
    </div>
  )
}

function Body({ view }: { view: TodayData }) {
  const t = useT()
  const f = useFormat()
  const nav = useNavigate()
  const prefs = usePrefs()
  const contextOf = useContextOf()
  const { show } = useOpenTask()
  const today = useToday()
  const items = useMemo(() => {
    const hue = (x: Parameters<typeof contextOf>[0] & { color?: string | null }) => contextOf(x)?.hue ?? x.color ?? 'slate'
    return [...buildItems(view.events, view.blocks, null, hue, contextOf), ...view.events.filter((e) => e.all_day).map((e) => eventItem(e, hue))]
  }, [view.events, view.blocks, contextOf])
  const rows = useMemo(() => entries(view.events, view.blocks), [view.events, view.blocks])
  const allDay = view.events.filter((e) => e.all_day)
  const classes = view.events.filter((e) => e.kind === 'class').length
  const others = view.events.filter((e) => !e.all_day && e.kind !== 'class').length
  const facts = [
    classes > 0 && t.today.classes(classes), others > 0 && t.today.events(others), view.focus_planned > 0 && t.today.focus(f.duration(view.focus_planned)),
  ].filter(Boolean)
  const habits = view.habits.filter((h) => h.due || h.status)
  const dueToday = view.due.filter((x) => x.due_date === view.day)
  const dueNext = view.due.filter((x) => x.due_date !== view.day)

  return (
    <ItemMenu items={items} onOpen={(i) => nav(`/plan?date=${isoDay(i.start)}&event=${i.event?.id ?? ''}`)}>
      <p className="mt-0.5 min-h-5 text-ink-2">{facts.join(' · ')}</p>
      <div className="mt-5">
        <DayArc
          day={today} wake={prefs.planning.wake} sleep={prefs.planning.sleep}
          onPick={(id) => { const b = view.blocks.find((x) => x.id === id); if (b?.task_id) show(b.task_id) }}
          items={rows.map((r) => ({
            id: r.type === 'event' ? r.event.id + r.event.occurrence : r.block.id, title: r.type === 'event' ? r.event.title : r.block.title, start: r.start, end: r.end, kind: r.type,
            hue: contextOf(r.type === 'event' ? r.event : r.block)?.hue ?? (r.type === 'event' ? r.event.color : r.block.color) ?? undefined, done: r.type === 'block' && r.block.status === 'done',
          }))}
        />
      </div>
      <Hints view={view} />
      {/* The width of the page decides, not that of the window: the assistant may stand next to it. */}
      <div className="@container mt-6"><div className="grid gap-x-12 @[660px]:grid-cols-[minmax(0,1fr)_292px]">
        <div className="@container min-w-0">
          <Section title={t.today.schedule} className="mt-0!" action={allDay.length > 0 && <span className="truncate text-sm text-ink-2">{allDay.map((e, i) => <span key={e.id + e.occurrence} data-item={eventKey(e)}>{i > 0 && ', '}{e.title}</span>)}</span>}>
            {rows.length ? <Agenda rows={rows} /> : (
              <div className="py-2"><p className="font-medium">{t.today.freeDay}</p><p className="text-ink-2">{t.today.freeDayText}</p></div>
            )}
          </Section>
          <Tomorrow after={rows} />
          {view.decide.length > 0 && <Decide tasks={view.decide} />}
        </div>
        <div className="min-w-0 @max-[660px]:mt-8">
          <Section title={t.today.toDo} className="mt-0!" count={dueToday.length || undefined}>
            <TaskList tasks={dueToday} hideDue stacked />
            <InlineCapture defaults={{ due: view.day }} placeholder={t.today.addToday} />
          </Section>
          {dueNext.length > 0 && <Section title={t.tasks.groups.tomorrow} count={dueNext.length}><TaskList tasks={dueNext} hideDue stacked /></Section>}
          {habits.length > 0 && (
            <Section title={t.today.habits}>{habits.map((h) => <HabitRow key={h.id} habit={h} day={view.day} />)}</Section>
          )}
          {view.done.length > 0 && <DoneToday tasks={view.done} />}
        </div>
      </div></div>
    </ItemMenu>
  )
}

/** In the evening, or when the day is over early, the question is when tomorrow begins and what to bring. */
function Tomorrow({ after }: { after: ReturnType<typeof entries> }) {
  const t = useT()
  const f = useFormat()
  const nav = useNavigate()
  const contextOf = useContextOf()
  const now = useNow()
  const day = isoDay(addDays(useToday(), 1))
  const over = now.getHours() >= 18 || (after.length > 0 && after.every((e) => e.end <= now))
  const { data: view } = useQuery({ queryKey: [...keys.today, day], enabled: over, staleTime: 60_000, queryFn: () => data(http.GET('/api/today', { params: { query: { day } } })) })
  const rows = over && view ? entries(view.events, view.blocks) : []
  if (!rows.length) return null
  return (
    <Section title={t.tasks.groups.tomorrow} action={<Button size="sm" variant="ghost" onClick={() => nav(`/plan?view=day&date=${day}`)}>{t.today.openPlan}</Button>}>
      <ul>
        {rows.slice(0, 4).map((e) => {
          const item = e.type === 'event' ? e.event : e.block
          const context = contextOf(item)
          const [title, detail] = e.type === 'event' ? splitTitle(item.title, context) : [item.title]
          return (
            <li key={`${e.type}${item.id}${+e.start}`} data-task={item.task_id ?? undefined} data-hue={context?.hue ?? item.color ?? 'slate'} className="flex min-h-9 items-center gap-3">
              <span className="w-23 shrink-0 text-sm text-ink-3 tabular-nums">{f.time(e.start)}</span>
              <span className={cx('h-5 w-0.75 shrink-0 rounded-full', e.type === 'event' ? 'bg-hue' : 'shadow-[inset_0_0_0_1px_var(--hue)]')} />
              <span className="min-w-0 truncate text-ink-2">{title}</span>
              <span className="shrink-0 text-sm text-ink-3">{[detail, e.type === 'event' && e.event.location].filter(Boolean).join(' · ')}</span>
            </li>
          )
        })}
      </ul>
      {rows.length > 4 && <p className="pl-29.75 text-sm text-ink-3">{t.today.andMore(rows.length - 4)}</p>}
    </Section>
  )
}

/** At most one quiet line of advice at a time, each with a way to say "not now". */
function Hints({ view }: { view: TodayData }) {
  const t = useT()
  const nav = useNavigate()
  const prefs = usePrefs()
  const propose = usePropose()
  const now = useNow()
  const [hidden, setHidden] = useState(() => localStorage.getItem('orbit.hint') ?? '')
  const hide = (key: string) => { localStorage.setItem('orbit.hint', key); setHidden(key) }
  const zone = Intl.DateTimeFormat().resolvedOptions().timeZone
  const s = view.status
  const build = (trigger: 'manual' | 'repair') => propose.mutate({ trigger }, { onSuccess: () => nav('/plan') })

  if (zone && zone !== prefs.timezone && sameOffset(zone, prefs.timezone) === false && hidden !== `tz:${zone}`) {
    return <Hint title={t.today.timezone(zone)} onHide={() => hide(`tz:${zone}`)} action={<Button size="sm" onClick={() => void savePrefs({ timezone: zone })}>{t.today.timezoneAction}</Button>} />
  }
  if (s.suggestion === 'first' && hidden !== s.signature) {
    return <Hint title={t.today.noPlan} text={t.today.noPlanText} onHide={() => hide(s.signature)} action={<Button size="sm" variant="primary" icon={CalendarPlus} busy={propose.isPending} onClick={() => build('manual')}>{t.today.buildPlan}</Button>} />
  }
  if (s.suggestion === 'repair' && hidden !== s.signature) {
    const count = (code: string) => s.issues.filter((i) => i.code === code).length
    return <Hint title={t.today.repair} text={t.today.repairText(count('missed'), count('conflict'), count('uncovered'))} onHide={() => hide(s.signature)} action={<Button size="sm" busy={propose.isPending} onClick={() => build('repair')}>{t.today.repairAction}</Button>} />
  }
  const lastDay = prefs.week_start === 1 ? 0 : 6
  const week = `review:${view.day}`
  if (prefs.notifications.weekly_review && now.getDay() === lastDay && now.getHours() >= 17 && hidden !== week) {
    return <Hint title={t.today.reviewDue} text={t.today.reviewText} onHide={() => hide(week)} action={<Button size="sm" onClick={() => nav('/review')}>{t.today.reviewAction}</Button>} />
  }
  return null
}

const offset = (tz: string) => new Date().toLocaleString('en-US', { timeZone: tz, timeZoneName: 'longOffset' }).split('GMT')[1]
function sameOffset(a: string, b: string) {
  try { return offset(a) === offset(b) } catch { return true }
}

function Hint({ title, text, action, onHide }: { title: string; text?: string; action: ReactNode; onHide: () => void }) {
  const t = useT()
  return (
    <div className="mt-4 flex items-center gap-3 rounded-lg bg-sunken py-2 pl-4 pr-2">
      <div className="min-w-0 flex-1"><span className="font-medium">{title}</span>{text && <span className="text-ink-2 max-sm:block sm:ml-2">{text}</span>}</div>
      {action}
      <IconButton icon={X} size="sm" label={t.today.notNow} onClick={onHide} />
    </div>
  )
}

function Decide({ tasks }: { tasks: Task[] }) {
  const t = useT()
  const f = useFormat()
  const today = useToday()
  const update = useUpdateTask()
  const drop = useDropTask()
  const bulk = useBulkUpdate()
  const toggle = useToggleTask()
  const { show } = useOpenTask()
  const contextOf = useContextOf()
  return (
    <Section title={t.today.decide(tasks.length)} action={tasks.length > 3 && <Button size="sm" variant="ghost" onClick={() => bulk.mutate({ ids: tasks.map((x) => x.id), patch: { due_date: isoDay(today) } })}>{`${t.today.reschedule}: ${t.dates.today.toLowerCase()}`}</Button>}>
      <p className="-mt-1 mb-1 text-sm text-ink-3">{t.today.decideText}</p>
      {tasks.map((x) => (
        <div key={x.id} data-task={x.id} data-hue={contextOf(x)?.hue} className="group/row -mx-2 flex min-h-11 items-center gap-x-3 gap-y-1 rounded-lg px-2 hover:bg-hover @max-[520px]:flex-wrap @max-[520px]:py-2">
          <button type="button" onClick={() => show(x.id)} className="tap flex min-w-0 flex-1 items-center gap-2 text-left @max-[520px]:basis-full">
            <span className="size-1.5 shrink-0 rounded-full bg-(--hue,var(--ink-4))" /><span className="truncate">{x.title}</span><span className="shrink-0 text-sm text-ink-3">{f.relativeDay(x.due_date!).toLowerCase()}</span>
          </button>
          <div className="relative flex gap-1 @max-[520px]:pl-3.5">
            <Button size="sm" onClick={() => toggle(x, true)}>{t.today.markDone}</Button>
            <DatePicker value={null} withTime={false} align="end" onChange={(d) => d && update.mutate({ id: x.id, due_date: d })}><Button size="sm" variant="ghost">{t.today.reschedule}</Button></DatePicker>
            <Button size="sm" variant="ghost" onClick={() => drop.mutate({ id: x.id })}>{x.rrule ? t.common.skip : t.today.letGo}</Button>
          </div>
        </div>
      ))}
    </Section>
  )
}

export function useLogHabit() {
  return useMutation({
    mutationFn: ({ id, day, status }: { id: string; day: string; status: 'done' | 'skipped' | null }) => data(http.PUT('/api/habits/{habit_id}/log', { params: { path: { habit_id: id } }, body: { day, status } })),
    onSettled: () => refresh('today', 'habits', 'blocks', 'goals'),
  })
}

function HabitRow({ habit, day }: { habit: HabitToday; day: string }) {
  const t = useT()
  const log = useLogHabit()
  const [local, setLocal] = useState<boolean | null>(null)
  const done = local ?? habit.status === 'done'
  const count = habit.week_done + (done === (habit.status === 'done') ? 0 : done ? 1 : -1)
  return (
    <div data-hue={habit.color} className="-mx-2 flex min-h-9 items-center gap-3 rounded-lg px-2 hover:bg-hover touch:min-h-11">
      <TaskCheck done={done} label={habit.title} onChange={(d) => { setLocal(d); log.mutate({ id: habit.id, day, status: d ? 'done' : null }, { onSettled: () => setTimeout(() => setLocal(null), 600) }) }} />
      <span className={cx('min-w-0 flex-1 truncate', done && 'text-ink-3')}>{habit.title}</span>
      <span className="flex shrink-0 gap-0.75" title={t.today.habitWeek(count, habit.per_week)} aria-label={t.today.habitWeek(count, habit.per_week)} role="img">
        {/* biome-ignore lint: identical dots */}
        {Array.from({ length: habit.per_week }, (_, i) => <span key={i} className={cx('size-1.5 rounded-full', i < count ? 'bg-hue' : 'bg-line-strong')} />)}
      </span>
    </div>
  )
}

function DoneToday({ tasks }: { tasks: Task[] }) {
  const t = useT()
  const [open, setOpen] = useState(false)
  return (
    <div className="mt-6">
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="flex h-8 items-center gap-1.5 text-sm text-ink-3 hover:text-ink">
        <CaretRight size={11} weight="bold" className={cx('transition-transform', open && 'rotate-90')} />{t.today.done} · {tasks.length}
      </button>
      {open && <TaskList tasks={tasks} hideDue stacked />}
    </div>
  )
}
