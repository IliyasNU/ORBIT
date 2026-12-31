import { Check, CheckCircle, Stop } from '@phosphor-icons/react'
import { useQuery } from '@tanstack/react-query'
import { AnimatePresence } from 'motion/react'
import * as motion from 'motion/react-m'
import { useEffect, useState } from 'react'
import { data, http } from '@/api/client'
import { keys } from '@/api/keys'
import { useFocusActions } from '@/api/planner'
import { useContextOf } from '@/app/session'
import { useOpenTask } from '@/features/tasks/TaskRow'
import { plannedTitle } from '@/features/plan/model'
import { useT } from '@/i18n'
import { spring } from '@/lib/motion'
import { useNow } from '@/lib/now'
import { IconButton, Menu } from '@/ui'

const useFocus = () => useQuery({ queryKey: keys.focus, queryFn: () => data(http.GET('/api/focus')), staleTime: 30_000 }).data

/** Minutes the clock has been running for a task, or null when it is not. */
export function useRunning(taskId: string | null): number | null {
  const entry = useFocus()?.entry
  const now = useNow()
  return entry && taskId && entry.task_id === taskId ? Math.max(1, Math.round((+now - +new Date(entry.started_at)) / 60_000)) : null
}

/** The running focus session. Present on every screen, never in the way. */
export function FocusPill() {
  const t = useT()
  const focus = useFocus()
  const { stop } = useFocusActions()
  const { show } = useOpenTask()
  const contextOf = useContextOf()
  const entry = focus?.entry
  const task = focus?.task
  return (
    <AnimatePresence>
      {entry && task && (
        <motion.div
          initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 12 }} transition={spring}
          className="pointer-events-none absolute inset-x-0 bottom-4 z-20 flex justify-center px-4 max-md:bottom-[calc(68px+env(safe-area-inset-bottom))]"
        >
          <div data-hue={contextOf(task)?.hue} className="pointer-events-auto flex h-12 max-w-full items-center gap-3 rounded-full bg-raised pl-4.5 pr-1.5 shadow-pop">
            <span className="size-2 shrink-0 animate-[pulse-soft_2.4s_ease-in-out_infinite] rounded-full bg-sun" />
            <Elapsed since={entry.started_at} limit={focus.block ? (+new Date(focus.block.end_at) - +new Date(focus.block.start_at)) / 60000 : task.expected_min - task.spent_min} />
            <button type="button" onClick={() => show(task.id)} className="min-w-0 max-w-70 truncate rounded-md px-1 text-left text-ink-2 hover:text-ink">{plannedTitle(task, t.plan.prepare)}</button>
            <Menu
              side="top"
              items={[
                { icon: Stop, label: t.today.stopFocus, onSelect: () => stop.mutate({}) },
                { icon: CheckCircle, label: t.today.stopAndFinish, onSelect: () => stop.mutate({ complete_task: true }) },
              ]}
            >
              <IconButton icon={Check} weight="bold" label={t.today.stopFocus} tooltipSide="top" className="size-9 rounded-full bg-ink text-inverse hover:bg-ink hover:text-inverse hover:opacity-85 aria-expanded:bg-ink aria-expanded:text-inverse" />
            </Menu>
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  )
}

function Elapsed({ since, limit }: { since: string; limit: number }) {
  const [, tick] = useState(0)
  useEffect(() => { const timer = setInterval(() => tick((x) => x + 1), 1000); return () => clearInterval(timer) }, [])
  const s = Math.max(0, Math.floor((Date.now() - +new Date(since)) / 1000))
  const h = Math.floor(s / 3600)
  const mm = String(Math.floor((s % 3600) / 60)).padStart(h ? 2 : 1, '0')
  return (
    <span className="shrink-0 text-section tabular-nums">
      {h ? `${h}:` : ''}{mm}:{String(s % 60).padStart(2, '0')}
      {limit > 5 && <span className="ml-1.5 text-sm font-normal text-ink-3">/ {Math.round(limit)}:00</span>}
    </span>
  )
}
