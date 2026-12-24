import { DotsSixVertical, Plus, X } from '@phosphor-icons/react'
import { useState } from 'react'
import type { Column } from '@/api/projects'
import type { Project, Task } from '@/api/types'
import { useT } from '@/i18n'
import { Dialog, IconButton, Select } from '@/ui'
import { MEANINGS, useColumns } from './columns'
import { statusIcon } from './menu'
import { NameField } from './NameField'
import { useSortable } from './sortable'

/** The same columns as on the board, for every other view. Changes take effect at once, there is nothing to confirm. */
export function ColumnsDialog({ project, tasks, onClose }: { project: Project; tasks: Task[]; onClose: () => void }) {
  const t = useT()
  const edit = useColumns(project, tasks)
  const [naming, setNaming] = useState(false)
  const sort = useSortable({ version: project.columns, lock: true, onDrop: (d) => edit.move(d.id, d.index) })
  const shift = (c: Column, delta: number) => {
    const to = project.columns.indexOf(c) + delta
    if (to < 0 || to >= project.columns.length) return
    sort.follow(c.id)
    edit.move(c.id, to)
  }
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title={t.projects.columns.title} description={t.projects.columns.text} size="md">
      <div ref={sort.root} data-flow="rows" className="relative -mx-2">
        {project.columns.map((c) => (
          <div key={c.id} data-item={c.id} data-in="columns" className="group/line flex h-10 items-center gap-1 rounded-lg pr-1 touch:h-12">
            <button
              type="button" tabIndex={0} aria-label={`${c.name}: ${t.projects.columns.left}, ${t.projects.columns.right}`} aria-keyshortcuts="ArrowUp ArrowDown" onPointerDown={(e) => sort.start(e, c.id)}
              onKeyDown={(e) => { const d = { ArrowUp: -1, ArrowDown: 1 }[e.key]; if (d) { e.preventDefault(); shift(c, d) } }} className="grid h-8 w-6 shrink-0 cursor-grab touch-none place-items-center rounded-md text-ink-4 hover:text-ink-2 touch:h-10 touch:w-8"
            ><DotsSixVertical size={16} weight="bold" /></button>
            <Name column={c} onSave={(name) => edit.rename(c.id, name)} />
            <Select
              quiet label={t.projects.columns.means} value={c.status} onChange={(s) => edit.mean(c, s)} className="w-34 text-ink-2"
              options={MEANINGS.map((s) => { const I = statusIcon[s]; return { value: s, text: t.statuses[s], label: <span className="flex items-center gap-2"><I size={15} className="shrink-0 text-ink-3" />{t.statuses[s]}</span> } })}
            />
            <IconButton icon={X} size="sm" label={t.projects.columns.delete} onClick={() => edit.remove(c)} />
          </div>
        ))}
      </div>
      {naming ? (
        <div className="flex h-10 items-center pl-4 touch:h-12"><NameField label={t.projects.columns.name} placeholder={t.projects.columns.name} onDone={(name) => { setNaming(false); if (name) edit.add(name) }} className="flex-1" /></div>
      ) : <button type="button" onClick={() => setNaming(true)} className="flex h-10 items-center gap-2.5 text-ink-3 hover:text-ink touch:h-12"><Plus size={14} />{t.projects.columns.add}</button>}
    </Dialog>
  )
}

function Name({ column: c, onSave }: { column: Column; onSave: (name: string) => void }) {
  const t = useT()
  const [draft, setDraft] = useState<string | null>(null)
  const done = () => { const v = draft?.trim(); setDraft(null); if (v && v !== c.name) onSave(v) }
  return (
    <input
      value={draft ?? c.name} aria-label={t.projects.columns.name} onChange={(e) => setDraft(e.target.value)} onBlur={done}
      onKeyDown={(e) => { if (e.key === 'Enter') e.currentTarget.blur(); if (e.key === 'Escape' && draft !== null) { e.stopPropagation(); setDraft(null) } }}
      className="h-8 min-w-0 flex-1 rounded-md bg-transparent px-1.5 transition-colors hover:bg-hover focus:bg-hover touch:h-10"
    />
  )
}
