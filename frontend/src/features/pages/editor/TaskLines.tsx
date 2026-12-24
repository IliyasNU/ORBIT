import { useEffect, useMemo, useRef, useState } from 'react'
import { useDoneTasks, useOpenTasks, useToggleTask } from '@/api/tasks'
import type { Task } from '@/api/types'
import { taskOf } from './doc'
import type { AnyEditor } from './scope'

type Line = { id: string; checked: boolean; task: string }

/** Checkboxes in front of lines that are tasks show the state of the task, wherever it was completed. */
function linesOf(editor: AnyEditor): Line[] {
  const out: Line[] = []
  editor.forEachBlock((b) => {
    const task = b.type === 'checkListItem' && taskOf(b.content)
    if (task) out.push({ id: b.id, checked: !!b.props.checked, task })
    return true
  })
  return out
}

export function TaskLines({ editor }: { editor: AnyEditor }) {
  const { data: open } = useOpenTasks()
  const [older, setOlder] = useState(false)
  const { data: done } = useDoneTasks(older)
  const toggle = useToggleTask()
  const tasks = useMemo(() => new Map<string, Task>([...(done ?? []), ...(open ?? [])].map((x) => [x.id, x])), [open, done])
  const now = useRef({ tasks, toggle })
  now.current = { tasks, toggle }

  useEffect(() => {
    const agree = () => {
      const lines = linesOf(editor)
      if (lines.some((l) => !now.current.tasks.has(l.task))) setOlder(true)
      for (const l of lines) {
        const task = now.current.tasks.get(l.task)
        if (task && (task.status === 'done') !== l.checked) editor.updateBlock(l.id, { props: { checked: task.status === 'done' } })
      }
    }
    agree()
    // Taking back a click with the keyboard changes only the text, so the task has the last word a moment later.
    let timer: ReturnType<typeof setTimeout> | undefined
    const stop = editor.onChange(() => { clearTimeout(timer); timer = setTimeout(agree, 500) })
    return () => { clearTimeout(timer); stop?.() }
  }, [editor, tasks])

  // Heard before the editor itself reacts, because it redraws the line at once.
  useEffect(() => {
    const clicked = (e: Event) => {
      const box = e.target as HTMLInputElement
      if (box.type !== 'checkbox' || !editor.domElement?.contains(box)) return
      const id = box.closest<HTMLElement>('[data-id]')?.dataset.id
      const task = id && taskOf(editor.getBlock(id)?.content)
      if (task) now.current.toggle({ id: task }, box.checked)
    }
    document.addEventListener('change', clicked, true)
    return () => document.removeEventListener('change', clicked, true)
  }, [editor])
  return null
}
