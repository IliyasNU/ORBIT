import { ArrowDown, ArrowUp, CaretDown, CheckCircle, DotsThree, ListChecks, PencilSimple, Plus, Trash } from '@phosphor-icons/react'
import { differenceInCalendarDays } from 'date-fns'
import { type CSSProperties, memo, useCallback, useMemo, useRef, useState } from 'react'
import { isDraft, keyOf, useDeleteMilestone, useMoveTask, useSaveMilestone } from '@/api/projects'
import { useDeleteTasks, useToggleTask, useUpdateTask } from '@/api/tasks'
import type { Milestone, Task } from '@/api/types'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { toDate, useFormat } from '@/lib/format'
import { useToday } from '@/lib/now'
import { DatePicker, IconButton, Menu, type MenuEntry, OrbitRing, TaskCheck, useCompact } from '@/ui'
import { dueLabel } from '../tasks/due'
import { focusRow, Priority, useOpenTask } from '../tasks/TaskRow'
import { AddRow } from './AddTask'
import { giveBack, spotIn } from './gesture'
import { currentMilestone, group, isOpen, isWaiting, place } from './model'
import { NameField } from './NameField'
import type { ViewProps } from './Project'
import { useSortable } from './sortable'
import { openStepMenu, stepOf, StepMenu } from './StepMenu'

const NONE = 'none'
const FRAME = 'relative w-full max-w-240 px-4 md:px-5'

/** What is folded is remembered. Until then a stage that was finished before the page opened stays out of the way. */
function useFolds(project: string, all: Task[], milestones: Milestone[]) {
  const key = `orbit.project.${project}.folds`
  const [own, setOwn] = useState<Record<string, boolean>>(() => JSON.parse(localStorage.getItem(key) ?? '{}'))
  const [finished] = useState(() => new Set(milestones.filter((m) => { const mine = all.filter((x) => x.milestone_id === m.id); return mine.length > 0 && !mine.some(isOpen) }).map((m) => m.id)))
  return {
    is: (id: string) => own[id] ?? finished.has(id),
    set: (id: string, folded: boolean) => { const next = { ...own, [id]: folded }; setOwn(next); localStorage.setItem(key, JSON.stringify(next)) },
  }
}

export function ListView({ project, milestones, all, tasks, filter }: ViewProps) {
  const t = useT()
  const { open, show } = useOpenTask()
  const move = useMoveTask(project.id)
  const save = useSaveMilestone(project.id)
  const update = useUpdateTask()
  const remove = useDeleteTasks()
  const toggle = useToggleTask()
  const latest = useRef(toggle)
  latest.current = toggle
  const check = useCallback((task: Task, done: boolean) => latest.current(task, done), [])
  const [naming, setNaming] = useState(false)
  const [dating, setDating] = useState<{ id: string; spot: CSSProperties; el: HTMLElement } | null>(null)

  const narrowed = !!filter.text.trim() || filter.milestones.length > 0
  const folds = useFolds(project.id, all, milestones)
  const byId = useMemo(() => new Map(all.map((x) => [x.id, x])), [all])
  const groups = useMemo(() => group(tasks, milestones).filter((g) => (g.milestone ? !narrowed || g.tasks.length > 0 : g.tasks.length > 0 || !milestones.length)), [tasks, milestones, narrowed])
  const current = currentMilestone(all, milestones)?.id ?? null
  const isFolded = (id: string | null) => !narrowed && !!id && folds.is(id)
  const shape = groups.map((g) => (isFolded(g.id) ? '-' : '+')).join('')

  const put = (id: string, list: string, index: number) => {
    const task = byId.get(id)
    const g = groups.find((x) => (x.id ?? NONE) === list)
    if (!task || !g) return
    const rows = g.tasks.filter((x) => x.id !== id)
    const to = place(id, rows, isFolded(g.id) ? rows.length : index, all) ?? { after: null, before: null, position: task.position }
    move.mutate({ task, ...to, ...(task.milestone_id !== g.id && { milestone: g.id }) })
  }
  const putStage = (id: string, index: number) => {
    const to = place(id, milestones.filter((m) => m.id !== id), index, milestones)
    if (to) save.mutate({ id, position: to.position })
  }
  // biome-ignore lint: `shape` stands for what is folded
  const version = useMemo(() => ({}), [groups, shape])
  const rows = useSortable({ version, lock: true, onDrop: (d) => put(d.id, d.list, d.index) })
  const stages = useSortable({ version: milestones, flow: 'stages', lock: true, line: true, glide: false, onDrop: (d) => putStage(d.id, d.index) })

  const onKeyDown = (e: React.KeyboardEvent) => {
    const row = e.target as HTMLElement
    const task = byId.get(row.dataset.step ?? '')
    if (!task || isDraft(task.id) || e.metaKey || e.ctrlKey) return
    const d = e.code === 'ArrowDown' || e.code === 'KeyJ' ? 1 : e.code === 'ArrowUp' || e.code === 'KeyK' ? -1 : 0
    if (d) {
      e.preventDefault()
      if (!e.altKey) { focusRow(row, d); return }
      const at = groups.findIndex((g) => g.tasks.includes(task))
      const index = groups[at]!.tasks.indexOf(task) + d
      const next = index < 0 || index >= groups[at]!.tasks.length ? groups[at + d] : groups[at]
      if (!next) return
      if (isFolded(next.id)) folds.set(next.id!, false)
      rows.follow(task.id)
      put(task.id, next.id ?? NONE, next === groups[at] ? index : d > 0 ? 0 : next.tasks.length)
    } else if (e.key === 'Enter') show(task.id)
    else if (e.key === ' ') { e.preventDefault(); toggle(task, isOpen(task)) }
    else if (e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); focusRow(row, 1); remove.mutate([task.id]) }
  }
  const dated = dating ? byId.get(dating.id) : undefined

  return (
    <StepMenu project={project} milestones={milestones} all={all}>
      <div className="scroll-area min-h-0 flex-1">
        <div ref={stages.root} data-flow="stages" className={cx(FRAME, 'pb-24')}>
          <div
            ref={rows.root} data-flow="rows" className="relative" onKeyDown={onKeyDown} onPointerDown={(e) => { const id = stepOf(e.target); if (id && !isDraft(id)) rows.start(e, id) }}
            onClick={(e) => {
              const id = stepOf(e.target)
              if (!id || isDraft(id)) return
              const el = (e.target as HTMLElement).closest<HTMLElement>('[data-due]')
              if (el) setDating({ id, el, spot: spotIn(el, rows.root.current!) })
              else show(open === id ? null : id)
            }}
          >
            {groups.map((g) => {
              const key = g.id ?? NONE
              const folded = isFolded(g.id)
              const at = g.milestone ? milestones.indexOf(g.milestone) : -1
              return (
                <section key={g.id ? keyOf(g.id) : NONE} className="group/stage">
                  {milestones.length > 0 && (
                    <div data-head data-in={key}>
                      <Stage
                        project={project.id} milestone={g.milestone} tasks={all.filter((x) => (g.milestone ? x.milestone_id === g.id : !x.milestone_id))} folded={folded} onFold={g.milestone && !narrowed ? () => folds.set(key, !folded) : undefined}
                        onGrab={(e) => { if (g.milestone && !isDraft(g.milestone.id)) stages.start(e, g.milestone.id) }}
                        onUp={at > 0 ? () => putStage(key, at - 1) : undefined} onDown={at >= 0 && at < milestones.length - 1 ? () => putStage(key, at + 1) : undefined}
                      />
                    </div>
                  )}
                  {!folded && g.tasks.map((x) => <StepRow key={keyOf(x.id)} task={x} list={key} waiting={isOpen(x) && isWaiting(x, byId)} open={open === x.id} onCheck={check} />)}
                  <div data-end data-in={key} className={cx(!folded && milestones.length > 0 && 'pb-3')}>
                    {!folded && !narrowed && (
                      <AddRow
                        project={project} defaults={{ milestone_id: g.id }} autoFocus={(!!g.id && isDraft(g.id)) || (!all.length && !milestones.length)}
                        className={cx('transition-opacity duration-150', milestones.length > 0 && g.id !== current && 'opacity-0 focus-within:opacity-100 group-hover/stage:opacity-100 touch:opacity-100')}
                      />
                    )}
                  </div>
                </section>
              )
            })}
            {dating && dated && (
              <DatePicker
                open align="end" withTime value={dated.due_date} time={dated.due_time} onChange={(due_date, due_time) => update.mutate({ id: dated.id, due_date, due_time })}
                onOpenChange={(o) => { if (!o) { giveBack(dating.el); setDating(null) } }}
              ><span aria-hidden className="pointer-events-none absolute" style={dating.spot} /></DatePicker>
            )}
          </div>
          <div data-end data-in="stages" data-of="stages" />
          {!narrowed && (naming ? (
            <div className="flex h-10 items-center gap-3 touch:h-12">
              <span className="size-4.5 shrink-0 rounded-full border-[1.5px] border-dashed border-ink-3" />
              <NameField label={t.projects.milestoneHint} placeholder={t.projects.milestoneHint} onDone={(title) => { setNaming(false); if (title) save.mutate({ title }) }} className="flex-1 text-section" />
            </div>
          ) : <button type="button" onClick={() => setNaming(true)} className="flex h-10 items-center gap-3 pr-2 text-ink-3 transition-colors hover:text-ink touch:h-12"><span className="grid w-4.5 place-items-center"><Plus size={14} /></span>{t.projects.addMilestone}</button>)}
        </div>
      </div>
    </StepMenu>
  )
}

function Stage({ project, milestone: m, tasks, folded, onFold, onGrab, onUp, onDown }: {
  project: string; milestone: Milestone | null; tasks: Task[]; folded: boolean; onFold?: () => void; onGrab: (e: React.PointerEvent) => void; onUp?: () => void; onDown?: () => void
}) {
  const t = useT()
  const f = useFormat()
  const compact = useCompact()
  const save = useSaveMilestone(project)
  const remove = useDeleteMilestone(project)
  const [renaming, setRenaming] = useState(false)
  const real = tasks.filter((x) => x.status !== 'dropped')
  const done = real.filter((x) => x.status === 'done').length
  const complete = real.length > 0 && done === real.length
  const count = real.length > 0 && t.projects.progress(done, real.length)
  const rename = () => setTimeout(() => setRenaming(true), 120)
  const menu: MenuEntry[] = m ? [
    { icon: PencilSimple, label: t.common.rename, onSelect: rename },
    onUp && { icon: ArrowUp, label: t.projects.moveUp, onSelect: onUp },
    onDown && { icon: ArrowDown, label: t.projects.moveDown, onSelect: onDown },
    { type: 'separator' },
    { icon: Trash, danger: true, label: t.projects.deleteMilestone, onSelect: () => remove.mutate(m) },
  ] : []
  const title = m?.title ?? t.projects.noMilestone
  const due = m && (
    <DatePicker align={compact ? 'start' : 'end'} value={m.due_date} onChange={(due_date) => save.mutate({ id: m.id, due_date })}>
      <button
        type="button" aria-label={t.projects.milestoneDue} onClick={(e) => e.stopPropagation()}
        className={cx('rounded-sm text-ink-3 tabular-nums transition-colors hover:text-ink', compact ? 'before:absolute before:-inset-y-3 relative' : 'w-29 px-1 py-0.5 text-right text-sm hover:bg-active', !m.due_date && !compact && 'opacity-0 focus-visible:opacity-100 group-hover/head:opacity-100 aria-expanded:opacity-100')}
      >{m.due_date ? (compact ? t.projects.until(f.dayShort(m.due_date)) : f.dayShort(m.due_date)) : t.tasks.due}</button>
    </DatePicker>
  )
  return (
    <div
      {...(m && { 'data-item': m.id, 'data-in': 'stages', 'data-of': 'stages', 'data-lift': 'fit' })} onPointerDown={onGrab} onClick={compact && !renaming ? onFold : undefined}
      className="group/head relative -mx-2 flex min-h-10 select-none items-center gap-3 rounded-lg px-2 md:pr-9 [-webkit-touch-callout:none] touch:min-h-14"
    >
      {onFold && !compact && (
        <button
          type="button" aria-expanded={!folded} aria-label={folded ? t.projects.unfold : t.projects.fold} onClick={onFold}
          className={cx('absolute -left-3 grid h-9 w-5 place-items-center rounded-md text-ink-4 transition-opacity hover:text-ink focus-visible:opacity-100', !folded && 'opacity-0 group-hover/head:opacity-100')}
        ><CaretDown size={11} weight="bold" className={cx('transition-transform duration-150', folded && '-rotate-90')} /></button>
      )}
      {complete ? <CheckCircle size={20} weight="fill" className="-mx-px shrink-0 text-hue" /> : <OrbitRing size={18} value={real.length ? done / real.length : null} />}
      <div className="min-w-0 flex-1 md:flex md:items-baseline md:gap-2.5">
        {renaming && m ? (
          <NameField value={m.title} label={t.projects.milestoneHint} onDone={(v) => { setRenaming(false); if (v) save.mutate({ id: m.id, title: v }) }} className="w-full text-section" />
        ) : m && !compact ? (
          <button type="button" title={title} onClick={() => setRenaming(true)} className={cx('min-w-0 cursor-text truncate text-section', complete && 'text-ink-2')}>{title}</button>
        ) : <span title={title} className={cx('block min-w-0 truncate text-section', complete && 'text-ink-2')}>{title}</span>}
        {compact ? <div className="text-sm text-ink-3 tabular-nums">{count}{count && m?.due_date && ' · '}{m?.due_date && due}</div> : !renaming && count && <span className="shrink-0 text-sm text-ink-3 tabular-nums">{count}</span>}
      </div>
      {!compact && due}
      {m && (
        <Menu items={menu}>
          <IconButton icon={DotsThree} size="sm" weight="bold" label={t.common.more} onClick={(e) => e.stopPropagation()} className="md:absolute! md:right-1.5 md:opacity-0 focus-visible:opacity-100 aria-expanded:opacity-100 group-hover/head:opacity-100" />
        </Menu>
      )}
    </div>
  )
}

const StepRow = memo(function StepRow({ task: x, list, waiting, open, onCheck }: { task: Task; list: string; waiting: boolean; open: boolean; onCheck: (task: Task, done: boolean) => void }) {
  const t = useT()
  const f = useFormat()
  const today = useToday()
  const closed = !isOpen(x)
  const due = closed ? x.completed_at && f.dayShort(x.completed_at) : dueLabel(x, f, today)
  const now = !closed && !!x.due_date && differenceInCalendarDays(toDate(x.due_date), today) === 0
  const estimate = !closed && x.estimate_min ? f.duration(x.estimate_min) : ''
  const parts = x.subtasks_total ?? 0
  const more = !!(estimate || (due && !closed))
  // On phones the ring stays level with the first line, whether or not there is a second one.
  const lead = more ? 'max-md:pt-2' : 'max-md:pt-3'
  return (
    <div
      data-item={x.id} data-step={x.id} data-in={list} data-row tabIndex={0} aria-label={x.title}
      className={cx('group/row relative -mx-2 flex min-h-9 select-none items-center gap-3 rounded-lg px-2 outline-offset-[-2px] transition-colors [-webkit-touch-callout:none] max-md:items-start md:pr-9 touch:min-h-11', open ? 'bg-active' : 'hover:bg-hover')}
    >
      {/* A grey ring says that other steps come first, the same as on the map. */}
      <span className={cx('flex max-md:mt-px', lead)} style={waiting ? ({ '--hue': 'var(--ink-4)' } as CSSProperties) : undefined}><TaskCheck done={x.status === 'done'} dropped={x.status === 'dropped'} doing={x.status === 'doing'} label={x.title} onChange={(d) => onCheck(x, d)} /></span>
      <div className={cx('min-w-0 flex-1 md:flex md:items-center md:gap-2 md:py-1.5', lead, more ? 'max-md:pb-2' : 'max-md:pb-3')}>
        <span className={cx('min-w-0 transition-colors duration-300 max-md:line-clamp-2 md:truncate', closed ? 'text-ink-3' : waiting && 'text-ink-2', x.status === 'dropped' && 'line-through')}>{x.title}</span>
        <Priority value={closed ? 0 : x.priority} className="max-md:hidden" />
        {parts > 0 && <span className="inline-flex shrink-0 items-center gap-1 text-xs text-ink-3 tabular-nums max-md:hidden"><ListChecks size={13} />{x.subtasks_done}/{parts}</span>}
        {more && <div className="text-sm text-ink-3 tabular-nums md:hidden">{estimate}{estimate && due && ' · '}<span className={cx(now && 'text-sun-ink')}>{due}</span></div>}
      </div>
      <span className="shrink-0 text-right text-sm text-ink-3 tabular-nums max-md:hidden">{estimate}</span>
      {closed ? <span className="w-29 shrink-0 px-1 text-right text-sm text-ink-3 tabular-nums max-md:hidden">{due}</span> : (
        <button
          type="button" data-due aria-label={t.tasks.due}
          className={cx('w-29 shrink-0 rounded-sm px-1 py-0.5 text-right text-sm tabular-nums transition-colors hover:bg-active hover:text-ink max-md:hidden', now ? 'text-sun-ink' : 'text-ink-3', !due && 'opacity-0 focus-visible:opacity-100 group-hover/row:opacity-100')}
        >{due ?? t.tasks.due}</button>
      )}
      <IconButton icon={DotsThree} size="sm" weight="bold" label={t.common.more} onClick={openStepMenu} data-nodrag className="absolute! right-1.5 opacity-0 focus-visible:opacity-100 group-hover/row:opacity-100 max-md:hidden" />
    </div>
  )
})

export function ListViewSkeleton() {
  return (
    <div aria-busy="true" className={cx(FRAME, 'min-h-0 flex-1 overflow-hidden')}>
      {Array.from({ length: 12 }, (_, i) => (
        // biome-ignore lint: static placeholder rows
        <div key={i} className={cx('flex items-center gap-3', i % 5 === 0 ? 'h-10' : 'h-9 touch:h-11', i > 0 && i % 5 === 0 && 'mt-12')}>
          <span className="skeleton size-4.5 shrink-0 rounded-full!" /><span className="skeleton h-3" style={{ width: `${i % 5 === 0 ? 18 : 52 - ((i * 13) % 24)}%` }} />
        </div>
      ))}
    </div>
  )
}
