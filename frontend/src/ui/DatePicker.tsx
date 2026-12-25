import { CaretLeft, CaretRight } from '@phosphor-icons/react'
import { addDays, addMonths, isSameDay, isSameMonth, startOfMonth } from 'date-fns'
import { type ReactNode, useEffect, useRef, useState } from 'react'
import { useT } from '@/i18n'
import { usePrefs } from '@/app/session'
import { cx } from '@/lib/cx'
import { isoDay, startOfWeek, toDate, useFormat } from '@/lib/format'
import { parseDay, parseDuration, parseTime } from '@/lib/parse'
import { useToday } from '@/lib/now'
import { Button, IconButton } from './Button'
import { Input } from './Field'
import { Popover } from './Popover'

/** Month grid. `marks` puts a dot under days that already have something on them. */
export function MonthGrid({
  value, onPick, month, onMonth, marks, range,
}: {
  value?: string | null; onPick: (day: string) => void; month: Date; onMonth: (m: Date) => void
  marks?: Set<string>; range?: [string, string]
}) {
  const t = useT()
  const f = useFormat()
  const first = usePrefs().week_start
  const today = useToday()
  const start = startOfWeek(startOfMonth(month), first)
  const days = Array.from({ length: 42 }, (_, i) => addDays(start, i))
  const grid = useRef<HTMLDivElement>(null)

  const move = (from: Date, delta: number) => {
    const next = addDays(from, delta)
    if (!isSameMonth(next, month)) onMonth(startOfMonth(next))
    requestAnimationFrame(() => grid.current?.querySelector<HTMLElement>(`[data-day="${isoDay(next)}"]`)?.focus())
  }
  const focusDay = value && isSameMonth(toDate(value), month) ? value : isSameMonth(today, month) ? isoDay(today) : isoDay(startOfMonth(month))

  return (
    <div className="w-full min-w-59 select-none touch:min-w-75">
      <div className="mb-1 flex items-center justify-between pl-1.5">
        <span className="text-sm font-medium">{f.month(month)}</span>
        <div className="flex">
          <IconButton icon={CaretLeft} size="sm" label={t.common.prevMonth} onClick={() => onMonth(addMonths(month, -1))} />
          <IconButton icon={CaretRight} size="sm" label={t.common.nextMonth} onClick={() => onMonth(addMonths(month, 1))} />
        </div>
      </div>
      <div ref={grid} role="grid" className="grid grid-cols-7 text-center">
        {days.slice(0, 7).map((d) => <span key={+d} className="grid h-7 place-items-center text-xs text-ink-3">{f.weekdayShort(d)}</span>)}
        {days.map((d) => {
          const key = isoDay(d)
          const on = value === key
          const now = isSameDay(d, today)
          const inside = range && key >= range[0] && key <= range[1]
          return (
            <button
              key={key} type="button" data-day={key} tabIndex={key === focusDay ? 0 : -1} aria-selected={on} aria-label={f.full(d)}
              onClick={() => onPick(key)}
              onKeyDown={(e) => {
                const step = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }[e.key]
                if (step) { e.preventDefault(); move(d, step) }
              }}
              className={cx(
                'relative grid h-8 place-items-center rounded-md text-sm tabular-nums transition-colors touch:h-10',
                on ? 'bg-ink font-medium text-inverse' : inside ? 'bg-active' : 'hover:bg-hover',
                !on && !isSameMonth(d, month) && 'text-ink-4', !on && now && 'font-semibold text-sun-ink',
              )}
            >
              {d.getDate()}
              {marks?.has(key) && <span className={cx('absolute bottom-1 size-1 rounded-full', on ? 'bg-inverse' : 'bg-ink-4')} />}
            </button>
          )
        })}
      </div>
    </div>
  )
}

/** Date with quick choices and free text such as "пт", "через 3 дня", "15.02 18:00". */
export function DatePicker({
  value, time, onChange, children, withTime, open, onOpenChange, clearable = true, align = 'start',
}: {
  value: string | null; time?: string | null; onChange: (day: string | null, time: string | null) => void; children: ReactNode
  withTime?: boolean; open?: boolean; onOpenChange?: (o: boolean) => void; clearable?: boolean; align?: 'start' | 'end'
}) {
  const t = useT()
  const [inner, setInner] = useState(false)
  const isOpen = open ?? inner
  const setOpen = onOpenChange ?? setInner
  // What was chosen is handed over when the picker closes. With every single step a task would move to its new day at once,
  // and the picker would leave together with its row before a time could be given.
  const chosen = useRef<{ day: string | null; time: string | null } | null>(null)
  const [shown, setShown] = useState(chosen.current)
  const settle = useRef(() => {})
  settle.current = () => {
    const x = chosen.current
    if (!x) return
    chosen.current = null
    setShown(null)
    onChange(x.day, x.time)
  }
  useEffect(() => { if (!isOpen) settle.current() }, [isOpen, shown])
  useEffect(() => () => settle.current(), [])
  return (
    <Popover trigger={children} open={isOpen} onOpenChange={setOpen} align={align} className="p-2.5" sheet={t.dates.date}>
      <DatePanel
        value={shown ? shown.day : value} time={shown ? shown.time : (time ?? null)} withTime={withTime} clearable={clearable}
        onChange={(day, tm, done) => { chosen.current = { day, time: tm }; setShown(chosen.current); if (done) setOpen(false) }}
      />
    </Popover>
  )
}

export function DatePanel({
  value, time, onChange, withTime, clearable,
}: { value: string | null; time: string | null; onChange: (day: string | null, time: string | null, done: boolean) => void; withTime?: boolean; clearable?: boolean }) {
  const t = useT()
  const f = useFormat()
  const today = useToday()
  const [month, setMonth] = useState(() => startOfMonth(value ? toDate(value) : today))
  const [text, setText] = useState('')
  const guess = text ? parseDay(text, today) : null
  const guessTime = text ? parseTime(text) : null
  useEffect(() => { if (guess) setMonth(startOfMonth(toDate(guess))) }, [guess])

  const weekday = today.getDay() || 7
  const quick: [string, Date][] = [
    [t.dates.today, today],
    [t.dates.tomorrow, addDays(today, 1)],
    ...(weekday < 6 ? [[t.dates.weekend, addDays(today, 6 - weekday)] as [string, Date]] : []),
    [t.dates.nextWeek, addDays(today, 8 - weekday)],
  ]
  return (
    <div className="flex flex-col gap-2">
      <Input
        autoFocus={!matchMedia('(hover: none)').matches} value={text} placeholder={t.dates.typeHint} aria-label={t.dates.typeHint}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && (guess || guessTime)) { e.preventDefault(); onChange(guess ?? value ?? isoDay(today), guessTime ?? time, true) }
        }}
      />
      <div className="flex flex-wrap gap-1 touch:-mx-2 touch:justify-between touch:gap-x-0">
        {quick.map(([label, d]) => (
          <button
            key={label} type="button" onClick={() => onChange(isoDay(d), time, true)} title={f.full(d)}
            className="rounded-md px-1.5 py-1 text-sm text-ink-2 hover:bg-hover hover:text-ink touch:px-2 touch:py-2"
          >
            {label}
          </button>
        ))}
      </div>
      <MonthGrid value={guess ?? value} month={month} onMonth={setMonth} onPick={(d) => onChange(d, time, !withTime)} />
      {(withTime || (clearable && value)) && (
        <div className="flex items-center justify-between gap-2 border-t border-line pt-2">
          {withTime ? (
            <TimeField value={time} onChange={(v) => onChange(value ?? isoDay(today), v, false)} onEnter={(v) => onChange(value ?? (v && isoDay(today)), v, true)} label={t.dates.time} placeholder={t.dates.noTime} className="w-26 touch:w-34" />
          ) : <span />}
          {clearable && value && <Button size="sm" variant="ghost" onClick={() => onChange(null, null, true)}>{t.dates.clear}</Button>}
        </div>
      )}
    </div>
  )
}

/** Accepts 9, 930, 9:30, 9.30, 6pm. `onEnter` is for places where the Enter key also ends the whole choice. */
export function TimeField({
  value, onChange, onEnter, label, placeholder, className, required,
}: { value: string | null; onChange: (v: string | null) => void; onEnter?: (v: string | null) => void; label: string; placeholder?: string; className?: string; required?: boolean }) {
  const shown = value ? value.slice(0, 5) : ''
  const [draft, setDraft] = useState(shown)
  useEffect(() => setDraft(shown), [shown])
  const commit = (done = (v: string | null) => { if ((v ?? '') !== shown) onChange(v) }) => {
    // Words that are no time leave the old one in place; an empty field takes it away.
    const next = parseTime(draft, true) ?? ((draft.trim() || required) && shown ? shown : null)
    setDraft(next ?? '')
    done(next)
  }
  return (
    <Input
      value={draft} inputMode="numeric" aria-label={label} placeholder={placeholder ?? '00:00'} className={cx('tabular-nums', className)}
      onFocus={(e) => e.target.select()} onChange={(e) => setDraft(e.target.value)} onBlur={() => commit()}
      onKeyDown={(e) => {
        if (e.key === 'Enter') { e.preventDefault(); commit(onEnter) }
        const step = { ArrowUp: 15, ArrowDown: -15 }[e.key]
        if (step && shown) {
          e.preventDefault()
          const [h = 0, m = 0] = shown.split(':').map(Number)
          const next = (h * 60 + m + step + 1440) % 1440
          onChange(`${String(Math.floor(next / 60)).padStart(2, '0')}:${String(next % 60).padStart(2, '0')}`)
        }
      }}
    />
  )
}

/** Accepts 90, 1.5ч, 1ч 30м, 2h, 1:30. Plain small numbers mean hours, larger ones minutes. */
export function DurationField({
  value, onChange, label, placeholder, className,
}: { value: number | null; onChange: (v: number | null) => void; label: string; placeholder?: string; className?: string }) {
  const f = useFormat()
  const shown = value ? f.duration(value) : ''
  const [draft, setDraft] = useState(shown)
  useEffect(() => setDraft(shown), [shown])
  const commit = () => {
    if (!draft.trim()) { if (value) onChange(null); return }
    const parsed = parseDuration(draft)
    if (parsed && parsed >= 5) { onChange(parsed); setDraft(f.duration(parsed)) } else setDraft(shown)
  }
  return (
    <Input
      value={draft} aria-label={label} placeholder={placeholder} className={className} onFocus={(e) => e.target.select()}
      onChange={(e) => setDraft(e.target.value)} onBlur={commit}
      onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); commit(); e.currentTarget.blur() } }}
    />
  )
}
