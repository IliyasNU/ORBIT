import { CalendarBlank, Check, Plus, WarningCircle, X } from '@phosphor-icons/react'
import { type ReactNode, useState } from 'react'
import type { Draft, NotesDraft, OutlineDraft, SyllabusDraft, TimetableDraft } from '@/api/imports'
import type { TaskKind } from '@/api/types'
import { useCourses } from '@/app/session'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { useFormat } from '@/lib/format'
import { Combo, DatePicker, DurationField, IconButton, Menu, PropertyButton, TextArea, Tooltip } from '@/ui'
import { QuietInput } from '../tasks/TaskPanel'

type Edit<T> = { draft: T; onChange: (d: T) => void }
/** Below this the parser guessed, and a human should look. A week that is named in the document is no guess: the notice above the list says how such dates come about. Nobody collects a reading, so its day matters little. */
export const isUnsure = (x: { confidence?: number; by_week?: boolean; due_date?: string | null; kind?: string }) => (x.confidence ?? 1) < 0.65 && !x.by_week && !!x.due_date && x.kind !== 'reading'

const replace = <T,>(rows: T[], i: number, patch: Partial<T>): T[] => rows.map((r, k) => (k === i ? { ...r, ...patch } : r))

export function Editor({ draft, onChange }: { draft: Draft; onChange: (d: Draft) => void }) {
  if (draft.kind === 'syllabus') return <Syllabus draft={draft} onChange={onChange} />
  if (draft.kind === 'timetable') return <Timetable draft={draft} onChange={onChange} />
  if (draft.kind === 'notes') return <Notes draft={draft} onChange={onChange} />
  return <Outline draft={draft} onChange={onChange} />
}

function Part({ title, count, children, folded, action }: { title: string; count?: number; children: ReactNode; folded?: boolean; action?: ReactNode }) {
  const t = useT()
  const [open, setOpen] = useState(!folded)
  return (
    <section className="mt-5 first:mt-0">
      <div className="flex min-h-7 items-center justify-between">
        <h4 className="text-sm font-medium text-ink-2">{title}{count !== undefined && <span className="ml-1.5 font-normal text-ink-3">{count}</span>}</h4>
        {action ?? (folded && <button type="button" onClick={() => setOpen(!open)} className="text-sm text-ink-3 hover:text-ink">{open ? t.common.showLess : t.common.showMore}</button>)}
      </div>
      {open && children}
    </section>
  )
}

export function Include({ on, onChange, label }: { on: boolean; onChange: (v: boolean) => void; label: string }) {
  return (
    <button
      type="button" role="checkbox" aria-checked={on} aria-label={label} onClick={() => onChange(!on)}
      className={cx('relative grid size-4.5 shrink-0 place-items-center rounded-md border-[1.5px] transition-colors before:absolute before:-inset-2.5', on ? 'border-ink bg-ink text-inverse' : 'border-line-strong hover:border-ink-3')}
    >
      {on && <Check size={11} weight="bold" />}
    </button>
  )
}

function CoursePick({ value, onPick, eventOption, isNew }: { value?: string | null; onPick: (id: string | null, asEvent: boolean) => void; eventOption?: boolean; isNew?: boolean }) {
  const t = useT()
  const courses = useCourses().filter((c) => !c.archived)
  const current = courses.find((c) => c.id === value)
  return (
    <Combo
      align="end" value={value ?? (eventOption && !isNew ? 'event' : 'new')} onPick={(id) => onPick(id === 'new' || id === 'event' ? null : id, id === 'event')}
      items={[{ id: 'new', label: t.imports.newCourse }, ...(eventOption ? [{ id: 'event', label: t.imports.asEvent }] : []), ...courses.map((c) => ({ id: c.id, label: c.title, hue: c.color, group: t.imports.mergeInto, keywords: [c.code] }))]}
      trigger={<PropertyButton className="ml-0! text-sm">{current ? <><span data-hue={current.color} className="size-2 shrink-0 rounded-full bg-hue" /><span className="truncate">{current.title}</span></> : <span className="text-ink-2">{eventOption && !isNew ? t.imports.asEvent : t.imports.newCourse}</span>}</PropertyButton>}
    />
  )
}

const KINDS: TaskKind[] = ['assignment', 'lab', 'reading', 'quiz', 'exam', 'project', 'presentation', 'task']

function Syllabus({ draft: d, onChange }: Edit<SyllabusDraft>) {
  const t = useT()
  const f = useFormat()
  const i = t.imports
  const set = (patch: Partial<SyllabusDraft>) => onChange({ ...d, ...patch })
  const course = (patch: Partial<SyllabusDraft['course']>) => set({ course: { ...d.course!, ...patch } })
  const components = d.components ?? []
  const items = d.items ?? []
  const classes = d.classes ?? []
  const total = components.reduce((s, c) => s + (c.weight ?? 0), 0)
  return (
    <>
      <div className="grid gap-x-6 sm:grid-cols-2">
        <Line label={i.course}><QuietInput value={d.course?.title ?? ''} label={i.course} placeholder={i.untitled} onSave={(title) => course({ title })} /></Line>
        <Line label={i.mergeInto}><CoursePick value={d.match_course_id} onPick={(id) => set({ match_course_id: id })} /></Line>
        <Line label={i.code}><QuietInput value={d.course?.code ?? ''} label={i.code} placeholder="—" onSave={(code) => course({ code })} /></Line>
        <Line label={i.teacher}><QuietInput value={d.course?.instructor ?? ''} label={i.teacher} placeholder="—" onSave={(instructor) => course({ instructor })} /></Line>
        <Line label={i.term}>
          <span className="flex items-center gap-1 text-sm">
            <DatePicker value={d.term?.start ?? null} onChange={(start) => set({ term: { ...d.term!, start } })}><PropertyButton empty={!d.term?.start} className="ml-0! text-sm">{d.term?.start ? f.dayShort(d.term.start) : t.common.none}</PropertyButton></DatePicker>–
            <DatePicker value={d.term?.end ?? null} onChange={(end) => set({ term: { ...d.term!, end } })}><PropertyButton empty={!d.term?.end} className="ml-0! text-sm">{d.term?.end ? f.dayShort(d.term.end) : t.common.none}</PropertyButton></DatePicker>
          </span>
        </Line>
      </div>
      {items.length > 0 && (
        <Part title={i.dates} count={items.filter((x) => x.include).length}>
          {items.map((x, k) => {
            const part = components.find((c) => c.key === x.component_key)
            const edit = (patch: Partial<typeof x>) => set({ items: replace(items, k, patch) })
            return (
              <div key={x.key} className={cx('flex items-start gap-3 border-t border-line py-1.5 first:border-0', !x.include && 'opacity-45')}>
                <span className="flex h-8 items-center"><Include on={x.include ?? true} label={x.title} onChange={(include) => edit({ include })} /></span>
                <div className="min-w-0 flex-1">
                  <QuietInput value={x.title} label={t.common.title} onSave={(title) => title && edit({ title })} className="-ml-2 text-ellipsis" />
                  <div className="-ml-1.5 flex min-w-0 items-center text-sm text-ink-3">
                    <Menu align="start" items={KINDS.map((kind) => ({ type: 'check' as const, label: t.kinds[kind], checked: x.kind === kind, onSelect: () => edit({ kind }) }))}><button type="button" className="shrink-0 rounded-md px-1.5 py-0.5 hover:bg-hover hover:text-ink">{t.kinds[(x.kind ?? 'task') as TaskKind]}</button></Menu>
                    {components.length > 0 && <Menu align="start" items={[{ type: 'check', label: t.common.none, checked: !part, onSelect: () => edit({ component_key: null }) }, ...components.map((c) => ({ type: 'check' as const, label: c.name, checked: c.key === x.component_key, onSelect: () => edit({ component_key: c.key }) }))]}><button type="button" className={cx('min-w-0 truncate rounded-md px-1.5 py-0.5 hover:bg-hover hover:text-ink', !part && 'text-ink-4')}>{part?.name ?? i.noComponent}</button></Menu>}
                  </div>
                </div>
                <span className="flex h-8 shrink-0 items-center gap-1 text-sm text-ink-2">
                  {isUnsure(x) && <Tooltip side="top" label={<span>{i.checkOne}. {i.fromLine}: «{x.source}»</span>}><button type="button" aria-label={i.checkOne} className="grid size-7 place-items-center text-sun-ink"><WarningCircle size={16} /></button></Tooltip>}
                  {!isUnsure(x) && x.by_week && <Tooltip side="top" label={<span>{i.byWeek}. {i.fromLine}: «{x.source}»</span>}><button type="button" aria-label={i.byWeek} className="grid size-7 place-items-center text-ink-4"><CalendarBlank size={15} /></button></Tooltip>}
                  <DatePicker align="end" value={x.due_date ?? null} time={x.due_time ?? null} withTime onChange={(due_date, due_time) => edit({ due_date, due_time, confidence: 1, by_week: false })}>
                    <button type="button" className={cx('min-w-26 rounded-md px-1.5 py-1 text-right tabular-nums hover:bg-hover', !x.due_date && 'text-ink-4')}>{x.due_date ? `${f.dayShort(x.due_date)}${x.due_time ? `, ${x.due_time.slice(0, 5)}` : ''}` : i.undated}</button>
                  </DatePicker>
                </span>
              </div>
            )
          })}
        </Part>
      )}
      <Part title={i.grade} count={components.length ? undefined : 0} action={<span className="flex items-center gap-2 text-sm text-ink-3 tabular-nums">{components.length > 0 && f.percent(total)}<IconButton icon={Plus} size="sm" label={i.addRow} onClick={() => set({ components: [...components, { key: `c${Date.now()}`, name: i.grade, weight: 0, drop_lowest: 0 }] })} /></span>}>
        <div className="grid gap-x-6 sm:grid-cols-2">
          {components.map((c, k) => (
            <div key={c.key} className="group/c flex min-h-8 items-center gap-2">
              <div className="min-w-0 flex-1"><QuietInput value={c.name} label={i.grade} onSave={(name) => name && set({ components: replace(components, k, { name }) })} className="-ml-2" /></div>
              <QuietInput value={String(c.weight)} label="%" onSave={(v) => set({ components: replace(components, k, { weight: Number(v.replace(',', '.')) || 0 }) })} className="w-14 text-right tabular-nums" /><span className="text-sm text-ink-3">%</span>
              <IconButton icon={X} size="sm" label={t.common.delete} onClick={() => set({ components: components.filter((_, n) => n !== k), items: items.map((x) => (x.component_key === c.key ? { ...x, component_key: null } : x)) })} className="opacity-0 focus-visible:opacity-100 group-hover/c:opacity-100 touch:opacity-100" />
            </div>
          ))}
        </div>
      </Part>
      {classes.length > 0 && (
        <Part title={i.classes} count={classes.length}>
          {classes.map((x, k) => (
            <div key={x.key} className={cx('flex min-h-8 items-center gap-3', !x.include && 'opacity-45')}>
              <Include on={x.include ?? true} label={i.classes} onChange={(include) => set({ classes: replace(classes, k, { include }) })} />
              <span className="w-20 shrink-0">{(x.weekdays ?? []).map((w) => f.weekdayShort(new Date(2024, 0, w))).join(', ')}</span><span className="tabular-nums">{x.start.slice(0, 5)}–{x.end.slice(0, 5)}</span><span className="truncate text-ink-3">{x.location}</span>
            </div>
          ))}
        </Part>
      )}
      {(d.outline ?? []).length > 0 && <Part folded title={i.topics} count={d.outline!.length}><ol className="columns-1 gap-8 text-ink-2 sm:columns-2">{d.outline!.map((o, k) => <li key={k} className="break-inside-avoid py-0.5"><span className="mr-2 inline-block w-5 text-right text-sm text-ink-3 tabular-nums">{o.week ?? ''}</span>{o.title}</li>)}</ol></Part>}
      {(d.materials ?? []).length > 0 && <Part folded={d.materials!.length > 4} title={i.materials} count={d.materials!.length}><ul>{d.materials!.map((m, k) => <li key={k} className="group/m flex min-h-7 items-center gap-2 text-ink-2"><span className="min-w-0 truncate" title={m.title}>{m.title}</span>{m.required && <span className="shrink-0 text-sm text-ink-3">{i.required}</span>}<IconButton icon={X} size="sm" label={t.common.delete} onClick={() => set({ materials: d.materials!.filter((_, n) => n !== k) })} className="ml-auto opacity-0 focus-visible:opacity-100 group-hover/m:opacity-100 touch:opacity-100" /></li>)}</ul></Part>}
    </>
  )
}

const Line = ({ label, children }: { label: string; children: ReactNode }) => <div className="grid min-h-9 grid-cols-[112px_minmax(0,1fr)] items-center"><span className="text-sm text-ink-3">{label}</span><div className="min-w-0">{children}</div></div>

function Timetable({ draft: d, onChange }: Edit<TimetableDraft>) {
  const t = useT()
  const f = useFormat()
  const entries = d.entries ?? []
  const edit = (k: number, patch: Partial<(typeof entries)[number]>) => onChange({ ...d, entries: replace(entries, k, patch) })
  const days = [1, 2, 3, 4, 5, 6, 7].map((day) => ({ key: String(day), title: f.weekday(new Date(2024, 0, day)), rows: entries.map((x, k) => ({ x, k })).filter(({ x }) => !x.date && x.weekdays?.includes(day)) }))
  const single = entries.map((x, k) => ({ x, k })).filter(({ x }) => x.date)
  return (
    <>
      <Line label={t.imports.term}>
        <span className="flex items-center gap-1 text-sm">
          <DatePicker value={d.term?.start ?? null} onChange={(start) => onChange({ ...d, term: { ...d.term!, start } })}><PropertyButton empty={!d.term?.start} className="ml-0! text-sm">{d.term?.start ? f.dayShort(d.term.start) : t.common.none}</PropertyButton></DatePicker>–
          <DatePicker value={d.term?.end ?? null} onChange={(end) => onChange({ ...d, term: { ...d.term!, end } })}><PropertyButton empty={!d.term?.end} className="ml-0! text-sm">{d.term?.end ? f.dayShort(d.term.end) : t.common.none}</PropertyButton></DatePicker>
        </span>
      </Line>
      {[...days, { key: 'once', title: t.dates.date, rows: single }].filter((g) => g.rows.length).map((g) => (
        <Part key={g.key} title={g.title.charAt(0).toUpperCase() + g.title.slice(1)}>
          {g.rows.sort((a, b) => a.x.start.localeCompare(b.x.start)).map(({ x, k }) => (
            <div key={x.key} className={cx('flex min-h-9 items-center gap-3 border-t border-line first:border-0 max-sm:flex-wrap max-sm:py-1', !x.include && 'opacity-45')}>
              <Include on={x.include ?? true} label={x.title} onChange={(include) => edit(k, { include })} />
              <span className="w-24 shrink-0 text-sm text-ink-3 tabular-nums">{x.start.slice(0, 5)}–{x.end.slice(0, 5)}</span>
              <div className="flex min-w-0 flex-1 items-center gap-2"><QuietInput value={x.title} label={t.common.title} onSave={(title) => title && edit(k, { title })} className="-ml-2" /></div>
              <span className="shrink-0 text-sm text-ink-3">{[x.location, x.every_weeks === 2 && t.imports.evenOdd, x.date && f.dayShort(x.date)].filter(Boolean).join(' · ')}</span>
              <div className="w-44 shrink-0 max-sm:pl-6"><CoursePick eventOption isNew={x.create_course} value={x.match_course_id} onPick={(id, asEvent) => edit(k, { match_course_id: id, create_course: !id && !asEvent })} /></div>
            </div>
          ))}
        </Part>
      ))}
    </>
  )
}

function Outline({ draft: d, onChange }: Edit<OutlineDraft>) {
  const t = useT()
  const f = useFormat()
  const stages = d.stages ?? []
  const editStage = (s: number, patch: Partial<(typeof stages)[number]>) => onChange({ ...d, stages: replace(stages, s, patch) })
  return (
    <>
      <div className="grid gap-x-6 sm:grid-cols-2">
        <Line label={t.common.title}><QuietInput value={d.title ?? ''} label={t.common.title} placeholder={t.imports.untitled} onSave={(title) => onChange({ ...d, title })} /></Line>
        <Line label={t.imports.weekly}><DurationField value={d.weekly_min ?? null} label={t.imports.weekly} placeholder="—" onChange={(weekly_min) => onChange({ ...d, weekly_min })} className="w-32 px-2! shadow-none! hover:bg-hover focus:shadow-[inset_0_0_0_1.5px_var(--ink)]!" /></Line>
        <Line label={t.imports.target}><DatePicker value={d.target_date ?? null} onChange={(target_date) => onChange({ ...d, target_date })}><PropertyButton empty={!d.target_date} className="ml-0!">{d.target_date ? f.day(d.target_date) : t.common.none}</PropertyButton></DatePicker></Line>
      </div>
      {stages.map((s, k) => (
        <Part key={s.key} title={s.title} count={s.steps?.length} action={s.due_date ? <span className="text-sm text-ink-3">{f.dayShort(s.due_date)}</span> : undefined}>
          {(s.steps ?? []).map((x, n) => {
            const edit = (patch: Partial<typeof x>) => editStage(k, { steps: replace(s.steps!, n, patch) })
            return (
              <div key={x.key} className={cx('flex min-h-9 items-center gap-3 border-t border-line first:border-0', !x.include && 'opacity-45')}>
                <Include on={x.include ?? true} label={x.title} onChange={(include) => edit({ include })} />
                <div className="min-w-0 flex-1"><QuietInput value={x.title} label={t.common.title} onSave={(title) => title && edit({ title })} className="-ml-2" /></div>
                {x.done && <span className="shrink-0 text-sm text-ink-3">{t.imports.doneAlready}</span>}
                {(x.resources ?? []).length > 0 && <span className="shrink-0 text-sm text-ink-3 max-sm:hidden">{t.imports.count.materials(x.resources!.length)}</span>}
                <DurationField value={x.estimate_min ?? null} label={t.tasks.estimate} placeholder="—" onChange={(estimate_min) => edit({ estimate_min })} className="w-26 px-2! text-right text-sm! shadow-none! hover:bg-hover focus:shadow-[inset_0_0_0_1.5px_var(--ink)]!" />
              </div>
            )
          })}
        </Part>
      ))}
    </>
  )
}

function Notes({ draft: d, onChange }: Edit<NotesDraft>) {
  const t = useT()
  return (
    <>
      <Line label={t.common.title}><QuietInput value={d.title ?? ''} label={t.common.title} placeholder={t.imports.untitled} onSave={(title) => onChange({ ...d, title })} /></Line>
      <Line label={t.imports.course}><CoursePick eventOption isNew={false} value={d.match_course_id} onPick={(id) => onChange({ ...d, match_course_id: id })} /></Line>
      <TextArea value={d.markdown} onChange={(e) => onChange({ ...d, markdown: e.target.value })} aria-label={t.imports.textTab} maxRows={16} className="mt-2 w-full font-mono text-sm!" />
    </>
  )
}
