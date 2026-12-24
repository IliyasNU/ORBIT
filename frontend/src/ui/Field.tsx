import { CaretDown, Check } from '@phosphor-icons/react'
import { Select as S, Switch as Sw } from 'radix-ui'
import { type ComponentProps, forwardRef, type ReactNode, useEffect, useId, useImperativeHandle, useLayoutEffect, useRef, useState } from 'react'
import { cx } from '@/lib/cx'
import { itemClass, surface } from './Menu'

/** Fields fill their column unless the caller gives them a width of their own. */
const wide = (className?: string) => (/(^|\s)(w-|flex-1|field-sizing)/.test(className ?? '') ? '' : 'w-full')
const box =
  'rounded-md bg-transparent text-base text-ink shadow-[inset_0_0_0_1px_var(--line-strong)] transition-shadow hover:shadow-[inset_0_0_0_1px_var(--ink-4)] focus:shadow-[inset_0_0_0_1.5px_var(--ink)] disabled:opacity-50 aria-invalid:shadow-[inset_0_0_0_1.5px_var(--danger)]'

export const Input = forwardRef<HTMLInputElement, ComponentProps<'input'> & { suffix?: ReactNode }>(function Input(
  { className, suffix, ...rest }, ref,
) {
  const field = <input ref={ref} className={cx(box, wide(className), 'h-8 px-2.5 touch:h-10', suffix != null && 'pr-9', className)} {...rest} />
  if (suffix == null) return field
  return (
    <span className="relative block">
      {field}
      <span className="pointer-events-none absolute inset-y-0 right-2.5 flex items-center text-sm text-ink-3">{suffix}</span>
    </span>
  )
})

/** Grows with its content; never shows an inner scrollbar unless `maxRows` is reached. */
export const TextArea = forwardRef<HTMLTextAreaElement, ComponentProps<'textarea'> & { plain?: boolean; maxRows?: number }>(
  function TextArea({ className, plain, maxRows = 24, value, rows = 1, ...rest }, ref) {
    const inner = useRef<HTMLTextAreaElement>(null)
    useImperativeHandle(ref, () => inner.current as HTMLTextAreaElement)
    // biome-ignore lint: height depends on the rendered value
    useLayoutEffect(() => {
      const el = inner.current
      if (!el) return
      el.style.height = 'auto'
      el.style.height = `${Math.min(el.scrollHeight, maxRows * 20 + 16)}px`
    }, [value, maxRows])
    return (
      <textarea
        ref={inner} rows={rows} value={value}
        className={cx('block resize-none', wide(className), plain ? 'bg-transparent' : `${box} px-2.5 py-1.5`, className)} {...rest}
      />
    )
  },
)

export function Field({
  label, hint, error, children, inline, className,
}: { label?: ReactNode; hint?: ReactNode; error?: ReactNode; children: ReactNode; inline?: boolean; className?: string }) {
  const id = useId()
  return (
    <div className={cx(inline ? 'flex min-h-10 items-center justify-between gap-6' : 'flex flex-col gap-1.5', className)} id={id}>
      {label && (
        <div className="min-w-0">
          <div className={cx(inline ? 'text-base text-ink' : 'text-sm font-medium text-ink-2')}>{label}</div>
          {inline && hint && <div className="mt-0.5 text-sm text-ink-3">{hint}</div>}
        </div>
      )}
      {inline ? <div className="shrink-0">{children}</div> : children}
      {!inline && hint && !error && <div className="text-sm text-ink-3">{hint}</div>}
      {error && <div role="alert" className="text-sm text-danger">{error}</div>}
    </div>
  )
}

export function Switch({ checked, onChange, label, disabled }: { checked: boolean; onChange: (v: boolean) => void; label: string; disabled?: boolean }) {
  return (
    <Sw.Root
      checked={checked} onCheckedChange={onChange} aria-label={label} disabled={disabled}
      className="relative h-5 w-8.5 shrink-0 rounded-full bg-line-strong transition-colors data-[state=checked]:bg-ink disabled:opacity-40 touch:h-6.5 touch:w-11"
    >
      <Sw.Thumb className="block size-4 translate-x-0.5 rounded-full bg-white shadow-sm transition-transform duration-150 data-[state=checked]:translate-x-4 dark:data-[state=checked]:bg-inverse touch:size-5.5 touch:data-[state=checked]:translate-x-5" />
    </Sw.Root>
  )
}

export type Option<T extends string> = { value: T; label: ReactNode; text?: string; hue?: string; hint?: ReactNode }

export function Select<T extends string>({
  value, onChange, options, placeholder, label, className, quiet, disabled,
}: {
  value: T | undefined; onChange: (v: T) => void; options: Option<T>[]; placeholder?: string; label: string; className?: string
  quiet?: boolean; disabled?: boolean
}) {
  const current = options.find((o) => o.value === value)
  return (
    <S.Root value={value} onValueChange={(v) => onChange(v as T)} disabled={disabled}>
      <S.Trigger
        aria-label={label}
        className={cx(
          'inline-flex h-8 min-w-0 select-none items-center gap-2 rounded-md px-2.5 text-base outline-offset-1 touch:h-10',
          quiet ? 'hover:bg-hover' : 'shadow-[inset_0_0_0_1px_var(--line-strong)] hover:bg-hover', className,
        )}
      >
        {current?.hue && <span data-hue={current.hue} className="size-2.5 shrink-0 rounded-full bg-hue" />}
        <span className={cx('min-w-0 flex-1 truncate text-left', !current && 'text-ink-4')}>{current ? current.label : placeholder}</span>
        <CaretDown size={12} className="shrink-0 text-ink-4" />
      </S.Trigger>
      <S.Portal>
        <S.Content position="popper" sideOffset={4} collisionPadding={8} className={cx(surface, 'min-w-(--radix-select-trigger-width)')}>
          <S.Viewport>
            {options.map((o) => (
              <S.Item key={o.value} value={o.value} textValue={o.text ?? (typeof o.label === 'string' ? o.label : undefined)} className={itemClass}>
                {o.hue && <span data-hue={o.hue} className="size-2.5 shrink-0 rounded-full bg-hue" />}
                <span className="min-w-0 flex-1">
                  <S.ItemText>{o.label}</S.ItemText>
                  {o.hint && <span className="block text-sm text-ink-3">{o.hint}</span>}
                </span>
                <S.ItemIndicator><Check size={14} weight="bold" /></S.ItemIndicator>
              </S.Item>
            ))}
          </S.Viewport>
        </S.Content>
      </S.Portal>
    </S.Root>
  )
}

/** Text that turns into an input on click. Enter and blur save, Escape restores. */
export function InlineEdit({
  value, onSave, className, placeholder, label, multiline, autoFocus,
}: {
  value: string; onSave: (v: string) => void; className?: string; placeholder?: string; label: string; multiline?: boolean; autoFocus?: boolean
}) {
  const [draft, setDraft] = useState(value)
  const editing = useRef(false)
  useEffect(() => { if (!editing.current) setDraft(value) }, [value])
  const commit = () => {
    editing.current = false
    const next = draft.trim()
    if (next && next !== value) onSave(next)
    else setDraft(value)
  }
  return (
    <TextArea
      plain autoFocus={autoFocus} aria-label={label} value={draft} placeholder={placeholder}
      onFocus={() => { editing.current = true }}
      onChange={(e) => setDraft(multiline ? e.target.value : e.target.value.replace(/\n/g, ' '))}
      onBlur={commit}
      onKeyDown={(e) => {
        if (e.key === 'Enter' && (!multiline || e.metaKey || e.ctrlKey)) { e.preventDefault(); e.currentTarget.blur() }
        if (e.key === 'Escape') { e.stopPropagation(); setDraft(value); editing.current = false; requestAnimationFrame(() => (e.target as HTMLElement).blur()) }
      }}
      className={className}
    />
  )
}
