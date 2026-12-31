import { ArrowDown, ArrowUp, CalendarBlank, Check, CheckCircle, CheckSquare, Columns, Flag, PencilSimple, SlidersHorizontal, Stack, Trash, X } from '@phosphor-icons/react'
import { differenceInCalendarDays } from 'date-fns'
import { AnimatePresence } from 'motion/react'
import * as motion from 'motion/react-m'
import { type CSSProperties, memo, type ReactNode, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { type Column, isDraft, keyOf, useEditTasks, useGoals, useMoveTask } from '@/api/projects'
import { useDeleteTasks, useToggleTask, useUpdateTask } from '@/api/tasks'
import type { Task, TaskPatch } from '@/api/types'
import { useCourses } from '@/app/session'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { toDate, useFormat } from '@/lib/format'
import { useHotkeys } from '@/lib/hotkeys'
import { useMediaQuery } from '@/lib/media'
import { leave, spring } from '@/lib/motion'
import { useToday } from '@/lib/now'
import { DatePicker, DurationField, IconButton, Menu, type MenuEntry, TaskCheck, Tooltip, useCompact } from '@/ui'
import { dueLabel } from '../tasks/due'
import { useOpenTask } from '../tasks/TaskRow'
import { AddRow } from './AddTask'
import { giveBack, spotIn } from './gesture'
import { statusIcon } from './menu'
import { columnOf, isOpen, isWaiting, place } from './model'
import { NameField } from './NameField'
import type { ViewProps } from './Project'
import { useSortable } from './sortable'
import { stepOf, StepMenu } from './StepMenu'

type Meta = { width: number; right?: boolean; extra?: boolean; down?: boolean }
const FIELDS = {
  status: { width: 116 }, milestone: { width: 188 }, due: { width: 132 }, priority: { width: 112, down: true }, estimate: { width: 104, right: true }, spent: { width: 108, right: true },
  start: { width: 120, extra: true }, course: { width: 180, extra: true }, goal: { width: 180, extra: true },
} satisfies Record<string, Meta>
type Field = keyof typeof FIELDS
type Key = 'title' | Field
type Sort = { key: Key; down: boolean }
const NAMES = Object.keys(FIELDS) as Field[]
const meta = (k: Field): Meta => FIELDS[k]

function read<T>(key: string, fallback: T): T {
  try { return (JSON.parse(localStorage.getItem(key) ?? 'null') as T | null) ?? fallback } catch { return fallback }
}

/** Without an estimate of one's own the plan counts with the usual time of such work. The column says so, or nobody could tell what its sum is made of. */
const usual = (x: Task) => !x.estimate_min && x.status !== 'dropped' && !!x.expected_min
const about = (minutes: string) => `≈\u00a0${minutes}`

export function TableView({ project, milestones, all, tasks }: ViewProps) {
  const t = useT()
  const f = useFormat()
  const compact = useCompact()
  const touch = useMediaQuery('(hover: none)')
  const { open, show } = useOpenTask()
  const courses = useCourses()
  const goals = useGoals().data
  const update = useUpdateTask()
  const edit = useEditTasks()
  const move = useMoveTask(project.id)
  const remove = useDeleteTasks()
  const toggle = useToggleTask()
  const latest = useRef(toggle)
  latest.current = toggle
  const check = useCallback((task: Task, done: boolean) => latest.current(task, done), [])
  const body = useRef<HTMLDivElement>(null)

  // --- columns and order

  const [fields, setFields] = useState<Field[]>(() => read<Field[]>('orbit.table.columns', NAMES.filter((k) => !meta(k).extra)).filter((k) => k in FIELDS))
  const shown = NAMES.filter((k) => fields.includes(k))
  const flip = (k: Field) => { const next = fields.includes(k) ? fields.filter((x) => x !== k) : [...fields, k]; setFields(next); localStorage.setItem('orbit.table.columns', JSON.stringify(next)) }
  const saved = `orbit.project.${project.id}.sort`
  const [sort, setSort] = useState<Sort | null>(() => read<Sort | null>(saved, null))
  /** First press sorts, the second turns the order round, the third gives back the order of the project. */
  const sortBy = (key: Key) => {
    const natural = key !== 'title' && !!meta(key).down
    const next = sort?.key !== key ? { key, down: natural } : sort.down === natural ? { key, down: !natural } : null
    setSort(next)
    localStorage.setItem(saved, JSON.stringify(next))
  }

  const byId = useMemo(() => new Map(all.map((x) => [x.id, x])), [all])
  const names = useMemo(() => ({
    milestone: new Map(milestones.map((m) => [m.id, m.title])), course: new Map(courses.map((c) => [c.id, c.title])), goal: new Map((goals ?? []).map((g) => [g.id, g.title])),
  }), [milestones, courses, goals])
  const rows = useMemo(() => {
    if (!sort) return tasks
    const value = (x: Task): string | number | null => {
      switch (sort.key) {
        case 'title': return x.title
        case 'status': return project.columns.indexOf(columnOf(x, project.columns)!)
        case 'milestone': { const i = milestones.findIndex((m) => m.id === x.milestone_id); return i < 0 ? null : i }
        case 'due': return x.due_date && `${x.due_date} ${x.due_time ?? '99'}`
        case 'priority': return x.priority || null
        case 'estimate': return x.estimate_min ?? (usual(x) ? x.expected_min : null)
        case 'spent': return x.spent_min || null
        case 'start': return x.start_date
        case 'course': return names.course.get(x.course_id ?? '') ?? null
        case 'goal': return names.goal.get(x.goal_id ?? '') ?? null
      }
    }
    const list = tasks.map((task) => ({ task, v: value(task) }))
    // Empty cells stay at the end in both directions: they are never what one looks for.
    return list.sort((a, b) => {
      if (a.v === null || b.v === null) return Number(a.v === null) - Number(b.v === null) || a.task.position - b.task.position
      const d = typeof a.v === 'string' ? a.v.localeCompare(String(b.v), f.locale, { numeric: true }) : a.v - Number(b.v)
      return (sort.down ? -d : d) || a.task.position - b.task.position
    }).map((x) => x.task)
  }, [tasks, sort, project.columns, milestones, names, f.locale])

  const sorting = useSortable({
    version: rows, lock: true,
    onDrop: ({ id, index }) => { const task = byId.get(id); const to = task && place(id, rows.filter((x) => x.id !== id), index, all); if (to) move.mutate({ task, ...to }) },
  })

  // --- selection

  const [selected, setSelected] = useState<ReadonlySet<string>>(new Set())
  const last = useRef<string | null>(null)
  const picked = useMemo(() => rows.filter((x) => selected.has(x.id)).map((x) => x.id), [rows, selected])
  const pick = (id: string, range: boolean) => {
    const next = new Set(selected)
    if (range && last.current) {
      const [a, b] = [rows.findIndex((x) => x.id === last.current), rows.findIndex((x) => x.id === id)].sort((p, q) => p - q)
      for (const x of rows.slice(Math.max(0, a!), b! + 1)) next.add(x.id)
    } else if (!next.delete(id)) next.add(id)
    last.current = id
    setSelected(next)
  }
  const clear = () => { setSelected(new Set()); last.current = null }
  useHotkeys({ 'mod+a': () => setSelected(new Set(rows.map((x) => x.id))) })
  useEffect(() => {
    if (!picked.length) return
    const escape = (e: KeyboardEvent) => { if (e.key === 'Escape' && !e.defaultPrevented && !document.querySelector('[role=menu][data-state=open],[role=dialog][data-state=open]:not([data-panel])')) { e.preventDefault(); setSelected(new Set()) } }
    window.addEventListener('keydown', escape, true)
    return () => window.removeEventListener('keydown', escape, true)
  }, [picked.length])

  // --- editing: one editor for the whole table, standing over the cell it belongs to

  const [editing, setEditing] = useState<{ id: string; key: Key; spot: CSSProperties; el: HTMLElement } | null>(null)
  const task = editing ? byId.get(editing.id) : undefined
  const begin = (id: string, key: Key, el: HTMLElement) => { if (key !== 'spent') setEditing({ id, key, el, spot: spotIn(el, body.current!) }) }
  const finish = () => { if (editing) { const { id, key } = editing; giveBack(editing.el.isConnected ? editing.el : null); requestAnimationFrame(() => { if (document.activeElement === document.body) cellOf(id, key)?.focus({ preventScroll: true }) }) } setEditing(null) }
  const cellOf = (id: string, key: Key) => body.current?.querySelector<HTMLElement>(`[data-step="${id}"] [data-cell="${key}"]`)
  /** A change in one of several selected rows is meant for all of them. */
  const change = (id: string, patch: TaskPatch) => { if (selected.has(id) && picked.length > 1) edit.mutate({ ids: picked, patch }); else update.mutate({ id, ...patch }) }
  const toColumn = (id: string, c: Column) => {
    const x = byId.get(id)
    if (selected.has(id) && picked.length > 1) edit.mutate({ ids: picked, patch: { column_id: c.id, status: c.status } })
    else if (x) move.mutate({ task: x, after: null, before: null, position: x.position, column: c })
  }
  const columnItems = (current: Column | undefined, onSelect: (c: Column) => void) => project.columns.map((c): MenuEntry => ({ type: 'check', icon: statusIcon[c.status], label: c.name, checked: c.id === current?.id, onSelect: () => onSelect(c) }))
  const stageItems = (current: string | null | undefined, onSelect: (id: string | null) => void): MenuEntry[] => [
    ...milestones.map((m): MenuEntry => ({ type: 'check', label: m.title, checked: m.id === current, onSelect: () => onSelect(m.id) })), milestones.length > 0 && { type: 'separator' }, { type: 'check', label: t.projects.noMilestone, checked: current === null, onSelect: () => onSelect(null) },
  ]
  const priorityItems = (current: number | null, onSelect: (p: number) => void) => [3, 2, 1, 0].map((p): MenuEntry => ({ type: 'check', label: t.priorities[p]!, checked: p === current, onSelect: () => onSelect(p) }))
  const menuFor = (x: Task, key: Key): MenuEntry[] => {
    if (key === 'status') return columnItems(columnOf(x, project.columns), (c) => toColumn(x.id, c))
    if (key === 'milestone') return stageItems(x.milestone_id, (milestone_id) => change(x.id, { milestone_id }))
    if (key === 'priority') return priorityItems(x.priority, (priority) => change(x.id, { priority }))
    if (key === 'course') return [...courses.filter((c) => !c.archived || c.id === x.course_id).map((c): MenuEntry => ({ type: 'check', hue: c.color, label: c.title, checked: c.id === x.course_id, onSelect: () => change(x.id, { course_id: c.id }) })), courses.length > 0 && { type: 'separator' }, { type: 'check', label: t.common.none, checked: !x.course_id, onSelect: () => change(x.id, { course_id: null }) }]
    return [...(goals ?? []).filter((g) => g.status === 'active' || g.id === x.goal_id).map((g): MenuEntry => ({ type: 'check', label: g.title, checked: g.id === x.goal_id, onSelect: () => change(x.id, { goal_id: g.id }) })), !!goals?.length && { type: 'separator' }, { type: 'check', label: t.projects.noGoal, checked: !x.goal_id, onSelect: () => change(x.id, { goal_id: null }) }]
  }

  const onClick = (e: React.MouseEvent) => {
    const el = e.target as HTMLElement
    const id = stepOf(el)
    if (!id || isDraft(id)) return
    if (el.closest('[data-pick]') || (picked.length > 0 && touch) || e.metaKey || e.ctrlKey || (e.shiftKey && picked.length > 0)) { pick(id, e.shiftKey); return }
    const cell = el.closest<HTMLElement>('[data-cell]')
    if (!cell) return
    const key = cell.dataset.cell as Key
    if (el.closest('[data-rename]')) begin(id, 'title', cell)
    else if (key === 'title') show(open === id ? null : id)
    else begin(id, key, cell)
  }
  const onKeyDown = (e: React.KeyboardEvent) => {
    const cell = e.target as HTMLElement
    const key = cell.dataset.cell as Key | undefined
    const id = stepOf(cell)
    const at = rows.findIndex((x) => x.id === id)
    if (!key || !id || at < 0 || e.metaKey || e.ctrlKey) return
    const [dx, dy] = ({ ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] } as Record<string, [number, number]>)[e.key] ?? [0, 0]
    if (dx) { e.preventDefault(); const line = ['title', ...shown] as Key[]; const next = line[line.indexOf(key) + dx]; if (next) cellOf(id, next)?.focus() }
    else if (dy) {
      e.preventDefault()
      const next = rows[at + dy]
      if (!next) return
      if (e.altKey) { if (sort) return; sorting.follow(id); const to = place(id, rows.filter((x) => x.id !== id), at + dy, all); if (to) move.mutate({ task: rows[at]!, ...to }); return }
      if (e.shiftKey) { setSelected(new Set([...selected, id, next.id])); last.current = next.id }
      cellOf(next.id, key)?.focus()
    } else if (e.key === 'Enter') { e.preventDefault(); if (key === 'title') show(id); else begin(id, key, cell) }
    else if (e.key === 'F2') { e.preventDefault(); begin(id, 'title', cellOf(id, 'title')!) }
    else if (e.key === ' ' || e.code === 'KeyX') { e.preventDefault(); pick(id, false) }
    else if (e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); remove.mutate(selected.has(id) ? picked : [id]); clear() }
  }

  const label = (k: Key) => t.projects.table[k]
  const everything = picked.length > 0 && picked.length === rows.length
  const sum = (k: 'expected_min' | 'spent_min') => { const n = rows.reduce((s, x) => s + (x.status === 'dropped' ? 0 : (x[k] ?? 0)), 0); return n ? f.duration(n) : '' }
  const guessed = rows.filter(usual).length
  const [name, tail] = compact ? [212, 48] : [300, 44]
  const cols = { '--cols': `minmax(${name}px, 1fr) ${shown.map((k) => `${FIELDS[k].width}px`).join(' ')} ${tail}px` } as CSSProperties
  const head = (k: Key) => {
    const on = sort?.key === k
    const right = k !== 'title' && meta(k).right
    const Arrow = (on ? sort.down : k !== 'title' && meta(k).down) ? ArrowDown : ArrowUp
    return (
      <div key={k} role="columnheader" aria-sort={on ? (sort.down ? 'descending' : 'ascending') : 'none'} className={cx('flex min-w-0 items-center', right && 'justify-end', k === 'title' && 'sticky left-0 z-10 bg-canvas pl-4 md:pl-5')}>
        {k === 'title' && !touch && (
          <Box on={everything} some={picked.length > 0} label={t.projects.table.selectAll} onClick={() => (everything ? clear() : setSelected(new Set(rows.map((x) => x.id))))} className={cx('absolute inset-y-0 left-0', !picked.length && 'opacity-0 focus-visible:opacity-100 group-hover/head:opacity-100')} />
        )}
        <button type="button" title={t.projects.table.sort(label(k).toLowerCase())} onClick={() => sortBy(k)} className={cx('group/sort flex h-7 min-w-0 items-center gap-1 rounded-md px-1.5 hover:bg-hover hover:text-ink touch:h-10', right ? 'flex-row-reverse' : k === 'title' ? '-ml-1.5' : '', on && 'text-ink')}>
          <span className="truncate">{label(k)}</span><Arrow size={11} weight="bold" className={cx('shrink-0 transition-opacity', !on && 'opacity-0 group-hover/sort:opacity-50')} />
        </button>
      </div>
    )
  }

  return (
    <StepMenu project={project} milestones={milestones} all={all} extra={(x) => [{ icon: CheckSquare, label: selected.has(x.id) ? t.projects.table.clear : t.projects.table.select, shortcut: 'X', onSelect: () => pick(x.id, false) }]}>
      <div
        className="group/table scroll-area relative min-h-0 flex-1 border-t border-line" style={cols}
        onScroll={(e) => { const el = e.currentTarget; if (el.scrollLeft > 0 !== (el.dataset.moved !== undefined)) { if (el.scrollLeft > 0) el.dataset.moved = ''; else delete el.dataset.moved } }}
      >
        <div role="grid" aria-label={project.title} aria-multiselectable className="flex min-h-full flex-col" style={{ minWidth: shown.reduce((w, k) => w + FIELDS[k].width, name + tail) }}>
          <div role="row" className="group/head sticky top-0 z-20 grid h-9 border-b border-line bg-canvas text-sm text-ink-3 [grid-template-columns:var(--cols)] touch:h-11">
            {head('title')}
            {shown.map(head)}
            <div role="columnheader" className="flex items-center justify-end pr-3">
              <Menu items={[{ type: 'label', label: t.projects.table.columns }, ...NAMES.map((k): MenuEntry => ({ type: 'check', label: label(k), checked: fields.includes(k), keepOpen: true, onSelect: () => flip(k) }))]}><IconButton icon={SlidersHorizontal} size="sm" label={t.projects.table.columns} /></Menu>
            </div>
          </div>
          <div ref={body} className="relative" onClick={onClick} onKeyDown={onKeyDown}>
            <div ref={sorting.root} data-flow="rows" className="relative" onPointerDown={(e) => { const id = stepOf(e.target); if (id && !isDraft(id) && !sort && !picked.length) sorting.start(e, id) }}>
              {rows.map((x, i) => (
                <Line
                  key={keyOf(x.id)} task={x} shown={shown.join()} first={i === 0} on={selected.has(x.id)} choosing={picked.length > 0} open={open === x.id} waiting={isOpen(x) && isWaiting(x, byId)} editing={editing?.id === x.id ? editing.key : null}
                  column={columnOf(x, project.columns)?.name ?? ''} milestone={names.milestone.get(x.milestone_id ?? '') ?? ''} course={names.course.get(x.course_id ?? '') ?? ''} goal={names.goal.get(x.goal_id ?? '') ?? ''} onCheck={check}
                  field={editing?.id !== x.id ? null : editing.key === 'title' ? (
                    <NameField value={x.title} label={t.common.title} onDone={(title) => { if (title) update.mutate({ id: x.id, title }); finish() }} className="w-full" />
                  ) : editing.key === 'estimate' ? <Estimate value={x.estimate_min} hint={t.tasks.estimateAuto(f.duration(x.expected_min))} onDone={(estimate_min) => { if (estimate_min !== x.estimate_min) change(x.id, { estimate_min }); finish() }} /> : null}
                />
              ))}
              <div data-end data-in="rows" />
            </div>
            {editing && task && (editing.key === 'due' || editing.key === 'start') && (
              <DatePicker
                open withTime={editing.key === 'due'} value={editing.key === 'due' ? task.due_date : task.start_date} time={editing.key === 'due' ? task.due_time : null} onOpenChange={(o) => { if (!o) finish() }}
                onChange={(day, time) => change(task.id, editing.key === 'due' ? { due_date: day, due_time: time } : { start_date: day })}
              ><span aria-hidden className="pointer-events-none absolute" style={editing.spot} /></DatePicker>
            )}
            {editing && task && ['status', 'milestone', 'priority', 'course', 'goal'].includes(editing.key) && (
              <Menu open align="start" items={menuFor(task, editing.key)} onOpenChange={(o) => { if (!o) finish() }}><span aria-hidden className="pointer-events-none absolute" style={editing.spot} /></Menu>
            )}
          </div>
          <div role="row" className="sticky left-0 w-max min-w-72 px-4 py-0.5 md:px-5"><div role="gridcell"><AddRow project={project} autoFocus={!all.length} /></div></div>
          <div className="flex-1" />
          {rows.length > 0 && (
            <div role="row" className="sticky bottom-0 z-20 grid h-9 border-t border-line bg-canvas text-sm text-ink-3 tabular-nums [grid-template-columns:var(--cols)]">
              <div role="gridcell" className="sticky left-0 flex items-center bg-canvas pl-4 md:pl-5">{t.projects.count[project.kind](rows.length)}</div>
              {shown.map((k) => <div key={k} role="gridcell" className={cx('flex items-center px-1.5', meta(k).right && 'justify-end')}>{k === 'estimate' ? <Tooltip side="top" label={guessed ? t.projects.table.sumUsual(guessed) : t.projects.table.sum}><span tabIndex={0} className="rounded-sm">{guessed ? about(sum('expected_min')) : sum('expected_min')}</span></Tooltip> : k === 'spent' ? sum('spent_min') : ''}</div>)}
              <span />
            </div>
          )}
        </div>
      </div>
      <AnimatePresence>
        {picked.length > 0 && (
          <motion.div
            initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 10, transition: leave }} transition={spring}
            className="absolute inset-x-0 bottom-12 z-30 mx-auto flex w-max max-w-[calc(100%-16px)] items-center gap-0.5 rounded-xl bg-raised p-1.5 shadow-pop"
          >
            <span className="whitespace-nowrap px-2.5 text-ink-2 tabular-nums max-md:text-sm">{t.projects.table.selected(picked.length)}</span>
            <IconButton icon={CheckCircle} label={t.common.done} tooltipSide="top" onClick={() => { const ids = picked.filter((id) => isOpen(byId.get(id)!)); if (ids.length) edit.mutate({ ids, patch: { status: 'done' } }); clear() }} />
            {!compact && <Menu side="top" align="center" items={columnItems(undefined, (c) => { edit.mutate({ ids: picked, patch: { column_id: c.id, status: c.status } }); clear() })}><IconButton icon={Columns} label={t.projects.table.status} tooltipSide="top" /></Menu>}
            <Menu side="top" align="center" items={stageItems(undefined, (milestone_id) => { edit.mutate({ ids: picked, patch: { milestone_id } }); clear() })}><IconButton icon={Stack} label={t.projects.milestone} tooltipSide="top" /></Menu>
            <DatePicker value={null} onChange={(due_date) => { edit.mutate({ ids: picked, patch: { due_date } }); clear() }}><IconButton icon={CalendarBlank} label={t.tasks.due} tooltipSide="top" /></DatePicker>
            <Menu side="top" align="center" items={priorityItems(null, (priority) => { edit.mutate({ ids: picked, patch: { priority } }); clear() })}><IconButton icon={Flag} label={t.tasks.priority} tooltipSide="top" /></Menu>
            <IconButton icon={Trash} label={t.common.delete} tooltipSide="top" onClick={() => { remove.mutate(picked); clear() }} />
            <span className="mx-1 h-5 w-px shrink-0 bg-line" />
            <IconButton icon={X} label={t.projects.table.clear} tooltipSide="top" onClick={clear} />
          </motion.div>
        )}
      </AnimatePresence>
    </StepMenu>
  )
}

function Box({ on, some, label, className, onClick }: { on: boolean; some?: boolean; label: string; className?: string; onClick?: () => void }) {
  return (
    <button type="button" data-pick data-nodrag role="checkbox" aria-checked={on ? true : some ? 'mixed' : false} aria-label={label} tabIndex={-1} onClick={onClick} className={cx('group/box flex w-5 items-center pl-px transition-opacity', className)}>
      <span className={cx('grid size-3.5 place-items-center rounded-sm transition-colors', on || some ? 'bg-ink text-inverse' : 'shadow-[inset_0_0_0_1.5px_var(--line-strong)] group-hover/box:shadow-[inset_0_0_0_1.5px_var(--ink-3)]')}>
        {on ? <Check size={10} weight="bold" /> : some ? <span className="h-0.5 w-1.75 rounded-full bg-inverse" /> : null}
      </span>
    </button>
  )
}

function Estimate({ value, hint, onDone }: { value: number | null; hint: string; onDone: (v: number | null) => void }) {
  const t = useT()
  const box = useRef<HTMLDivElement>(null)
  const next = useRef(value)
  useEffect(() => { box.current?.querySelector('input')?.focus() }, [])
  // The field commits on its own blur first; only then the final value is known.
  return (
    <div ref={box} data-nodrag onClick={(e) => e.stopPropagation()} onKeyDown={(e) => { e.stopPropagation(); if (e.key === 'Escape') { next.current = value; onDone(value) } }} onBlur={() => setTimeout(() => onDone(next.current), 0)}>
      <DurationField value={value} onChange={(v) => { next.current = v }} label={t.projects.table.estimate} placeholder={hint} className="h-7! w-full px-1.5! text-right text-sm!" />
    </div>
  )
}

/** One row. Cells are plain buttons, the editors live outside, so hundreds of rows stay light. */
const Line = memo(function Line({ task: x, shown, first, on, choosing, open, waiting, editing, field, column, milestone, course, goal, onCheck }: {
  task: Task; shown: string; first: boolean; on: boolean; choosing: boolean; open: boolean; waiting: boolean; editing: Key | null; field: ReactNode; column: string; milestone: string; course: string; goal: string; onCheck: (task: Task, done: boolean) => void
}) {
  const t = useT()
  const f = useFormat()
  const today = useToday()
  const closed = !isOpen(x)
  const text: Record<Field, string> = {
    status: x.status === 'dropped' ? t.statuses.dropped : column, milestone, course, goal, due: dueLabel(x, f, today) ?? '', start: x.start_date ? f.dayShort(x.start_date) : '',
    priority: x.priority ? t.priorities[x.priority]! : '', estimate: x.estimate_min ? f.duration(x.estimate_min) : usual(x) ? about(f.duration(x.expected_min)) : '', spent: x.spent_min ? f.duration(x.spent_min) : '',
  }
  const now = !closed && !!x.due_date && differenceInCalendarDays(toDate(x.due_date), today) === 0
  return (
    <div
      role="row" aria-selected={on} data-item={x.id} data-step={x.id} data-in="rows" data-on={on || open || undefined}
      className="group/row grid h-9 select-none border-b border-line bg-(--row) [--row:transparent] [-webkit-touch-callout:none] [grid-template-columns:var(--cols)] hover:[--row:var(--hover)] data-on:[--row:var(--active)] touch:h-11"
    >
      <div className="sticky left-0 z-10 flex min-w-0 items-center gap-2.5 pl-4 [background:linear-gradient(var(--row),var(--row)),var(--canvas)] group-data-moved/table:shadow-[1px_0_0_var(--line)] md:pl-5">
        <span role="gridcell" className="contents"><Box on={on} label={`${t.projects.table.select}: ${x.title}`} className={cx('absolute inset-y-0 left-0', choosing ? (on ? '' : 'opacity-60') : 'opacity-0 group-hover/row:opacity-100 touch:hidden')} /></span>
        <span role="gridcell" className="flex" style={waiting ? ({ '--hue': 'var(--ink-4)' } as CSSProperties) : undefined}><TaskCheck done={x.status === 'done'} dropped={x.status === 'dropped'} doing={x.status === 'doing'} label={x.title} onChange={(d) => onCheck(x, d)} /></span>
        {editing === 'title' ? <div className="min-w-0 flex-1 pr-3">{field}</div> : (
          <div role="gridcell" data-cell="title" tabIndex={first ? 0 : -1} className="flex h-full min-w-0 flex-1 items-center gap-2 rounded-md pr-2 outline-offset-[-2px]">
            <span className={cx('min-w-0 truncate', closed ? 'text-ink-3' : waiting && 'text-ink-2', x.status === 'dropped' && 'line-through')}>{x.title}</span>
            <span className="flex-1" />
            <button type="button" data-rename data-nodrag tabIndex={-1} aria-label={t.common.rename} title={t.common.rename} className="grid size-6 shrink-0 place-items-center rounded-md text-ink-3 opacity-0 hover:bg-hover hover:text-ink group-hover/row:opacity-100 touch:hidden"><PencilSimple size={14} /></button>
          </div>
        )}
      </div>
      {(shown ? (shown.split(',') as Field[]) : []).map((k) => (
        <div key={k} className="flex min-w-0 items-center">
          {editing === k && field ? <div className="w-full">{field}</div> : (
            <div
              role="gridcell" data-cell={k} tabIndex={-1} aria-label={`${t.projects.table[k]}: ${text[k] || '—'}`}
              className={cx(
                'flex h-7 w-full min-w-0 items-center gap-1.5 rounded-md px-1.5 text-sm tabular-nums outline-offset-[-2px] transition-colors touch:h-10', meta(k).right && 'justify-end', k !== 'spent' && 'hover:bg-hover', editing === k && 'bg-active',
                k === 'due' && now ? 'text-sun-ink' : closed || k === 'spent' || (k === 'estimate' && usual(x)) ? 'text-ink-3' : 'text-ink-2',
              )}
            >
              {k === 'priority' && x.priority > 1 && <Flag size={13} weight={x.priority === 3 ? 'fill' : 'regular'} className="shrink-0" />}
              <span title={k === 'estimate' && usual(x) ? t.projects.table.usual : undefined} className={cx('truncate', k === 'estimate' && x.status === 'dropped' && 'line-through')}>{text[k]}</span>
            </div>
          )}
        </div>
      ))}
    </div>
  )
})

export function TableSkeleton() {
  return (
    <div aria-busy="true" className="min-h-0 flex-1 overflow-hidden border-t border-line">
      <div className="h-9 border-b border-line touch:h-11" />
      {Array.from({ length: 14 }, (_, i) => (
        // biome-ignore lint: static placeholder rows
        <div key={i} className="flex h-9 items-center gap-2.5 border-b border-line px-4 md:px-5 touch:h-11">
          <span className="skeleton size-4.5 shrink-0 rounded-full!" /><span className="skeleton h-3" style={{ width: `${34 - ((i * 11) % 18)}%` }} /><span className="flex-1" /><span className="skeleton h-3 w-20 max-md:hidden" /><span className="skeleton h-3 w-28 max-md:hidden" /><span className="skeleton h-3 w-14 max-md:hidden" />
        </div>
      ))}
    </div>
  )
}
