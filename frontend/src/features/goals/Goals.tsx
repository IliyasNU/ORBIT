import { CaretRight } from '@phosphor-icons/react'
import { AnimatePresence } from 'motion/react'
import * as motion from 'motion/react-m'
import { type ReactNode, useCallback, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router'
import { useCreateGoal, useGoals, useHabits, useUpdateGoal, useUpdateHabit } from '@/api/rhythm'
import type { Goal, Habit } from '@/api/types'
import { Page, PageTitle } from '@/app/Page'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { row } from '@/lib/motion'
import { Button, Empty, Skeleton } from '@/ui'
import { AddLine } from './AddLine'
import { GoalRow } from './GoalRow'
import { HabitDialog } from './HabitDialog'
import { HabitRow, HabitsHeader } from './HabitRow'
import { positionAt, SortableList } from './Sortable'

const ORDER: Goal['status'][] = ['paused', 'done', 'dropped']

export default function Goals() {
  const t = useT()
  const goals = useGoals()
  const habits = useHabits()
  if (goals.isError && habits.isError) return <Page name={t.goals.title}><Empty title={t.errors.network}><Button onClick={() => { void goals.refetch(); void habits.refetch() }}>{t.common.retry}</Button></Empty></Page>
  return (
    <Page name={t.goals.title}>
      <PageTitle>{t.goals.title}</PageTitle>
      <GoalList goals={goals.data} />
      <HabitList habits={habits.data} />
    </Page>
  )
}

/** `?goal=` and `?habit=` point at one item; the page opens or shows it wherever it is. */
function useSpot(key: 'goal' | 'habit') {
  const [params, setParams] = useSearchParams()
  const set = useCallback((id: string | null) => setParams((p) => {
    const next = new URLSearchParams(p)
    if (id) next.set(key, id)
    else next.delete(key)
    return next
  }, { replace: true, preventScrollReset: true }), [setParams, key])
  return [params.get(key), set] as const
}

function GoalList({ goals }: { goals?: Goal[] }) {
  const t = useT()
  const g = t.goals
  const create = useCreateGoal()
  const update = useUpdateGoal()
  const [open, setOpen] = useSpot('goal')
  const active = (goals ?? []).filter((x) => x.status === 'active')
  const rest = (goals ?? []).filter((x) => x.status !== 'active').sort((a, b) => ORDER.indexOf(a.status) - ORDER.indexOf(b.status))
  const move = (id: string, position: number) => update.mutate({ id, position })
  const shift = (i: number) => (delta: number) => { if (active[i + delta]) move(active[i]!.id, positionAt(active, i, i + delta)) }
  const show = (x: Goal) => (o: boolean) => setOpen(o ? x.id : null)
  return (
    <section className="mt-6">
      <h2 className="text-section mb-1">{g.goals}</h2>
      {!goals ? <Loading rows={3} /> : (
        <>
          {!active.length && <p className="max-w-120 pb-1 text-ink-3">{g.goalsEmpty}</p>}
          <SortableList items={active} onMove={move}>{(x, i) => <GoalRow goal={x} open={open === x.id} onOpen={show(x)} onShift={active.length > 1 ? shift(i) : undefined} />}</SortableList>
          <AddLine label={g.newGoal} size={26} onAdd={(title) => create.mutate({ title }, { onSuccess: (x) => setOpen(x.id) })} />
          {rest.length > 0 && <Fold label={g.earlier} count={rest.length} forced={rest.some((x) => x.id === open)}>{rest.map((x) => <GoalRow key={x.id} goal={x} open={open === x.id} onOpen={show(x)} />)}</Fold>}
        </>
      )}
    </section>
  )
}

function HabitList({ habits }: { habits?: Habit[] }) {
  const t = useT()
  const g = t.goals
  const update = useUpdateHabit()
  const [spot, setSpot] = useSpot('habit')
  const [editing, setEditing] = useState<{ habit?: Habit; title?: string } | null>(null)
  const active = (habits ?? []).filter((h) => !h.paused)
  const paused = (habits ?? []).filter((h) => h.paused)
  const move = (id: string, position: number) => update.mutate({ id, position })
  const shift = (i: number) => (delta: number) => { if (active[i + delta]) move(active[i]!.id, positionAt(active, i, i + delta)) }
  const loaded = !!habits
  useEffect(() => {
    if (!spot || !loaded) return
    const at = requestAnimationFrame(() => document.querySelector(`[data-habit="${CSS.escape(spot)}"]`)?.scrollIntoView({ block: 'center', behavior: 'smooth' }))
    const clear = setTimeout(() => setSpot(null), 2600)
    return () => { cancelAnimationFrame(at); clearTimeout(clear) }
  }, [spot, loaded, setSpot])
  const one = (h: Habit, i?: number) => <HabitRow key={h.id} habit={h} lit={spot === h.id} onEdit={() => setEditing({ habit: h })} onShift={i !== undefined && active.length > 1 ? shift(i) : undefined} />
  return (
    <section className="@container mt-10">
      <div className="mb-1 flex min-h-6 items-end justify-between gap-6"><h2 className="text-section">{g.habits}</h2>{active.length > 0 && <HabitsHeader />}</div>
      {!habits ? <Loading rows={4} /> : (
        <>
          {!active.length && <p className="max-w-120 pb-1 text-ink-3">{g.habitsEmpty}</p>}
          <SortableList items={active} onMove={move}>{one}</SortableList>
          <AddLine label={g.newHabit} size={26} onAdd={(title) => setEditing({ title })} />
          {paused.length > 0 && <Fold label={g.paused} count={paused.length} forced={paused.some((h) => h.id === spot)}>{paused.map((h) => one(h))}</Fold>}
        </>
      )}
      {editing && <HabitDialog key={editing.habit?.id ?? 'new'} habit={editing.habit} title={editing.title} used={(habits ?? []).map((h) => h.color)} onClose={() => setEditing(null)} />}
    </section>
  )
}

function Fold({ label, count, forced, children }: { label: string; count: number; forced: boolean; children: ReactNode }) {
  const [open, setOpen] = useState(forced)
  useEffect(() => { if (forced) setOpen(true) }, [forced])
  return (
    <div className="mt-1">
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="flex h-8 items-center gap-1.5 text-sm text-ink-3 hover:text-ink touch:h-11">
        <CaretRight size={11} weight="bold" className={cx('transition-transform', open && 'rotate-90')} />{label} · {count}
      </button>
      <AnimatePresence initial={false}>{open && <motion.div {...row} className="overflow-y-clip">{children}</motion.div>}</AnimatePresence>
    </div>
  )
}

function Loading({ rows }: { rows: number }) {
  return (
    <div aria-busy="true">
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="flex min-h-13 items-center gap-3.5"><Skeleton className="size-6 rounded-full" /><div className="flex-1 space-y-2"><div className="skeleton h-3" style={{ width: `${46 - i * 7}%` }} /><div className="skeleton h-2.5" style={{ width: `${30 + i * 5}%` }} /></div></div>
      ))}
    </div>
  )
}
