import { addHours } from 'date-fns'
import { useMemo, useState } from 'react'
import { useSaveEvent } from '@/api/planner'
import type { EventIn, EventItem } from '@/api/types'
import { useContextOf, useCourses, useProjects, useTerms } from '@/app/session'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { isoDay, isoTime, toDate, useFormat } from '@/lib/format'
import { Button, Combo, type ComboItem, DatePicker, Dialog, Field, Input, Select, Switch, TextArea, TimeField } from '@/ui'
import { byDay, repeatKey, rruleDays } from '../tasks/recurrence'
import { concernsSeries, contextKey, endless, eventBody, type EventForm, spanOf } from './eventForm'
import { Overlap } from './Overlap'
import { ScopeDialog, type Scope } from './Scope'

type Kind = 'event' | 'class' | 'meeting' | 'work' | 'workout' | 'personal'
type Repeat = 'never' | 'daily' | 'weekly' | 'biweekly' | 'monthly'

/** Create or edit an event. For a series, the question "which ones?" comes last, once, on saving. */
export function EventDialog({ event, slot, title: initialTitle, course, onClose }: { event?: EventItem; slot?: { start: Date; end: Date }; title?: string; course?: string; onClose: () => void }) {
  const t = useT()
  const f = useFormat()
  const e = t.plan.event
  const save = useSaveEvent()
  const courses = useCourses()
  const projects = useProjects()
  const terms = useTerms()
  const contextOf = useContextOf()
  const start0 = event ? new Date(event.start_at) : (slot?.start ?? new Date())
  const end0 = event ? new Date(event.end_at) : (slot?.end ?? addHours(start0, 1))
  const [title, setTitle] = useState(event?.title ?? initialTitle ?? '')
  const [day, setDay] = useState(isoDay(start0))
  const [from, setFrom] = useState(isoTime(start0))
  const [to, setTo] = useState(isoTime(end0))
  const [allDay, setAllDay] = useState(event?.all_day ?? false)
  const [kind, setKind] = useState<Kind>((event?.kind as Kind) ?? (course ? 'class' : 'event'))
  const [where, setWhere] = useState(event?.location ?? '')
  const [notes, setNotes] = useState(event?.notes ?? '')
  const [busy, setBusy] = useState(event?.busy ?? true)
  const [context, setContext] = useState<string | null>((event && contextKey(event)) ?? (course ? `course:${course}` : null))
  const initialRepeat = useMemo<Repeat>(() => {
    const k = repeatKey(event?.rrule)
    if (k === 'none') return course && !event ? 'weekly' : 'never'
    if (k === 'daily' || k === 'biweekly' || k === 'monthly') return k
    return /INTERVAL=2/.test(event?.rrule ?? '') ? 'biweekly' : 'weekly'
  }, [event, course])
  const [repeat, setRepeat] = useState<Repeat>(initialRepeat)
  const [days, setDays] = useState<number[]>(() => { const d = rruleDays(event?.rrule); return d.length ? d : [start0.getDay() || 7] })
  const until0 = event?.rrule?.match(/UNTIL=(\d{4})(\d{2})(\d{2})/)
  const [until, setUntil] = useState<string | null>(until0 ? `${until0[1]}-${until0[2]}-${until0[3]}` : course ? (terms.find((x) => x.id === courses.find((c) => c.id === course)?.term_id)?.end_date ?? null) : null)
  // The rule of an existing series may say more than this form can show, so only the part that somebody changed here is written anew.
  const [newRhythm, setNewRhythm] = useState(!event)
  const [newEnd, setNewEnd] = useState(!event)
  const [asking, setAsking] = useState<Partial<EventIn> | null>(null)
  const [invalid, setInvalid] = useState(false)

  const current = contextOf({ course_id: context?.startsWith('course') ? context.slice(7) : null, project_id: context?.startsWith('project') ? context.slice(8) : null })
  const contexts: ComboItem[] = [
    { id: '', label: t.common.none },
    ...courses.filter((c) => !c.archived).map((c) => ({ id: `course:${c.id}`, label: c.title, hue: c.color, keywords: [c.code], group: t.nav.courses })),
    ...projects.filter((p) => p.status === 'active').map((p) => ({ id: `project:${p.id}`, label: p.title, hue: p.color, group: t.nav.projects })),
  ]
  const pickContext = (id: string) => {
    setContext(id || null)
    // A class belongs to a term, so the series ends with it unless the user says otherwise.
    const course = courses.find((c) => `course:${c.id}` === id)
    if (course) {
      if (!title.trim()) setTitle(course.title)
      if (kind === 'event') setKind('class')
      const term = terms.find((x) => x.id === course.term_id)
      if (term && !until && newRhythm) setUntil(term.end_date)
    }
  }
  const pickDay = (d: string) => {
    const [old, next] = [toDate(day).getDay() || 7, toDate(d).getDay() || 7]
    // Of a class on two days a week only the one that is open moves.
    if (days.includes(old) && (event || days.length === 1)) setDays([...new Set(days.map((x) => (x === old ? next : x)))].sort())
    setDay(d)
  }
  const rule = (): string | null => {
    if (repeat === 'never') return null
    const by = `;BYDAY=${[...days].sort().map(byDay).join(',')}`
    const rhythm = repeat === 'daily' ? 'FREQ=DAILY' : repeat === 'monthly' ? 'FREQ=MONTHLY' : `FREQ=WEEKLY${repeat === 'biweekly' ? ';INTERVAL=2' : ''}${by}`
    const base = newRhythm || !event?.rrule ? rhythm : endless(event.rrule)
    if (!until) return base
    const last = new Date(`${until}T23:59:59`)
    return `${base};UNTIL=${last.toISOString().replace(/[-:]/g, '').replace(/\.\d+/, '')}`
  }
  const form: EventForm = { title, day, from, to, allDay, kind, where, notes, busy, context, ...((newRhythm || newEnd) && { rule: rule() }) }
  const submit = (body: Partial<EventIn>, scope: Scope = 'all') => save.mutate({ id: event?.id, scope, occurrence: event?.occurrence, ...body } as never, { onSuccess: onClose })
  const trySave = () => {
    if (!title.trim()) { setInvalid(true); return }
    const body = eventBody(form, event)
    if (!Object.keys(body).length) onClose()
    else if (event?.recurring) setAsking(body)
    else submit(body)
  }
  const [start, end] = spanOf(form, event)

  return (
    <>
      <Dialog
        open onOpenChange={(o) => !o && onClose()} title={event ? e.edit : t.plan.newEvent}
        footer={<><Button variant="ghost" onClick={onClose}>{t.common.cancel}</Button><Button variant="primary" busy={save.isPending} onClick={trySave}>{event ? t.common.save : t.common.create}</Button></>}
      >
        <form onSubmit={(x) => { x.preventDefault(); trySave() }} className="flex flex-col gap-4">
          <Input autoFocus value={title} aria-invalid={invalid && !title.trim()} onChange={(x) => setTitle(x.target.value)} placeholder={e.title} aria-label={e.title} className="h-10" />
          <div className="flex flex-wrap items-center gap-2">
            <DatePicker value={day} clearable={false} onChange={(d) => d && pickDay(d)}><Button>{allDay ? f.full(toDate(day)) : `${f.weekdayShort(toDate(day))}, ${f.day(toDate(day))}`}</Button></DatePicker>
            {!allDay && <><TimeField required value={from} label={e.starts} onChange={(v) => { if (!v) return; const shift = mins(v) - mins(from); setFrom(v); setTo(hhmm(mins(to) + shift)) }} className="w-18 text-center" /><span className="text-ink-3">–</span><TimeField required value={to} label={e.ends} onChange={(v) => v && setTo(v)} className="w-18 text-center" /></>}
            <label className="ml-auto flex items-center gap-2 text-sm text-ink-2"><Switch checked={allDay} onChange={setAllDay} label={t.plan.allDay} />{t.plan.allDay}</label>
          </div>
          {!allDay && busy && <Overlap start={start} end={end} own={event?.id} className="-mt-2 text-sm" />}
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label={t.tasks.pickContext}>
              <Combo items={contexts} value={context ?? ''} onPick={pickContext} trigger={<Button className="w-full justify-start font-normal">{current ? <><span data-hue={current.hue} className="size-2.5 rounded-full bg-hue" /><span className="truncate">{current.title}</span></> : <span className="text-ink-4">{t.common.none}</span>}</Button>} />
            </Field>
            <Field label={e.kind}><Select label={e.kind} value={kind} onChange={setKind} options={(['event', 'class', 'meeting', 'work', 'workout', 'personal'] as Kind[]).map((k) => ({ value: k, label: t.kinds[k] }))} /></Field>
            <Field label={e.where}><Input value={where} aria-label={e.where} onChange={(x) => setWhere(x.target.value)} /></Field>
            <Field label={e.repeat}><Select label={e.repeat} value={repeat} onChange={(r) => { setRepeat(r); setNewRhythm(true) }} options={(['never', 'daily', 'weekly', 'biweekly', 'monthly'] as Repeat[]).map((k) => ({ value: k, label: e[k] }))} /></Field>
          </div>
          {repeat !== 'never' && (
            <div className="flex flex-wrap items-center justify-between gap-3">
              {repeat === 'weekly' || repeat === 'biweekly' ? <WeekdayPicker value={days} onChange={(d) => { if (d.length) { setDays(d); setNewRhythm(true) } }} label={e.weekdays} /> : <span />}
              <div className="flex items-center gap-2 text-sm text-ink-2">{e.until}<DatePicker value={until} onChange={(d) => { setUntil(d); setNewEnd(true) }} align="end"><Button size="sm">{until ? f.day(until) : '—'}</Button></DatePicker></div>
            </div>
          )}
          <Field label={e.notes}><TextArea value={notes} rows={2} aria-label={e.notes} onChange={(x) => setNotes(x.target.value)} /></Field>
          <Field inline label={e.busy} hint={e.busyHint}><Switch checked={busy} onChange={setBusy} label={e.busy} /></Field>
          <button type="submit" hidden />
        </form>
      </Dialog>
      {asking && <ScopeDialog question={e.scopeEdit} series={concernsSeries(asking)} onClose={() => setAsking(null)} onPick={(scope) => { setAsking(null); submit(asking, scope) }} />}
    </>
  )
}

const mins = (v: string) => { const [h = 0, m = 0] = v.split(':').map(Number); return h * 60 + m }
const hhmm = (v: number) => { const m = (v + 1440) % 1440; return `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}` }

export function WeekdayPicker({ value, onChange, label }: { value: number[]; onChange: (d: number[]) => void; label: string }) {
  const f = useFormat()
  return (
    <div role="group" aria-label={label} className="flex gap-1">
      {[1, 2, 3, 4, 5, 6, 7].map((d) => {
        const on = value.includes(d)
        return (
          <button key={d} type="button" aria-pressed={on} onClick={() => onChange(on ? value.filter((x) => x !== d) : [...value, d].sort())} className={cx('grid size-8 place-items-center rounded-full text-sm transition-colors touch:size-10', on ? 'bg-ink text-inverse' : 'text-ink-2 hover:bg-hover')}>
            {f.weekdayShort(new Date(2024, 0, d))}
          </button>
        )
      })}
    </div>
  )
}
