import { type ReactNode, useState } from 'react'
import { flushSync } from 'react-dom'
import { isDraft } from '@/api/projects'
import type { Milestone, Project, Task } from '@/api/types'
import { ContextMenu, type MenuEntry } from '@/ui'
import { useStepMenu } from './menu'

export const stepOf = (target: EventTarget | null) => (target instanceof Element ? (target.closest<HTMLElement>('[data-step]')?.dataset.step ?? null) : null)
const nobody = { id: '', title: '', status: 'todo', priority: 0 } as Task

/** One context menu for a whole view instead of one per row. It belongs to the step under the pointer or to the focused one. */
export function StepMenu({ project, milestones, all, extra, children }: { project: Project; milestones: Milestone[]; all: Task[]; extra?: (task: Task) => MenuEntry[]; children: ReactNode }) {
  const [subject, setSubject] = useState<string | null>(null)
  const task = subject && !isDraft(subject) ? all.find((x) => x.id === subject) : undefined
  const items = useStepMenu(task ?? nobody, project, milestones, task && extra ? extra(task) : [])
  const note = (e: React.SyntheticEvent) => setSubject(stepOf(e.target))
  // A long press is counted from this very event, so the menu has to know its step before the event goes on.
  const press = (e: React.PointerEvent) => { const id = stepOf(e.target); if (id !== subject) flushSync(() => setSubject(id)) }
  return (
    <ContextMenu items={items} disabled={!task}>
      <div className="contents" onPointerDownCapture={press} onFocusCapture={note} onContextMenuCapture={note}>{children}</div>
    </ContextMenu>
  )
}

/** Opens the same menu from a button, for those who look for it there. */
export function openStepMenu(e: React.MouseEvent<HTMLElement>) {
  e.stopPropagation()
  const r = e.currentTarget.getBoundingClientRect()
  e.currentTarget.dispatchEvent(new MouseEvent('contextmenu', { bubbles: true, cancelable: true, clientX: r.left, clientY: r.bottom + 4 }))
}
