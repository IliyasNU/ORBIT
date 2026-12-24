import { useMutation, useQuery } from '@tanstack/react-query'
import { queryClient, refresh } from '@/app/query'
import { t } from '@/i18n'
import { fmt } from '@/lib/format'
import { toast } from '@/ui/Feedback'
import { data, http, type Schemas } from './client'
import { keys, TASK_VIEWS } from './keys'
import { findTask, patchTasks } from './tasks'
import type { Milestone, Project, ProjectDetail, Task, TaskCreate, TaskPatch } from './types'

export type Column = Schemas['Column']
export type ProjectPatch = Partial<Omit<Project, 'id'>>
type Parsed = Schemas['CaptureOut']

const at = (id: string) => ({ params: { path: { project_id: id } } })
const CHANGE = ['project-change'] as const
/** Several quick changes refresh once, after the last of them, so that an older answer never flashes in between. */
const settle = (...names: string[]) => { if (queryClient.isMutating({ mutationKey: CHANGE }) <= 1) void refresh(...names) }
const settleTasks = () => settle(...TASK_VIEWS)
const settleProject = () => settle('project', 'projects', 'goals', 'plan-status', 'forecast')
const hold = (id: string) => queryClient.cancelQueries({ queryKey: keys.project(id) })

/** New rows are shown before the server has named them. React keeps the first name, so nothing is mounted twice. */
const aliases = new Map<string, string>()
export const keyOf = (id: string) => aliases.get(id) ?? id
export const isDraft = (id: string) => id.startsWith('new-')
let serial = 0

function editDetail(id: string, change: (d: ProjectDetail) => ProjectDetail) {
  const before = queryClient.getQueryData<ProjectDetail>(keys.project(id))
  if (before) queryClient.setQueryData(keys.project(id), change(before))
  return () => { if (before) queryClient.setQueryData(keys.project(id), before) }
}

// --- projects

export const useProject = (id: string) => useQuery({ queryKey: keys.project(id), queryFn: () => data(http.GET('/api/projects/{project_id}', at(id))) })

export const useCreateProject = () =>
  useMutation({
    mutationFn: (body: Partial<Schemas['ProjectCreate']> & { title: string }) => data(http.POST('/api/projects', { body: body as never })),
    onSuccess: (project) => {
      queryClient.setQueryData<ProjectDetail>(keys.project(project.id), { project, milestones: [], tasks: [] })
      queryClient.setQueryData<Project[]>(keys.projects, (old) => old && [...old, project])
    },
  })

export const useUpdateProject = () =>
  useMutation({
    mutationKey: CHANGE,
    mutationFn: ({ id, ...body }: ProjectPatch & { id: string }) => data(http.PATCH('/api/projects/{project_id}', { ...at(id), body: body as never })),
    onMutate: async ({ id, ...body }) => {
      await Promise.all([hold(id), queryClient.cancelQueries({ queryKey: keys.projects })])
      const list = queryClient.getQueryData<Project[]>(keys.projects)
      queryClient.setQueryData<Project[]>(keys.projects, (old) => old?.map((p) => (p.id === id ? { ...p, ...body } : p)))
      const undo = editDetail(id, (d) => ({ ...d, project: { ...d.project, ...body } }))
      return () => { queryClient.setQueryData(keys.projects, list); undo() }
    },
    onError: (_e, _v, rollback) => rollback?.(),
    onSettled: settleProject,
  })

export const useReorderProject = () =>
  useMutation({
    mutationKey: CHANGE,
    mutationFn: ({ id, after, before }: { id: string; after: string | null; before: string | null; position: number }) => data(http.POST('/api/projects/reorder', { body: { id, after, before, set_milestone: false } })),
    onMutate: async ({ id, position }) => {
      await queryClient.cancelQueries({ queryKey: keys.projects })
      const list = queryClient.getQueryData<Project[]>(keys.projects)
      queryClient.setQueryData<Project[]>(keys.projects, (old) => old?.map((p) => (p.id === id ? { ...p, position } : p)).sort((a, b) => a.position - b.position))
      return () => queryClient.setQueryData(keys.projects, list)
    },
    onError: (_e, _v, rollback) => rollback?.(),
    onSettled: () => settle('projects'),
  })

export const useDeleteProject = () =>
  useMutation({
    mutationKey: CHANGE,
    mutationFn: ({ id }: { id: string; title: string }) => data(http.DELETE('/api/projects/{project_id}', at(id))),
    onMutate: async ({ id }) => {
      await queryClient.cancelQueries({ queryKey: keys.projects })
      const list = queryClient.getQueryData<Project[]>(keys.projects)
      queryClient.setQueryData<Project[]>(keys.projects, (old) => old?.filter((p) => p.id !== id))
      return () => queryClient.setQueryData(keys.projects, list)
    },
    onError: (_e, _v, rollback) => rollback?.(),
    onSuccess: (_d, { id, title }) => {
      const all = () => refresh('project', 'projects', ...TASK_VIEWS)
      toast.undo(t().common.deleted(title), () => void data(http.POST('/api/projects/{project_id}/restore', at(id))).then(all, toast.error))
      queryClient.removeQueries({ queryKey: keys.project(id) })
    },
    onSettled: () => settle('projects', 'tasks', 'today', 'blocks', 'plan-status', 'forecast', 'goals'),
  })

/** Board columns. `keep` names cards that stay in a column whose meaning changes: they follow the column, not the other way round. */
export const useSaveColumns = (projectId: string) =>
  useMutation({
    mutationKey: CHANGE,
    mutationFn: async ({ columns, keep }: { columns: Column[]; keep?: { ids: string[]; column: string } }) => {
      await data(http.PATCH('/api/projects/{project_id}', { ...at(projectId), body: { columns } as never }))
      if (keep?.ids.length) await data(http.PATCH('/api/tasks/bulk', { body: { ids: keep.ids, patch: { column_id: keep.column } as never } }))
    },
    onMutate: async ({ columns, keep }) => {
      await hold(projectId)
      const status = columns.find((c) => c.id === keep?.column)?.status
      const staying = new Set(keep?.ids)
      return editDetail(projectId, (d) => ({ ...d, project: { ...d.project, columns }, tasks: status ? d.tasks.map((x) => (staying.has(x.id) ? { ...x, column_id: keep!.column, status } : x)) : d.tasks }))
    },
    onError: (_e, _v, rollback) => rollback?.(),
    onSettled: settleTasks,
  })

// --- milestones

export const useSaveMilestone = (projectId: string) =>
  useMutation({
    mutationKey: CHANGE,
    mutationFn: ({ id, ...body }: Partial<Milestone>) =>
      id
        ? data(http.PATCH('/api/milestones/{milestone_id}', { params: { path: { milestone_id: id } }, body: body as never }))
        : data(http.POST('/api/projects/{project_id}/milestones', { ...at(projectId), body: body as never })),
    onMutate: async ({ id, ...body }) => {
      await hold(projectId)
      const temp = `new-${++serial}`
      const undo = editDetail(projectId, (d) => ({
        ...d,
        milestones: (id
          ? d.milestones.map((m) => (m.id === id ? { ...m, ...body } : m))
          : [...d.milestones, { id: temp, project_id: projectId, title: '', summary: '', due_date: null, position: (d.milestones.at(-1)?.position ?? 0) + 1, ...body }]
        ).sort((a, b) => a.position - b.position),
      }))
      return { undo, temp }
    },
    onError: (_e, _v, ctx) => ctx?.undo(),
    onSuccess: (saved, { id }, ctx) => {
      if (id) return
      aliases.set(saved.id, ctx.temp)
      editDetail(projectId, (d) => ({ ...d, milestones: d.milestones.map((m) => (m.id === ctx.temp ? saved : m)) }))
    },
    onSettled: () => settle('project'),
  })

export const useDeleteMilestone = (projectId: string) =>
  useMutation({
    mutationKey: CHANGE,
    mutationFn: (m: Milestone) => data(http.DELETE('/api/milestones/{milestone_id}', { params: { path: { milestone_id: m.id } } })),
    onMutate: async (m) => {
      await hold(projectId)
      const inside = (queryClient.getQueryData<ProjectDetail>(keys.project(projectId))?.tasks ?? []).filter((x) => x.milestone_id === m.id).map((x) => x.id)
      const undo = editDetail(projectId, (d) => ({ ...d, milestones: d.milestones.filter((x) => x.id !== m.id), tasks: d.tasks.map((x) => (x.milestone_id === m.id ? { ...x, milestone_id: null } : x)) }))
      return { undo, inside }
    },
    onError: (_e, _v, ctx) => ctx?.undo(),
    onSuccess: (_d, m, { inside }) => {
      const restore = async () => {
        const again = await data(http.POST('/api/projects/{project_id}/milestones', { ...at(projectId), body: { title: m.title, summary: m.summary, due_date: m.due_date, position: m.position } }))
        if (inside.length) await data(http.PATCH('/api/tasks/bulk', { body: { ids: inside, patch: { milestone_id: again.id } as never } }))
        await refresh('project')
      }
      toast.undo(t().projects.milestoneRemoved(m.title), () => void restore().catch(toast.error), inside.length ? t().projects.milestoneTasksStay : undefined)
    },
    onSettled: settleTasks,
  })

// --- tasks inside a project

type NewTask = Partial<TaskCreate> & { text: string; parsed?: Parsed }

function draftTask(projectId: string, { text, parsed, ...body }: NewTask, tasks: Task[]): Task {
  const now = new Date().toISOString()
  return {
    id: `new-${++serial}`, title: parsed?.title || text.trim(), notes: '', kind: 'task', status: 'todo', priority: parsed?.priority ?? 0, due_date: parsed?.due_date ?? null, due_time: parsed?.due_time ?? null, start_date: null,
    duration_min: null, location: '', estimate_min: parsed?.estimate_min ?? null, spent_min: 0, auto_plan: true, energy: null, area_id: null, course_id: null, component_id: null, project_id: projectId, milestone_id: null,
    goal_id: null, parent_id: null, column_id: null, score: null, max_score: null, rrule: null, tags: [], position: Math.max(0, ...tasks.map((x) => x.position)) + 1, completed_at: null, created_at: now, updated_at: now,
    expected_min: parsed?.estimate_min ?? 45, planned_min: 0, next_block: null, depends_on: [], blocked: false, subtasks_done: 0, subtasks_total: 0, ...body,
  } as Task
}

/** Adds a task written in plain words. It appears at once; dates and durations are understood on the way. */
export const useAddTask = (project: Pick<Project, 'id' | 'kind'>) =>
  useMutation({
    mutationKey: CHANGE,
    mutationFn: async ({ text, parsed, ...body }: NewTask) => {
      const p = parsed ?? (await data(http.POST('/api/capture/parse', { body: { text } })))
      return data(http.POST('/api/tasks', {
        body: {
          title: p.title || text.trim(), kind: project.kind === 'roadmap' && p.kind === 'task' ? 'step' : p.type === 'event' ? 'task' : p.kind, due_date: p.due_date ?? p.start?.slice(0, 10) ?? null, due_time: p.due_time, start_date: p.start_date,
          estimate_min: p.estimate_min, priority: p.priority, tags: p.tags, rrule: p.rrule, project_id: project.id, ...body,
        } as never,
      }))
    },
    onMutate: async (body) => {
      await hold(project.id)
      const temp = draftTask(project.id, body, queryClient.getQueryData<ProjectDetail>(keys.project(project.id))?.tasks ?? [])
      const undo = editDetail(project.id, (d) => ({ ...d, tasks: [...d.tasks, temp] }))
      return { undo, temp }
    },
    onError: (_e, _v, ctx) => ctx?.undo(),
    onSuccess: (task, _v, { temp }) => {
      aliases.set(task.id, temp.id)
      editDetail(project.id, (d) => ({ ...d, tasks: d.tasks.map((x) => (x.id === temp.id ? task : x)) }))
    },
    onSettled: settleTasks,
  })

const finish = (id: string) => data(http.POST('/api/tasks/{task_id}/complete', { params: { path: { task_id: id } } }))
type Finished = Awaited<ReturnType<typeof finish>>

function takeBack(done: Finished[]) {
  return Promise.all(done.map((out) => data(http.POST('/api/tasks/{task_id}/reopen', { params: { path: { task_id: out.task.id } }, body: { restore: out.released, remove_task_id: out.next_task?.id ?? null, subtasks: out.closed } }))))
}

export type Move = { task: Task; after: string | null; before: string | null; position: number; column?: Column; milestone?: string | null }

/** Moves a task to another place, column or milestone. Dropping it into a finishing column completes it like the checkbox does. */
export const useMoveTask = (projectId: string) =>
  useMutation({
    mutationKey: CHANGE,
    mutationFn: async ({ task, after, before, column, milestone }: Move) => {
      const done = column?.status === 'done' && (task.status === 'todo' || task.status === 'doing') ? await finish(task.id) : null
      await data(http.POST('/api/tasks/reorder', { body: { id: task.id, after, before, column_id: column?.id ?? null, milestone_id: milestone ?? null, set_milestone: milestone !== undefined } }))
      return done
    },
    onMutate: async ({ task, position, column, milestone }) => {
      await hold(projectId)
      return patchTasks([task.id], (x) => ({
        ...x, position, ...(milestone !== undefined && { milestone_id: milestone }),
        ...(column && { column_id: column.id, ...(column.status !== x.status && !(column.status === 'done' && x.status === 'dropped') && { status: column.status, completed_at: column.status === 'done' ? new Date().toISOString() : null }) }),
      }))
    },
    onError: (_e, _v, rollback) => rollback?.(),
    onSuccess: (done, { task }) => {
      if (!done) return
      const d = t().tasks
      const facts = [done.released_min >= 10 && d.released(fmt().duration(done.released_min)), done.unblocked.length > 0 && d.unblocked(done.unblocked.length)].filter(Boolean)
      const undo = async () => {
        await takeBack([done])
        await data(http.PATCH('/api/tasks/{task_id}', { params: { path: { task_id: task.id } }, body: { column_id: task.column_id, position: task.position, milestone_id: task.milestone_id } as never }))
        await refresh(...TASK_VIEWS)
      }
      toast.undo(d.completed(task.title), () => void undo().catch(toast.error), facts.join(' · ') || undefined)
    },
    onSettled: settleTasks,
  })

/** One change for many tasks, with an undo that gives every task its own previous value back. */
export const useEditTasks = () =>
  useMutation({
    mutationKey: CHANGE,
    mutationFn: async ({ ids, patch }: { ids: string[]; patch: TaskPatch }) => {
      if (patch.status !== 'done') { await data(http.PATCH('/api/tasks/bulk', { body: { ids, patch: patch as never } })); return null }
      // The optimistic change sets no completion time, so its absence tells which of them were still open.
      const done = await Promise.all(ids.filter((id) => !findTask(id)?.completed_at).map(finish))
      if (patch.column_id) await data(http.PATCH('/api/tasks/bulk', { body: { ids, patch: { column_id: patch.column_id } as never } }))
      return done
    },
    onMutate: ({ ids, patch }) => {
      const fields = Object.keys(patch) as (keyof TaskPatch)[]
      const before = new Map<string, string[]>()
      for (const id of ids) {
        const task = findTask(id)
        if (!task) continue
        const old = JSON.stringify(Object.fromEntries(fields.map((k) => [k, task[k as keyof Task]])))
        before.set(old, [...(before.get(old) ?? []), id])
      }
      return { rollback: patchTasks(ids, (x) => ({ ...x, ...patch }) as Task), before }
    },
    onError: (_e, _v, ctx) => ctx?.rollback(),
    onSuccess: (done, { ids }, { before }) => {
      const undo = async () => {
        if (done) await takeBack(done)
        for (const [old, same] of before) await data(http.PATCH('/api/tasks/bulk', { body: { ids: same, patch: JSON.parse(old) as never } }))
        await refresh(...TASK_VIEWS)
      }
      toast.undo(t().projects.changed(ids.length), () => void undo().catch(toast.error))
    },
    onSettled: settleTasks,
  })

export const useGoals = () => useQuery({ queryKey: keys.goals, queryFn: () => data(http.GET('/api/goals')) })
