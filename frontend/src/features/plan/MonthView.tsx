import { addDays, isSameDay, isSameMonth } from 'date-fns'
import type { EventItem, Task } from '@/api/types'
import { useContextOf } from '@/app/session'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { isoDay, useFormat } from '@/lib/format'
import { useToday } from '@/lib/now'
import { useCompact } from '@/ui'
import { weeksOf } from './layout'
import { eventKey } from './model'

const FIT = 4

/** Month: exams, one-off events and deadlines. Weekly classes are left out, they would only add noise. */
export function MonthView({ first, month, events, tasks, onDay, onTask }: { first: Date; month: Date; events: EventItem[]; tasks: Task[]; onDay: (d: Date, event?: string) => void; onTask: (id: string) => void }) {
  const t = useT()
  const f = useFormat()
  const today = useToday()
  const compact = useCompact()
  const contextOf = useContextOf()
  const weeks = weeksOf(month, first)
  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="grid shrink-0 grid-cols-7 border-b border-line">
        {Array.from({ length: 7 }, (_, i) => <span key={i} className="px-2.5 py-1.5 text-sm text-ink-3">{f.weekdayShort(addDays(first, i))}</span>)}
      </div>
      <div className="grid min-h-0 flex-1 grid-cols-7" style={{ gridTemplateRows: `repeat(${weeks}, minmax(0, 1fr))` }}>
        {Array.from({ length: weeks * 7 }, (_, i) => {
          const d = addDays(first, i)
          const key = isoDay(d)
          const rows = [
            ...events.filter((e) => !(e.recurring && e.kind === 'class') && isoDay(new Date(e.start_at)) <= key && isoDay(new Date(+new Date(e.end_at) - 1)) >= key)
              .map((e) => ({ key: eventKey(e) as string | undefined, id: e.id + e.occurrence, title: e.title, hue: contextOf(e)?.hue ?? e.color ?? 'slate', time: e.all_day ? '' : f.time(e.start_at), task: e.task_id, event: e.id as string | undefined, solid: true })),
            ...tasks.filter((x) => x.due_date === key && !events.some((e) => e.task_id === x.id)).map((x) => ({ key: undefined, id: x.id, title: x.title, hue: contextOf(x)?.hue ?? 'slate', time: x.due_time?.slice(0, 5) ?? '', task: x.id as string | null | undefined, event: undefined, solid: false })),
          ]
          const inside = isSameMonth(d, month)
          return (
            <div key={key} onClick={() => onDay(d)} className={cx('min-h-0 min-w-0 overflow-hidden border-line p-1 transition-colors hover:bg-hover', i % 7 > 0 && 'border-l', i >= 7 && 'border-t')}>
              <button type="button" aria-label={rows.length ? `${f.full(d)}: ${rows.map((r) => r.title).join(', ')}` : f.full(d)} className={cx('mb-0.5 block rounded-sm px-1 text-left text-sm tabular-nums', !inside ? 'text-ink-4' : isSameDay(d, today) ? 'font-semibold text-sun-ink' : 'text-ink-2')}>{d.getDate()}</button>
              {compact ? (
                <div className="flex flex-wrap gap-0.75 px-1">{rows.slice(0, 6).map((r) => <span key={r.id} data-hue={r.hue} className="size-1.5 rounded-full bg-hue" />)}</div>
              ) : (
                <>
                  {rows.slice(0, rows.length > FIT ? FIT - 1 : FIT).map((r) => (
                    <button
                      key={r.id} type="button" data-hue={r.hue} data-item={r.key} data-task={r.key ? undefined : r.task} title={r.title} onClick={(e) => { e.stopPropagation(); if (r.task) onTask(r.task); else onDay(d, r.event) }}
                      className={cx('mb-0.5 flex h-5 w-full min-w-0 items-center gap-1.5 rounded-sm px-1.5 text-left text-xs', r.solid ? 'bg-hue-soft text-hue-ink' : 'text-ink-2 hover:text-ink')}
                    >
                      {!r.solid && <span className="size-1.5 shrink-0 rounded-full bg-hue" />}
                      <span className="truncate">{r.title}</span>
                    </button>
                  ))}
                  {rows.length > FIT && <div className="px-1.5 text-xs text-ink-3">+{rows.length - FIT + 1} {t.common.more.toLowerCase()}</div>}
                </>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}
