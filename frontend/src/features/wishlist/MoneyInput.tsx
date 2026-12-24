import { useLayoutEffect, useRef, useState } from 'react'
import { cx } from '@/lib/cx'
import { useFormat } from '@/lib/format'
import { Input } from '@/ui'
import { parseNumber } from '../goals/NumberInput'
import { useMoney } from './money'

/** A sum that reads as text with its currency and turns into a plain number while it is edited. */
export function MoneyInput({ value, currency, onSave, label, placeholder, autoFocus, onDone, right, className }: {
  value: number | null; currency: string; onSave: (v: number | null) => void; label: string; placeholder?: string; autoFocus?: boolean; onDone?: () => void; right?: boolean; className?: string
}) {
  const f = useFormat()
  const money = useMoney()
  const [draft, setDraft] = useState<string | null>(null)
  const field = useRef<HTMLInputElement>(null)
  const editing = draft !== null
  const shown = value === null ? '' : money(value, currency)
  // Everything is selected at once, so that typing replaces the sum; a mouse press puts its caret a moment later.
  useLayoutEffect(() => {
    const el = field.current
    if (!editing || !el) return
    const text = el.value
    el.select()
    const frame = requestAnimationFrame(() => { if (el.value === text) el.select() })
    return () => cancelAnimationFrame(frame)
  }, [editing])
  const commit = () => {
    if (draft === null) return
    const n = parseNumber(draft)
    if (n !== value && (n === null ? !draft.trim() : n >= 0)) onSave(n)
    setDraft(null)
    onDone?.()
  }
  return (
    <span className={cx('group/sum relative inline-flex', className)}>
      <Input
        ref={field} value={draft ?? shown} inputMode="decimal" autoComplete="off" aria-label={label} placeholder={placeholder} autoFocus={autoFocus} size={1}
        onFocus={() => setDraft(value === null ? '' : f.number(value, 2))} onChange={(e) => setDraft(e.target.value)} onBlur={commit}
        onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); e.currentTarget.blur() } if (e.key === 'Escape') { e.stopPropagation(); setDraft(null); const el = e.currentTarget; requestAnimationFrame(() => { el.blur(); onDone?.() }) } }}
        className={cx(
          'field-sizing-content w-auto! min-w-14 px-1.5! text-inherit! tabular-nums shadow-none! hover:bg-hover focus:bg-transparent focus:shadow-[inset_0_0_0_1.5px_var(--ink)]!',
          'touch:not-focus:absolute touch:not-focus:inset-0 touch:not-focus:w-full! touch:not-focus:opacity-0', right && 'text-right',
        )}
      />
      {/* Phones need large type in a field to edit it, but a sum at rest keeps the size of the sentence around it. */}
      <span aria-hidden className={cx('hidden h-10 min-w-14 items-center px-1.5 tabular-nums touch:group-not-focus-within/sum:flex', right && 'justify-end', !shown && 'text-ink-4')}>{shown || placeholder}</span>
    </span>
  )
}
