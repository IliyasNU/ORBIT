import { CaretDown, Plus } from '@phosphor-icons/react'
import { useEffect, useState } from 'react'
import type { ProjectDetail } from '@/api/types'
import { useT } from '@/i18n'
import { IconButton, Menu, type MenuEntry, Popover } from '@/ui'
import { AddRow } from './AddTask'
import { currentMilestone, steps } from './model'

/** Adds a task from anywhere on the page; it goes to the milestone that is being worked on unless told otherwise. */
export function QuickAdd({ detail, open, onOpenChange }: { detail: ProjectDetail; open: boolean; onOpenChange: (o: boolean) => void }) {
  const t = useT()
  const { project, milestones } = detail
  const [chosen, setChosen] = useState<string | null | undefined>(undefined)
  useEffect(() => { if (!open) setChosen(undefined) }, [open])
  const id = chosen === undefined ? (currentMilestone(steps(detail), milestones)?.id ?? null) : chosen
  const milestone = milestones.find((m) => m.id === id)
  const items: MenuEntry[] = [...milestones.map((m): MenuEntry => ({ type: 'check', label: m.title, checked: m.id === id, onSelect: () => setChosen(m.id) })), { type: 'separator' }, { type: 'check', label: t.projects.noMilestone, checked: !milestone, onSelect: () => setChosen(null) }]
  const label = t.projects.addTask[project.kind]
  return (
    <Popover open={open} onOpenChange={onOpenChange} align="end" className="w-92 max-w-[calc(100vw-20px)] px-3.5 py-2" trigger={<IconButton icon={Plus} label={label} shortcut="N" />}>
      <AddRow project={project} defaults={{ milestone_id: id }} autoFocus />
      {milestones.length > 0 && (
        <div className="-ml-1.5 flex items-center border-t border-line pt-1.5">
          <Menu align="start" items={items}><button type="button" className="flex h-7 min-w-0 items-center gap-1.5 rounded-md px-1.5 text-sm text-ink-2 hover:bg-hover hover:text-ink aria-expanded:bg-active touch:h-10"><span className="text-ink-3">{t.projects.to}</span><span className="truncate">{milestone?.title ?? t.projects.noMilestone}</span><CaretDown size={11} className="shrink-0 text-ink-4" /></button></Menu>
        </div>
      )}
    </Popover>
  )
}
