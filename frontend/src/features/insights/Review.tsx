import { ArrowUpRight, CalendarPlus, CaretLeft, CaretRight } from '@phosphor-icons/react'
import { addDays, addWeeks, differenceInCalendarDays } from 'date-fns'
import { AnimatePresence } from 'motion/react'
import * as motion from 'motion/react-m'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { prefetchReview, saveReviewNote, useReview, useReviewNote } from '@/api/insights'
import { useForecast, usePropose } from '@/api/planner'
import { useHabits } from '@/api/rhythm'
import { useCompleteTask, useDropTask, useToggleTask, useUpdateTask } from '@/api/tasks'
import type { Habit, Review as ReviewData, Task } from '@/api/types'
import { Page, PageTitle } from '@/app/Page'
import { type Context, useContextOf, usePrefs } from '@/app/session'
import { useT } from '@/i18n'
import { useAutosave } from '@/lib/autosave'
import { cx } from '@/lib/cx'
import { isoDay, startOfWeek, toDate, useFormat } from '@/lib/format'
import { useHotkeys } from '@/lib/hotkeys'
import { row } from '@/lib/motion'
import { useToday } from '@/lib/now'
import { useWidth } from '@/lib/size'
import { Button, DatePicker, Empty, errorText, HUES, IconButton, OrbitRing, Skeleton, TaskCheck, TextArea, toast } from '@/ui'
import { TaskList } from '../tasks/TaskList'
import { useOpenTask } from '../tasks/TaskRow'
import { Part, PartsLoading } from './Part'
import { TimeSplit } from './TimeSplit'

/** Two minutes to look back and ahead. The facts are already here; the only thing to write is a thought, if there is one. */
export default function Review() {
  const t = useT()
  const f = useFormat()
  const r = t.review
  const [params, setParams] = useSearchParams()
  const today = useToday()
  const first = usePrefs().week_start
  const current = startOfWeek(today, first)
  // In the first days of a week the finished one is what there is to look back at.
  const asked = params.get('week')
  const start = asked ? startOfWeek(toDate(asked), first) : differenceInCalendarDays(today, current) < 2 ? addWeeks(current, -1) : current
  const week = isoDay(start)
  const { data, isPlaceholderData, isError, error, refetch } = useReview(week)
  const latest = start >= current
  const go = (d: Date) => setParams({ week: isoDay(d) }, { replace: true })
  const step = (n: number) => { if (n < 0 || !latest) go(addWeeks(start, n)) }
  useHotkeys({ arrowleft: () => step(-1), arrowright: () => step(1) })
  useEffect(() => { prefetchReview(isoDay(addWeeks(toDate(week), -1))) }, [week])

  return (
    <Page
      name={r.name} width="wide"
      actions={
        <div className="flex items-center">
          <IconButton icon={CaretLeft} label={r.prev} shortcut="←" onClick={() => step(-1)} />
          <Button size="sm" variant="ghost" disabled={latest} onClick={() => go(current)}>{r.thisWeek}</Button>
          <IconButton icon={CaretRight} label={r.next} shortcut="→" disabled={latest} onClick={() => step(1)} />
        </div>
      }
    >
      <div className="@container mx-auto max-w-220">
        <PageTitle>{r.title(f.span(start, addDays(start, 6)))}</PageTitle>
        {isError ? <Empty title={errorText(error)}><Button onClick={() => void refetch()}>{t.common.retry}</Button></Empty>
          : !data ? <><Skeleton className="mb-6 mt-2 h-3.5 w-56" /><PartsLoading parts={[{ lines: 4 }, { lines: 5 }, { lines: 2 }, { lines: 4 }]} /></> : <div className={cx('transition-opacity', isPlaceholderData && 'pointer-events-none opacity-40')}><Body data={data} start={start} live={+start === +current} /></div>}
      </div>
    </Page>
  )
}

function Body({ data, start, live }: { data: ReviewData; start: Date; live: boolean }) {
  const t = useT()
  const f = useFormat()
  const r = t.review
  const today = useToday()
  const habits = useWeekHabits(data.week)
  const quiet = !data.done.length && !data.focus
  // Looking ahead only makes sense while the following week is not over.
  const open = addDays(start, 14) > today
  return (
    <>
      <p className="mb-6 mt-0.5 min-h-5 text-ink-2">{[live && r.soFar, quiet ? !live && r.quiet : r.summary(data.done.length, data.focus ? f.duration(data.focus) : null)].filter(Boolean).join(' · ')}</p>
      {/* A week without records does not have to report on every heading. */}
      {(!quiet || habits.length > 0) && <Done tasks={data.done} habits={habits} />}
      {!quiet && <Part rows title={r.time} note={data.focus > 0 && `${f.duration(data.focus)} ${r.total}`}>
        {data.slices.length ? <div className="@2xl:pt-3.5"><TimeSplit slices={data.slices} /></div> : <p className="py-1.5 text-ink-3">{r.noTime}</p>}
      </Part>}
      <Carried tasks={data.carried} optional={quiet} />
      {open && <Ahead data={data} start={addDays(start, 7)} />}
      <Note key={data.week} week={data.week} pageId={data.page_id} />
      {open && <Close start={addDays(start, 7)} next={live} />}
    </>
  )
}

const FEW = 6

function Done({ tasks, habits }: { tasks: Task[]; habits: WeekHabit[] }) {
  const t = useT()
  const r = t.review
  const contextOf = useContextOf()
  const groups = useMemo(() => {
    const map = new Map<string, { context?: Context; tasks: Task[] }>()
    for (const x of tasks) {
      const context = contextOf(x)
      const key = context?.id ?? ''
      const group = map.get(key) ?? { context, tasks: [] }
      group.tasks.push(x)
      map.set(key, group)
    }
    const rank = (c?: Context) => (c ? HUES.indexOf(c.hue as never) : 99)
    return [...map.values()].sort((a, b) => rank(a.context) - rank(b.context))
  }, [tasks, contextOf])
  return (
    <Part rows title={r.done}>
      {!groups.length && <p className="py-1.5 text-ink-3">{r.nothingDone}</p>}
      <div className="flex flex-col gap-2.5 @max-2xl:gap-0">
        {groups.map((g) => <Group key={g.context?.id ?? ''} context={g.context} tasks={g.tasks} />)}
        <Habits rows={habits} />
      </div>
    </Part>
  )
}

/** The course stands in its own margin, so every finished task is one line and nothing else. */
const beside = 'grid gap-x-6 @2xl:grid-cols-[minmax(0,1fr)_minmax(0,2.2fr)]'

function Group({ context, tasks }: { context?: Context; tasks: Task[] }) {
  const t = useT()
  const [all, setAll] = useState(false)
  const shown = all || tasks.length <= FEW + 1 ? tasks : tasks.slice(0, FEW)
  return (
    <div data-hue={context?.hue ?? 'slate'} className={beside}>
      <h3 className="flex h-9 min-w-0 items-center gap-2 text-sm text-ink-2 @max-2xl:sr-only">
        <span className="size-2 shrink-0 rounded-full bg-hue" />
        {context ? <Link to={context.link} title={context.title} className="line-clamp-2 leading-4.5 hover:text-ink">{context.title}</Link> : t.review.other}
      </h3>
      <div className="min-w-0">
        <AnimatePresence initial={false}>{shown.map((x) => <motion.div key={x.id} {...row} className="overflow-y-clip"><DoneRow task={x} context={context} /></motion.div>)}</AnimatePresence>
        {shown.length < tasks.length && <button type="button" onClick={() => setAll(true)} className="flex h-8 items-center pl-7.5 text-sm text-ink-3 hover:text-ink touch:h-11">{t.review.more(tasks.length - shown.length)}</button>}
      </div>
    </div>
  )
}

/** Finished work is the content here, so unlike in task lists it is not dimmed. */
function DoneRow({ task, context }: { task: Task; context?: Context }) {
  const toggle = useToggleTask()
  const { open, show } = useOpenTask()
  return (
    <div data-task={task.id} className={cx('-mx-2 flex min-h-9 items-center gap-3 rounded-lg px-2 transition-colors hover:bg-hover touch:min-h-11', open === task.id && 'bg-active')}>
      <TaskCheck done={task.status === 'done'} label={task.title} onChange={(d) => toggle(task, d)} />
      <button type="button" onClick={() => show(task.id)} className="min-w-0 flex-1 self-stretch truncate rounded-md text-left">{task.title}</button>
      {context && <span className="flex max-w-28 shrink-0 items-center gap-1.5 text-sm text-ink-3 @2xl:hidden"><span className="size-1.5 shrink-0 rounded-full bg-hue" /><span className="truncate">{context.short}</span></span>}
    </div>
  )
}

type WeekHabit = { h: Habit; w: NonNullable<Habit['weeks']>[number] }

function useWeekHabits(week: string): WeekHabit[] {
  const { data } = useHabits()
  return useMemo(() => (data ?? []).flatMap((h) => { const w = h.weeks?.find((x) => x.week === week); return w && w.done > 0 ? [{ h, w }] : [] }), [data, week])
}

function Habits({ rows }: { rows: WeekHabit[] }) {
  const t = useT()
  if (!rows.length) return null
  return (
    <div className={cx(beside, '@max-2xl:mt-3')}>
      <h3 className="flex h-9 items-center text-sm text-ink-2 @2xl:pl-4">{t.review.habits}</h3>
      <ul className="grid gap-x-6 @2xl:grid-cols-[repeat(auto-fill,minmax(200px,1fr))]">
        {rows.map(({ h, w }) => (
          <li key={h.id} data-hue={h.color} className="flex min-h-9 min-w-0 items-center gap-3 touch:min-h-11">
            <span className="grid w-4.5 shrink-0 place-items-center"><OrbitRing size={16} value={Math.min(1, w.done / w.target)} /></span>
            <Link to={`/goals?habit=${h.id}`} className="tap min-w-0 hover:underline @max-2xl:flex-1"><span className="block truncate">{h.title}</span></Link>
            <span className="-ml-1.5 shrink-0 text-sm text-ink-3 tabular-nums">{t.common.of(w.done, w.target)}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

/** With `optional` the section only appears when there was something to decide, and then stays to say that it is done. */
function Carried({ tasks, optional }: { tasks: Task[]; optional: boolean }) {
  const t = useT()
  const f = useFormat()
  const r = t.review
  const update = useUpdateTask()
  const complete = useCompleteTask()
  const drop = useDropTask()
  const contextOf = useContextOf()
  const { show } = useOpenTask()
  const [settled, setSettled] = useState<Set<string>>(new Set())
  const settle = (id: string, on: boolean) => setSettled((s) => { const next = new Set(s); if (on) next.add(id); else next.delete(id); return next })
  const rows = tasks.filter((x) => !settled.has(x.id) && (x.status === 'todo' || x.status === 'doing'))
  const move = (x: Task, due_date: string) => {
    settle(x.id, true)
    update.mutate({ id: x.id, due_date }, { onError: () => settle(x.id, false) })
    toast.undo(r.moved(f.relativeDay(due_date)), () => { settle(x.id, false); update.mutate({ id: x.id, due_date: x.due_date }) }, x.title)
  }
  const had = useRef(false)
  if (tasks.length) had.current = true
  if (optional && !had.current) return null
  return (
    <Part rows title={r.carried} note={rows.length > 0 && r.carriedText}>
      <AnimatePresence initial={false} mode="popLayout">
        {!rows.length && <motion.p key="none" initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="py-1.5 text-ink-3">{r.nothingCarried}</motion.p>}
        {rows.map((x) => (
          <motion.div key={x.id} {...row} className="overflow-y-clip">
            <div data-task={x.id} data-hue={contextOf(x)?.hue} className="-mx-2 flex min-h-11 items-center gap-3 rounded-lg px-2 hover:bg-hover max-sm:flex-wrap max-sm:gap-y-1 max-sm:py-2">
              <button type="button" onClick={() => show(x.id)} className="flex min-w-0 flex-1 items-center gap-2.5 text-left max-sm:basis-full">
                <span className="mx-1.25 size-2 shrink-0 rounded-full bg-(--hue,var(--ink-4))" /><span className="line-clamp-2 min-w-0" title={x.title}>{x.title}</span><span className="shrink-0 text-sm text-ink-3 tabular-nums">{f.dayShort(x.due_date!)}</span>
              </button>
              <div className="-mr-2 flex gap-1 max-sm:pl-7">
                <Button size="sm" onClick={() => complete.mutate(x.id)}>{r.markDone}</Button>
                <DatePicker value={null} align="end" onChange={(d) => d && move(x, d)}><Button size="sm" variant="ghost">{r.move}</Button></DatePicker>
                <Button size="sm" variant="ghost" onClick={() => drop.mutate({ id: x.id })}>{x.rrule ? t.common.skip : r.letGo}</Button>
              </div>
            </div>
          </motion.div>
        ))}
      </AnimatePresence>
    </Part>
  )
}

function Ahead({ data, start }: { data: ReviewData; start: Date }) {
  const t = useT()
  const f = useFormat()
  const r = t.review
  const { data: forecast } = useForecast()
  // The course is on the ring already; its name needs room the title does not have to give up.
  const [box, width] = useWidth()
  const [all, setAll] = useState(false)
  const load = forecast?.weeks.find((w) => w.week === isoDay(start))
  const demand = load?.demand ?? data.next_load
  const busy = !!load && load.demand > load.capacity * 1.05
  const tasks = data.ahead.filter((x) => x.status === 'todo' || x.status === 'doing')
  const shown = all || tasks.length <= FEW + 1 ? tasks : tasks.slice(0, FEW)
  return (
    <Part rows title={r.ahead} note={<><span className="@2xl:block">{f.span(start, addDays(start, 6))}</span><span className="@2xl:hidden"> · </span>{r.aheadFacts(tasks.length, data.next_events)}</>}>
      {demand > 0 && (
        <div className="mb-3 pt-1.5">
          <p className="text-pretty">{load && load.capacity > 0 ? `${r.load(f.hours(demand), f.hours(load.capacity))}. ` : `${r.loadOnly(f.hours(demand))}. `}{load && load.capacity > 0 && <span className="text-ink-2">{busy ? r.loadBusy : demand > load.capacity * 0.8 ? r.loadFull : r.loadCalm}</span>}</p>
          {load && load.capacity > 0 && <Load demand={load.demand} capacity={load.capacity} />}
        </div>
      )}
      {tasks.length ? <div ref={box}><TaskList tasks={shown} hideContext={width < 600} /></div> : <p className="py-1.5 text-ink-3">{r.nothingAhead}</p>}
      {shown.length < tasks.length && <button type="button" onClick={() => setAll(true)} className="flex h-8 items-center pl-7.5 text-sm text-ink-3 hover:text-ink touch:h-11">{r.more(tasks.length - shown.length)}</button>}
    </Part>
  )
}

/** Work against the free time of the week. What goes beyond the mark does not fit. */
function Load({ demand, capacity }: { demand: number; capacity: number }) {
  const over = Math.max(0, demand - capacity)
  return (
    <div className="mt-2.5 flex h-1.5 gap-0.5" aria-hidden>
      <span className={cx('rounded-l-full bg-ink', !over && 'rounded-r-full')} style={{ flex: `${demand - over} 0 0` }} />
      {over > 0 ? <><span className="-my-1 w-0.5 rounded-full bg-ink" /><span className="rounded-r-full bg-ink-4" style={{ flex: `${over} 0 0` }} /></> : <span className="rounded-full bg-active" style={{ flex: `${capacity - demand} 0 0` }} />}
    </div>
  )
}

function Note({ week, pageId }: { week: string; pageId: string | null }) {
  const t = useT()
  const { data: known, isError } = useReviewNote(pageId)
  // A page that cannot be read (for example, already deleted) must not hide the field.
  if (pageId && !known && !isError) return <Part rows title={t.review.note}><Skeleton className="mt-2 h-4 w-3/5" /></Part>
  if (known && known.text === null) {
    return (
      <Part rows title={t.review.note} note={<PageLink id={pageId!} />}>
        <p className="line-clamp-6 whitespace-pre-line py-1.5">{known.plain}</p>
        <p className="text-sm text-ink-3">{t.review.richNote}</p>
      </Part>
    )
  }
  return <NoteField week={week} pageId={pageId} initial={known?.text ?? ''} />
}

const PageLink = ({ id }: { id: string }) => {
  const t = useT()
  return <Link to={`/p/${id}`} className="tap inline-flex items-center gap-1 hover:text-ink">{t.review.openPage}<ArrowUpRight size={12} /></Link>
}

function NoteField({ week, pageId, initial }: { week: string; pageId: string | null; initial: string }) {
  const t = useT()
  const [state, setState] = useState<'' | 'saving' | 'saved'>('')
  const page = useRef(pageId)
  const queue = useRef<Promise<unknown>>(Promise.resolve())
  // Saves go one after another: the first of them creates the page the others belong to.
  const save = (text: string) => {
    setState('saving')
    queue.current = queue.current.then(async () => {
      try { page.current = await saveReviewNote(week, text, page.current); setState('saved') } catch (error) { setState(''); toast.error(error) }
    })
  }
  const note = useAutosave(initial, save)
  return (
    <Part rows title={t.review.note} note={<span className="flex min-h-4.5 gap-3">{pageId && <PageLink id={pageId} />}<span role="status">{state === 'saving' ? t.common.saving : state === 'saved' ? t.common.saved : ''}</span></span>}>
      <TextArea plain rows={2} maxRows={40} value={note.draft} placeholder={t.review.noteHint} aria-label={t.review.note} onChange={(e) => note.set(e.target.value)} onBlur={note.flush} className="min-h-14 py-1.5 leading-5.5" />
    </Part>
  )
}

function Close({ start, next }: { start: Date; next: boolean }) {
  const t = useT()
  const nav = useNavigate()
  const propose = usePropose()
  return (
    <div className="grid gap-x-8 border-t border-line py-8 @2xl:grid-cols-[176px_minmax(0,1fr)]">
      <span />
      <div>
        <Button variant="primary" size="lg" icon={CalendarPlus} busy={propose.isPending} className="max-sm:w-full" onClick={() => propose.mutate({ trigger: 'manual' }, { onSuccess: () => nav(`/plan?date=${isoDay(start)}`) })}>{next ? t.review.close : t.review.closeThis}</Button>
        <p className="mt-2.5 max-w-110 text-sm text-ink-3">{t.review.closeText}</p>
      </div>
    </div>
  )
}
