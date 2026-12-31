import { useMemo } from 'react'
import { keepPreviousData, useMutation, useQuery } from '@tanstack/react-query'
import { refresh, queryClient } from '@/app/query'
import { t } from '@/i18n'
import { fmt } from '@/lib/format'
import { toast } from '@/ui/Feedback'
import { data, http } from './client'
import { keys, TASK_VIEWS } from './keys'
import type { Task, TaskCreate, TaskPatch } from './types'

export const useOpenTasks = () =>
  useQuery({ queryKey: keys.tasks('open'), queryFn: () => data(http.GET('/api/tasks', { params: { query: { status: 'open' } } })) })
export const useDoneTasks = (enabled = true) =>
  useQuery({ queryKey: keys.tasks('done'), enabled, queryFn: () => data(http.GET('/api/tasks', { params: { query: { status: 'done', limit: 200 } } })) })

/** Everything due in these days, also what is finished: a deadline that has been met does not vanish from the calendar. */
export function useDeadlines(from: string, to: string): Task[] {
  const { data: open } = useOpenTasks()
  const { data: done } = useQuery({
    queryKey: [...keys.tasks('done'), from, to], placeholderData: keepPreviousData,
    queryFn: () => data(http.GET('/api/tasks', { params: { query: { status: 'done', due_from: from, due_to: to } } })),
  })
  return useMemo(() => { const known = new Set(open?.map((x) => x.id)); return [...(open ?? []), ...(done ?? []).filter((x) => !known.has(x.id))] }, [open, done])
}

export function useTask(id: string | null) {
  return useQuery({
    queryKey: keys.task(id ?? ''),
    enabled: !!id,
    queryFn: () => data(http.GET('/api/tasks/{task_id}', { params: { path: { task_id: id! } } })),
    placeholderData: () => findTask(id ?? ''),
  })
}

const isTask = (v: unknown): v is Task => !!v && typeof v === 'object' && 'expected_min' in v && 'id' in v

/** Visits every task inside a cached response, whatever its shape. */
function mapTasks<T>(value: T, fn: (t: Task) => Task | null, depth = 0): T {
  if (depth > 4 || value === null || typeof value !== 'object') return value
  if (Array.isArray(value)) {
    let changed = false
    const out: unknown[] = []
    for (const item of value) {
      const next = isTask(item) ? fn(item) : mapTasks(item, fn, depth + 1)
      if (next !== item) changed = true
      if (next !== null || item === null) out.push(next)
    }
    return (changed ? out : value) as T
  }
  if (isTask(value)) return (fn(value) ?? value) as T
  let copy: Record<string, unknown> | null = null
  for (const [k, v] of Object.entries(value as Record<string, unknown>)) {
    const next = mapTasks(v, fn, depth + 1)
    if (next !== v) copy = { ...(copy ?? (value as Record<string, unknown>)), [k]: next }
  }
  return (copy ?? value) as T
}

const TASK_CACHES = new Set(['tasks', 'task', 'course', 'project', 'today', 'review', 'forecast', 'return'])

export function patchTasks(ids: Iterable<string>, change: (t: Task) => Task | null) {
  const set = new Set(ids)
  const snapshot = queryClient.getQueriesData({ predicate: (q) => TASK_CACHES.has(String(q.queryKey[0])) })
  for (const [key, value] of snapshot) {
    const next = mapTasks(value, (task) => (set.has(task.id) ? change(task) : task))
    if (next !== value) queryClient.setQueryData(key, next)
  }
  return () => { for (const [key, value] of snapshot) queryClient.setQueryData(key, value) }
}

export function findTask(id: string): Task | undefined {
  let found: Task | undefined
  for (const [, value] of queryClient.getQueriesData({ predicate: (q) => TASK_CACHES.has(String(q.queryKey[0])) })) {
    mapTasks(value, (task) => { if (task.id === id) found ??= task; return task })
    if (found) return found
  }
}

const refreshTasks = () => refresh(...TASK_VIEWS)

export const useCreateTask = () =>
  useMutation({
    mutationFn: (body: TaskCreate) => data(http.POST('/api/tasks', { body: body as never })),
    onSuccess: (task) => {
      queryClient.setQueryData<Task[]>(keys.tasks('open'), (old) => (old && task.status !== 'done' ? [...old, task] : old))
      return refreshTasks()
    },
  })

export const useUpdateTask = () =>
  useMutation({
    mutationFn: ({ id, ...patch }: TaskPatch & { id: string }) => data(http.PATCH('/api/tasks/{task_id}', { params: { path: { task_id: id } }, body: patch as never })),
    onMutate: ({ id, ...patch }) => patchTasks([id], (task) => ({ ...task, ...patch }) as Task),
    onError: (_e, _v, rollback) => rollback?.(),
    onSuccess: (task) => {
      patchTasks([task.id], () => task)
      return refreshTasks()
    },
  })

export const useBulkUpdate = () =>
  useMutation({
    mutationFn: ({ ids, patch }: { ids: string[]; patch: TaskPatch }) => data(http.PATCH('/api/tasks/bulk', { body: { ids, patch: patch as never } })),
    onMutate: ({ ids, patch }) => patchTasks(ids, (task) => ({ ...task, ...patch }) as Task),
    onError: (_e, _v, rollback) => rollback?.(),
    onSettled: refreshTasks,
  })

/** The row stays for a moment so that the completion can be seen, then leaves with the next refresh. */
const LINGER = 900

export const finishTask = (id: string, body: { status: 'done' | 'dropped'; repeat: boolean } = { status: 'done', repeat: true }) =>
  data(http.POST('/api/tasks/{task_id}/complete', { params: { path: { task_id: id } }, body }))
export type Finished = Awaited<ReturnType<typeof finishTask>>

/** What finishing a task has changed besides comes with the answer and goes back as it is. */
export const takeBack = (out: Pick<Finished, 'undo'> & { task: { id: string } }) => data(http.POST('/api/tasks/{task_id}/reopen', { params: { path: { task_id: out.task.id } }, body: out.undo }))

export function finishedFacts(out: Finished): string | undefined {
  const d = t().tasks
  return [
    out.released_min >= 10 && d.released(fmt().duration(out.released_min)),
    out.unblocked.length > 0 && d.unblocked(out.unblocked.length),
    out.next_task?.due_date && d.nextOccurrence(fmt().relativeDay(out.next_task.due_date).toLowerCase()),
  ].filter(Boolean).join(' · ') || undefined
}

export const useCompleteTask = () =>
  useMutation({
    mutationFn: (id: string) => finishTask(id),
    onMutate: (id) => patchTasks([id], (task) => ({ ...task, status: 'done', completed_at: new Date().toISOString() })),
    onError: (_e, _v, rollback) => rollback?.(),
    onSuccess: (out) => {
      toast.undo(t().tasks.completed(out.task.title), () => { void takeBack(out).then(refreshTasks, toast.error) }, finishedFacts(out))
      void refresh('focus') // a timer ends with its task, and it has nothing to linger for
      setTimeout(refreshTasks, LINGER)
    },
  })

/** Lets a task go. Of a repeating one only this time, unless `forGood`. */
export const useDropTask = () =>
  useMutation({
    mutationFn: ({ id, forGood }: { id: string; forGood?: boolean }) => finishTask(id, { status: 'dropped', repeat: !forGood }),
    onMutate: ({ id }) => patchTasks([id], (task) => ({ ...task, status: 'dropped' })),
    onError: (_e, _v, rollback) => rollback?.(),
    onSuccess: (out) => {
      toast.undo(t().tasks.dropped(out.task.title), () => { void takeBack(out).then(refreshTasks, toast.error) }, finishedFacts(out))
      return refreshTasks()
    },
  })

export const useReopenTask = () =>
  useMutation({
    mutationFn: (id: string) => data(http.POST('/api/tasks/{task_id}/reopen', { params: { path: { task_id: id } }, body: { status: 'todo' } })),
    onMutate: (id) => patchTasks([id], (task) => ({ ...task, status: 'todo', completed_at: null })),
    onError: (_e, _v, rollback) => rollback?.(),
    onSettled: refreshTasks,
  })

export const useDeleteTasks = () =>
  useMutation({
    mutationFn: (ids: string[]) => data(http.POST('/api/tasks/bulk-delete', { body: { ids } })),
    onMutate: (ids) => patchTasks(ids, () => null),
    onError: (_e, _v, rollback) => rollback?.(),
    onSuccess: (gone, asked) => {
      toast.undo(asked.length > 1 ? t().tasks.movedMany(asked.length) : t().tasks.movedToTrash, () => {
        void data(http.POST('/api/tasks/restore', { body: gone })).then(refreshTasks, toast.error)
      })
      return refreshTasks()
    },
  })

export function useToggleTask() {
  const complete = useCompleteTask()
  const reopen = useReopenTask()
  return (task: Pick<Task, 'id'>, done: boolean) => (done ? complete.mutate(task.id) : reopen.mutate(task.id))
}

export const useReorderTask = () =>
  useMutation({
    mutationFn: (body: { id: string; after?: string | null; before?: string | null; column_id?: string | null; milestone_id?: string | null; set_milestone?: boolean }) =>
      data(http.POST('/api/tasks/reorder', { body: { set_milestone: false, ...body } })),
    onSettled: refreshTasks,
  })
