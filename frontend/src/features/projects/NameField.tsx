import { useRef, useState } from 'react'
import { cx } from '@/lib/cx'

/** A name edited in place. Enter and leaving the field keep it; Escape, an empty field and the same name change nothing. */
export function NameField({ value = '', label, placeholder, className, onDone }: {
  value?: string; label: string; placeholder?: string; className?: string; onDone: (name: string | null, entered: boolean) => void
}) {
  const [draft, setDraft] = useState(value)
  const over = useRef(false)
  const done = (name: string | null, entered: boolean) => {
    if (over.current) return
    over.current = true
    const v = name?.trim()
    onDone(v && v !== value ? v : null, entered)
  }
  return (
    <input
      autoFocus value={draft} aria-label={label} placeholder={placeholder} data-nodrag onFocus={(e) => e.target.select()} onChange={(e) => setDraft(e.target.value)} onBlur={() => done(draft, false)}
      onClick={(e) => e.stopPropagation()}
      onKeyDown={(e) => { e.stopPropagation(); if (e.key === 'Enter' && !e.nativeEvent.isComposing) done(draft, true); if (e.key === 'Escape') done(null, false) }}
      className={cx('min-w-0 bg-transparent', className)}
    />
  )
}
