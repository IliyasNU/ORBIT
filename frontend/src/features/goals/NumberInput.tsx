import { useState } from 'react'
import { cx } from '@/lib/cx'
import { useFormat } from '@/lib/format'
import { Input } from '@/ui'

/** Accepts "12 990", "7,5" and "7.5"; null when there is no number in it. */
export const parseNumber = (v: string) => { const n = Number(v.replace(/[\s\u00a0\u202f]/g, '').replace(',', '.')); return v.trim() && Number.isFinite(n) ? n : null }

/** A number that reads as text until it is touched and is only as wide as its digits. */
export function NumberInput({ value, onSave, label, placeholder = '0', clearable, className, autoFocus }: {
  value: number | null; onSave: (v: number | null) => void; label: string; placeholder?: string; clearable?: boolean; className?: string; autoFocus?: boolean
}) {
  const f = useFormat()
  const [draft, setDraft] = useState<string | null>(null)
  const shown = value === null ? '' : f.number(value, 2)
  const commit = () => {
    if (draft === null) return
    const n = parseNumber(draft)
    if (n !== value && (n !== null || (clearable && !draft.trim()))) onSave(n)
    setDraft(null)
  }
  return (
    <Input
      value={draft ?? shown} inputMode="decimal" aria-label={label} placeholder={placeholder} autoFocus={autoFocus} onFocus={(e) => { setDraft(shown); e.target.select() }} onChange={(e) => setDraft(e.target.value)} onBlur={commit}
      onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); e.currentTarget.blur() } if (e.key === 'Escape') { e.stopPropagation(); setDraft(null); const el = e.currentTarget; requestAnimationFrame(() => el.blur()) } }}
      className={cx('field-sizing-content w-auto! min-w-8 px-1.5! tabular-nums shadow-none! hover:bg-hover focus:bg-transparent focus:shadow-[inset_0_0_0_1.5px_var(--ink)]!', className)}
    />
  )
}
