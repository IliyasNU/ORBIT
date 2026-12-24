import { DotsThree, Flag, LinkSimpleBreak, ListChecks, Repeat } from '@phosphor-icons/react'
import { differenceInCalendarDays } from 'date-fns'
import { memo, type ReactNode } from 'react'
import { useSearchParams } from 'react-router'
import { useDeleteTasks, useToggleTask, useUpdateTask } from '@/api/tasks'
import type { Task } from '@/api/types'
import { useContextOf } from '@/app/session'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { toDate, useFormat } from '@/lib/format'
import { useToday } from '@/lib/now'
import { ContextMenu, DatePicker, IconButton, Menu, TaskCheck, Tooltip } from '@/ui'
import { dueLabel } from './due'
import { useTaskMenu } from './useTaskMenu'

/** Opens a task in the side panel without leaving the current screen. */
export function useOpenTask() {
  const [params, setParams] = useSearchParams()
  const open = params.get('task')
  return {
    open,
    show: (id: string | null) =>
      setParams((p) => {
        const next = new URLSearchParams(p)
        if (id) next.set('task', id)
        else next.delete('task')
        return next
      }, { replace: open !== null }),
  }
}

/** Arrow keys walk through every row on the screen, across groups. */
export function focusRow(from: HTMLElement, delta: number) {
  const rows = [...document.querySelectorAll<HTMLElement>('[data-row]')]
  rows[rows.indexOf(from) + delta]?.focus()
}

export const Priority = ({ value, className }: { value: number; className?: string }) => {
  const t = useT()
  if (value < 2) return null
  return <Flag size={13} weight={value === 3 ? 'fill' : 'regular'} aria-label={t.priorities[value]} className={cx('shrink-0 text-ink-2', className)} />
}

export const TaskRow = memo(function TaskRow({
  task, hideContext, hideDue, selected, onSelect, lead, trailing, stacked,
}: { task: Task; hideContext?: boolean; hideDue?: boolean; stacked?: boolean; selected?: boolean; onSelect?: (id: string, e: { shift: boolean; mod: boolean }) => boolean; lead?: ReactNode; trailing?: ReactNode }) {
  const t = useT()
  const f = useFormat()
  const today = useToday()
  const contextOf = useContextOf()
  const { open, show } = useOpenTask()
  const toggle = useToggleTask()
  const remove = useDeleteTasks()
  const update = useUpdateTask()
  const menu = useTaskMenu(task)
  const context = contextOf(task)
  const closed = task.status === 'done' || task.status === 'dropped'
  const due = dueLabel(task, f, today)
  const diff = task.due_date ? differenceInCalendarDays(toDate(task.due_date), today) : null

  return (
    <ContextMenu items={menu}>
      <div
        data-row data-hue={context?.hue} tabIndex={0} aria-label={task.title}
        onClick={(e) => { if (!onSelect?.(task.id, { shift: e.shiftKey, mod: e.metaKey || e.ctrlKey })) show(open === task.id ? null : task.id) }}
        onKeyDown={(e) => {
          if (e.target !== e.currentTarget) return
          const key = e.code
          if (key === 'ArrowDown' || key === 'KeyJ') { e.preventDefault(); focusRow(e.currentTarget, 1) }
          else if (key === 'ArrowUp' || key === 'KeyK') { if (e.metaKey || e.ctrlKey) return; e.preventDefault(); focusRow(e.currentTarget, -1) }
          else if (key === 'Enter') show(task.id)
          else if (key === 'Space') { e.preventDefault(); toggle(task, !closed) }
          else if (key === 'Backspace' || key === 'Delete') { e.preventDefault(); remove.mutate([task.id]) }
        }}
        className={cx(
          'group/row relative -mx-2 flex min-h-9 items-center gap-3 rounded-lg px-2 outline-offset-[-2px] transition-colors hover:bg-hover touch:min-h-11',
          (selected || open === task.id) && 'bg-active hover:bg-active',
        )}
      >
        {lead}
        <span className={cx('flex', stacked && 'self-start pt-1.5')}><TaskCheck done={task.status === 'done'} dropped={task.status === 'dropped'} doing={task.status === 'doing'} label={task.title} onChange={(d) => toggle(task, d)} /></span>
        {stacked ? (
          <div className="min-w-0 flex-1 py-1.5">
            <div className={cx('line-clamp-2 transition-colors duration-300', closed && 'text-ink-3')}>{task.title}<Priority value={closed ? 0 : task.priority} className="ml-1.5 inline align-[-1px]" /></div>
            <div className="mt-0.5 truncate text-sm text-ink-3 tabular-nums">
              {[!hideContext && context?.short, !closed && (task.due_time ? (task.on_day || task.kind === 'quiz' || task.kind === 'exam' ? t.tasks.at : t.tasks.by)(task.due_time.slice(0, 5)) : task.window !== 'any' && t.tasks.windows[task.window]), !closed && task.estimate_min && f.duration(task.expected_min)].filter(Boolean).join(' · ')}
            </div>
          </div>
        ) : <>
        <div className="flex min-w-0 flex-1 items-center gap-2 py-1.5">
          <span className={cx('min-w-0 truncate transition-colors duration-300', closed && 'text-ink-3', task.status === 'dropped' && 'line-through', task.blocked && !closed && 'text-ink-2')}>{task.title}</span>
          <Priority value={closed ? 0 : task.priority} />
          {task.rrule && <Repeat size={13} className="shrink-0 text-ink-4" aria-label={t.tasks.repeat} />}
          {task.blocked && !closed && <Tooltip label={t.tasks.waitingFor(task.depends_on?.length ?? 1)}><LinkSimpleBreak size={13} className="shrink-0 text-ink-4" /></Tooltip>}
          {(task.subtasks_total ?? 0) > 0 && (
            <span className="inline-flex shrink-0 items-center gap-1 text-xs text-ink-3 tabular-nums"><ListChecks size={13} />{task.subtasks_done}/{task.subtasks_total}</span>
          )}
        </div>
        <div className="flex shrink-0 items-center gap-4 text-sm text-ink-3 tabular-nums">
          {trailing}
          {!hideContext && (context || !hideDue) && (
            <span className="flex w-22 items-center gap-1.5 max-lg:w-auto max-lg:max-w-24">{context && <><span className="size-1.5 shrink-0 rounded-full bg-hue" /><span className="truncate">{context.short}</span></>}</span>
          )}
          <span className="w-17 text-right max-lg:hidden">{!closed && task.estimate_min ? f.duration(task.expected_min) : ''}</span>
          {!hideDue && !closed && (
            <DatePicker value={task.due_date} time={task.due_time} withTime align="end" onChange={(d, time) => update.mutate({ id: task.id, due_date: d, due_time: time })}>
              <button
                type="button" onClick={(e) => e.stopPropagation()} aria-label={due ? `${t.tasks.due}: ${due}` : t.tasks.due}
                className={cx('tap -mr-1 min-w-29 rounded-sm px-1 py-0.5 text-right hover:bg-active hover:text-ink max-md:min-w-0', diff === 0 && 'text-sun-ink', !due && 'opacity-0 focus-visible:opacity-100 group-hover/row:opacity-100 max-md:hidden')}
              >
                {due ?? t.tasks.due}
              </button>
            </DatePicker>
          )}
          {!hideDue && closed && task.completed_at && <span>{f.dayShort(task.completed_at)}</span>}
        </div>
        <Menu items={menu}>
          <IconButton icon={DotsThree} size="sm" weight="bold" label={t.common.more} onClick={(e) => e.stopPropagation()} className="absolute! -right-6.5 opacity-0 focus-visible:opacity-100 aria-expanded:opacity-100 group-hover/row:opacity-100 max-md:hidden" />
        </Menu>
        </>}
      </div>
    </ContextMenu>
  )
})
