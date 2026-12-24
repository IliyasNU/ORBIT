import { Archive, CheckCircle, Circle, Columns, FlagCheckered, FunnelSimple, Kanban, MapTrifold, Notebook, PauseCircle, PencilSimple, PlayCircle, Stack, Trash } from '@phosphor-icons/react'
import { useNavigate } from 'react-router'
import { data, http } from '@/api/client'
import { type Column, useDeleteProject, useEditTasks, useMoveTask, useUpdateProject } from '@/api/projects'
import type { Milestone, Project, Task } from '@/api/types'
import { refresh } from '@/app/query'
import { useT } from '@/i18n'
import { type MenuEntry, toast } from '@/ui'
import { useTaskMenu } from '../tasks/useTaskMenu'
import { columnOf } from './model'

export const kindIcon = { project: Kanban, roadmap: MapTrifold }

/** Opens the page with notes and creates it on the first visit. */
export function useNotes(p: Project) {
  const nav = useNavigate()
  return async () => {
    if (p.page_id) { nav(`/p/${p.page_id}`); return }
    try {
      const page = await data(http.POST('/api/pages', { body: { title: p.title, icon: 'notebook', project_id: p.id, kind: 'page' } }))
      await data(http.PATCH('/api/projects/{project_id}', { params: { path: { project_id: p.id } }, body: { page_id: page.id } as never }))
      void refresh('project', 'projects', 'pages')
      nav(`/p/${page.id}`)
    } catch (error) { toast.error(error) }
  }
}

export function useProjectMenu(p: Project, { onRename, onFilter, onColumns, onDeleted }: { onRename?: () => void; onFilter?: () => void; onColumns?: () => void; onDeleted?: () => void } = {}): MenuEntry[] {
  const t = useT()
  const update = useUpdateProject()
  const remove = useDeleteProject()
  const notes = useNotes(p)
  const set = (status: Project['status']) => () => update.mutate({ id: p.id, status })
  const page = !!onColumns
  return [
    onRename && { icon: PencilSimple, label: t.common.rename, shortcut: 'F2', onSelect: onRename },
    onFilter && { icon: FunnelSimple, label: t.projects.filter.label, onSelect: onFilter },
    onColumns && { icon: Columns, label: t.projects.columns.edit, onSelect: onColumns },
    page && { icon: Notebook, label: p.page_id ? t.projects.openNotes : t.projects.createNotes, onSelect: () => void notes() },
    page && !!p.page_id && { icon: Notebook, label: t.projects.detachNotes, onSelect: () => update.mutate({ id: p.id, page_id: null }) },
    { type: 'separator' },
    p.status !== 'active' && { icon: PlayCircle, label: t.projects.resume, onSelect: set('active') },
    p.status === 'active' && { icon: PauseCircle, label: t.projects.pause, onSelect: set('paused') },
    (p.status === 'active' || p.status === 'paused') && { icon: FlagCheckered, label: t.projects.finish, onSelect: set('done') },
    p.status !== 'archived' && { icon: Archive, label: t.projects.archive, onSelect: set('archived') },
    { type: 'separator' },
    { icon: Trash, danger: true, label: t.projects.delete[p.kind], onSelect: () => { onDeleted?.(); remove.mutate({ id: p.id, title: p.title }) } },
  ]
}

/** The menu of a task, with the places it can go to inside its project. */
export function useStepMenu(task: Task, project: Project, milestones: Milestone[], extra: MenuEntry[] = []): MenuEntry[] {
  const t = useT()
  const base = useTaskMenu(task)
  const edit = useEditTasks()
  const move = useMoveTask(project.id)
  const column = columnOf(task, project.columns)
  const cut = base.findIndex((x) => !!x && x.type === 'separator') + 1
  const toColumn = (c: Column) => move.mutate({ task, after: null, before: null, position: task.position, column: c })
  return [
    ...base.slice(0, cut),
    ...extra,
    { type: 'sub', icon: Columns, label: t.projects.columns.column, items: project.columns.map((c) => ({ type: 'check', label: c.name, checked: c.id === column?.id, onSelect: () => { if (c.id !== column?.id) toColumn(c) } })) },
    milestones.length > 0 && {
      type: 'sub', icon: Stack, label: t.projects.milestone,
      items: [
        ...milestones.map((m): MenuEntry => ({ type: 'check', label: m.title, checked: task.milestone_id === m.id, onSelect: () => edit.mutate({ ids: [task.id], patch: { milestone_id: m.id } }) })),
        { type: 'separator' },
        { type: 'check', label: t.projects.noMilestone, checked: !task.milestone_id, onSelect: () => edit.mutate({ ids: [task.id], patch: { milestone_id: null } }) },
      ],
    },
    ...base.slice(cut),
  ]
}
export const statusIcon = { todo: Circle, doing: PlayCircle, done: CheckCircle }
