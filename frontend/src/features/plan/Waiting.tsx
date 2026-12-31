import { X } from '@phosphor-icons/react'
import { useMemo } from 'react'
import { useOpenTasks } from '@/api/tasks'
import type { Task } from '@/api/types'
import { useContextOf } from '@/app/session'
import { useT } from '@/i18n'
import { useFormat } from '@/lib/format'
import { useToday } from '@/lib/now'
import { IconButton } from '@/ui'
import { dueLabel } from '../tasks/due'
import { useOpenTask } from '../tasks/TaskRow'

/** Open work that has no time yet, nearest deadlines first. */
export function useWaiting(): Task[] {
  const { data: tasks = [] } = useOpenTasks()
  return useMemo(() => tasks
    .filter((x) => !x.parent_id && !x.blocked && x.expected_min - x.spent_min - (x.planned_min ?? 0) >= 15 && (x.due_date || x.priority > 0 || x.project_id))
    .sort((a, b) => (a.due_date ?? '9').localeCompare(b.due_date ?? '9') || b.priority - a.priority || a.position - b.position), [tasks])
}

export function Waiting({ tasks, onDrag, onClose }: { tasks: Task[]; onDrag: (task: Task, hue: string, e: React.PointerEvent) => void; onClose: () => void }) {
  const t = useT()
  const f = useFormat()
  const today = useToday()
  const contextOf = useContextOf()
  const { show } = useOpenTask()
  return (
    <aside className="flex w-68 shrink-0 flex-col border-l border-line">
      <div className="flex h-11 shrink-0 items-center justify-between pl-4 pr-2">
        <h2 className="text-section">{t.plan.unplannedTitle}</h2>
        <IconButton icon={X} size="sm" label={t.common.close} onClick={onClose} />
      </div>
      <p className="px-4 pb-2 text-sm text-ink-3">{tasks.length ? t.plan.unplannedHint : t.plan.unplannedEmpty}</p>
      <div className="scroll-area min-h-0 flex-1 px-2 pb-4">
        {tasks.slice(0, 60).map((x) => {
          const c = contextOf(x)
          return (
            <div
              key={x.id} data-task={x.id} data-hue={c?.hue ?? 'slate'} role="button" tabIndex={0} onPointerDown={(e) => onDrag(x, c?.hue ?? 'slate', e)} onClick={() => show(x.id)} onKeyDown={(e) => e.key === 'Enter' && show(x.id)}
              className="flex cursor-grab items-start gap-2.5 rounded-lg px-2 py-1.5 hover:bg-hover active:cursor-grabbing"
            >
              <span className="mt-1.5 size-2 shrink-0 rounded-full bg-hue" />
              <div className="min-w-0 flex-1">
                <div className="line-clamp-2">{x.title}</div>
                <div className="text-sm text-ink-3 tabular-nums">{[f.duration(x.expected_min - x.spent_min - (x.planned_min ?? 0)), dueLabel(x, f, today)].filter(Boolean).join(' · ')}</div>
              </div>
            </div>
          )
        })}
      </div>
    </aside>
  )
}
