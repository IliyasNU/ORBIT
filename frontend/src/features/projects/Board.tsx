import { ArrowLeft, ArrowRight, DotsThree, ListChecks, PencilSimple, Plus, Trash } from '@phosphor-icons/react'
import { memo, useEffect, useMemo, useRef, useState } from 'react'
import { type Column, isDraft, keyOf, useMoveTask } from '@/api/projects'
import { useDeleteTasks, useToggleTask } from '@/api/tasks'
import type { Project, Task } from '@/api/types'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { isoDay, useFormat } from '@/lib/format'
import { useMediaQuery } from '@/lib/media'
import { useToday } from '@/lib/now'
import { IconButton, Menu, type MenuEntry, useCompact } from '@/ui'
import { dueLabel } from '../tasks/due'
import { Priority, useOpenTask } from '../tasks/TaskRow'
import { AddCard } from './AddTask'
import { MEANINGS, useColumns } from './columns'
import { statusIcon } from './menu'
import { columnOf, isOpen, place } from './model'
import { NameField } from './NameField'
import type { ViewProps } from './Project'
import { useSortable } from './sortable'
import { stepOf, StepMenu } from './StepMenu'

/** A finished column can hold years of work; the rest waits behind a button. */
const LIMIT = 40
const COLUMN = 'flex min-w-62 max-w-92 flex-1 basis-0 flex-col max-md:w-[calc(100vw-52px)] max-md:max-w-none max-md:flex-none max-md:snap-start'

export function Board({ project, milestones, all, tasks }: ViewProps) {
  const t = useT()
  const { open, show } = useOpenTask()
  const compact = useCompact()
  const few = compact || project.columns.length < 4
  const covered = !useMediaQuery('(min-width: 1240px)') && !compact && !!open
  const move = useMoveTask(project.id)
  const toggle = useToggleTask()
  const remove = useDeleteTasks()
  const edit = useColumns(project, all)
  const [adding, setAdding] = useState<string | null>(() => (all.length ? null : (project.columns[0]?.id ?? null)))
  const [naming, setNaming] = useState(false)
  const [full, setFull] = useState<ReadonlySet<string>>(new Set())

  const byId = useMemo(() => new Map(all.map((x) => [x.id, x])), [all])
  const stages = useMemo(() => new Map(milestones.map((m) => [m.id, m.title])), [milestones])
  const lists = useMemo(() => {
    const by = new Map(project.columns.map((c) => [c.id, [] as Task[]]))
    for (const x of tasks) by.get(columnOf(x, project.columns)?.id ?? '')?.push(x)
    return project.columns.map((column) => { const own = by.get(column.id)!; return { column, tasks: own, shown: full.has(column.id) ? own : own.slice(0, LIMIT) } })
  }, [tasks, project.columns, full])

  const put = (id: string, column: string, index: number) => {
    const task = byId.get(id)
    const list = lists.find((l) => l.column.id === column)
    if (!task || !list) return
    move.mutate({ task, ...(place(id, list.tasks.filter((x) => x.id !== id), index, all) ?? { after: null, before: null, position: task.position }), column: list.column })
  }
  const cards = useSortable({ version: lists, flow: 'cards', onDrop: (d) => put(d.id, d.list, d.index) })
  const order = useSortable({ version: `${project.columns.map((c) => c.id).join()}${naming}`, flow: 'columns', axis: 'x', lock: true, onDrop: (d) => edit.move(d.id, d.index) })

  // biome-ignore lint: follows the choice, not every change of the board
  useEffect(() => {
    if (!open) return
    const timer = setTimeout(() => cards.root.current?.querySelector(`[data-step="${open}"]`)?.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: 'smooth' }), 60)
    return () => clearTimeout(timer)
  }, [open, covered])

  const onKeyDown = (e: React.KeyboardEvent) => {
    const card = e.target as HTMLElement
    const task = byId.get(card.dataset.step ?? '')
    if (!task || isDraft(task.id) || e.metaKey || e.ctrlKey) return
    const step = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1], KeyK: [0, -1], KeyJ: [0, 1] }[e.code] as [number, number] | undefined
    if (step) {
      e.preventDefault()
      const [dx, dy] = step
      const at = lists.findIndex((l) => l.column.id === card.dataset.in)
      if (e.altKey) {
        const [from, to] = [lists[at]!, lists[at + dx]]
        const index = from.tasks.indexOf(task) + dy
        if (!to || index < 0 || (dy && index >= from.tasks.length)) return
        cards.follow(task.id)
        put(task.id, to.column.id, Math.min(index, dx ? to.tasks.length : index))
      } else if (dy) {
        const rows = [...card.parentElement!.querySelectorAll<HTMLElement>('[data-step]')]
        rows[rows.indexOf(card) + dy]?.focus()
      } else {
        const flows = [...cards.root.current!.querySelectorAll<HTMLElement>('[data-flow="cards"]')]
        const y = card.getBoundingClientRect().top
        for (let i = at + dx; flows[i]; i += dx) {
          const near = [...flows[i]!.querySelectorAll<HTMLElement>('[data-step]')].map((el) => ({ el, d: Math.abs(el.getBoundingClientRect().top - y) })).sort((a, b) => a.d - b.d)[0]
          if (near) { near.el.focus(); break }
        }
      }
    } else if (e.key === 'Enter') show(task.id)
    else if (e.key === ' ') { e.preventDefault(); toggle(task, isOpen(task)) }
    else if (e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); remove.mutate([task.id]) }
  }

  return (
    <StepMenu project={project} milestones={milestones} all={all}>
      <div
        ref={cards.root} onKeyDown={onKeyDown} onPointerDown={(e) => { const id = stepOf(e.target); if (id && !isDraft(id)) cards.start(e, id) }}
        onClick={(e) => { const id = stepOf(e.target); if (id && !isDraft(id)) show(open === id ? null : id) }}
        className="group/board min-h-0 flex-1 overflow-x-auto overflow-y-hidden overscroll-x-contain pl-4 max-md:snap-x max-md:snap-mandatory max-md:scroll-pl-4 md:pl-5" style={{ scrollPaddingRight: covered ? 440 : 20 }}
      >
        <p id="board-keys" className="sr-only">{t.projects.board.keys}</p>
        <div ref={order.root} data-flow="columns" className="relative flex h-full gap-3 md:gap-4">
          {lists.map(({ column, tasks: own, shown }, i) => (
            <ColumnView
              key={column.id} project={project} column={column} index={i} last={i === lists.length - 1} count={own.length} edit={edit} adding={adding === column.id} onAdd={(on) => setAdding(on ? column.id : null)}
              onGrab={(e) => order.start(e, column.id)} hint={!all.length && i === 0} hidden={own.length - shown.length} onMore={() => setFull(new Set([...full, column.id]))}
            >
              {shown.map((x, k) => <Card key={keyOf(x.id)} task={x} list={column.id} stage={stages.get(x.milestone_id ?? '')} open={open === x.id} first={k === 0} />)}
            </ColumnView>
          ))}
          <div data-end data-in="columns" className="-ml-3 w-0 md:-ml-4" />
          <div className={cx('shrink-0 pr-4 max-md:snap-start md:pr-5', naming ? 'w-68' : few ? 'w-36' : 'w-13')} style={covered ? { paddingRight: 440, width: 560 } : undefined}>
            {naming ? (
              <div className="flex h-10 items-center gap-2"><statusIcon.doing size={15} className="shrink-0 text-ink-4" /><NameField label={t.projects.columns.name} placeholder={t.projects.columns.name} onDone={(name) => { setNaming(false); if (name) edit.add(name) }} className="flex-1 font-medium" /></div>
            ) : !few ? <div className="flex h-10 items-center"><IconButton icon={Plus} label={t.projects.columns.add} onClick={() => setNaming(true)} /></div> : (
              <button type="button" onClick={() => setNaming(true)} className="flex h-10 items-center gap-1.5 whitespace-nowrap pr-2 text-ink-3 transition-colors hover:text-ink"><Plus size={14} />{t.projects.columns.add}</button>
            )}
          </div>
        </div>
      </div>
    </StepMenu>
  )
}

function ColumnView({ project, column: c, index, last, count, edit, adding, onAdd, onGrab, hint, hidden, onMore, children }: {
  project: Project; column: Column; index: number; last: boolean; count: number; edit: ReturnType<typeof useColumns>; adding: boolean; onAdd: (on: boolean) => void
  onGrab: (e: React.PointerEvent) => void; hint: boolean; hidden: number; onMore: () => void; children: React.ReactNode
}) {
  const t = useT()
  const [renaming, setRenaming] = useState(false)
  const composer = useRef<HTMLDivElement>(null)
  // biome-ignore lint: the field stays in sight while cards are added above it
  useEffect(() => { if (adding) composer.current?.scrollIntoView({ block: 'nearest', inline: 'nearest' }) }, [adding, count])
  const Mark = statusIcon[c.status]
  const menu: MenuEntry[] = [
    { icon: PencilSimple, label: t.common.rename, onSelect: () => setTimeout(() => setRenaming(true), 120) },
    index > 0 && { icon: ArrowLeft, label: t.projects.columns.left, onSelect: () => edit.move(c.id, index - 1) },
    !last && { icon: ArrowRight, label: t.projects.columns.right, onSelect: () => edit.move(c.id, index + 1) },
    { type: 'separator' },
    { type: 'label', label: t.projects.columns.means },
    ...MEANINGS.map((s): MenuEntry => ({ type: 'check', icon: statusIcon[s], label: t.statuses[s], checked: c.status === s, onSelect: () => edit.mean(c, s) })),
    { type: 'separator' },
    { icon: Trash, danger: true, label: t.projects.columns.delete, onSelect: () => edit.remove(c) },
  ]
  return (
    <section data-item={c.id} data-in="columns" data-lift="pad" aria-label={c.name} className={cx('group/column', COLUMN)}>
      <header onPointerDown={onGrab} className="flex h-10 shrink-0 select-none items-center gap-2 pl-0.5 [-webkit-touch-callout:none]">
        <Mark size={15} weight={c.status === 'done' ? 'fill' : 'regular'} aria-label={t.statuses[c.status]} className={cx('shrink-0', c.status === 'todo' ? 'text-ink-4' : 'text-hue')} />
        {renaming ? (
          <NameField value={c.name} label={t.projects.columns.name} onDone={(name) => { setRenaming(false); if (name) edit.rename(c.id, name) }} className="flex-1 font-medium" />
        ) : (
          <button type="button" title={c.name} onClick={() => setRenaming(true)} className="tap min-w-0 cursor-text font-medium"><span className="block truncate">{c.name}</span></button>
        )}
        {!renaming && <span className="text-ink-3 tabular-nums">{count || ''}</span>}
        <span className="flex-1" />
        <span data-nodrag className="flex opacity-0 transition-opacity focus-within:opacity-100 group-hover/column:opacity-100 has-aria-expanded:opacity-100 touch:opacity-100">
          <IconButton icon={Plus} size="sm" label={t.projects.addTask[project.kind]} onClick={() => onAdd(true)} />
          <Menu items={menu}><IconButton icon={DotsThree} size="sm" weight="bold" label={t.common.more} /></Menu>
        </span>
      </header>
      <div className="no-scrollbar -mx-1.5 min-h-0 flex-1 overflow-y-auto overscroll-y-contain px-1.5 pb-3 pt-1">
        <div data-flow="cards" className="relative flex flex-col gap-2">
          {children}
          <div data-end data-in={c.id} />
        </div>
        <div className="transition-opacity group-data-sorting/board:opacity-0">
          {hidden > 0 && <button type="button" onClick={onMore} className="flex h-9 w-full items-center px-3 text-sm text-ink-3 hover:text-ink touch:h-11">{t.projects.columns.more(hidden)}</button>}
          {adding ? <div ref={composer} className="scroll-mb-3"><AddCard project={project} defaults={{ column_id: c.id, status: c.status }} onClose={() => onAdd(false)} /></div> : (
            <button type="button" onClick={() => onAdd(true)} className="flex h-9 w-full items-center gap-1.5 rounded-lg px-3 text-ink-3 transition-colors hover:bg-hover hover:text-ink touch:h-11"><Plus size={14} />{t.projects.addTask[project.kind]}</button>
          )}
          {hint && <p className="px-3 pt-2 text-sm text-ink-3">{t.projects.board.emptyText}</p>}
        </div>
      </div>
    </section>
  )
}

const Card = memo(function Card({ task: x, list, stage, open, first }: { task: Task; list: string; stage?: string; open: boolean; first: boolean }) {
  const f = useFormat()
  const today = useToday()
  const closed = !isOpen(x)
  const due = closed ? null : dueLabel(x, f, today)
  const rest = [!closed && !!x.estimate_min && f.duration(x.estimate_min), stage].filter(Boolean).join(' · ')
  const parts = x.subtasks_total ?? 0
  return (
    <div
      data-item={x.id} data-step={x.id} data-in={list} role="button" tabIndex={first ? 0 : -1} aria-describedby="board-keys" aria-label={x.title}
      className={cx(
        'select-none rounded-lg bg-raised px-3 py-2.5 outline-offset-1 transition-shadow [-webkit-touch-callout:none]',
        open ? 'shadow-[0_0_0_1.5px_var(--hue)]' : 'shadow-lift hover:shadow-[0_0_0_1px_var(--line-strong),0_1px_2px_rgb(20_24_31/6%)]',
      )}
    >
      <div className={cx('line-clamp-4 text-pretty hyphens-auto [overflow-wrap:anywhere]', closed && 'text-ink-3', x.status === 'dropped' && 'line-through')}>
        {x.title}<Priority value={closed ? 0 : x.priority} className="ml-1.5 inline align-[-1px]" />
      </div>
      {(due || rest || parts > 0) && (
        <div className="mt-1 flex items-center gap-3 text-sm text-ink-3 tabular-nums">
          <span className="min-w-0 flex-1 truncate">{due && <span className={cx(x.due_date === isoDay(today) && 'text-sun-ink')}>{due}</span>}{due && rest && ' · '}{rest}</span>
          {parts > 0 && <span className="inline-flex shrink-0 items-center gap-1"><ListChecks size={14} />{x.subtasks_done}/{parts}</span>}
        </div>
      )}
    </div>
  )
})

export function BoardSkeleton() {
  return (
    <div aria-busy="true" className="flex min-h-0 flex-1 gap-3 overflow-hidden px-4 md:gap-4 md:px-5">
      {[4, 2, 3].map((n, i) => (
        // biome-ignore lint: static placeholder columns
        <div key={i} className={COLUMN}>
          <div className="flex h-10 items-center"><div className="skeleton h-3 w-24" /></div>
          <div className="flex flex-col gap-2 pt-1">{Array.from({ length: n }, (_, k) => <div key={k} className="skeleton rounded-lg!" style={{ height: k % 3 === 1 ? 80 : 60 }} />)}</div>
        </div>
      ))}
      <div className="w-36 shrink-0" />
    </div>
  )
}
