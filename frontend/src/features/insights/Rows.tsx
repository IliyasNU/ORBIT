import { type FocusEvent, type PointerEvent, type ReactNode, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import type { Schemas } from '@/api/client'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { useFormat } from '@/lib/format'
import { useWidth } from '@/lib/size'
import { type Fact, Legend, Tip } from './charts'
import { inHueOrder } from './TimeSplit'

export type Accuracy = Schemas['Accuracy']
export type Health = Schemas['CourseHealth']

/** Name, picture, value. Where there is little room the picture goes under the words. */
const columns = '@min-[740px]:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_128px]'

type RowProps = { hue: string; title: string; value: string; to?: string; label: string; facts: Fact[]; children: ReactNode; dot?: boolean }

function Row({ hue, title, value, to, label, facts, children, dot = true }: RowProps) {
  const [ref, width] = useWidth()
  const [on, setOn] = useState(false)
  const [tip, setTip] = useState(false)
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined)
  useEffect(() => () => clearTimeout(timer.current), [])
  // Everything important is written in the row, so the details wait until the pointer rests.
  const watch = {
    onPointerEnter: (e: PointerEvent) => { setOn(true); if (e.pointerType === 'mouse') timer.current = setTimeout(() => setTip(true), 350) },
    onPointerLeave: () => { clearTimeout(timer.current); setOn(false); setTip(false) },
    onFocus: (e: FocusEvent<HTMLElement>) => { if (e.currentTarget.matches(':focus-visible')) { setOn(true); setTip(true) } },
    onBlur: () => { setOn(false); setTip(false) },
  }
  const body = (
    <>
      <span className="flex min-w-0 items-center gap-2">{dot && <span className="size-2 shrink-0 rounded-full bg-hue" />}<span className="truncate">{title}</span></span>
      <span className="whitespace-nowrap text-right text-sm text-ink-2 tabular-nums @min-[740px]:order-3">{value}</span>
      <span className="relative col-span-2 block @min-[740px]:order-2 @min-[740px]:col-span-1">{children}</span>
    </>
  )
  const style = cx('-mx-2 grid min-h-9 grid-cols-[minmax(0,1fr)_auto] items-center gap-x-5 rounded-lg px-2 transition-colors @max-[740px]:py-1.5', columns, on && 'bg-hover')
  return (
    <div ref={ref} data-hue={hue} className="relative">
      {to ? <Link to={to} aria-label={label} className={style} {...watch}>{body}</Link> : <div role="img" aria-label={label} tabIndex={0} className={style} {...watch}>{body}</div>}
      {tip && <Tip x={width / 2} y={42} width={width} title={title} rows={facts} size={224} />}
    </div>
  )
}

const said = (title: string, facts: Fact[]) => `${title}: ${facts.map((x) => `${x.label} ${x.value}`).join(', ')}`

/** Exact in the middle, half and double at the edges: equal deviations look equal. `reach` is the edge in doublings. */
const place = (ratio: number, reach: number) => 50 + 50 * Math.max(-1, Math.min(1, Math.log2(ratio) / reach))

export function useRatio() {
  const a = useT().insights.accuracy
  return (r: number) => (Math.abs(r - 1) < 0.08 ? a.exact : r > 1 ? a.longer(r) : a.shorter(r))
}

export function Ratios({ rows }: { rows: Accuracy[] }) {
  const t = useT()
  const a = t.insights.accuracy
  const say = useRatio()
  const reach = rows.some((x) => Math.abs(Math.log2(x.ratio)) > 1.05) ? 2 : 1
  const courses = inHueOrder(rows.filter((x) => x.scope === 'course'))
  const kinds = rows.filter((x) => x.scope === 'kind').sort((x, y) => y.ratio - x.ratio)
  const one = (x: Accuracy) => {
    const title = x.scope === 'course' ? x.title : ((t.kinds as Record<string, string>)[x.key] ?? x.key)
    const facts = [{ label: a.real, value: say(x.ratio) }, { label: a.based, value: a.count(x.count) }]
    const at = place(x.ratio, reach)
    return (
      <Row key={x.key} hue={x.color} title={title} value={say(x.ratio)} to={x.scope === 'course' ? `/courses/${x.key}` : undefined} label={said(title, facts)} facts={facts} dot={x.scope === 'course'}>
        <span className="mx-1.5 block h-5">
          <span className="relative block h-full">
            <span className="absolute left-1/2 top-0 h-full w-px bg-line-strong @min-[740px]:-top-2 @min-[740px]:h-9" />
            {Math.abs(at - 50) > 6 && <span className="absolute top-1/2 h-0.5 -translate-y-1/2 bg-hue" style={{ left: `${Math.min(50, at)}%`, width: `${Math.abs(at - 50)}%` }} />}
            <span className="absolute top-1/2 size-2.5 -translate-1/2 rounded-full bg-hue ring-2 ring-canvas" style={{ left: `${at}%` }} />
          </span>
        </span>
      </Row>
    )
  }
  return (
    <div>
      {[{ name: a.courses, list: courses }, { name: a.kinds, list: kinds }].filter((x) => x.list.length).map((g, i) => (
        <div key={g.name} className={cx(i > 0 && 'mt-4')}>
          <h3 className="mb-0.5 text-sm text-ink-3">{g.name}</h3>
          {g.list.map(one)}
        </div>
      ))}
      <div className={cx('mt-1.5 grid gap-x-5 text-xs text-ink-3', columns)} aria-hidden>
        <span className="relative mx-1.5 flex justify-between whitespace-nowrap @min-[740px]:col-start-2"><span>{a.axis(2 ** reach)[0]}</span><span className="absolute left-1/2 -translate-x-1/2">{a.exactly}</span><span>{a.axis(2 ** reach)[1]}</span></span>
        <span className="w-32 @max-[740px]:hidden" />
      </div>
    </div>
  )
}

/** Points that are already earned, points that can still be earned and the target among them. */
export function useCourseWords() {
  const c = useT().insights.courses
  const f = useFormat()
  return (x: Health) => (x.target === null ? c.noTarget : x.needed === null ? '' : x.needed <= 0 ? c.enough : x.needed > 100 ? c.beyond(f.percent(x.ceiling)) : c.need(f.percent(x.needed)))
}

export function Targets({ rows }: { rows: Health[] }) {
  const t = useT()
  const f = useFormat()
  const c = t.insights.courses
  const say = useCourseWords()
  return (
    <div>
      <div className="mb-2"><Legend items={[{ mark: <span className="h-2 w-3 rounded-xs bg-ink-3" />, label: c.secured }, { mark: <span className="h-2 w-3 rounded-xs bg-ink-3 opacity-30" />, label: c.possible }, { mark: <span className="h-px w-3 bg-ink-4" />, label: c.lost }, { mark: <span className="h-3 w-0.5 rounded-full bg-ink" />, label: c.target }]} /></div>
      {inHueOrder(rows).map((x) => {
        const secured = ((x.current ?? 0) * x.graded_weight) / 100
        const facts: Fact[] = [
          { label: c.current, value: f.percent(x.current ?? 0) }, ...(x.target !== null ? [{ label: c.target, value: f.percent(x.target) }] : []),
          ...(x.target !== null && x.needed !== null ? [{ label: c.needed, value: x.needed <= 0 ? '0' : f.percent(x.needed) }] : []),
          { label: c.ceiling, value: f.percent(x.ceiling) }, { label: c.graded, value: f.percent(x.graded_weight) },
        ]
        return (
          <Row key={x.id} hue={x.color} title={x.title} value={say(x)} to={`/courses/${x.id}`} label={said(x.title, facts)} facts={facts}>
            <span className="relative my-1.5 block h-2">
              <span className="absolute inset-x-0 top-1/2 h-px bg-line-strong" />
              <span className="absolute inset-y-0 left-0 flex gap-0.5 bg-canvas" style={{ width: `${x.ceiling}%` }}>
                {secured > 0 && <span className="rounded-l-full bg-hue" style={{ flex: `${secured} 0 0` }} />}
                {x.ceiling - secured > 0.5 && <span className="rounded-r-full bg-hue opacity-30" style={{ flex: `${x.ceiling - secured} 0 0` }} />}
              </span>
              {x.target !== null && <span className="absolute -inset-y-1 w-0.5 -translate-x-1/2 rounded-full bg-ink ring-2 ring-canvas" style={{ left: `${x.target}%` }} />}
            </span>
          </Row>
        )
      })}
    </div>
  )
}
