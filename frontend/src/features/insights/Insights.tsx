import { ArrowRight, ArrowUpRight, ChartBar, ChartLineUp, Table as TableIcon } from '@phosphor-icons/react'
import { addDays, differenceInCalendarDays } from 'date-fns'
import type { ReactNode } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { useInsights } from '@/api/insights'
import type { Insights as Data } from '@/api/types'
import { Page, PageTitle } from '@/app/Page'
import { usePrefs } from '@/app/session'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { isoDay, toDate, useFormat } from '@/lib/format'
import { useToday } from '@/lib/now'
import { Button, Empty, errorText, IconButton, Segmented, Skeleton } from '@/ui'
import { crowded } from '../plan/model'
import { Answer, Dash, Legend, PunchCard, Swatch, Table, TRACK, WeekColumns } from './charts'
import { Part, PartsLoading } from './Part'
import { Recommendations } from './Recommendations'
import { Ratios, Targets, useRatio } from './Rows'
import { inHueOrder, TimeSplit } from './TimeSplit'

const PERIODS = [4, 8, 12]

/** Questions people really ask about their weeks. Each is answered with a sentence first and a picture second. */
export default function Insights() {
  const t = useT()
  const f = useFormat()
  const i = t.insights
  const nav = useNavigate()
  const today = useToday()
  const [params, setParams] = useSearchParams()
  const weeks = PERIODS.includes(Number(params.get('weeks'))) ? Number(params.get('weeks')) : 8
  const table = params.get('view') === 'table'
  const set = (key: string, value: string | null) => setParams((p) => { const next = new URLSearchParams(p); if (value) next.set(key, value); else next.delete(key); return next }, { replace: true, preventScrollReset: true })
  const { data, isPlaceholderData, isError, error, refetch } = useInsights(weeks)
  const nothing = data && !data.total_focus && !data.recommendations.length && !data.accuracy.length && !data.weeks.some((w) => w.planned) && !data.outlook.some((w) => w.demand) && !data.courses.some((c) => c.current !== null)

  return (
    <Page
      name={i.title} width="wide"
      actions={!nothing && (
        <>
          <IconButton icon={table ? ChartBar : TableIcon} label={table ? i.asCharts : i.asTable} active={table} onClick={() => set('view', table ? null : 'table')} />
          <Segmented size="sm" label={i.period} value={String(weeks)} onChange={(v) => set('weeks', v)} options={PERIODS.map((x) => ({ value: String(x), label: i.short(x) }))} />
        </>
      )}
    >
      <div className="@container mx-auto max-w-220">
        <div className="flex items-baseline justify-between gap-4">
          <PageTitle>{i.title}</PageTitle>
          <Link to="/review" className="group flex items-center gap-1.5 text-ink-2 hover:text-ink touch:-my-2.5 touch:py-2.5">{i.review}<ArrowRight size={14} className="transition-transform group-hover:translate-x-0.5" /></Link>
        </div>
        {isError ? <Empty title={errorText(error)}><Button onClick={() => void refetch()}>{t.common.retry}</Button></Empty>
          : nothing ? <Empty icon={ChartLineUp} title={i.empty} text={i.emptyText}><Button variant="primary" onClick={() => nav('/today')}>{i.emptyAction}</Button></Empty>
          : (
            <>
              <div className="mb-6 mt-0.5 min-h-5 text-ink-2">{data ? f.span(data.since, today) : <Skeleton className="mt-2 h-3.5 w-44" />}</div>
              {data ? <div className={cx('transition-opacity', isPlaceholderData && 'pointer-events-none opacity-40')}><Answers data={data} table={table} /></div>
                : <PartsLoading parts={[{ lines: 4 }, { lines: 2, block: 230 }, { lines: 1, block: 220 }, { lines: 1, block: 220 }]} />}
            </>
          )}
      </div>
    </Page>
  )
}

function Answers({ data, table }: { data: Data; table: boolean }) {
  return (
    <>
      <Recommendations items={data.recommendations} />
      <Time data={data} table={table} />
      <Plan data={data} table={table} />
      <Focus data={data} table={table} />
      <Accuracy data={data} table={table} />
      <Ahead data={data} table={table} />
      <Courses data={data} table={table} />
    </>
  )
}

/** A sentence and, when there is enough behind it, a picture. */
function Question({ title, note, answer, little, children }: { title: string; note?: ReactNode; answer: string | null; little: string; children?: ReactNode }) {
  return (
    <Part title={title} note={answer !== null && note}>
      {answer === null ? <p className="max-w-140 text-ink-3 @2xl:pt-1.25">{little}</p> : <><Answer>{answer}</Answer>{children && <div className="mt-5">{children}</div>}</>}
    </Part>
  )
}

type Props = { data: Data; table: boolean }

function Time({ data, table }: Props) {
  const t = useT()
  const f = useFormat()
  const today = useToday()
  const i = t.insights.time
  const total = data.total_focus
  // The average counts from the first day with work, not from before the person came.
  const from = data.days.find((d) => d.minutes > 0)
  const daily = f.duration(total / Math.max(1, from ? differenceInCalendarDays(today, toDate(from.day)) + 1 : 1))
  const top = data.slices[0]
  const answer = !top || total < 30 ? null : top.type === 'other' ? i.total(f.duration(total), daily) : data.slices.length === 1 ? i.only(f.duration(total), top.title) : i.answer(f.duration(total), daily, top.title, f.duration(top.minutes))
  return (
    <Question title={i.question} note={t.insights.weeks(data.weeks.length)} answer={answer} little={i.little}>
      {table ? <Table head={[i.what, i.spent, i.share]} rows={inHueOrder(data.slices).map((s) => [s.title || i.other, f.duration(s.minutes), f.percent((100 * s.minutes) / total)])} /> : <TimeSplit slices={data.slices} />}
    </Question>
  )
}

/** Weeks before the first trace of activity say nothing and only take room. */
function lived(weeks: Data['weeks']) {
  const first = weeks.findIndex((w) => w.planned || w.focus || w.finished)
  return weeks.slice(Math.min(Math.max(0, first), Math.max(0, weeks.length - 4)))
}

function Plan({ data, table }: Props) {
  const t = useT()
  const f = useFormat()
  const nav = useNavigate()
  const i = t.insights.plan
  const weeks = lived(data.weeks)
  // Weeks without a single trace are a pause. They stay visible, but they do not count against anybody.
  const counted = weeks.filter((w) => !w.away)
  const planned = counted.reduce((s, w) => s + w.planned, 0)
  const kept = counted.reduce((s, w) => s + w.kept, 0)
  const share = planned ? (100 * kept) / planned : 0
  return (
    <Question title={i.question} note={t.insights.weeks(data.weeks.length)} answer={planned ? [i.answer(f.percent(share), f.hours(kept), f.hours(planned)), share >= 90 && i.most].filter(Boolean).join(' ') : null} little={i.little}>
      {table ? <Table head={[i.week, i.planned, i.kept, i.all, i.finished]} rows={weeks.map((w) => [f.span(w.week, addDays(toDate(w.week), 6)), f.hours(w.planned), f.hours(w.kept), f.hours(w.focus), f.number(w.finished)])} />
        : (
          <>
            <Legend items={[{ mark: <Swatch className="bg-ink" />, label: i.kept }, { mark: <Swatch color={TRACK} />, label: i.planned }]} />
            <WeekColumns
              label={i.question} onPick={(week) => nav(`/review?week=${week}`)}
              columns={weeks.map((w) => ({
                week: w.week, bar: w.kept, track: w.away ? 0 : w.planned, strong: true,
                facts: w.away ? [{ label: i.away, value: '' }] : [{ label: i.planned, value: f.duration(w.planned) }, { label: i.kept, value: f.duration(w.kept) }, { label: i.all, value: f.duration(w.focus) }, { label: i.finished, value: String(w.finished) }],
              }))}
            />
          </>
        )}
    </Question>
  )
}

const PARTS: [string, number, number][] = [['night', 0, 6], ['morning', 6, 12], ['afternoon', 12, 18], ['evening', 18, 24]]

function Focus({ data, table }: Props) {
  const t = useT()
  const f = useFormat()
  const first = usePrefs().week_start
  const i = t.insights.focus
  const parts = PARTS.map(([key, from, to]) => ({ key, from, to, minutes: data.hours.reduce((s, r) => s + r.slice(from, to).reduce((a, b) => a + b, 0), 0) }))
  const total = parts.reduce((s, x) => s + x.minutes, 0)
  const top = parts.reduce((a, b) => (b.minutes > a.minutes ? b : a))
  // The same threshold as the planner uses before it suggests another time of day.
  const clear = total >= 600 && top.minutes >= 0.55 * total
  let peak: [number, number] = [0, 0]
  data.hours.forEach((r, d) => r.forEach((m, h) => { if (m > data.hours[peak[0]]![peak[1]]!) peak = [d, h] }))
  const day = (d: number) => f.weekday(new Date(2024, 0, d + 1))
  const answer = total < 180 ? null : `${clear ? i.answer(t.insights.parts[top.key]!, f.percent((100 * top.minutes) / total)) : i.even} ${i.best(day(peak[0]), `${peak[1]}:00\u2060–\u2060${peak[1] + 1}:00`)}`
  const shown = parts.filter((x) => x.key !== 'night' || x.minutes)
  const order = first === 7 ? [6, 0, 1, 2, 3, 4, 5] : [0, 1, 2, 3, 4, 5, 6]
  return (
    <Question title={i.question} note={t.insights.weeks(data.weeks.length)} answer={answer} little={i.little}>
      {table ? <Table head={[i.day, ...shown.map((x) => t.insights.partNames[x.key]!), i.all]} rows={order.map((d) => { const r = data.hours[d]!; const sum = (a: number, b: number) => r.slice(a, b).reduce((x, y) => x + y, 0); return [day(d), ...shown.map((x) => (sum(x.from, x.to) ? f.duration(sum(x.from, x.to)) : '')), sum(0, 24) ? f.duration(sum(0, 24)) : ''] })} />
        : <><PunchCard hours={data.hours} first={first} band={clear ? [top.from, top.to] : null} label={i.chart} /><p className="mt-1.5 text-sm text-ink-3">{i.size}</p></>}
    </Question>
  )
}

const isOff = (r: number) => r < 0.75 || r > 1.3

function Accuracy({ data, table }: Props) {
  const t = useT()
  const i = t.insights.accuracy
  const say = useRatio()
  const kind = (key: string) => (t.kinds as Record<string, string>)[key] ?? key
  const byScope = (scope: string) => data.accuracy.filter((x) => x.scope === scope)
  // Courses are what can be corrected, so the sentence speaks about them first.
  const rows = byScope('course').length ? byScope('course') : byScope('kind')
  const off = rows.filter((x) => isOff(x.ratio)).sort((a, b) => Math.abs(Math.log(b.ratio)) - Math.abs(Math.log(a.ratio)))
  const [slow, fast] = [off.find((x) => x.ratio > 1), off.find((x) => x.ratio < 1)]
  const lead = off[0]
  const rest = off.length === (slow && fast ? 2 : 1) && rows.length > off.length ? ` ${i.rest}` : ''
  const answer = !rows.length ? null : !lead ? i.close : lead.scope === 'kind' ? i.off(kind(lead.key), lead.ratio) + rest : (slow && fast ? i.offBoth(slow.title, slow.ratio, fast.title, fast.ratio) : i.offCourse(lead.title, lead.ratio)) + rest
  return (
    <Question title={i.question} answer={answer} little={i.little}>
      {table ? <Table head={[i.what, i.real, i.based]} rows={[...inHueOrder(byScope('course')).map((x) => [x.title, say(x.ratio), i.count(x.count)]), ...byScope('kind').map((x) => [kind(x.key), say(x.ratio), i.count(x.count)])]} /> : <Ratios rows={data.accuracy} />}
    </Question>
  )
}

function Ahead({ data, table }: Props) {
  const t = useT()
  const f = useFormat()
  const nav = useNavigate()
  const i = t.insights.ahead
  const weeks = data.outlook
  const span = (w: { week: string }) => f.span(w.week, addDays(toDate(w.week), 6))
  const tight = crowded
  const now = weeks[0] && tight(weeks[0]) ? weeks[0] : null
  const later = weeks.slice(1).filter(tight)
  const next = later[0] && (later.length > 1 ? i.crunches(later.length, span(later[0])) : i.crunch(span(later[0]), f.hours(later[0].demand), f.hours(later[0].capacity)))
  const answer = !weeks.some((w) => w.demand > 0) ? null : now ? `${i.now(f.hours(now.demand), f.hours(now.capacity))} ${next ?? i.nowThen}` : (next ?? i.calm)
  return (
    <Question title={i.question} answer={answer} little={i.little} note={<Link to="/plan?view=term" className="tap inline-flex items-center gap-1 hover:text-ink">{i.open}<ArrowUpRight size={12} /></Link>}>
      {table ? <Table head={[t.insights.plan.week, i.demand, i.capacity, i.deadlines]} rows={weeks.map((w) => [span(w), f.hours(w.demand), f.hours(w.capacity), w.deadlines.length || ''])} />
        : (
          <>
            <Legend items={[...(now || later.length ? [{ mark: <Swatch className="bg-ink" />, label: i.busy }] : []), { mark: <Swatch className="bg-ink-4" />, label: i.demand }, { mark: <Dash />, label: i.capacity }]} />
            <WeekColumns
              label={i.question} limitName={i.capacity} onPick={(week) => nav(`/plan?view=week&date=${isoDay(toDate(week))}`)}
              columns={weeks.map((w) => ({ week: w.week, bar: w.demand, limit: w.capacity, strong: tight(w), facts: [{ label: i.demand, value: f.hours(w.demand) }, { label: i.capacity, value: f.hours(w.capacity) }, { label: i.deadlines, value: String(w.deadlines.length) }] }))}
            />
          </>
        )}
    </Question>
  )
}

function Courses({ data, table }: Props) {
  const t = useT()
  const f = useFormat()
  const i = t.insights.courses
  if (!data.courses.length) return null
  const graded = data.courses.filter((c) => c.current !== null)
  const waiting = data.courses.filter((c) => c.current === null)
  const worry = graded.filter((c) => c.target !== null && c.needed !== null && (c.needed > 100 || (c.needed >= 90 && c.current! < c.target)))
  const percent = (x: number | null) => (x === null ? '' : f.percent(x))
  return (
    <Question title={i.question} answer={!graded.length ? null : worry.length ? i.attention(worry.map((c) => c.title), graded.length > worry.length) : i.all} little={i.little}>
      {table ? <Table head={[i.course, i.current, i.target, i.needed, i.ceiling, i.graded]} rows={inHueOrder(graded).map((c) => [c.title, percent(c.current), percent(c.target), percent(c.needed && Math.max(0, c.needed)), percent(c.ceiling), percent(c.graded_weight)])} /> : <Targets rows={graded} />}
      {waiting.length > 0 && <p className="mt-3 text-sm text-ink-3">{i.noGrades(waiting.map((c) => c.title).join(', '))}</p>}
    </Question>
  )
}
