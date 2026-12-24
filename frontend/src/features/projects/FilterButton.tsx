import { FunnelSimple, MagnifyingGlass } from '@phosphor-icons/react'
import type { Milestone } from '@/api/types'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { IconButton, Popover, Switch } from '@/ui'
import { filtered, useFilter } from './model'

export function FilterButton({ projectId, milestones, open, onOpenChange }: { projectId: string; milestones: Milestone[]; open: boolean; onOpenChange: (o: boolean) => void }) {
  const t = useT()
  const [filter, set] = useFilter(projectId)
  const on = filtered(filter)
  const rows = [...milestones.map((m) => ({ id: m.id, title: m.title })), ...(milestones.length ? [{ id: 'none', title: t.projects.noMilestone }] : [])]
  const toggle = (id: string) => set({ milestones: filter.milestones.includes(id) ? filter.milestones.filter((x) => x !== id) : [...filter.milestones, id] })
  return (
    <Popover
      open={open} onOpenChange={onOpenChange} align="end" className="w-72 p-1.5"
      trigger={<span className="relative"><IconButton icon={FunnelSimple} label={t.projects.filter.label} shortcut="F" active={open} onClick={() => onOpenChange(!open)} />{on && <span className="pointer-events-none absolute right-1.5 top-1.5 size-1.5 rounded-full bg-ink ring-2 ring-canvas" />}</span>}
    >
      <div className="flex h-9 items-center gap-2 px-2 touch:h-11">
        <MagnifyingGlass size={15} className="shrink-0 text-ink-3" />
        <input autoFocus={!matchMedia('(hover: none)').matches} value={filter.text} onChange={(e) => set({ text: e.target.value })} onKeyDown={(e) => { if (e.key === 'Enter') onOpenChange(false) }} placeholder={t.projects.filter.text} aria-label={t.projects.filter.text} className="min-w-0 flex-1 bg-transparent" />
      </div>
      <label className="flex min-h-9 items-center justify-between gap-3 rounded-md px-2 hover:bg-hover touch:min-h-11">{t.projects.filter.hideDone}<Switch checked={filter.hideDone} onChange={(hideDone) => set({ hideDone })} label={t.projects.filter.hideDone} /></label>
      {rows.length > 0 && (
        <div className="mt-1 border-t border-line pt-1">
          <div className="px-2 pb-0.5 pt-1.5 text-xs text-ink-3">{t.projects.filter.milestones}</div>
          <div className="scroll-area max-h-60">
            {rows.map((m) => {
              const picked = filter.milestones.includes(m.id)
              return (
                <button key={m.id} type="button" role="checkbox" aria-checked={picked} onClick={() => toggle(m.id)} className="flex min-h-8 w-full items-center gap-2.5 rounded-md px-2 text-left hover:bg-hover touch:min-h-11">
                  <span className={cx('grid size-4 shrink-0 place-items-center rounded-sm border-[1.5px]', picked ? 'border-ink bg-ink' : 'border-line-strong')}>{picked && <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden><path d="m2 5.2 2.1 2L8 3" fill="none" stroke="var(--inverse)" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" /></svg>}</span>
                  <span className="min-w-0 truncate">{m.title}</span>
                </button>
              )
            })}
          </div>
        </div>
      )}
      {on && <button type="button" onClick={() => set({ text: '', milestones: [], hideDone: false })} className="mt-1 flex min-h-8 w-full items-center rounded-md px-2 text-sm text-ink-2 hover:bg-hover hover:text-ink touch:min-h-11">{t.projects.filter.reset}</button>}
    </Popover>
  )
}
