import { AnimatePresence, motion } from 'motion/react'
import type { ComponentProps } from 'react'
import type { Task } from '@/api/types'
import { row } from '@/lib/motion'
import { TaskRow } from './TaskRow'

/** Rows animate only when they appear or leave; the rest of the list stays perfectly still. */
export function TaskList({ tasks, ...props }: { tasks: Task[] } & Omit<ComponentProps<typeof TaskRow>, 'task'>) {
  return (
    <AnimatePresence initial={false}>
      {tasks.map((task) => (
        <motion.div key={task.id} {...row} className="overflow-clip [overflow-clip-margin:10px]">
          <TaskRow task={task} {...props} />
        </motion.div>
      ))}
    </AnimatePresence>
  )
}
