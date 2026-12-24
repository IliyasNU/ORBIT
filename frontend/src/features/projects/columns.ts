import { ApiError } from '@/api/client'
import { keys } from '@/api/keys'
import { type Column, isDraft, useSaveColumns } from '@/api/projects'
import type { Project, ProjectDetail, Task } from '@/api/types'
import { queryClient } from '@/app/query'
import { useT } from '@/i18n'
import { toast } from '@/ui'
import { columnOf } from './model'

export const MEANINGS = ['todo', 'doing', 'done'] as const

/** Everything that can be done to the columns of a board. The board itself and the dialog share it. */
export function useColumns(project: Project, tasks: Task[]) {
  const t = useT()
  const save = useSaveColumns(project.id)
  const columns = project.columns
  const latest = () => queryClient.getQueryData<ProjectDetail>(keys.project(project.id))?.project.columns ?? columns
  const cards = (id: string) => tasks.filter((x) => !isDraft(x.id) && columnOf(x, columns)?.id === id).map((x) => x.id)
  const put = (next: Column[], ids: string[] = [], column = '') => save.mutate({ columns: next, ...(ids.length > 0 && { keep: { ids, column } }) })
  /** New tasks need somewhere to start and finished ones somewhere to arrive. */
  const needed = (c: Column) => c.status !== 'doing' && !columns.some((x) => x.id !== c.id && x.status === c.status)
  const refuse = () => toast.error(new ApiError('columns_incomplete', 422))
  const swap = (id: string, patch: Partial<Column>) => latest().map((c) => (c.id === id ? { ...c, ...patch } : c))

  return {
    rename: (id: string, name: string) => put(swap(id, { name })),
    move: (id: string, index: number) => {
      const rest = columns.filter((c) => c.id !== id)
      rest.splice(index, 0, columns.find((c) => c.id === id)!)
      put(rest)
    },
    /** A new column stands before the finishing ones: that is where work passes through. */
    add: (name: string) => {
      const next = [...columns]
      next.splice(columns.findLastIndex((c) => c.status !== 'done') + 1, 0, { id: `c${Math.random().toString(36).slice(2, 10)}`, name, status: 'doing' })
      put(next)
    },
    mean: (c: Column, status: Column['status']) => {
      if (status === c.status) return
      if (needed(c)) { refuse(); return }
      const ids = cards(c.id)
      put(swap(c.id, { status }), ids, c.id)
      if (ids.length) toast.undo(t.projects.changed(ids.length), () => put(swap(c.id, { status: c.status }), ids, c.id))
    },
    remove: (c: Column) => {
      if (needed(c)) { refuse(); return }
      const at = columns.findIndex((x) => x.id === c.id)
      const far = (x: Column) => Math.abs(columns.indexOf(x) - at) + (x.status === c.status ? 0 : 100) + (x.status === 'done' ? 50 : 0)
      const near = columns.filter((x) => x.id !== c.id).sort((a, b) => far(a) - far(b))[0]!
      const ids = cards(c.id)
      put(columns.filter((x) => x.id !== c.id), ids, near.id)
      toast.undo(t.projects.columns.removed(c.name), () => {
        const now = latest().filter((x) => x.id !== c.id)
        put([...now.slice(0, at), c, ...now.slice(at)], ids, c.id)
      }, ids.length ? t.projects.columns.removedText : undefined)
    },
  }
}
