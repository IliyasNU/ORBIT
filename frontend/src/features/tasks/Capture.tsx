import { ArrowElbowDownLeft, CalendarBlank, Clock, Flag, FolderSimple, Hash, type Icon, Repeat, Shapes, SunHorizon, Timer, X } from '@phosphor-icons/react'
import { useQuery } from '@tanstack/react-query'
import { Dialog as D } from 'radix-ui'
import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router'
import { data, http, type Schemas } from '@/api/client'
import { useSaveEvent } from '@/api/planner'
import { useCreateTask } from '@/api/tasks'
import { ui, useUi } from '@/app/ui-state'
import { Overlap } from '@/features/plan/Overlap'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { isoDay, useFormat } from '@/lib/format'
import { Button, Kbd, Switch, toast, Tooltip, useCompact } from '@/ui'

type Parsed = Schemas['CaptureOut']

const ICONS: Record<string, Icon> = {
  due_date: CalendarBlank, due_time: Clock, start: Clock, end: Clock, start_date: CalendarBlank, window: SunHorizon, estimate_min: Timer, duration_min: Timer, priority: Flag, tags: Hash,
  course_id: FolderSimple, project_id: FolderSimple, area_id: FolderSimple, rrule: Repeat, kind: Shapes,
}

/** `ignore` holds phrases the user has declared to be plain words. */
export function useParsed(text: string, ignore: string[] = []) {
  const [settled, setSettled] = useState(text)
  useEffect(() => {
    const timer = setTimeout(() => setSettled(text), 90)
    return () => clearTimeout(timer)
  }, [text])
  const query = useQuery({
    queryKey: ['capture', settled, ignore], enabled: settled.trim().length > 1, staleTime: 60_000, gcTime: 60_000, placeholderData: (old) => old,
    queryFn: () => data(http.POST('/api/capture/parse', { body: { text: settled, ignore } })),
  })
  return { parsed: text.trim().length > 1 ? query.data : undefined, fresh: settled === text && !query.isPlaceholderData }
}

/** Paints understood phrases behind the text the user is typing. */
export function Highlighted({ text, tokens }: { text: string; tokens: Parsed['tokens'] }) {
  const parts = useMemo(() => {
    const out: { text: string; field?: string }[] = []
    let at = 0
    for (const token of [...tokens].sort((a, b) => a.start - b.start)) {
      if (token.start < at) continue
      if (token.start > at) out.push({ text: text.slice(at, token.start) })
      out.push({ text: text.slice(token.start, token.end), field: token.field })
      at = token.end
    }
    out.push({ text: text.slice(at) })
    return out
  }, [text, tokens])
  return (
    <>
      {parts.map((p, i) => (
        // biome-ignore lint: parts are positional
        <span key={i} className={cx(p.field && 'rounded-sm bg-sun-soft shadow-[0_0_0_2px_var(--sun-soft)]')}>{p.text}</span>
      ))}
      {'\u200b'}
    </>
  )
}

/** Where on the calendar the line of text will stand, if it names a time. */
function momentOf(p: Parsed): { start: Date | null; end: Date | null } {
  if (p.start && p.end) return { start: new Date(p.start), end: new Date(p.end) }
  if (p.kind !== 'task' || !p.due_time || p.start_date !== p.due_date) return { start: null, end: null }
  const start = new Date(`${p.due_date}T${p.due_time}`)
  return { start, end: new Date(+start + (p.estimate_min ?? 30) * 60_000) }
}

export function useCapture() {
  const create = useCreateTask()
  const saveEvent = useSaveEvent()
  const f = useFormat()
  const t = useT()
  const nav = useNavigate()

  return async (text: string, defaults: { due?: string; course_id?: string; project_id?: string }, known?: Parsed, ignore: string[] = []) => {
    const p = known ?? (await data(http.POST('/api/capture/parse', { body: { text, ignore } })))
    if (p.type === 'event' && p.start && p.end) {
      const kinds = ['class', 'work', 'meeting', 'personal', 'workout']
      const e = await saveEvent.mutateAsync({
        title: p.title, start_at: p.start, end_at: p.end, rrule: p.rrule, kind: (kinds.includes(p.kind) ? p.kind : 'event') as never,
        course_id: p.course_id ?? defaults.course_id, project_id: p.project_id ?? defaults.project_id,
      })
      const day = isoDay(new Date(p.start))
      toast.action(t.tasks.captured(e.title), t.common.open, () => nav(`/plan?date=${day}`), `${f.relativeDay(p.start)}, ${f.range(p.start, p.end)}`)
      return
    }
    const task = await create.mutateAsync({
      title: p.title || text.trim(), kind: p.kind as never, due_date: p.due_date ?? defaults.due ?? null, due_time: p.due_time, start_date: p.start_date, window: p.window, estimate_min: p.estimate_min,
      duration_min: p.duration_min, priority: p.priority, tags: p.tags, rrule: p.rrule, area_id: p.area_id,
      course_id: p.course_id ?? defaults.course_id ?? null, project_id: p.project_id ?? (p.course_id ? null : defaults.project_id) ?? null,
    })
    toast.action(t.tasks.captured(task.title), t.common.open, () => nav({ search: `?task=${task.id}` }), task.due_date ? f.relativeDay(task.due_date) : undefined)
  }
}

export function CaptureDialog() {
  const capture = useUi((s) => s.capture)
  return (
    <D.Root open={capture !== null} onOpenChange={(open) => !open && ui().set({ capture: null })}>
      <D.Portal>
        <D.Overlay className="overlay fixed inset-0 z-60 bg-black/25 dark:bg-black/55" />
        {capture && <CaptureForm key={JSON.stringify(capture)} initial={capture} />}
      </D.Portal>
    </D.Root>
  )
}

function CaptureForm({ initial }: { initial: NonNullable<ReturnType<typeof ui>['capture']> }) {
  const t = useT()
  const compact = useCompact()
  const [text, setText] = useState(initial.text ?? '')
  const [keep, setKeep] = useState(false)
  const [busy, setBusy] = useState(false)
  const [ignore, setIgnore] = useState<string[]>([])
  const { parsed, fresh } = useParsed(text, ignore)
  const capture = useCapture()
  const input = useRef<HTMLTextAreaElement>(null)

  const submit = async () => {
    if (!text.trim() || busy) return
    setBusy(true)
    try {
      await capture(text, initial, fresh ? parsed : undefined, ignore)
      if (keep) { setText(''); setIgnore([]); input.current?.focus() } else ui().set({ capture: null })
    } catch {
      // The error toast is already visible; the text stays in the field.
    } finally {
      setBusy(false)
    }
  }
  const chips = (parsed?.tokens ?? []).filter((x, i, all) => all.findIndex((y) => y.field === x.field && y.label === x.label) === i)

  return (
    <D.Content
      aria-describedby={undefined}
      className={cx('fixed z-70 bg-raised shadow-pop outline-none', compact ? 'sheet inset-x-0 bottom-0 rounded-t-2xl pb-safe' : 'dialog inset-x-0 top-[18vh] mx-auto w-150 rounded-xl')}
    >
      <D.Title className="sr-only">{t.tasks.add}</D.Title>
      <div className="relative px-5 pt-4.5">
        <div aria-hidden className="pointer-events-none absolute inset-x-5 whitespace-pre-wrap break-words text-[17px] leading-6.5 text-transparent">
          <Highlighted text={text} tokens={fresh ? (parsed?.tokens ?? []) : []} />
        </div>
        <textarea
          ref={input} autoFocus rows={1} value={text} placeholder={t.tasks.addHint} aria-label={t.tasks.add}
          onChange={(e) => setText(e.target.value.replace(/\n/g, ' '))}
          onKeyDown={(e) => { if (e.key === 'Enter' && !e.nativeEvent.isComposing) { e.preventDefault(); void submit() } }}
          className="relative block field-sizing-content w-full resize-none bg-transparent text-[17px]! leading-6.5"
        />
      </div>
      <div className="flex min-h-9 flex-wrap items-center gap-x-3.5 gap-y-1 px-5 pt-2 text-sm text-ink-2" aria-live="polite">
        {parsed?.type === 'event' && <span className="text-sun-ink">{t.tasks.asEvent}</span>}
        {chips.map((c) => {
          const I = ICONS[c.field] ?? Hash
          return (
            <Tooltip key={c.field + c.label} label={t.tasks.notThis}>
              <button
                type="button" onClick={() => { setIgnore([...ignore, text.slice(c.start, c.end)]); input.current?.focus() }}
                className="group/chip -mx-1.5 inline-flex h-6 items-center gap-1.5 rounded-md px-1.5 transition-colors hover:bg-hover hover:text-ink touch:h-8"
              >
                <I size={14} className="text-ink-3 group-hover/chip:hidden group-focus-visible/chip:hidden" /><X size={14} className="hidden text-ink-3 group-hover/chip:block group-focus-visible/chip:block" />{c.label}
              </button>
            </Tooltip>
          )
        })}
      </div>
      {parsed && <Overlap {...momentOf(parsed)} className="block px-5 pt-1 text-sm" />}
      <div className="mt-1 flex items-center justify-between border-t border-line px-5 py-3">
        <label className="flex items-center gap-2 text-sm text-ink-3">
          <Switch checked={keep} onChange={setKeep} label={t.tasks.captureKeep} />
          {t.tasks.captureKeep}
        </label>
        <Button variant="primary" disabled={!text.trim()} busy={busy} onClick={() => void submit()}>
          {t.tasks.capture}
          {!compact && <Kbd keys="enter" inverse />}
        </Button>
      </div>
    </D.Content>
  )
}

/** The same understanding, inline at the end of a list. */
export function InlineCapture({ defaults, placeholder, autoFocus }: { defaults: { due?: string; course_id?: string; project_id?: string }; placeholder?: string; autoFocus?: boolean }) {
  const t = useT()
  const [text, setText] = useState('')
  const [focused, setFocused] = useState(false)
  const { parsed, fresh } = useParsed(text)
  const capture = useCapture()
  const submit = async () => {
    const value = text
    if (!value.trim()) return
    setText('')
    try { await capture(value, defaults, fresh ? parsed : undefined) } catch { setText(value) }
  }
  return (
    <div className="flex min-h-9 items-center gap-3 rounded-lg touch:min-h-11">
      <span className={cx('size-4.5 shrink-0 rounded-full border-[1.5px] border-dashed transition-colors', focused ? 'border-ink-3' : 'border-ink-4')} />
      <div className="relative min-w-0 flex-1">
        <div aria-hidden className="pointer-events-none absolute inset-0 overflow-hidden whitespace-pre text-base leading-9 text-transparent max-md:text-[16px]"><Highlighted text={text} tokens={fresh ? (parsed?.tokens ?? []) : []} /></div>
        <input
          autoFocus={autoFocus} value={text} placeholder={placeholder ?? t.tasks.add} aria-label={placeholder ?? t.tasks.add}
          onFocus={() => setFocused(true)} onBlur={() => setFocused(false)} onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.nativeEvent.isComposing) { e.preventDefault(); void submit() }
            if (e.key === 'Escape') { setText(''); e.currentTarget.blur() }
          }}
          className="relative h-9 w-full bg-transparent"
        />
      </div>
      {text && <ArrowElbowDownLeft size={14} className="text-ink-4" />}
    </div>
  )
}
