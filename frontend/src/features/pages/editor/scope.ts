import type { BlockNoteEditor } from '@blocknote/core'
import { createContext, useContext, useMemo, useRef } from 'react'
import { useNavigate } from 'react-router'
import { data, http } from '@/api/client'
import { useCreateTask, useDeleteTasks } from '@/api/tasks'
import { useT } from '@/i18n'
import { isoDay, isoTime } from '@/lib/format'
import { toast } from '@/ui'
import { useOpenTask } from '../../tasks/TaskRow'
import { taskOf, textOf } from './doc'

// biome-ignore lint: the schema of the editor is only known at run time to these helpers
export type AnyEditor = BlockNoteEditor<any, any, any>
/** The page an editor belongs to: new tasks and pages inherit its course or project. */
export type PageScope = { id: string; course_id: string | null; project_id: string | null; readOnly: boolean }
export const ScopeContext = createContext<PageScope>({ id: '', course_id: null, project_id: null, readOnly: true })
export const useScope = () => useContext(ScopeContext)

/** Follows links inside the app without reloading it; a task opens in its panel next to the page. */
export function useFollow() {
  const nav = useNavigate()
  const { show } = useOpenTask()
  const follow = (href: string, away = false) => {
    const inner = href.startsWith('/') ? href : href.startsWith(`${location.origin}/`) ? href.slice(location.origin.length) : null
    if (away || !inner || inner.startsWith('/api/')) { window.open(href, '_blank', 'noopener'); return }
    const task = /^\/tasks\/([\w-]{36})/.exec(inner)?.[1]
    if (task) show(task)
    else nav(inner)
  }
  const ref = useRef(follow)
  ref.current = follow
  return useMemo(() => (href: string, away?: boolean) => ref.current(href, away), [])
}

const LINES = new Set(['paragraph', 'bulletListItem', 'numberedListItem', 'checkListItem', 'toggleListItem'])

/** Lines that can still become tasks: with words in them and not a task already. */
export const canBeTask = (block: { type: string; content?: unknown }) => block.type !== 'codeBlock' && !!textOf(block.content).trim() && !taskOf(block.content)

/** Turns lines into real tasks, understanding dates in them. A line keeps its words and gets the checkbox of its task. */
export function useMakeTasks(editor: AnyEditor) {
  const t = useT()
  const scope = useScope()
  const create = useCreateTask()
  const remove = useDeleteTasks()
  const { show } = useOpenTask()
  return async (ids: string[]) => {
    const made: { task: { id: string; title: string }; line: { id: string; type: string; content: unknown } }[] = []
    try {
      for (const id of ids) {
        const line = editor.getBlock(id)
        if (!line || !canBeTask(line)) continue
        const text = textOf(line.content).trim().slice(0, 300)
        const p = await data(http.POST('/api/capture/parse', { body: { text } }))
        const start = p.type === 'event' && p.start ? new Date(p.start) : null
        const task = await create.mutateAsync({
          title: p.title || text, kind: (start ? 'task' : p.kind) as never, due_date: start ? isoDay(start) : p.due_date, due_time: start ? isoTime(start) : p.due_time,
          start_date: p.start_date, estimate_min: p.estimate_min, duration_min: start ? null : p.duration_min, priority: p.priority, tags: p.tags, area_id: p.area_id,
          course_id: p.course_id ?? scope.course_id, project_id: p.project_id ?? (p.course_id ? null : scope.project_id),
        })
        const now = editor.getBlock(id)
        if (now) editor.updateBlock(now, { ...(LINES.has(now.type) && { type: 'checkListItem', props: { checked: false } }), content: [{ type: 'link', href: `/tasks/${task.id}`, content: [{ type: 'text', text: textOf(now.content), styles: {} }] }] })
        made.push({ task, line: { id, type: line.type, content: line.content } })
      }
    } catch (error) { toast.error(error) }
    if (made.length === 1) toast.action(t.tasks.captured(made[0]!.task.title), t.common.open, () => show(made[0]!.task.id))
    if (made.length > 1) {
      toast.undo(t.pages.madeTasks(made.length), () => {
        for (const { line } of made) if (editor.getBlock(line.id)) editor.updateBlock(line.id, { type: line.type, content: line.content } as never)
        remove.mutate(made.map((x) => x.task.id))
      })
    }
  }
}
