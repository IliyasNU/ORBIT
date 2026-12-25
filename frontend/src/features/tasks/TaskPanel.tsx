import { ArrowUpRight, Bell, BookOpen, CalendarBlank, CaretDown, Clock, DotsThree, FileText, Flag, FolderSimple, GraduationCap, HourglassSimple, type Icon, LinkSimple, ListBullets, MapPin, Play, Plus, PushPin, Repeat, Shapes, SunHorizon, Tag, Target, TreeStructure, X } from '@phosphor-icons/react'
import { useQuery } from '@tanstack/react-query'
import { type ReactNode, useState } from 'react'
import { Link } from 'react-router'
import { data, http } from '@/api/client'
import { keys } from '@/api/keys'
import { useDeleteBlock, useFocusActions } from '@/api/planner'
import { useAddMaterial, useDeleteMaterial, useMaterials } from '@/api/study'
import { useCreateTask, useOpenTasks, useTask, useToggleTask, useUpdateTask } from '@/api/tasks'
import type { Task, TaskKind, TaskPatch } from '@/api/types'
import { refresh } from '@/app/query'
import { SidePanel } from '@/app/SidePanel'
import { useContextOf, useCourses, useProjects } from '@/app/session'
import { useT } from '@/i18n'
import { useAutosave } from '@/lib/autosave'
import { cx } from '@/lib/cx'
import { isoMoment, useFormat } from '@/lib/format'
import { useToday } from '@/lib/now'
import {
  Button, Combo, type ComboItem, DatePicker, DurationField, Empty, IconButton, InlineEdit, Input, Menu, type MenuEntry, PropertyButton, Skeleton, Switch, TaskCheck, TextArea, toast,
} from '@/ui'
import { dueLabel, isErrand } from './due'
import { describeRule, type RepeatKey, repeatKey, repeatRule } from './recurrence'
import { TaskRow, useOpenTask } from './TaskRow'
import { useTaskMenu } from './useTaskMenu'

export function TaskPanel({ id }: { id: string }) {
  const t = useT()
  const { show } = useOpenTask()
  const { data: task, isError } = useTask(id)
  return (
    <SidePanel title={task?.title ?? t.kinds.task} onClose={() => show(null)}>
      {task ? <Details task={task} onClose={() => show(null)} /> : isError ? (
        <Empty title={t.errors.not_found}><Button onClick={() => show(null)}>{t.common.close}</Button></Empty>
      ) : (
        <div className="space-y-3 p-5"><Skeleton className="h-6 w-3/4" /><Skeleton className="h-4 w-1/2" /><Skeleton className="h-4 w-2/3" /></div>
      )}
    </SidePanel>
  )
}

export function Row({ icon: I, label, children }: { icon: Icon; label: string; children: ReactNode }) {
  return (
    <div className="grid min-h-8 grid-cols-[116px_1fr] items-center gap-2 touch:min-h-10">
      <span className="flex items-center gap-2 text-sm text-ink-3"><I size={15} className="shrink-0" />{label}</span>
      <div className="min-w-0">{children}</div>
    </div>
  )
}

type Extra = 'start' | 'window' | 'repeat' | 'where' | 'depends' | 'tags' | 'energy' | 'milestone' | 'reminder'

function Details({ task, onClose }: { task: Task; onClose: () => void }) {
  const t = useT()
  const f = useFormat()
  const today = useToday()
  const update = useUpdateTask()
  const toggle = useToggleTask()
  const focus = useFocusActions()
  const contextOf = useContextOf()
  const courses = useCourses()
  const projects = useProjects()
  const menu = useTaskMenu(task, { onDeleted: onClose })
  const [shown, setShown] = useState<Set<Extra>>(new Set())
  const { data: reminders = [] } = useReminders(task.id)
  const context = contextOf(task)
  const course = courses.find((c) => c.id === task.course_id)
  const patch = (p: TaskPatch) => update.mutate({ id: task.id, ...p })
  const notes = useAutosave(task.notes, (v) => patch({ notes: v }))
  const closed = task.status === 'done' || task.status === 'dropped'
  const fixed = task.kind === 'exam' || task.kind === 'quiz'

  const has: Record<Extra, boolean> = {
    start: !!task.start_date && !task.on_day, window: task.window !== 'any', repeat: !!task.rrule, where: fixed || !!task.location, depends: (task.depends_on?.length ?? 0) > 0, tags: task.tags.length > 0, energy: !!task.energy,
    milestone: !!task.milestone_id, reminder: reminders.length > 0,
  }
  const visible = (k: Extra) => has[k] || shown.has(k)
  const extraLabels: [Extra, Icon, string][] = [
    ['reminder', Bell, t.tasks.reminder], ['repeat', Repeat, t.tasks.repeat], ['start', CalendarBlank, t.tasks.start], ['window', SunHorizon, t.tasks.window], ['depends', TreeStructure, t.tasks.dependsOn], ['tags', Tag, t.tasks.tags], ['where', MapPin, t.tasks.where], ['energy', Target, t.tasks.energy],
  ]
  const hidden = extraLabels.filter(([k]) => !visible(k))

  const contextItems: ComboItem[] = [
    { id: 'none', label: t.tasks.noContext },
    ...courses.filter((c) => !c.archived).map((c) => ({ id: `course:${c.id}`, label: c.title, hue: c.color, group: t.nav.courses, keywords: [c.code] })),
    ...projects.filter((p) => p.status !== 'archived').map((p) => ({ id: `project:${p.id}`, label: p.title, hue: p.color, group: p.kind === 'roadmap' ? t.nav.roadmaps : t.nav.projects })),
  ]
  const kindItems = (['task', 'assignment', 'lab', 'reading', 'quiz', 'exam', 'project', 'presentation', 'step'] as TaskKind[]).map((k): MenuEntry => ({ type: 'check', label: t.kinds[k], checked: task.kind === k, onSelect: () => patch({ kind: k }) }))

  return (
    <div data-hue={context?.hue} className="flex min-h-0 flex-1 flex-col">
      <div className="flex h-13 shrink-0 items-center gap-1 pl-5 pr-3">
        {context ? (
          <Link to={context.link} className="flex min-w-0 items-center gap-1.5 text-sm text-ink-2 hover:text-ink"><span className="size-2 shrink-0 rounded-full bg-hue" /><span className="truncate">{context.title}</span></Link>
        ) : <span className="text-sm text-ink-3">{t.kinds[task.kind]}</span>}
        <span className="flex-1" />
        {!closed && <IconButton icon={Play} label={t.tasks.focus} onClick={() => focus.start.mutate({ task_id: task.id })} />}
        <Menu items={menu}><IconButton icon={DotsThree} weight="bold" label={t.common.more} /></Menu>
        <IconButton icon={X} label={t.common.close} shortcut="esc" onClick={onClose} />
      </div>

      <div className="scroll-area min-h-0 flex-1 px-5 pb-10">
        <div className="flex items-start gap-3 pb-4 pt-1">
          <div className="pt-1"><TaskCheck size={20} done={task.status === 'done'} dropped={task.status === 'dropped'} doing={task.status === 'doing'} label={task.title} onChange={(d) => toggle(task, d)} /></div>
          <InlineEdit value={task.title} onSave={(title) => patch({ title })} label={t.common.title} className={cx('text-[17px]! font-semibold leading-6 tracking-[-0.01em]', closed && 'text-ink-3')} />
        </div>

        <div>
          <Row icon={CalendarBlank} label={fixed ? t.dates.date : task.on_day ? t.tasks.when : t.tasks.due}>
            <div className="flex min-w-0 items-center">
              <DatePicker value={task.due_date} time={task.due_time} withTime onChange={(d, time) => patch({ due_date: d, due_time: time })}>
                <PropertyButton empty={!task.due_date} className="w-auto shrink-0">{dueLabel(task, f, today) ?? t.dates.noDate}</PropertyButton>
              </DatePicker>
              {task.due_date && isErrand(task) && (
                <Menu align="start" items={([[true, t.tasks.onDay], [false, t.tasks.byDay]] as const).map(([on, label]): MenuEntry => ({ type: 'check', label, checked: !!task.on_day === on, onSelect: () => patch({ start_date: on ? task.due_date : null }) }))}>
                  <PropertyButton className="ml-2 w-auto min-w-0 text-ink-3"><span className="truncate">{task.on_day ? t.tasks.onDay : t.tasks.byDay}</span></PropertyButton>
                </Menu>
              )}
            </div>
          </Row>
          <Row icon={HourglassSimple} label={fixed ? t.tasks.preparation : t.tasks.estimate}>
            <div className="-ml-2 flex items-center gap-2">
              <DurationField
                value={task.estimate_min} label={t.tasks.estimate} placeholder={t.tasks.estimateAuto(f.duration(task.expected_min))} onChange={(v) => patch({ estimate_min: v })}
                className="w-36 px-2! shadow-none! touch:w-44 hover:bg-hover focus:bg-transparent focus:shadow-[inset_0_0_0_1.5px_var(--ink)]!"
              />
              {task.spent_min > 0 && <span className="text-sm text-ink-3">{t.tasks.spent.toLowerCase()} {f.duration(task.spent_min)}</span>}
            </div>
          </Row>
          <Row icon={FolderSimple} label={t.tasks.pickContext.split(' ')[0]!}>
            <Combo
              items={contextItems} value={task.course_id ? `course:${task.course_id}` : task.project_id ? `project:${task.project_id}` : 'none'}
              onPick={(v) => { const [type, ref] = v.split(':'); patch({ course_id: type === 'course' ? ref : null, project_id: type === 'project' ? ref : null }) }}
              trigger={<PropertyButton empty={!context}>{context ? <><span className="size-2 shrink-0 rounded-full bg-hue" /><span className="truncate">{context.title}</span></> : t.common.none}</PropertyButton>}
            />
          </Row>
          <Row icon={Shapes} label={t.tasks.kind}><Menu align="start" items={kindItems}><PropertyButton>{t.kinds[task.kind]}</PropertyButton></Menu></Row>
          <Row icon={Flag} label={t.tasks.priority}>
            <Menu align="start" items={[3, 2, 1, 0].map((p): MenuEntry => ({ type: 'check', label: t.priorities[p]!, checked: task.priority === p, onSelect: () => patch({ priority: p }) }))}>
              <PropertyButton empty={!task.priority}>{t.priorities[task.priority]}</PropertyButton>
            </Menu>
          </Row>
          {course && course.components.length > 0 && (
            <Row icon={GraduationCap} label={t.tasks.component}>
              <Combo
                items={[{ id: 'none', label: t.common.none }, ...course.components.map((c) => ({ id: c.id, label: c.name, hint: f.percent(c.weight) }))]} value={task.component_id ?? 'none'}
                onPick={(v) => patch({ component_id: v === 'none' ? null : v })}
                trigger={<PropertyButton empty={!task.component_id}><span className="truncate">{course.components.find((c) => c.id === task.component_id)?.name ?? t.common.none}</span></PropertyButton>}
              />
            </Row>
          )}
          {course && <Row icon={Target} label={t.tasks.score}><Score task={task} onSave={patch} /></Row>}
          {visible('reminder') && <Row icon={Bell} label={t.tasks.reminder}><Reminder task={task} /></Row>}
          {visible('repeat') && <Row icon={Repeat} label={t.tasks.repeat}><RepeatMenu rule={task.rrule} day={task.due_date} onChange={(rrule) => patch({ rrule })} /></Row>}
          {visible('start') && (
            <Row icon={CalendarBlank} label={t.tasks.start}>
              <DatePicker value={task.start_date} onChange={(d) => patch({ start_date: d })}><PropertyButton empty={!task.start_date}>{task.start_date ? f.relativeDay(task.start_date) : t.dates.noDate}</PropertyButton></DatePicker>
            </Row>
          )}
          {visible('window') && (
            <Row icon={SunHorizon} label={t.tasks.window}>
              <Menu align="start" items={(['any', 'morning', 'day', 'evening'] as const).map((w): MenuEntry => ({ type: 'check', label: t.tasks.windows[w], checked: task.window === w, onSelect: () => patch({ window: w }) }))}>
                <PropertyButton empty={task.window === 'any'}>{t.tasks.windows[task.window]}</PropertyButton>
              </Menu>
            </Row>
          )}
          {visible('where') && <Row icon={MapPin} label={t.tasks.where}><div className="-ml-2"><QuietInput value={task.location} label={t.tasks.where} placeholder="—" onSave={(v) => patch({ location: v })} /></div></Row>}
          {fixed && (
            <Row icon={Clock} label={t.tasks.duration}>
              <DurationField value={task.duration_min} label={t.tasks.duration} placeholder="—" onChange={(v) => patch({ duration_min: v })} className="-ml-2 w-36 px-2! shadow-none! hover:bg-hover focus:shadow-[inset_0_0_0_1.5px_var(--ink)]!" />
            </Row>
          )}
          {visible('depends') && <Row icon={TreeStructure} label={t.tasks.dependsOn}><Dependencies task={task} onSave={(ids) => patch({ depends_on: ids })} /></Row>}
          {visible('tags') && <Row icon={Tag} label={t.tasks.tags}><Tags task={task} onSave={(tags) => patch({ tags })} /></Row>}
          {visible('energy') && (
            <Row icon={Target} label={t.tasks.energy}>
              <Menu align="start" items={([[null, t.tasks.anyEnergy], ['deep', t.tasks.deep], ['light', t.tasks.light]] as const).map(([v, label]): MenuEntry => ({ type: 'check', label, checked: task.energy === v, onSelect: () => patch({ energy: v }) }))}>
                <PropertyButton empty={!task.energy}>{task.energy === 'deep' ? t.tasks.deep : task.energy === 'light' ? t.tasks.light : t.tasks.anyEnergy}</PropertyButton>
              </Menu>
            </Row>
          )}
          {hidden.length > 0 && (
            <Menu align="start" items={hidden.map(([k, icon, label]): MenuEntry => ({ icon, label, onSelect: () => setShown(new Set([...shown, k])) }))}>
              <button type="button" className="-ml-1 mt-0.5 flex h-8 items-center gap-1.5 rounded-md px-1 text-sm text-ink-3 hover:text-ink"><CaretDown size={12} />{t.common.more}</button>
            </Menu>
          )}
        </div>

        {!closed && <Planned task={task} onAuto={(v) => patch({ auto_plan: v })} />}

        <Block title={t.tasks.notes}>
          <TextArea plain value={notes.draft} onChange={(e) => notes.set(e.target.value)} onBlur={notes.flush} placeholder="…" rows={2} maxRows={60} className="min-h-10 leading-5.5" aria-label={t.tasks.notes} />
        </Block>
        <Subtasks parent={task} />
        <Links task={task} />
        <TimeLog task={task} />
        <p className="mt-8 text-xs text-ink-3">{t.tasks.created(f.day(task.created_at))}</p>
      </div>
    </div>
  )
}

export function Block({ title, action, children }: { title: string; action?: ReactNode; children: ReactNode }) {
  return (
    <section className="mt-5">
      <div className="mb-1 flex min-h-7 items-center justify-between"><h3 className="text-sm font-medium text-ink-2">{title}</h3>{action}</div>
      {children}
    </section>
  )
}

export function QuietInput({ value, onSave, label, placeholder, className }: { value: string; onSave: (v: string) => void; label: string; placeholder?: string; className?: string }) {
  const [draft, setDraft] = useState(value)
  const [focused, setFocused] = useState(false)
  return (
    <Input
      value={focused ? draft : value} aria-label={label} placeholder={placeholder} className={cx('min-w-0 px-2! shadow-none! hover:bg-hover focus:bg-transparent focus:shadow-[inset_0_0_0_1.5px_var(--ink)]!', className)}
      onFocus={() => { setDraft(value); setFocused(true) }} onChange={(e) => setDraft(e.target.value)}
      onBlur={() => { setFocused(false); if (draft.trim() !== value) onSave(draft.trim()) }}
      onKeyDown={(e) => { if (e.key === 'Enter') e.currentTarget.blur(); if (e.key === 'Escape') { e.stopPropagation(); setDraft(value); e.currentTarget.blur() } }}
    />
  )
}

export function Score({ task, onSave }: { task: Task; onSave: (p: TaskPatch) => void }) {
  const t = useT()
  const f = useFormat()
  const number = (v: string) => { const n = Number(v.replace(',', '.')); return v.trim() && Number.isFinite(n) && n >= 0 ? n : null }
  return (
    <div className="-ml-2 flex items-center gap-1">
      <QuietInput value={task.score === null ? '' : String(task.score)} label={t.tasks.score} placeholder="—" onSave={(v) => onSave({ score: number(v), max_score: task.max_score ?? 100 })} className="field-sizing-content w-auto min-w-9 max-w-20 tabular-nums" />
      <span className="text-sm text-ink-3">{t.tasks.scoreOf}</span>
      <QuietInput value={String(task.max_score ?? 100)} label={t.tasks.scoreOf} onSave={(v) => { const n = number(v); if (n) onSave({ max_score: n }) }} className="field-sizing-content w-auto min-w-9 max-w-20 tabular-nums" />
      {task.score !== null && <span className="text-sm text-ink-2 tabular-nums">{f.percent((100 * task.score) / (task.max_score || 100))}</span>}
    </div>
  )
}

export function RepeatMenu({ rule, day, onChange }: { rule: string | null; day: string | null; onChange: (rule: string | null) => void }) {
  const t = useT()
  const f = useFormat()
  const current = repeatKey(rule)
  const options: RepeatKey[] = ['none', 'daily', 'weekdays', 'weekly', 'biweekly', 'monthly']
  return (
    <Menu align="start" items={options.map((k): MenuEntry => ({ type: 'check', label: t.tasks.repeatOptions[k], checked: k === current, onSelect: () => onChange(repeatRule(k, day)) }))}>
      <PropertyButton empty={!rule}><span className="truncate">{describeRule(rule, t, f)}</span></PropertyButton>
    </Menu>
  )
}

export const useReminders = (taskId: string) =>
  useQuery({ queryKey: keys.reminders(taskId), queryFn: () => data(http.GET('/api/reminders', { params: { query: { task_id: taskId } } })) })

function Reminder({ task }: { task: Task }) {
  const t = useT()
  const f = useFormat()
  const r = t.tasks.remind
  const { data: rows = [] } = useReminders(task.id)
  const after = () => refresh('reminders')
  const add = (body: { before_min?: number; remind_at?: string }) => void data(http.POST('/api/reminders', { body: { task_id: task.id, title: '', before_min: body.before_min ?? null, remind_at: body.remind_at ?? null } })).then(after, toast.error)
  const remove = (id: string) => void data(http.DELETE('/api/reminders/{reminder_id}', { params: { path: { reminder_id: id } } })).then(after, toast.error)
  const options: [number, string][] = [[0, r.atTime], [60, r.hour], [1440, r.day], [2880, r.twoDays]]
  const label = (x: (typeof rows)[number]) => options.find(([m]) => m === x.before_min)?.[1] ?? `${f.relativeDay(x.remind_at)}, ${f.time(x.remind_at)}`
  return (
    <div className="flex min-w-0 flex-wrap items-center">
      {rows.map((x) => <PropertyButton key={x.id} title={t.common.delete} onClick={() => remove(x.id)} className="group/r"><span className={cx(x.fired_at && 'text-ink-3')}>{label(x)}</span><X size={11} className="text-ink-4 group-hover/r:text-ink" /></PropertyButton>)}
      <DatePicker value={null} withTime onChange={(d, time) => d && add({ remind_at: isoMoment(new Date(`${d}T${time ?? '09:00'}`)) })}>
        <IconButton icon={Clock} size="sm" label={r.custom} />
      </DatePicker>
      <Menu align="start" items={options.map(([m, text]): MenuEntry => ({ label: text, disabled: !task.due_date, onSelect: () => add({ before_min: m }) }))}><IconButton icon={Plus} size="sm" label={t.common.add} /></Menu>
    </div>
  )
}

function Dependencies({ task, onSave }: { task: Task; onSave: (ids: string[]) => void }) {
  const t = useT()
  const { data: all = [] } = useOpenTasks()
  const contextOf = useContextOf()
  const ids = task.depends_on ?? []
  const near = (x: Task) => (task.project_id && x.project_id === task.project_id) || (task.course_id && x.course_id === task.course_id)
  const items = all.filter((x) => x.id !== task.id && !x.parent_id).sort((a, b) => Number(near(b)) - Number(near(a))).map((x) => ({ id: x.id, label: x.title, hue: contextOf(x)?.hue }))
  const names = ids.map((i) => all.find((x) => x.id === i)?.title).filter(Boolean)
  return (
    <Combo
      multiple items={items} value={ids} onPick={(i) => onSave(ids.includes(i) ? ids.filter((x) => x !== i) : [...ids, i])}
      trigger={<PropertyButton empty={!ids.length} className="py-1"><span className="line-clamp-2">{names.join(', ') || (ids.length ? t.statuses.done : t.common.none)}</span></PropertyButton>}
    />
  )
}

function Tags({ task, onSave }: { task: Task; onSave: (tags: string[]) => void }) {
  const t = useT()
  const { data: known = [] } = useQuery({ queryKey: keys.tags, queryFn: () => data(http.GET('/api/tags')) })
  const items = [...new Set([...task.tags, ...known])].map((x) => ({ id: x, label: x }))
  return (
    <Combo
      multiple items={items} value={task.tags} onPick={(x) => onSave(task.tags.includes(x) ? task.tags.filter((y) => y !== x) : [...task.tags, x])}
      create={{ label: (x) => `${t.common.create} «${x}»`, onCreate: (x) => onSave([...task.tags, x]) }}
      trigger={<PropertyButton empty={!task.tags.length}><span className="truncate">{task.tags.map((x) => `#${x}`).join('  ') || t.common.none}</span></PropertyButton>}
    />
  )
}

function Planned({ task, onAuto }: { task: Task; onAuto: (v: boolean) => void }) {
  const t = useT()
  const f = useFormat()
  const remove = useDeleteBlock()
  const { data: blocks = [] } = useQuery({ queryKey: keys.taskBlocks(task.id), queryFn: () => data(http.GET('/api/tasks/{task_id}/blocks', { params: { path: { task_id: task.id } } })) })
  const ahead = blocks.filter((b) => b.status === 'planned' && new Date(b.end_at) > new Date())
  const [all, setAll] = useState(false)
  const listed = all || ahead.length <= 5 ? ahead : ahead.slice(0, 4)
  const total = ahead.reduce((s, b) => s + (+new Date(b.end_at) - +new Date(b.start_at)) / 60000, 0)
  return (
    <Block title={t.tasks.planned} action={total > 0 && <span className="text-sm text-ink-3 tabular-nums">{f.duration(total)}</span>}>
      {ahead.length > 0 ? (
        <ul>
          {listed.map((b) => (
            <li key={b.id} className="group/b -mx-2 flex h-8 items-center gap-2.5 rounded-md px-2 hover:bg-hover touch:h-10">
              <Clock size={15} className="text-ink-3" />
              <Link to={`/plan?date=${b.start_at.slice(0, 10)}&task=${task.id}`} className="flex-1 tabular-nums">{f.relativeDay(b.start_at)}, {f.range(b.start_at, b.end_at)}</Link>
              {b.pinned && <PushPin size={13} className="text-ink-4" aria-label={t.plan.pinned} />}
              <IconButton icon={X} size="sm" label={t.plan.removeBlock} onClick={() => remove.mutate(b)} className="opacity-0 focus-visible:opacity-100 group-hover/b:opacity-100 touch:opacity-100" />
            </li>
          ))}
          {listed.length < ahead.length && <li><button type="button" onClick={() => setAll(true)} className="h-8 pl-6.5 text-sm text-ink-3 hover:text-ink">{t.common.showMore}: {ahead.length - listed.length}</button></li>}
        </ul>
      ) : <p className="text-ink-3">{t.tasks.notPlanned}</p>}
      <label className="mt-1.5 flex min-h-8 items-center justify-between gap-4 text-ink-2">{t.tasks.autoPlan}<Switch checked={task.auto_plan} onChange={onAuto} label={t.tasks.autoPlan} /></label>
    </Block>
  )
}

function Subtasks({ parent }: { parent: Task }) {
  const t = useT()
  const create = useCreateTask()
  const [text, setText] = useState('')
  const [adding, setAdding] = useState(false)
  const { data: rows = [] } = useQuery({
    queryKey: ['tasks', 'sub', parent.id], enabled: (parent.subtasks_total ?? 0) > 0,
    queryFn: () => data(http.GET('/api/tasks', { params: { query: { status: 'all', parent_id: parent.id } } })),
  })
  const add = () => { if (text.trim()) create.mutate({ title: text.trim(), parent_id: parent.id }); setText('') }
  return (
    <Block title={t.tasks.subtasks} action={<IconButton icon={Plus} size="sm" label={t.tasks.addSubtask} onClick={() => setAdding(true)} />}>
      {rows.map((s) => <TaskRow key={s.id} task={s} hideContext />)}
      {adding && (
        <div className="flex h-9 items-center gap-3">
          <span className="size-4.5 shrink-0 rounded-full border-[1.5px] border-dashed border-ink-4" />
          <input
            autoFocus value={text} placeholder={t.tasks.addSubtask} aria-label={t.tasks.addSubtask} className="min-w-0 flex-1 bg-transparent" onChange={(e) => setText(e.target.value)}
            onBlur={() => { add(); setAdding(false) }}
            onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); add() } if (e.key === 'Escape') { e.stopPropagation(); setText(''); setAdding(false) } }}
          />
        </div>
      )}
    </Block>
  )
}

export const materialIcon: Record<string, Icon> = { book: BookOpen, file: FileText, page: FileText, link: LinkSimple, article: FileText, video: Play, repo: LinkSimple }

function Links({ task }: { task: Task }) {
  const t = useT()
  const { data: rows = [] } = useMaterials({ task_id: task.id })
  const add = useAddMaterial()
  const remove = useDeleteMaterial()
  const [adding, setAdding] = useState(false)
  const [text, setText] = useState('')
  const submit = () => {
    const value = text.trim()
    if (value) add.mutate({ title: value.replace(/^https?:\/\/(www\.)?/, '').replace(/\/$/, ''), url: value, task_id: task.id })
    setText('')
    setAdding(false)
  }
  return (
    <Block title={t.tasks.materials} action={<IconButton icon={Plus} size="sm" label={t.tasks.addMaterial} onClick={() => setAdding(true)} />}>
      {rows.map((m) => {
        const I = materialIcon[m.kind] ?? LinkSimple
        return (
          <div key={m.id} className="group/b -mx-2 flex min-h-8 items-center gap-2.5 rounded-md px-2 hover:bg-hover">
            <I size={15} className="shrink-0 text-ink-3" />
            {m.url ? <a href={m.url} target="_blank" rel="noreferrer noopener" className="min-w-0 flex-1 truncate hover:underline">{m.title}<ArrowUpRight size={12} className="ml-1 inline text-ink-4" /></a> : <span className="min-w-0 flex-1 truncate">{m.title}</span>}
            <IconButton icon={X} size="sm" label={t.common.delete} onClick={() => remove.mutate(m.id)} className="opacity-0 focus-visible:opacity-100 group-hover/b:opacity-100 touch:opacity-100" />
          </div>
        )
      })}
      {adding && <Input autoFocus value={text} placeholder="https://" onChange={(e) => setText(e.target.value)} onBlur={submit} onKeyDown={(e) => { if (e.key === 'Enter') submit(); if (e.key === 'Escape') { e.stopPropagation(); setText(''); setAdding(false) } }} />}
    </Block>
  )
}

function TimeLog({ task }: { task: Task }) {
  const t = useT()
  const f = useFormat()
  const [adding, setAdding] = useState(false)
  const { data: rows = [] } = useQuery({ queryKey: keys.taskTime(task.id), queryFn: () => data(http.GET('/api/tasks/{task_id}/time', { params: { path: { task_id: task.id } } })) })
  const after = () => refresh('task-time', 'task', 'tasks', 'today', 'insights', 'course', 'project')
  const log = (minutes: number | null) => {
    setAdding(false)
    if (minutes) void data(http.POST('/api/time', { body: { task_id: task.id, minutes } })).then(after, toast.error)
  }
  if (!rows.length && !adding) {
    return <button type="button" onClick={() => setAdding(true)} className="mt-5 flex h-8 items-center gap-2 text-sm text-ink-3 hover:text-ink"><Clock size={15} />{t.tasks.logTime}</button>
  }
  return (
    <Block title={t.tasks.timeLog} action={<IconButton icon={Plus} size="sm" label={t.tasks.logTime} onClick={() => setAdding(true)} />}>
      {adding && <DurationField value={null} label={t.tasks.logTime} placeholder={t.tasks.estimateHint} onChange={log} />}
      {rows.map((e) => (
        <div key={e.id} className="group/b -mx-2 flex h-8 items-center gap-2.5 rounded-md px-2 text-ink-2 tabular-nums hover:bg-hover">
          <ListBullets size={15} className="text-ink-3" />
          <span className="flex-1">{f.relativeDay(e.started_at)}, {f.time(e.started_at)}</span>
          <span>{f.duration(e.minutes)}</span>
          <IconButton icon={X} size="sm" label={t.common.delete} onClick={() => void data(http.DELETE('/api/time/{entry_id}', { params: { path: { entry_id: e.id } } })).then(after, toast.error)} className="opacity-0 focus-visible:opacity-100 group-hover/b:opacity-100 touch:opacity-100" />
        </div>
      ))}
    </Block>
  )
}
