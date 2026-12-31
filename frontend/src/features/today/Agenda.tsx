import { CheckCircle, DotsThree, MapPin, Play, PushPin, X } from '@phosphor-icons/react'
import { useState } from 'react'
import { useNavigate } from 'react-router'
import { useFinishBlock, useFocusActions, useSkipBlock } from '@/api/planner'
import { useToggleTask } from '@/api/tasks'
import type { Block, EventItem } from '@/api/types'
import { useContextOf } from '@/app/session'
import { useRunning } from './FocusPill'
import { blockKey, eventKey, splitTitle } from '@/features/plan/model'
import { useOpenTask } from '@/features/tasks/TaskRow'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { isoDay, minutesBetween, useFormat } from '@/lib/format'
import { useNow } from '@/lib/now'
import { Button, DurationField, IconButton, Menu, Popover, TaskCheck } from '@/ui'

export type Entry = { type: 'event'; start: Date; end: Date; event: EventItem } | { type: 'block'; start: Date; end: Date; block: Block }

export function entries(events: EventItem[], blocks: Block[]): Entry[] {
  return [
    ...events.filter((e) => !e.all_day).map((event): Entry => ({ type: 'event', start: new Date(event.start_at), end: new Date(event.end_at), event })),
    ...blocks.map((block): Entry => ({ type: 'block', start: new Date(block.start_at), end: new Date(block.end_at), block })),
  ].sort((a, b) => +a.start - +b.start || +a.end - +b.end)
}

const GAP = 45

export function Agenda({ rows }: { rows: Entry[] }) {
  const t = useT()
  const f = useFormat()
  const now = useNow()
  const [showPast, setShowPast] = useState(false)
  const settled = (e: Entry) => e.end <= now && (e.type === 'event' || e.block.status !== 'planned')
  const past = rows.filter(settled)
  const rest = rows.filter((e) => !settled(e))
  const next = rest.find((e) => e.start > now)
  const listed = showPast ? [...past, ...rest] : rest
  return (
    <div>
      {past.length > 0 && (
        <button type="button" onClick={() => setShowPast(!showPast)} className="tap mb-1 flex h-7 items-center text-sm text-ink-3 hover:text-ink">
          {showPast ? t.common.showLess : `${t.today.earlier} · ${past.length}`}
        </button>
      )}
      {!rest.length && <p className="py-2 text-ink-2">{t.today.nothingLeft}</p>}
      <ol>
        {listed.map((e, i) => {
          const before = listed[i - 1]
          const from = before && before.end > now ? before.end : before ? (e.start > now && before.end < now ? now : before.end) : null
          const gap = from ? minutesBetween(from, e.start) : 0
          return (
            <li key={e.type === 'event' ? e.event.id + e.event.occurrence : e.block.id}>
              {gap >= GAP && e.start > now && (
                <div className="flex h-8 items-center pl-29.75 text-sm text-ink-3">{t.today.free(f.duration(gap))}</div>
              )}
              <AgendaRow entry={e} now={now} next={e === next} />
            </li>
          )
        })}
      </ol>
    </div>
  )
}

function AgendaRow({ entry: e, now, next }: { entry: Entry; now: Date; next: boolean }) {
  const t = useT()
  const f = useFormat()
  const nav = useNavigate()
  const contextOf = useContextOf()
  const { show } = useOpenTask()
  const toggle = useToggleTask()
  const item = e.type === 'event' ? e.event : e.block
  const context = contextOf(item)
  const [title, detail] = e.type === 'event' ? splitTitle(item.title, context) : [item.title]
  const hue = context?.hue ?? item.color ?? 'slate'
  const current = e.start <= now && e.end > now
  const over = e.end <= now
  const asking = e.type === 'block' && over && e.block.status === 'planned'
  const wait = next ? minutesBetween(now, e.start) : 0
  const taskId = e.type === 'event' ? e.event.task_id : e.block.task_id
  const sub = [
    current ? t.today.until(f.time(e.end)) : next && wait < 180 ? t.today.inMinutes(f.duration(Math.max(1, wait))) : null,
    context && !item.title.startsWith(context.title) ? context.name : detail ?? (e.type === 'event' && e.event.kind !== 'event' ? t.kinds[e.event.kind as 'class'] : null),
  ].filter(Boolean)

  return (
    <div
      data-item={e.type === 'event' ? eventKey(e.event) : blockKey(e.block)} data-hue={hue} onClick={() => (taskId ? show(taskId) : nav(`/plan?date=${isoDay(e.start)}${e.type === 'event' ? `&event=${e.event.id}` : ''}`))}
      className={cx('group/row relative -mx-2 flex min-h-13 items-center gap-3 rounded-lg px-2 py-1.5 transition-colors hover:bg-hover', over && e.type === 'event' && 'text-ink-3')}
    >
      <span className={cx('w-23 shrink-0 text-sm tabular-nums', current ? 'font-medium text-sun-ink' : 'text-ink-3')}>{f.range(e.start, e.end)}</span>
      <span className={cx('h-8 w-0.75 shrink-0 rounded-full', e.type === 'event' ? 'bg-hue' : 'shadow-[inset_0_0_0_1px_var(--hue)]', over && 'opacity-40')} />
      <div className="min-w-0 flex-1">
        {/* The whole row answers a click; the title is there for the keyboard. */}
        <button type="button" className={cx('block max-w-full truncate rounded-sm text-left', current && 'font-medium')}>{title}</button>
        {asking ? <DidItHappen block={e.block} /> : <div className="flex min-w-0 items-center gap-1.5 text-sm text-ink-3">
          <span className="truncate">{sub.join(' · ')}</span>
          {e.type === 'event' && e.event.location && <span className="flex max-w-[70%] shrink-0 items-center gap-1 truncate">{sub.length > 0 && '·'}<MapPin size={12} className="shrink-0" />{e.event.location}</span>}
          {e.type === 'block' && e.block.pinned && <PushPin size={11} className="shrink-0" aria-label={t.plan.pinned} />}
        </div>}
      </div>
      {e.type === 'block' && !asking && <BlockActions block={e.block} current={current} />}
      {e.type === 'event' && taskId && <span className="flex touch:-m-2 touch:p-2" onClick={(x) => x.stopPropagation()}><TaskCheck done={e.event.done} label={item.title} onChange={(d) => toggle({ id: taskId }, d)} /></span>}
    </div>
  )
}

/** A block whose time has passed asks one question, below its title so that the title stays readable. */
function DidItHappen({ block }: { block: Block }) {
  const t = useT()
  const finish = useFinishBlock()
  const skip = useSkipBlock()
  const answer = 'rounded-md px-1.5 py-0.5 text-ink-2 transition-colors hover:bg-active hover:text-ink touch:min-h-10 touch:px-2.5'
  return (
    <div className="-ml-0.5 flex min-w-0 flex-wrap items-center gap-x-0.5 text-sm" onClick={(e) => e.stopPropagation()}>
      <span className="mr-1 pl-0.5 text-ink-3">{t.today.unconfirmed}</span>
      <button type="button" onClick={() => finish.mutate({ id: block.id })} className={cx(answer, 'font-medium text-ink')}>{t.today.yes}</button>
      <Popover trigger={<button type="button" className={answer}>{t.today.partly}</button>}>
        <DurationField value={null} label={t.today.howLong} placeholder={t.tasks.estimateHint} onChange={(m) => m && finish.mutate({ id: block.id, minutes: m })} className="w-40" />
      </Popover>
      <button type="button" onClick={() => skip.mutate(block.id)} className={answer}>{t.today.no}</button>
    </div>
  )
}

function BlockActions({ block, current }: { block: Block; current: boolean }) {
  const t = useT()
  const f = useFormat()
  const running = useRunning(block.task_id)
  const focus = useFocusActions()
  const finish = useFinishBlock()
  const skip = useSkipBlock()
  const toggle = useToggleTask()
  if (block.status === 'done') return <TaskCheck done label={block.title} disabled />
  if (block.status === 'skipped') return null
  return (
    <div className="flex items-center gap-1" onClick={(e) => e.stopPropagation()}>
      {running !== null && <span className="flex h-7 items-center gap-1.5 text-sm text-sun-ink tabular-nums"><span className="size-1.5 rounded-full bg-sun" />{t.today.running(f.duration(running))}</span>}
      {block.task_id && running === null && (
        <span className={cx(!current && 'hidden group-hover/row:block group-focus-within/row:block touch:hidden')}>
          <Button size="sm" variant={current ? 'primary' : 'ghost'} icon={Play} onClick={() => focus.start.mutate({ block_id: block.id })}>{t.today.startFocus}</Button>
        </span>
      )}
      <Menu
        items={[
          { icon: CheckCircle, label: t.today.markDone, onSelect: () => finish.mutate({ id: block.id }) },
          block.task_id ? { icon: CheckCircle, label: `${t.today.markDone}: ${t.kinds.task.toLowerCase()}`, onSelect: () => toggle({ id: block.task_id! }, true) } : null,
          { icon: X, label: t.today.skip, onSelect: () => skip.mutate(block.id) },
        ]}
      >
        <IconButton icon={DotsThree} weight="bold" size="sm" label={t.common.more} className="hidden aria-expanded:grid group-hover/row:grid group-focus-within/row:grid touch:grid" />
      </Menu>
    </div>
  )
}
