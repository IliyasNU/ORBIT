import { create } from 'zustand'
import type { Column } from '@/api/projects'
import type { Milestone, Project, ProjectDetail, Task } from '@/api/types'
import { match } from '@/ui/Combo'

export type View = Project['view']
export const VIEWS: View[] = ['board', 'list', 'map', 'timeline', 'table']
export type State = 'done' | 'dropped' | 'doing' | 'ready' | 'waiting' | 'later'
export type Group = { id: string | null; milestone: Milestone | null; tasks: Task[] }

export const isOpen = (x: Pick<Task, 'status'>) => x.status === 'todo' || x.status === 'doing'
export const link = (p: Pick<Project, 'id' | 'kind'>) => `/${p.kind === 'roadmap' ? 'roadmaps' : 'projects'}/${p.id}`
export const share = (p: Pick<Project, 'tasks_done' | 'tasks_total'>) => (p.tasks_total ? p.tasks_done / p.tasks_total : null)

/** Known from the loaded tasks, so that the next step lights up at the moment the previous one is finished. */
export function isWaiting(task: Task, byId: Map<string, Task>): boolean {
  const deps = task.depends_on ?? []
  if (!deps.length) return false
  return deps.some((d) => { const x = byId.get(d); return x ? isOpen(x) : task.blocked })
}
export function stateOf(task: Task, byId: Map<string, Task>): State {
  if (task.status === 'done' || task.status === 'dropped' || task.status === 'doing') return task.status
  return isWaiting(task, byId) ? 'waiting' : 'ready'
}

/**
 * Where a roadmap has no drawn links, its stages are the order: steps beyond the stage being worked on are not offered yet.
 * Following an explicit link is always possible.
 */
export function stagedStates(tasks: Task[], byId: Map<string, Task>, milestones: Milestone[]): Map<string, State> {
  const at = milestones.findIndex((m) => m.id === currentMilestone([...byId.values()], milestones)?.id)
  const stage = new Map(milestones.map((m, i) => [m.id, i]))
  return new Map(tasks.map((x) => {
    const state = stateOf(x, byId)
    return [x.id, state === 'ready' && !(x.depends_on ?? []).length && at >= 0 && (stage.get(x.milestone_id ?? '') ?? 0) > at ? 'later' : state]
  }))
}

const byPosition = (a: Task, b: Task) => a.position - b.position || a.created_at.localeCompare(b.created_at)
/** Subtasks belong to their parent and are not shown on their own. */
export const steps = (detail: ProjectDetail) => detail.tasks.filter((x) => !x.parent_id).sort(byPosition)

export function group(tasks: Task[], milestones: Milestone[]): Group[] {
  const by = new Map<string | null, Task[]>(milestones.map((m) => [m.id, []]))
  const loose: Task[] = []
  for (const x of tasks) (by.get(x.milestone_id) ?? loose).push(x)
  return [{ id: null, milestone: null, tasks: loose }, ...milestones.map((m) => ({ id: m.id, milestone: m, tasks: by.get(m.id)! }))]
}
/** The milestone that is being worked on: the first one with something left to do. */
export const currentMilestone = (tasks: Task[], milestones: Milestone[]) =>
  milestones.find((m) => tasks.some((x) => x.milestone_id === m.id && isOpen(x))) ?? milestones.find((m) => !tasks.some((x) => x.milestone_id === m.id)) ?? null

export const columnOf = (task: Task, columns: Column[]): Column | undefined =>
  columns.find((c) => c.id === task.column_id) ?? columns.find((c) => c.status === (task.status === 'dropped' ? 'done' : task.status)) ?? columns[0]

/**
 * Where a row goes when it is dropped at `index` of `rows` (without the row itself). Neighbours are taken from the order of
 * the whole project, so the new position never coincides with a task from another group.
 */
export function place<T extends { id: string; position: number }>(id: string, rows: T[], index: number, all: T[]): { after: string | null; before: string | null; position: number } | null {
  const order = all.filter((x) => x.id !== id)
  const prev = rows[index - 1]
  const next = rows[index]
  const at = (x: T) => order.findIndex((o) => o.id === x.id)
  const [a, b] = prev ? [prev, order[at(prev) + 1]] : next ? [order[at(next) - 1], next] : [undefined, undefined]
  if (!a && !b) return null
  return { after: a?.id ?? null, before: b?.id ?? null, position: a && b ? (a.position + b.position) / 2 : a ? a.position + 1 : b!.position - 1 }
}

// --- filter

export type Filter = { text: string; milestones: string[]; hideDone: boolean }
const initial = new Map<string, Filter>()
function saved(id: string): Filter {
  if (!initial.has(id)) initial.set(id, { text: '', milestones: [], hideDone: localStorage.getItem(`orbit.project.${id}.hideDone`) === 'yes' })
  return initial.get(id)!
}

const useFilters = create<{ by: Record<string, Filter>; set: (id: string, patch: Partial<Filter>) => void }>((set) => ({
  by: {},
  set: (id, patch) => {
    if (patch.hideDone !== undefined) localStorage.setItem(`orbit.project.${id}.hideDone`, patch.hideDone ? 'yes' : 'no')
    set((s) => ({ by: { ...s.by, [id]: { ...(s.by[id] ?? saved(id)), ...patch } } }))
  },
}))
/** Kept while the app is open, so coming back to a project shows it as it was left. */
export function useFilter(id: string): [Filter, (patch: Partial<Filter>) => void] {
  const own = useFilters((s) => s.by[id])
  const set = useFilters((s) => s.set)
  return [own ?? saved(id), (patch) => set(id, patch)]
}
export const filtered = (f: Filter) => !!f.text.trim() || f.milestones.length > 0 || f.hideDone
export function passes(f: Filter, x: Task): boolean {
  if (f.hideDone && !isOpen(x)) return false
  if (f.milestones.length && !f.milestones.includes(x.milestone_id ?? 'none')) return false
  return !f.text.trim() || match(f.text, [x.title, ...x.tags]) > 0
}
