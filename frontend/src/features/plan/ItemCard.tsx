import { ArrowUpRight, CheckCircle, Clock, MapPin, PencilSimple, Play, PushPin, PushPinSlash, Trash, X } from '@phosphor-icons/react'
import { useState } from 'react'
import { Link } from 'react-router'
import { useDeleteBlock, useDeleteEvent, useEditDraft, useFinishBlock, useFocusActions, useMoveBlock, useSkipBlock } from '@/api/planner'
import { useToggleTask } from '@/api/tasks'
import { useContextOf } from '@/app/session'
import { useT } from '@/i18n'
import { isoMoment, isoTime, useFormat } from '@/lib/format'
import { Button, DatePicker, IconButton, TimeField } from '@/ui'
import { describeRule } from '../tasks/recurrence'
import type { Item } from './model'
import { ScopeDialog } from './Scope'

type Reason = { code: string; days?: number; part?: number; of?: number; name?: string }

export function useReasonText() {
  const t = useT()
  const f = useFormat()
  const r = t.plan.reasons
  return (x: Reason, due?: string | null): string | null => {
    switch (x.code) {
      case 'deadline': return due ? r.due(f.day(due)) : r.deadline(x.days ?? 0)
      case 'spread': return r.spread(x.part ?? 1, x.of ?? 1)
      case 'weekly': return r.weekly(x.name ?? '')
      default: return (r as unknown as Record<string, string>)[x.code] ?? null
    }
  }
}

/** What a click on the calendar shows: facts, the reason, and the few things one would want to do. */
export function ItemCard({ item, proposalId, onClose, onEdit, onOpenTask }: { item: Item; proposalId?: string; onClose: () => void; onEdit: () => void; onOpenTask: (id: string) => void }) {
  const t = useT()
  const f = useFormat()
  const contextOf = useContextOf()
  const reason = useReasonText()
  const move = useMoveBlock()
  const removeBlock = useDeleteBlock()
  const finish = useFinishBlock()
  const skip = useSkipBlock()
  const focus = useFocusActions()
  const editDraft = useEditDraft()
  const removeEvent = useDeleteEvent()
  const toggle = useToggleTask()
  const [asking, setAsking] = useState(false)
  const { block, draft, event } = item
  const source = block ?? draft ?? event!
  const context = contextOf(source)
  const taskId = block?.task_id ?? draft?.task_id ?? event?.task_id
  const reasons = ((block?.reasons ?? draft?.reasons ?? []) as Reason[]).map((r) => reason(r, block?.due_date ?? draft?.due_date)).filter(Boolean)
  const past = item.end <= new Date()
  const act = (fn: () => void) => () => { fn(); onClose() }

  const setTime = (day: string | null, from: string, to: string) => {
    if (!day) return
    const start = new Date(`${day}T${from}`)
    let end = new Date(`${day}T${to}`)
    if (end <= start) end = new Date(end.getTime() + 86_400_000)
    const body = { start_at: isoMoment(start), end_at: isoMoment(end) }
    if (block) move.mutate({ id: block.id, ...body })
    if (draft && proposalId) editDraft.mutate({ id: proposalId, key: draft.key, ...body })
  }
  const day = isoMoment(item.start).slice(0, 10)

  return (
    <div data-hue={item.hue} className="w-75">
      <div className="flex items-start gap-2 px-4 pb-1 pt-3.5">
        <div className="min-w-0 flex-1">
          <div className="font-medium">{item.title}{item.detail && ` · ${item.detail}`}</div>
          {context && context.title !== item.title && <Link to={context.link} className="mt-0.5 flex items-center gap-1.5 text-sm text-ink-2 hover:text-ink"><span className="size-1.5 rounded-full bg-hue" />{context.title}</Link>}
        </div>
        <IconButton icon={X} size="sm" label={t.common.close} onClick={onClose} className="-mr-1.5 -mt-0.5" />
      </div>
      <div className="flex flex-col gap-1 px-4 pb-3 text-ink-2">
        {(block && block.status === 'planned') || draft ? (
          <div className="-ml-2 flex items-center gap-1">
            <DatePicker value={day} clearable={false} onChange={(d) => setTime(d, isoTime(item.start), isoTime(item.end))}><Button size="sm" variant="ghost" className="px-2">{f.weekdayShort(item.start)}, {f.dayShort(item.start)}</Button></DatePicker>
            <TimeField required value={isoTime(item.start)} label={t.plan.event.starts} onChange={(v) => v && setTime(day, v, isoTime(new Date(new Date(`${day}T${v}`).getTime() + (+item.end - +item.start))))} className="h-7! w-14 px-1! text-center text-sm!" />
            <span className="text-ink-3">–</span>
            <TimeField required value={isoTime(item.end)} label={t.plan.event.ends} onChange={(v) => v && setTime(day, isoTime(item.start), v)} className="h-7! w-14 px-1! text-center text-sm!" />
          </div>
        ) : (
          <div className="flex items-center gap-2 text-sm"><Clock size={14} className="text-ink-3" />{f.weekdayShort(item.start)}, {f.dayShort(item.start)}, {f.range(item.start, item.end)}</div>
        )}
        {event?.location && <div className="flex items-center gap-2 text-sm"><MapPin size={14} className="text-ink-3" />{event.location}</div>}
        {event?.rrule && <div className="text-sm text-ink-3">{describeRule(event.rrule, t, f)}</div>}
        {event?.readonly && <div className="text-sm text-ink-3">{t.plan.event.external}</div>}
        {event?.notes && <p className="mt-1 line-clamp-4 whitespace-pre-wrap text-sm">{event.notes}</p>}
        {reasons.length > 0 && <ul className="mt-1 border-l-2 border-hue-line pl-2.5 text-sm">{reasons.map((r) => <li key={r}>{r}</li>)}</ul>}
      </div>
      <div className="flex items-center gap-1 border-t border-line p-1.5">
        {block && !past && block.status === 'planned' && block.task_id && <Button size="sm" variant="ghost" icon={Play} onClick={act(() => focus.start.mutate({ block_id: block.id }))}>{t.today.startFocus}</Button>}
        {block && block.status === 'planned' && <Button size="sm" variant="ghost" icon={CheckCircle} onClick={act(() => finish.mutate({ id: block.id }))}>{t.today.markDone}</Button>}
        {block && past && block.status === 'planned' && <Button size="sm" variant="ghost" onClick={act(() => skip.mutate(block.id))}>{t.today.no}</Button>}
        {event && taskId && !event.done && <Button size="sm" variant="ghost" icon={CheckCircle} onClick={act(() => toggle({ id: taskId }, true))}>{t.today.markDone}</Button>}
        <span className="flex-1" />
        {taskId && <IconButton icon={ArrowUpRight} label={t.plan.openTask} onClick={act(() => onOpenTask(taskId))} />}
        {block && block.status === 'planned' && !past && <IconButton icon={block.pinned ? PushPinSlash : PushPin} label={block.pinned ? t.plan.unpin : t.plan.pin} onClick={act(() => move.mutate({ id: block.id, pinned: !block.pinned }))} />}
        {block && block.status !== 'done' && <IconButton icon={Trash} label={t.plan.removeBlock} onClick={act(() => removeBlock.mutate(block))} />}
        {draft && proposalId && <Button size="sm" variant="ghost" icon={X} onClick={act(() => editDraft.mutate({ id: proposalId, key: draft.key, remove: true }))}>{t.plan.removeBlock}</Button>}
        {event && !event.readonly && !event.task_id && <><IconButton icon={PencilSimple} label={t.plan.event.edit} onClick={onEdit} /><IconButton icon={Trash} label={t.common.delete} onClick={() => (event.recurring ? setAsking(true) : act(() => removeEvent.mutate({ event, scope: 'all' }))())} /></>}
      </div>
      {asking && event && <ScopeDialog question={t.plan.event.scopeDelete} onClose={() => setAsking(false)} onPick={(scope) => { setAsking(false); removeEvent.mutate({ event, scope }); onClose() }} />}
    </div>
  )
}
