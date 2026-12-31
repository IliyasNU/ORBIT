import {
  ArrowCounterClockwise, CalendarBlank, CheckCircle, Copy, CopySimple, Flag, FolderSimple, MinusCircle, Play, SkipForward, Trash,
} from '@phosphor-icons/react'
import { useMemo } from 'react'
import { useFocusActions } from '@/api/planner'
import { useCreateTask, useDeleteTasks, useDropTask, useToggleTask, useUpdateTask } from '@/api/tasks'
import type { Task } from '@/api/types'
import { useCourses, useProjects } from '@/app/session'
import { useT } from '@/i18n'
import { useToday } from '@/lib/now'
import { type MenuEntry, toast } from '@/ui'
import { quickDates } from './due'

export function useTaskMenu(task: Task, { onDeleted, focus: focusable = true }: { onDeleted?: () => void; focus?: boolean } = {}): MenuEntry[] {
  const t = useT()
  const today = useToday()
  const update = useUpdateTask()
  const drop = useDropTask()
  const remove = useDeleteTasks()
  const create = useCreateTask()
  const toggle = useToggleTask()
  const focus = useFocusActions()
  const courses = useCourses()
  const projects = useProjects()

  return useMemo<MenuEntry[]>(() => {
    const open = task.status === 'todo' || task.status === 'doing'
    const contexts: MenuEntry[] = [
      { type: 'check', label: t.tasks.noContext, checked: !task.course_id && !task.project_id, onSelect: () => update.mutate({ id: task.id, course_id: null, project_id: null }) },
      { type: 'separator' },
      ...courses.filter((c) => !c.archived).map((c): MenuEntry => ({ type: 'check', hue: c.color, label: c.title, checked: task.course_id === c.id, onSelect: () => update.mutate({ id: task.id, course_id: c.id, project_id: null }) })),
      ...projects.filter((p) => p.status === 'active').map((p): MenuEntry => ({ type: 'check', hue: p.color, label: p.title, checked: task.project_id === p.id, onSelect: () => update.mutate({ id: task.id, project_id: p.id, course_id: null }) })),
    ]
    return [
      open && { icon: CheckCircle, label: t.common.done, onSelect: () => toggle(task, true) },
      !open && { icon: ArrowCounterClockwise, label: t.tasks.reopen, onSelect: () => toggle(task, false) },
      open && focusable && { icon: Play, label: t.tasks.focus, onSelect: () => focus.start.mutate({ task_id: task.id }) },
      { type: 'separator' },
      {
        type: 'sub', icon: CalendarBlank, label: t.tasks.moveTo,
        items: [
          ...quickDates(today, t).map(([label, day]): MenuEntry => ({ type: 'check', label, checked: task.due_date === day, onSelect: () => update.mutate({ id: task.id, due_date: day }) })),
          { type: 'separator' },
          { type: 'check', label: t.dates.noDate, checked: !task.due_date, onSelect: () => update.mutate({ id: task.id, due_date: null, due_time: null }) },
        ],
      },
      {
        type: 'sub', icon: Flag, label: t.tasks.priority,
        items: [3, 2, 1, 0].map((p): MenuEntry => ({ type: 'check', label: t.priorities[p]!, checked: task.priority === p, onSelect: () => update.mutate({ id: task.id, priority: p }) })),
      },
      { type: 'sub', icon: FolderSimple, label: t.tasks.pickContext, items: contexts },
      { type: 'separator' },
      // Browsers keep the clipboard to pages with HTTPS and to this computer itself.
      !!navigator.clipboard && { icon: Copy, label: t.tasks.copyLink, onSelect: () => void navigator.clipboard.writeText(`${location.origin}/tasks/${task.id}`).then(() => toast.show(t.common.copied)) },
      {
        icon: CopySimple, label: t.tasks.duplicate,
        onSelect: () => {
          const { title, notes, kind, priority, due_date, due_time, estimate_min, course_id, project_id, milestone_id, component_id, tags, location: where, duration_min, energy, auto_plan } = task
          create.mutate({ title, notes, kind, priority, due_date, due_time, estimate_min, course_id, project_id, milestone_id, component_id, tags, location: where, duration_min, energy, auto_plan })
        },
      },
      open && !!task.rrule && { icon: SkipForward, label: t.tasks.skipOnce, onSelect: () => drop.mutate({ id: task.id }) },
      open && { icon: MinusCircle, label: t.tasks.drop, onSelect: () => drop.mutate({ id: task.id, forGood: true }) },
      { icon: Trash, label: t.common.delete, danger: true, onSelect: () => { remove.mutate([task.id]); onDeleted?.() } },
    ]
  }, [task, t, today, courses, projects, update, drop, remove, create, toggle, focus, focusable, onDeleted])
}
