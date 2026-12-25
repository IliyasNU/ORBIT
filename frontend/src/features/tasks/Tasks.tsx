import { CalendarBlank, CaretRight, CheckCircle, CheckSquareOffset, FolderSimple, MagnifyingGlass, SlidersHorizontal, Trash, X } from '@phosphor-icons/react'
import { AnimatePresence } from 'motion/react'
import * as motion from 'motion/react-m'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useBulkUpdate, useDeleteTasks, useDoneTasks, useOpenTasks } from '@/api/tasks'
import type { Task } from '@/api/types'
import { Page, PageTitle, Section } from '@/app/Page'
import { useContextOf, useCourses, usePrefs, useProjects } from '@/app/session'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { useFormat } from '@/lib/format'
import { useGrowing } from '@/lib/growing'
import { useHotkeys } from '@/lib/hotkeys'
import { spring } from '@/lib/motion'
import { useToday } from '@/lib/now'
import { Button, Combo, DatePicker, Empty, IconButton, ListSkeleton, match, Menu, Segmented } from '@/ui'
import { InlineCapture } from './Capture'
import { dueGroup } from './due'
import { TaskList } from './TaskList'

type Filter = 'all' | 'study' | 'projects' | 'personal' | 'done'
type GroupBy = 'due' | 'context' | 'priority' | 'none'
type Group = { key: string; title: string; hue?: string; tasks: Task[] }

const read = <T extends string>(key: string, fallback: T) => (localStorage.getItem(key) as T | null) ?? fallback

export default function Tasks() {
  const t = useT()
  const today = useToday()
  const prefs = usePrefs()
  const contextOf = useContextOf()
  const f = useFormat()
  const [filter, setFilter] = useState<Filter>('all')
  const [groupBy, setGroupBy] = useState<GroupBy>(() => read('orbit.tasks.group', 'due'))
  const [waiting, setWaiting] = useState(() => localStorage.getItem('orbit.tasks.waiting') === 'yes')
  const [search, setSearch] = useState<string | null>(null)
  const { data: open, isPending } = useOpenTasks()
  const { data: done } = useDoneTasks(filter === 'done')
  const [selected, setSelected] = useState<Set<string>>(new Set())
  const last = useRef<string | null>(null)
  // Steps without a date live in their projects; here they would bury everything else.
  const [steps, setSteps] = useState(false)

  const source = filter === 'done' ? done : open
  const visible = useMemo(() => (source ?? []).filter((x) => {
    if (x.parent_id) return false
    if (filter === 'study' && !x.course_id) return false
    if (filter === 'projects' && !x.project_id) return false
    if (filter === 'personal' && (x.course_id || x.project_id)) return false
    return !search?.trim() || match(search, [x.title, contextOf(x)?.title ?? '', contextOf(x)?.short ?? '', ...x.tags]) > 0
  }), [source, filter, search, contextOf])
  const held = filter === 'done' || waiting || search ? 0 : visible.filter((x) => x.blocked).length
  const shown = held ? visible.filter((x) => !x.blocked) : visible

  const groups = useMemo<Group[]>(() => {
    if (filter === 'done') return [{ key: 'done', title: t.tasks.groups.done, tasks: shown }]
    const by = new Map<string, Group>()
    const push = (key: string, title: string, task: Task, hue?: string) => {
      if (!by.has(key)) by.set(key, { key, title, hue, tasks: [] })
      by.get(key)!.tasks.push(task)
    }
    const order = [...shown].sort((a, b) => (a.due_date ?? '9').localeCompare(b.due_date ?? '9') || (a.due_time ?? '99').localeCompare(b.due_time ?? '99') || b.priority - a.priority || a.position - b.position)
    for (const x of order) {
      if (groupBy === 'due') {
        const g = dueGroup(x, today, prefs.week_start)
        if (g === 'later') push(`later ${x.due_date!.slice(0, 7)}`, f.month(x.due_date!), x)
        else if (g === 'none' && x.project_id) push('steps', t.tasks.groups.steps, x)
        else push(g, t.tasks.groups[g], x)
      }
      else if (groupBy === 'context') { const c = contextOf(x); push(c?.id ?? 'none', c?.title ?? t.tasks.noContext, x, c?.hue) }
      else if (groupBy === 'priority') push(String(x.priority), t.priorities[x.priority]!, x)
      else push('all', '', x)
    }
    const rank = ['decide', 'today', 'tomorrow', 'week', 'nextWeek', 'later', 'none', 'steps']
    const place = (key: string) => rank.indexOf(key.split(' ')[0]!)
    return [...by.values()].sort((a, b) => groupBy === 'due' ? place(a.key) - place(b.key) || a.key.localeCompare(b.key) : groupBy === 'priority' ? Number(b.key) - Number(a.key) : Number(a.key === 'none') - Number(b.key === 'none'))
  }, [shown, groupBy, filter, today, prefs.week_start, contextOf, t, f])

  const folded = !steps && filter !== 'projects'
  const flat = useMemo(() => groups.filter((g) => g.key !== 'steps' || !folded).flatMap((g) => g.tasks.map((x) => x.id)), [groups, folded])
  // biome-ignore lint: a new filter starts a new selection
  useEffect(() => { setSelected(new Set()) }, [filter, groupBy])
  // One function for the life of the screen: with a new one after every change all rows would be drawn again.
  const now = useRef({ selected, flat })
  now.current = { selected, flat }
  const pick = useCallback((id: string, e: { shift: boolean; mod: boolean }) => {
    const { selected, flat } = now.current
    if (!e.shift && !e.mod && !selected.size) return false
    const next = new Set(selected)
    if (e.shift && last.current) {
      const [a, b] = [flat.indexOf(last.current), flat.indexOf(id)].sort((x, y) => x - y)
      for (const x of flat.slice(a, b! + 1)) next.add(x)
    } else if (next.has(id)) next.delete(id)
    else next.add(id)
    last.current = id
    setSelected(next)
    return true
  }, [])
  useHotkeys({
    esc: () => { if (selected.size) setSelected(new Set()); else setSearch(null) },
    x: () => { const row = document.activeElement?.closest<HTMLElement>('[data-row-id]'); if (row) pick(row.dataset.rowId!, { shift: false, mod: true }) },
    f: () => setSearch(search ?? ''),
    'mod+a': () => setSelected(new Set(flat)),
    // The first arrow press enters the list; from there on the rows handle the keys themselves.
    j: () => document.querySelector<HTMLElement>('[data-row]')?.focus(), arrowdown: () => document.querySelector<HTMLElement>('[data-row]')?.focus(),
  })

  const { limit, more } = useGrowing(flat.length)
  const begun: Group[] = []
  let room = limit
  for (const g of groups) {
    const closed = g.key === 'steps' && folded
    // A folded group is one line. It needs no room, only that everything above it is there.
    if (closed ? room < 0 : room <= 0) break
    begun.push(closed || g.tasks.length <= room ? g : { ...g, tasks: g.tasks.slice(0, room) })
    if (!closed) room -= g.tasks.length
  }
  const countOf = (key: string) => groups.find((g) => g.key === key)!.tasks.length

  const empty = !isPending && !groups.some((g) => g.tasks.length)
  return (
    <Page
      name={t.tasks.title}
      actions={
        <>
          {search === null ? <IconButton icon={MagnifyingGlass} label={t.tasks.searchHint} shortcut="F" onClick={() => setSearch('')} /> : (
            <div className="flex h-8 w-60 items-center gap-2 rounded-md bg-hover px-2.5 max-sm:w-44">
              <MagnifyingGlass size={15} className="shrink-0 text-ink-3" />
              <input autoFocus value={search} onChange={(e) => setSearch(e.target.value)} onKeyDown={(e) => e.key === 'Escape' && setSearch(null)} placeholder={t.tasks.searchHint} aria-label={t.tasks.searchHint} className="min-w-0 flex-1 bg-transparent" />
              <button type="button" aria-label={t.common.close} onClick={() => setSearch(null)}><X size={13} className="text-ink-3" /></button>
            </div>
          )}
          <Menu items={[
            { type: 'label', label: t.tasks.groupBy.label },
            ...(['due', 'context', 'priority', 'none'] as GroupBy[]).map((g) => ({ type: 'check' as const, label: t.tasks.groupBy[g], checked: groupBy === g, onSelect: () => { setGroupBy(g); localStorage.setItem('orbit.tasks.group', g) } })),
            { type: 'separator' },
            { type: 'check', label: t.tasks.filters.waiting, checked: waiting, onSelect: () => { setWaiting(!waiting); localStorage.setItem('orbit.tasks.waiting', waiting ? 'no' : 'yes') } },
          ]}
          ><IconButton icon={SlidersHorizontal} label={t.tasks.groupBy.label} /></Menu>
        </>
      }
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <PageTitle>{t.tasks.title}</PageTitle>
        <div className="no-scrollbar max-w-full overflow-x-auto"><Segmented size="sm" label={t.tasks.title} value={filter} onChange={setFilter} options={(['all', 'study', 'projects', 'personal', 'done'] as Filter[]).map((v) => ({ value: v, label: t.tasks.filters[v] }))} /></div>
      </div>
      {filter !== 'done' && <div className="mt-4"><InlineCapture defaults={{}} placeholder={t.tasks.addHint} /></div>}
      {isPending ? <div className="mt-6"><ListSkeleton rows={9} /></div> : empty ? (
        <Empty icon={CheckCircle} title={search ? t.tasks.emptyFilter : filter === 'done' ? t.tasks.emptyDone : t.tasks.empty} text={search || filter === 'done' ? undefined : t.tasks.emptyText} />
      ) : begun.map((g) => g.key === 'steps' && folded ? (
        <button key={g.key} type="button" aria-expanded={false} onClick={() => setSteps(true)} className="mt-6 flex h-8 items-center gap-1.5 text-section text-ink-2 hover:text-ink"><CaretRight size={11} weight="bold" />{g.title}<span className="font-normal text-ink-3 tabular-nums">{g.tasks.length}</span></button>
      ) : (
        <Section key={g.key} className={cx(g.title ? 'mt-6' : 'mt-2')} count={g.title ? countOf(g.key) : undefined} title={g.title && <span data-hue={g.hue} className="inline-flex items-center gap-2">{g.hue && <span className="size-2 rounded-full bg-hue" />}{g.title}</span>}>
          <TaskList tasks={g.tasks} hideContext={groupBy === 'context'} hideDue={groupBy === 'due' && (g.key === 'today' || g.key === 'tomorrow')} selectedIds={selected} onPick={pick} />
        </Section>
      ))}
      {more}
      {!more && held > 0 && (
        <button type="button" onClick={() => { setWaiting(true); localStorage.setItem('orbit.tasks.waiting', 'yes') }} className="tap mt-6 text-sm text-ink-3 hover:text-ink">{t.tasks.heldBack(held)}</button>
      )}
      <SelectionBar ids={[...selected]} onClear={() => setSelected(new Set())} />
    </Page>
  )
}

function SelectionBar({ ids, onClear }: { ids: string[]; onClear: () => void }) {
  const t = useT()
  const bulk = useBulkUpdate()
  const remove = useDeleteTasks()
  const courses = useCourses()
  const projects = useProjects()
  const run = (fn: () => void) => { fn(); onClear() }
  return (
    <AnimatePresence>
      {ids.length > 0 && (
        <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 10 }} transition={spring} className="fixed inset-x-0 bottom-5 z-30 mx-auto flex w-max max-w-[calc(100vw-24px)] items-center gap-0.5 rounded-xl bg-raised p-1.5 shadow-pop max-md:bottom-19">
          <span className="px-2.5 text-ink-2 tabular-nums">{t.tasks.selected(ids.length)}</span>
          <IconButton icon={CheckSquareOffset} label={t.common.done} tooltipSide="top" onClick={() => run(() => bulk.mutate({ ids, patch: { status: 'done' } }))} />
          <DatePicker value={null} onChange={(d) => run(() => bulk.mutate({ ids, patch: { due_date: d } }))}><IconButton icon={CalendarBlank} label={t.tasks.moveTo} tooltipSide="top" /></DatePicker>
          <Combo
            side="top" onPick={(v) => { const [type, id] = v.split(':'); run(() => bulk.mutate({ ids, patch: { course_id: type === 'course' ? id : null, project_id: type === 'project' ? id : null } })) }}
            items={[{ id: 'none', label: t.tasks.noContext }, ...courses.filter((c) => !c.archived).map((c) => ({ id: `course:${c.id}`, label: c.title, hue: c.color })), ...projects.filter((p) => p.status === 'active').map((p) => ({ id: `project:${p.id}`, label: p.title, hue: p.color }))]}
            trigger={<IconButton icon={FolderSimple} label={t.tasks.pickContext} tooltipSide="top" />}
          />
          <IconButton icon={Trash} label={t.common.delete} tooltipSide="top" onClick={() => run(() => remove.mutate(ids))} />
          <span className="mx-1 h-5 w-px bg-line" />
          <Button size="sm" variant="ghost" onClick={onClear}>{t.tasks.clearSelection}</Button>
        </motion.div>
      )}
    </AnimatePresence>
  )
}
