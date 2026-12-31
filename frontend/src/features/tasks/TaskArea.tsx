import { ArrowUpRight } from '@phosphor-icons/react'
import { type ReactNode, useState } from 'react'
import { findTask, useTask } from '@/api/tasks'
import type { Task } from '@/api/types'
import { useT } from '@/i18n'
import { ContextMenu, type MenuEntry, useSubject } from '@/ui'
import { useOpenTask } from './TaskRow'
import { useTaskMenu } from './useTaskMenu'

const nobody = { id: '', title: '', status: 'todo', priority: 0 } as Task
const taskOf = (el: Element) => el.closest<HTMLElement>('[data-task]')?.dataset.task || null

/** The menu of a task of which the screen knows only the id. What is missing is loaded when the menu opens. */
export function useMenuOfTask(id: string | null | undefined, open: boolean, options?: { focus?: boolean }): MenuEntry[] {
  const t = useT()
  const { show } = useOpenTask()
  const { data } = useTask(open && id ? id : null)
  const task = id ? (data?.id === id ? data : findTask(id)) : undefined
  const rest = useTaskMenu(task ?? nobody, options)
  if (!id) return []
  return [{ icon: ArrowUpRight, label: t.plan.openTask, onSelect: () => show(id) }, ...(task ? rest : [])]
}

/** Wherever a task is only mentioned, in a month, a hint or a review, `data-task` gives it the menu it has in a list. */
export function TaskArea({ children }: { children: ReactNode }) {
  const [id, handlers] = useSubject(taskOf)
  const [open, setOpen] = useState(false)
  const items = useMenuOfTask(id, open)
  return <ContextMenu items={items} disabled={!id} onOpenChange={setOpen}><div className="contents" {...handlers}>{children}</div></ContextMenu>
}
