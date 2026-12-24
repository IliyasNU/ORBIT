import { CalendarBlank, CircleHalf, type Icon, LinkSimple, Notebook, Plus, ShieldCheck, Target } from '@phosphor-icons/react'
import { type ReactNode, useState } from 'react'
import { Link } from 'react-router'
import { type ProjectPatch, useGoals, useUpdateProject } from '@/api/projects'
import { useMaterials } from '@/api/study'
import type { Project } from '@/api/types'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { useFormat } from '@/lib/format'
import { Button, Combo, DatePicker, Dialog, DurationField, IconPicker, Menu, type MenuEntry, OrbitRing, Popover, PropertyButton, TextArea, Tooltip } from '@/ui'
import { Row } from '../tasks/TaskPanel'
import { Materials } from './Materials'
import { kindIcon, useNotes } from './menu'
import { share } from './model'

type Key = 'due' | 'weekly' | 'goal' | 'materials' | 'notes'
const fact = 'flex h-7 min-w-0 items-center gap-1.5 rounded-md px-1.5 text-sm transition-colors hover:bg-hover hover:text-ink aria-expanded:bg-active aria-expanded:text-ink'

function useProjectFacts(p: Project) {
  const t = useT()
  const f = useFormat()
  const update = useUpdateProject()
  const save = (patch: ProjectPatch) => update.mutate({ id: p.id, ...patch })
  const goals = (useGoals().data ?? []).filter((g) => g.status === 'active' || g.id === p.goal_id)
  const goal = goals.find((g) => g.id === p.goal_id)
  const materials = useMaterials({ project_id: p.id }).data?.length ?? 0
  const left = p.minutes_total - p.minutes_done
  const goalItems = [...(goal ? [{ id: 'none', label: t.projects.noGoal }] : []), ...goals.map((g) => ({ id: g.id, label: g.title }))]
  const statuses = (['active', 'paused', 'done', 'archived'] as const).map((s): MenuEntry => ({ type: 'check', label: t.projects.status[s], checked: p.status === s, onSelect: () => save({ status: s }) }))
  return { t, f, save, goals, goal, goalItems, materials, left, statuses }
}

/** One line under the title. What is set is shown, what is not stays behind a single quiet button. */
export function Facts({ project: p }: { project: Project }) {
  const { t, f, save, goals, goal, goalItems, materials, left, statuses } = useProjectFacts(p)
  const notes = useNotes(p)
  const [more, setMore] = useState(false)
  const has: Record<Key, boolean> = { due: !!p.due_date, weekly: !!p.weekly_min, goal: !!goal, materials: materials > 0, notes: !!p.page_id }
  const names: Record<Key, string> = { due: t.tasks.due, weekly: t.projects.protectShort, goal: t.projects.goal, materials: t.projects.materials, notes: t.projects.notes }
  const missing = (Object.keys(has) as Key[]).filter((k) => !has[k])
  const show = (k: Key) => has[k] || more
  const tone = (k: Key) => cx(fact, has[k] ? 'text-ink-2' : 'text-ink-3')

  return (
    <div className="-ml-1.5 flex flex-wrap items-center gap-x-1.5 gap-y-0.5">
      {p.tasks_total > 0 && (
        <Tooltip label={t.projects.spentOf(f.hours(p.minutes_done), f.hours(p.minutes_total))}>
          <span className="flex h-7 items-center gap-1.5 px-1.5 text-sm text-ink-2 tabular-nums"><OrbitRing size={16} value={share(p)} />{t.projects.progress(p.tasks_done, p.tasks_total)}{left > 0 && <span className="text-ink-3">· {t.projects.hoursLeft(f.hours(left))}</span>}</span>
        </Tooltip>
      )}
      {p.status !== 'active' && <Menu align="start" items={statuses}><button type="button" className={cx(fact, 'text-ink-2')}><CircleHalf size={15} className="text-ink-3" />{t.projects.status[p.status]}</button></Menu>}
      {show('due') && (
        <DatePicker value={p.due_date} onChange={(due_date) => save({ due_date })}>
          <button type="button" className={tone('due')}><CalendarBlank size={15} className="text-ink-3" />{p.due_date ? t.projects.until(f.day(p.due_date)) : names.due}</button>
        </DatePicker>
      )}
      {show('weekly') && <Popover className="w-72 p-3.5" trigger={<button type="button" className={cx(tone('weekly'), 'tabular-nums')}><ShieldCheck size={15} className="text-ink-3" />{p.weekly_min ? t.projects.weekly(f.duration(p.weekly_min)) : names.weekly}</button>}><Protected project={p} onSave={(weekly_min) => save({ weekly_min })} /></Popover>}
      {show('goal') && (
        <Combo
          items={goalItems} value={goal?.id ?? null} onPick={(id) => save({ goal_id: id === 'none' ? null : id })} footer={<GoalsLink none={!goals.length} />}
          trigger={<button type="button" className={tone('goal')}><Target size={15} className="shrink-0 text-ink-3" /><span className="max-w-56 truncate">{goal?.title ?? names.goal}</span></button>}
        />
      )}
      {show('materials') && <Popover className="w-84 max-w-[calc(100vw-20px)] p-3" trigger={<button type="button" className={tone('materials')}><LinkSimple size={15} className="text-ink-3" />{materials ? t.projects.materialsCount(materials) : names.materials}</button>}><Materials projectId={p.id} autoFocus /></Popover>}
      {show('notes') && <button type="button" onClick={() => void notes()} className={tone('notes')}><Notebook size={15} className="text-ink-3" />{names.notes}</button>}
      {missing.length > 0 && !more && (
        <button type="button" onClick={() => setMore(true)} className={cx(fact, 'text-ink-3')}><Plus size={13} />{missing.map((k, i) => (i ? names[k].toLowerCase() : names[k])).join(', ')}</button>
      )}
    </div>
  )
}

function GoalsLink({ none }: { none: boolean }) {
  const t = useT()
  return <Link to="/goals" className="flex min-h-8 items-center gap-2 rounded-md px-2 text-sm text-ink-2 hover:bg-hover hover:text-ink touch:min-h-11">{none && <span>{t.projects.noGoals}.</span>}{t.projects.openGoals}</Link>
}

/** Protected time is the least familiar idea on this page, so it explains itself where it is set. */
function Protected({ project: p, onSave, bare }: { project: Project; onSave: (v: number | null) => void; bare?: boolean }) {
  const t = useT()
  const f = useFormat()
  const left = p.minutes_total - p.minutes_done
  const steps = [120, 180, 300, 480]
  return (
    <div>
      {!bare && <div className="font-medium">{t.projects.protect}</div>}
      <p className={cx('text-sm text-ink-2', !bare && 'mt-0.5')}>{t.projects.protectText}</p>
      <div className="mt-3 flex items-center gap-1">
        <DurationField value={p.weekly_min} onChange={onSave} label={t.projects.protect} placeholder={t.projects.weeklyHint} className="w-28!" />
        {steps.map((m) => <button key={m} type="button" aria-pressed={p.weekly_min === m} onClick={() => onSave(m)} className="h-7 min-w-8 rounded-md px-1.5 text-sm text-ink-2 tabular-nums hover:bg-hover hover:text-ink aria-pressed:bg-active aria-pressed:text-ink touch:h-10">{m / 60}</button>)}
      </div>
      {!!p.weekly_min && left > 0 && <p className="mt-2.5 text-sm text-ink-3">{t.projects.protectPace(f.hours(left), Math.max(1, Math.ceil(left / p.weekly_min)))}</p>}
      {!!p.weekly_min && <button type="button" onClick={() => onSave(null)} className="mt-1 h-7 text-sm text-ink-3 hover:text-ink touch:h-10">{t.projects.protectNone}</button>}
    </div>
  )
}

/** Everything about a project in one sheet: on phones the page itself shows only its name and the work. */
export function Details({ project: p, open, onOpenChange }: { project: Project; open: boolean; onOpenChange: (o: boolean) => void }) {
  const { t, f, save, goals, goal, goalItems, left, statuses } = useProjectFacts(p)
  const notes = useNotes(p)
  const [title, setTitle] = useState(p.title)
  const [summary, setSummary] = useState(p.summary)
  const row = (icon: Icon, label: string, children: ReactNode) => <Row icon={icon} label={label}>{children}</Row>
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title={t.projects.details} size="sm">
      <div className="flex items-start gap-2">
        <span className="-ml-1.5"><IconPicker value={p.icon} fallback={kindIcon[p.kind]} hue={p.color} onChange={(icon) => save({ icon })} onHue={(color) => save({ color })} size={22} /></span>
        <TextArea plain value={title} aria-label={t.common.title} onChange={(e) => setTitle(e.target.value.replace(/\n/g, ' '))} onBlur={() => { if (title.trim() && title.trim() !== p.title) save({ title: title.trim() }); else setTitle(p.title) }} onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); e.currentTarget.blur() } }} className="pt-1 text-[17px]! font-semibold leading-6 tracking-[-0.01em]" />
      </div>
      <TextArea plain value={summary} placeholder={t.projects.summaryHint} aria-label={t.projects.summaryHint} onChange={(e) => setSummary(e.target.value)} onBlur={() => { if (summary.trim() !== p.summary) save({ summary: summary.trim() }) }} className="mt-1 leading-5.5 text-ink-2" />
      <div className="mt-3">
        {p.tasks_total > 0 && row(CircleHalf, t.projects.count[p.kind](p.tasks_total).replace(/^[\d\s]+/, '').replace(/^./, (c) => c.toUpperCase()), <span className="tabular-nums" data-hue={p.color}>{t.projects.progress(p.tasks_done, p.tasks_total)}{left > 0 && <span className="text-ink-3"> · {t.projects.hoursLeft(f.hours(left))}</span>}</span>)}
        {row(CircleHalf, t.projects.status.label, <Menu align="start" items={statuses}><PropertyButton>{t.projects.status[p.status]}</PropertyButton></Menu>)}
        {row(CalendarBlank, t.tasks.due, <DatePicker value={p.due_date} onChange={(due_date) => save({ due_date })}><PropertyButton empty={!p.due_date}>{p.due_date ? f.day(p.due_date) : t.dates.noDate}</PropertyButton></DatePicker>)}
        {row(Target, t.projects.goal, <Combo items={goalItems} value={goal?.id ?? null} onPick={(id) => save({ goal_id: id === 'none' ? null : id })} footer={<GoalsLink none={!goals.length} />} trigger={<PropertyButton empty={!goal}><span className="truncate">{goal?.title ?? t.projects.noGoal}</span></PropertyButton>} />)}
      </div>
      <h3 className="mb-1 mt-6 text-section">{t.projects.protect}</h3>
      <Protected bare project={p} onSave={(weekly_min) => save({ weekly_min })} />
      <h3 className="mb-1 mt-6 text-section">{t.projects.materials}</h3>
      <Materials projectId={p.id} />
      <Button icon={Notebook} className="mt-5 w-full" onClick={() => void notes()}>{p.page_id ? t.projects.openNotes : t.projects.createNotes}</Button>
    </Dialog>
  )
}
