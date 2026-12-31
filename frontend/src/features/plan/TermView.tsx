import { CalendarDots, UploadSimple } from '@phosphor-icons/react'
import { addDays, isSameMonth } from 'date-fns'
import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router'
import { useForecast } from '@/api/planner'
import type { Forecast } from '@/api/types'
import { useContextOf, useTerms } from '@/app/session'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { toDate, useFormat } from '@/lib/format'
import { useGrowing } from '@/lib/growing'
import { useToday } from '@/lib/now'
import { useWidth } from '@/lib/size'
import { Button, Empty, HUES, Segmented, Skeleton } from '@/ui'
import { TaskRow } from '../tasks/TaskRow'
import { crowded } from './model'

type Week = Forecast['weeks'][number]
type Series = { id: string; title: string; hue: string; norm: boolean }


export function TermView({ onWeek }: { onWeek: (d: Date) => void }) {
  const t = useT()
  const nav = useNavigate()
  const { data } = useForecast()
  const [table, setTable] = useState(false)
  const [picked, setPicked] = useState<string | null>(null)
  const list = useRef<HTMLDivElement>(null)
  const contextOf = useContextOf()
  const series = useMemo<Series[]>(() => {
    const ids = new Set((data?.weeks ?? []).flatMap((w) => Object.keys(w.by_group)))
    return [...ids].map((id) => {
      const c = contextOf({ course_id: id, project_id: id })
      return { id, title: c?.title ?? t.plan.term.other, hue: c?.hue ?? 'slate', norm: !!data?.flexible?.includes(id) }
    }).sort((a, b) => Number(a.norm) - Number(b.norm) || HUES.indexOf(a.hue as never) - HUES.indexOf(b.hue as never) || a.title.localeCompare(b.title))
  }, [data, contextOf, t])

  const { limit, more, reveal } = useGrowing(data?.weeks.reduce((n, w) => n + w.deadlines.length, 0) ?? 0, 50)
  // The picked week may still lie below what has been drawn.
  const [jump, setJump] = useState(0)
  // biome-ignore lint: every tap on a bar counts, also a second one on the same week
  useEffect(() => { if (picked) list.current?.querySelector(`[data-week="${picked}"]`)?.scrollIntoView({ behavior: 'smooth', block: 'start' }) }, [jump])

  if (!data) return <div className="scroll-area flex-1 px-4 md:px-10"><div className="mx-auto max-w-240 pt-8"><Skeleton className="h-6 w-56" /><Skeleton className="mt-6 h-56 w-full" /></div></div>
  if (!data.weeks.some((w) => w.demand > 0) && !data.tasks.length) {
    return <Empty icon={CalendarDots} title={t.plan.term.empty} text={t.plan.term.emptyText}><Button variant="primary" icon={UploadSimple} onClick={() => nav('/import')}>{t.nav.import}</Button></Empty>
  }
  const heavy = data.weeks.filter(crowded).length
  const upTo = (week: Week) => data.weeks.slice(0, data.weeks.indexOf(week)).reduce((n, w) => n + w.deadlines.length, 0)
  const pick = (w: Week) => { reveal(upTo(w)); setPicked(w.week); setJump((x) => x + 1) }

  return (
    <div ref={list} className="scroll-area flex-1 px-4 pb-20 md:px-10">
      <div className="mx-auto max-w-240">
        <div className="flex items-start justify-between gap-4 pt-4">
          <div>
            <h2 className="text-section">{t.plan.term.title}</h2>
            <p className="text-ink-2">{heavy ? t.plan.term.crunch(heavy) : t.plan.term.calm}.{series.some((s) => s.norm) && ` ${t.plan.term.normText}`}</p>
          </div>
          <Segmented size="sm" label={t.plan.term.title} value={table ? 'table' : 'chart'} onChange={(v) => setTable(v === 'table')} options={[{ value: 'chart', label: t.plan.term.chart }, { value: 'table', label: t.plan.term.table }]} />
        </div>
        {table ? <LoadTable weeks={data.weeks} series={series} /> : <LoadChart weeks={data.weeks} series={series} picked={picked} onPick={pick} />}
        <div className="mt-10">
          {data.weeks.filter((w) => upTo(w) < limit).map((w) => <WeekRow key={w.week} week={w} tasks={data.tasks} active={picked === w.week} onOpen={() => onWeek(toDate(w.week))} />)}
          {more}
        </div>
      </div>
    </div>
  )
}

function WeekRow({ week, tasks, active, onOpen }: { week: Week; tasks: Forecast['tasks']; active: boolean; onOpen: () => void }) {
  const t = useT()
  const f = useFormat()
  const today = useToday()
  const terms = useTerms()
  const start = toDate(week.week)
  const mine = tasks.filter((x) => week.deadlines.includes(x.id))
  const now = today >= start && today < addDays(start, 7)
  const pause = terms.flatMap((x) => x.breaks ?? []).find((b) => toDate(b.start) < addDays(start, 7) && toDate(b.end) >= start)
  if (!mine.length && !now && !pause) return null
  return (
    <section data-week={week.week} className={cx('grid scroll-mt-4 gap-x-6 border-t border-line py-3 md:grid-cols-[180px_1fr]', active && 'bg-hover')}>
      <button type="button" onClick={onOpen} className="self-start py-1.5 text-left max-md:flex max-md:items-baseline max-md:gap-3">
        <div className={cx('font-medium', now && 'text-sun-ink')}>{f.span(start, addDays(start, 6))}</div>
        <div className="text-sm text-ink-3 tabular-nums">{f.hours(week.demand)}{crowded(week) && ` · ${t.plan.term.busy.toLowerCase()}`}</div>
        {pause && <div className="text-sm text-ink-3">{pause.name || t.plan.term.breakName}</div>}
      </button>
      <div className="min-w-0">{mine.length ? mine.map((x) => <TaskRow key={x.id} task={x} />) : <p className="py-2 text-ink-3">{t.plan.term.nothing}</p>}</div>
    </section>
  )
}

const H = 190
const AXIS = 40

function LoadChart({ weeks, series, picked, onPick }: { weeks: Week[]; series: Series[]; picked: string | null; onPick: (w: Week) => void }) {
  const t = useT()
  const f = useFormat()
  const today = useToday()
  const [ref, width] = useWidth()
  const [hover, setHover] = useState<number | null>(null)
  const top = Math.max(...weeks.map((w) => Math.max(w.demand, w.capacity)), 60)
  const unit = [60, 120, 300, 600, 1200].find((u) => top / u <= 4.5) ?? 1800
  const max = Math.ceil(top / unit) * unit
  const y = (m: number) => H - (m / max) * H
  const plot = Math.max(0, width - AXIS)
  const step = plot / weeks.length
  const bar = Math.min(24, step * 0.56)
  const shown = hover !== null ? weeks[hover] : null
  // Capacity differs between weeks, so it is a stepped reference line rather than a straight one.
  const line = weeks.map((w, i) => `${i ? 'L' : 'M'}${AXIS + i * step} ${y(w.capacity)}H${AXIS + (i + 1) * step}`).join('')
  const full = Math.max(...weeks.map((w) => w.capacity))
  const widest = weeks.findLastIndex((w) => w.capacity === full)
  return (
    <figure className="mt-5">
      <div className="mb-3 flex flex-wrap gap-x-4 gap-y-1 text-sm text-ink-2">
        {series.map((s) => <span key={s.id} data-hue={s.hue} className="flex items-center gap-1.5"><span className={cx('size-2.5 rounded-xs', s.norm ? 'bg-hue-soft shadow-[inset_0_0_0_1px_var(--hue-line)]' : 'bg-hue')} />{s.title}{s.norm && <span className="text-ink-3">({t.plan.term.norm})</span>}</span>)}
        <span className="flex items-center gap-1.5"><svg width="16" height="2" aria-hidden><path d="M0 1H16" stroke="var(--ink-3)" strokeWidth="1.5" strokeDasharray="5 3" /></svg>{t.plan.term.capacity}</span>
      </div>
      <div ref={ref} className="relative" onPointerLeave={() => setHover(null)}>
        {width > 0 && (
          <svg width={width} height={H + 26} role="group" aria-label={t.plan.term.title} className="block overflow-visible">
            {Array.from({ length: max / unit + 1 }, (_, i) => i * unit).map((m) => (
              <g key={m}><line x1={AXIS} x2={width} y1={y(m)} y2={y(m)} stroke={m ? 'var(--line)' : 'var(--line-strong)'} /><text x={AXIS - 8} y={y(m) + 4} textAnchor="end" className="fill-ink-3 text-[12px] tabular-nums">{m / 60}</text></g>
            ))}
            {weeks.map((w, i) => {
              const x = AXIS + i * step + (step - bar) / 2
              const start = toDate(w.week)
              const now = today >= start && today < addDays(start, 7)
              let at = 0
              const parts = series.filter((s) => (w.by_group[s.id] ?? 0) > 0)
              const month = i === 0 || !isSameMonth(start, toDate(weeks[i - 1]!.week))
              // In a narrow chart the name of the month gives way to "now" beside it.
              const label = now ? t.plan.term.today : month && !(step < 44 && i === 1) ? f.monthShort(start) : ''
              return (
                <g key={w.week} role="button" tabIndex={0} aria-label={`${label} ${f.span(start, addDays(start, 6))}: ${f.hours(w.demand)} / ${f.hours(w.capacity)}`.trim()} onPointerEnter={() => setHover(i)} onFocus={() => setHover(i)} onBlur={() => setHover(null)} onClick={() => onPick(w)} onKeyDown={(e) => e.key === 'Enter' && onPick(w)} className="outline-none">
                  <rect x={AXIS + i * step} y={0} width={step} height={H + 24} fill={hover === i || picked === w.week ? 'var(--hover)' : 'transparent'} rx={6} />
                  {parts.map((s, k) => {
                    const m = w.by_group[s.id]!
                    const y1 = y(at + m)
                    const h = Math.max(1, y(at) - y1 - (k ? 2 : 0))
                    at += m
                    const r = k === parts.length - 1 ? Math.min(4, h) : 0
                    return <path key={s.id} data-hue={s.hue} fill={s.norm ? 'var(--hue-soft)' : 'var(--hue)'} stroke={s.norm ? 'var(--hue-line)' : undefined} d={`M${x} ${y1 + h}V${y1 + r}q0 ${-r} ${r} ${-r}h${bar - 2 * r}q${r} 0 ${r} ${r}V${y1 + h}Z`} />
                  })}
                  {label && <text x={AXIS + i * step + step / 2} y={H + 18} textAnchor="middle" className={cx('text-[12px]', now ? 'fill-sun-ink font-medium' : 'fill-ink-3')}>{label}</text>}
                </g>
              )
            })}
            <path d={line} fill="none" stroke="var(--ink-3)" strokeWidth={1.5} strokeDasharray="6 4" className="pointer-events-none" />
            {full > 0 && <text x={AXIS + (widest + 1) * step} y={y(full) - 6} textAnchor="end" className="pointer-events-none fill-ink-2 text-[12px]">{t.plan.term.capacity} {f.hours(full)}</text>}
          </svg>
        )}
        {shown && hover !== null && (
          <div className="pointer-events-none absolute z-20 w-60 rounded-lg bg-raised p-3 text-sm shadow-pop" style={{ left: Math.min(Math.max(0, AXIS + (hover + 0.5) * step - 120), Math.max(0, width - 240)), top: H + 30 }}>
            <div className="mb-1.5 font-medium">{f.span(toDate(shown.week), addDays(toDate(shown.week), 6))}</div>
            {series.filter((s) => shown.by_group[s.id]).reverse().map((s) => <div key={s.id} data-hue={s.hue} className="flex items-center gap-2 py-0.5"><span className="h-0.75 w-3 rounded-full bg-hue" /><span className="min-w-0 flex-1 truncate text-ink-2">{s.title}</span><span className="font-medium tabular-nums">{f.hours(shown.by_group[s.id]!)}</span></div>)}
            <div className="mt-1.5 flex justify-between border-t border-line pt-1.5 text-ink-2"><span>{t.plan.term.capacity}</span><span className="font-medium text-ink tabular-nums">{f.hours(shown.capacity)}</span></div>
            {shown.deadlines.length > 0 && <div className="flex justify-between text-ink-2"><span>{t.plan.term.deadlines}</span><span className="font-medium text-ink tabular-nums">{shown.deadlines.length}</span></div>}
          </div>
        )}
      </div>
    </figure>
  )
}

function LoadTable({ weeks, series }: { weeks: Week[]; series: Series[] }) {
  const t = useT()
  const f = useFormat()
  return (
    <div className="mt-5 overflow-x-auto">
      <table className="w-full text-sm tabular-nums">
        <thead className="text-ink-3"><tr className="border-b border-line">
          <th className="py-2 pr-4 text-left font-normal">{t.plan.views.week}</th>
          {series.map((s) => <th key={s.id} data-hue={s.hue} className="max-w-32 px-2 py-2 text-right font-normal"><span className="inline-flex max-w-full items-center gap-1.5"><span className="size-2 shrink-0 rounded-xs bg-hue" /><span className="truncate">{s.title}</span></span></th>)}
          <th className="px-2 py-2 text-right font-normal">{t.plan.term.demand}</th><th className="py-2 pl-2 text-right font-normal">{t.plan.term.capacity}</th>
        </tr></thead>
        <tbody>
          {weeks.map((w) => (
            <tr key={w.week} className="border-b border-line last:border-0">
              <td className="whitespace-nowrap py-1.5 pr-4">{f.span(toDate(w.week), addDays(toDate(w.week), 6))}</td>
              {series.map((s) => <td key={s.id} className="px-2 text-right text-ink-2">{w.by_group[s.id] ? f.hours(w.by_group[s.id]!) : ''}</td>)}
              <td className="px-2 text-right font-medium">{f.hours(w.demand)}</td><td className="pl-2 text-right text-ink-2">{f.hours(w.capacity)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
