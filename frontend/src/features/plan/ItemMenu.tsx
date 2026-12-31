import { ArrowUpRight, CheckCircle, PencilSimple, Play, PushPin, PushPinSlash, Trash, X } from '@phosphor-icons/react'
import { lazy, type ReactNode, Suspense, useState } from 'react'
import { useDeleteBlock, useDeleteEvent, useEditDraft, useFinishBlock, useFocusActions, useMoveBlock, useSkipBlock } from '@/api/planner'
import { useOpenTasks } from '@/api/tasks'
import type { EventItem } from '@/api/types'
import { useT } from '@/i18n'
import { ContextMenu, type MenuEntry, useSubject } from '@/ui'
import { useMenuOfTask } from '../tasks/TaskArea'
import type { Item } from './model'
import { ScopeDialog } from './Scope'

const EventDialog = lazy(() => import('./EventDialog').then((m) => ({ default: m.EventDialog })))

const GROUND = 'ground:'
const subjectOf = (el: Element, at: { x: number; y: number }) =>
  el.closest<HTMLElement>('[data-item]')?.dataset.item ?? (el.closest('[data-ground]') ? `${GROUND}${at.x},${at.y}` : null)

/**
 * The context menu of everything that stands in a schedule: what can be done with this piece of time, then what can be done with its task.
 * `ground` is the menu of the free time between, `hold: false` leaves the long press to dragging.
 */
export function ItemMenu({ items, proposalId, onOpen, ground, hold, children }: {
  items: Item[]; proposalId?: string; onOpen: (item: Item) => void; ground?: (x: number, y: number) => MenuEntry[]; hold?: boolean; children: ReactNode
}) {
  const t = useT()
  const [subject, handlers] = useSubject(subjectOf, { hold })
  const [open, setOpen] = useState(false)
  const [editing, setEditing] = useState<EventItem | null>(null)
  const [asking, setAsking] = useState<EventItem | null>(null)
  const move = useMoveBlock()
  const removeBlock = useDeleteBlock()
  const finish = useFinishBlock()
  const skip = useSkipBlock()
  const focus = useFocusActions()
  const editDraft = useEditDraft()
  const removeEvent = useDeleteEvent()

  const item = subject ? items.find((i) => i.key === subject) : undefined
  const { block, draft, event } = item ?? {}
  // Blocks know only the id of their task. With the tasks at hand the menu opens complete and does not grow under the pointer.
  useOpenTasks()
  const [first, ...task] = useMenuOfTask(block?.task_id ?? draft?.task_id ?? event?.task_id, open, { focus: !block })

  const entries = (): MenuEntry[] => {
    if (subject?.startsWith(GROUND)) { const [x, y] = subject.slice(GROUND.length).split(',').map(Number); return ground?.(x!, y!) ?? [] }
    if (!item) return []
    const own: MenuEntry[] = []
    if (block) {
      const planned = block.status === 'planned'
      const past = item.end <= new Date()
      own.push(
        planned && !past && !!block.task_id && { icon: Play, label: t.tasks.focus, onSelect: () => focus.start.mutate({ block_id: block.id }) },
        planned && { icon: CheckCircle, label: t.today.markDone, onSelect: () => finish.mutate({ id: block.id }) },
        planned && { icon: X, label: past ? t.today.no : t.today.skip, onSelect: () => skip.mutate(block.id) },
        planned && !past && { icon: block.pinned ? PushPinSlash : PushPin, label: block.pinned ? t.plan.unpin : t.plan.pin, onSelect: () => move.mutate({ id: block.id, pinned: !block.pinned }) },
        block.status !== 'done' && { icon: Trash, label: t.plan.removeBlock, onSelect: () => removeBlock.mutate(block) },
      )
    }
    if (draft && proposalId) own.push({ icon: Trash, label: t.plan.removeBlock, onSelect: () => editDraft.mutate({ id: proposalId, key: draft.key, remove: true }) })
    if (event && !event.task_id) {
      own.push(
        !event.all_day && { icon: ArrowUpRight, label: t.common.open, onSelect: () => onOpen(item) },
        !event.readonly && { icon: PencilSimple, label: t.plan.event.edit, onSelect: () => setEditing(event) },
        !event.readonly && { icon: Trash, danger: true, label: t.common.delete, onSelect: () => (event.recurring ? setAsking(event) : removeEvent.mutate({ event, scope: 'all' })) },
      )
    }
    const mine = own.filter(Boolean)
    // Time and task can both be done or taken away, so the menu says where the one ends and the other begins.
    return [first, ...mine, ...(task.length ? [...(mine.length ? [{ type: 'separator' }, { type: 'label', label: t.kinds.task }] satisfies MenuEntry[] : []), ...task] : [])]
  }
  const list = entries()

  return (
    <>
      <ContextMenu items={list} disabled={!list.some(Boolean)} onOpenChange={setOpen}><div className="contents" {...handlers}>{children}</div></ContextMenu>
      {editing && <Suspense><EventDialog event={editing} onClose={() => setEditing(null)} /></Suspense>}
      {asking && <ScopeDialog question={t.plan.event.scopeDelete} onClose={() => setAsking(null)} onPick={(scope) => { removeEvent.mutate({ event: asking, scope }); setAsking(null) }} />}
    </>
  )
}
