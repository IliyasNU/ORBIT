import { AnimatePresence } from 'motion/react'
import * as motion from 'motion/react-m'
import type { ComponentProps } from 'react'
import type { Task } from '@/api/types'
import { row } from '@/lib/motion'
import { TaskRow } from './TaskRow'

/** Rows animate only when they appear or leave; the rest of the list stays perfectly still. */
export function TaskList({ tasks, selectedIds, onPick, ...props }: {
  tasks: Task[]; selectedIds?: Set<string>; onPick?: (id: string, e: { shift: boolean; mod: boolean }) => boolean
} & Omit<ComponentProps<typeof TaskRow>, 'task' | 'selected' | 'onSelect'>) {
  return (
    <AnimatePresence initial={false}>
      {tasks.map((task) => (
        <motion.div key={task.id} {...row} data-row-id={task.id} className="overflow-clip [overflow-clip-margin:10px]">
          <TaskRow task={task} selected={selectedIds?.has(task.id)} onSelect={onPick && ((e) => onPick(task.id, e))} {...props} />
        </motion.div>
      ))}
    </AnimatePresence>
  )
}
