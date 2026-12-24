import {
  ArrowUpRight, CalendarBlank, CaretCircleDown, Check, CheckSquare, Hash, type Icon, Kanban, LinkSimple, List, Minus, Table, Tag, TextAa, TextAlignLeft,
} from '@phosphor-icons/react'
import { type ComponentProps, memo, useEffect, useRef, useState } from 'react'
import type { Prop, SelectOption, Value as Raw, View } from '@/api/pages'
import { cx } from '@/lib/cx'
import { type Formatter, isoDay, useFormat } from '@/lib/format'
import { useToday } from '@/lib/now'
import { Input } from '@/ui'
import { isEmpty, type Kind, optionOf, plain, shortUrl } from './logic'

export const TYPE_ICON: Record<Kind, Icon> = { title: TextAa, text: TextAlignLeft, number: Hash, select: CaretCircleDown, multi_select: Tag, date: CalendarBlank, checkbox: CheckSquare, url: LinkSimple }
export const VIEW_ICON: Record<View['type'], Icon> = { table: Table, board: Kanban, list: List, calendar: CalendarBlank }

export const Chip = ({ option, className }: { option: SelectOption; className?: string }) => (
  <span data-hue={option.color} className={cx('inline-flex h-5 min-w-0 max-w-full shrink-0 items-center rounded-sm bg-hue-soft px-1.5 text-sm text-hue-ink', className)}>
    <span className="truncate">{option.name}</span>
  </span>
)

export const Box = ({ on, some, className }: { on: boolean; some?: boolean; className?: string }) => (
  <span className={cx('grid size-4 shrink-0 place-items-center rounded-sm transition-colors', on || some ? 'bg-ink text-inverse' : 'bg-canvas shadow-[inset_0_0_0_1.5px_var(--line-strong)]', className)}>
    {on ? <Check size={11} weight="bold" /> : some && <Minus size={11} weight="bold" />}
  </span>
)

/** 3 фев, 14:30. Moments of creation are shown in local time. */
export function dateText(f: Formatter, value: Raw): string {
  const s = String(value ?? '')
  if (!s) return ''
  if (/^\d{4}-\d{2}-\d{2}(T\d{2}:\d{2})?$/.test(s)) return f.dayShort(s.slice(0, 10)) + (s.length > 10 ? `, ${s.slice(11, 16)}` : '')
  return Number.isNaN(+new Date(s)) ? '' : `${f.dayShort(new Date(s))}, ${f.time(new Date(s))}`
}

/** A value in one line. Options that do not fit are left out whole rather than cut in half. */
export const Value = memo(function Value({ prop, value, link = true, className }: { prop: Prop; value: Raw; link?: boolean; className?: string }) {
  const f = useFormat()
  const today = isoDay(useToday())
  if (isEmpty(value) && prop.type !== 'checkbox') return null
  switch (prop.type) {
    case 'select': { const o = optionOf(prop, value); return o ? <Chip option={o} className={className} /> : null }
    case 'multi_select': return (
      <span className={cx('flex h-5 min-w-0 flex-wrap gap-1 overflow-hidden', className)}>
        {(Array.isArray(value) ? value : []).map((v) => { const o = optionOf(prop, v); return o && <Chip key={v} option={o} /> })}
      </span>
    )
    case 'checkbox': return <Box on={value === true} className={className} />
    case 'date': return <span className={cx('truncate tabular-nums', String(value).startsWith(today) && 'text-sun-ink', className)}>{dateText(f, value)}</span>
    case 'number': return <span className={cx('truncate tabular-nums', className)}>{f.number(Number(value), 8)}</span>
    case 'url': return link ? (
      <a href={String(value)} target="_blank" rel="noreferrer noopener" title={String(value)} onClick={(e) => e.stopPropagation()} className={cx('group/link flex min-w-0 max-w-[calc(100%-22px)] items-center gap-0.5 underline decoration-line-strong underline-offset-3 hover:text-ink hover:decoration-ink-3', className)}>
        <span className="truncate">{shortUrl(String(value))}</span><ArrowUpRight size={12} className="shrink-0 text-ink-4 group-hover/link:text-ink-2" />
      </a>
    ) : <span className={cx('truncate', className)}>{shortUrl(String(value))}</span>
    default: return <span className={cx('truncate', className)}>{plain(prop, value)}</span>
  }
})

/** A field that saves when it is left or confirmed. Escape restores what was there. */
export function DraftInput({ value, onSave, onEnter, ...rest }: Omit<ComponentProps<typeof Input>, 'value' | 'onChange' | 'suffix'> & { value: string; onSave: (v: string) => void; onEnter?: () => void }) {
  const [text, setText] = useState(value)
  const state = useRef({ text, value, onSave })
  state.current = { text, value, onSave }
  const commit = () => {
    const { text: now, value: was, onSave: save } = state.current
    const next = now.trim()
    if (next && next !== was) save(next)
    else setText(was)
  }
  useEffect(() => setText(value), [value])
  // Closing a popover removes the field without a blur.
  // biome-ignore lint: only when it goes away
  useEffect(() => () => { const s = state.current; if (s.text.trim() && s.text.trim() !== s.value) s.onSave(s.text.trim()) }, [])
  return (
    <Input
      {...rest} value={text} onChange={(e) => setText(e.target.value)} onBlur={commit}
      onKeyDown={(e) => {
        if (e.key === 'Enter') { e.preventDefault(); commit(); onEnter?.() }
        if (e.key === 'Escape') { state.current.text = value; setText(value) }
      }}
    />
  )
}
