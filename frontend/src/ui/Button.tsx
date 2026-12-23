import { CircleNotch, type Icon } from '@phosphor-icons/react'
import { type ComponentProps, forwardRef } from 'react'
import { cx } from '@/lib/cx'
import { Tooltip } from './Tooltip'

type Variant = 'primary' | 'secondary' | 'ghost' | 'danger'
type Size = 'sm' | 'md' | 'lg'

const base =
  'inline-flex shrink-0 select-none items-center justify-center whitespace-nowrap rounded-md font-medium transition-[background-color,color,opacity,transform,box-shadow] active:scale-[0.98] disabled:pointer-events-none disabled:opacity-45'
const variants: Record<Variant, string> = {
  primary: 'bg-ink text-inverse hover:opacity-88',
  secondary: 'text-ink shadow-[inset_0_0_0_1px_var(--line-strong)] hover:bg-hover',
  ghost: 'text-ink-2 hover:bg-hover hover:text-ink aria-expanded:bg-active aria-expanded:text-ink',
  danger: 'text-danger shadow-[inset_0_0_0_1px_var(--line-strong)] hover:bg-danger-soft',
}
const sizes: Record<Size, string> = {
  sm: 'h-7 gap-1.5 px-2.5 text-sm touch:h-9 touch:px-3',
  md: 'h-8 gap-1.5 px-3 text-base touch:h-10 touch:px-4',
  lg: 'h-10 gap-2 px-4.5 text-base touch:h-11',
}

export type ButtonProps = ComponentProps<'button'> & { variant?: Variant; size?: Size; icon?: Icon; busy?: boolean }

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { variant = 'secondary', size = 'md', icon: I, busy, className, children, disabled, type = 'button', ...rest }, ref,
) {
  return (
    <button ref={ref} type={type} disabled={disabled || busy} className={cx(base, variants[variant], sizes[size], className)} {...rest}>
      {busy ? <CircleNotch size={15} className="animate-spin" /> : I && <I size={16} className="-ml-0.5" />}
      {children}
    </button>
  )
})

export const IconButton = forwardRef<
  HTMLButtonElement,
  Omit<ComponentProps<'button'>, 'children'> & {
    icon: Icon; label: string; size?: 'sm' | 'md'; active?: boolean; shortcut?: string
    weight?: 'regular' | 'fill' | 'bold'; tooltipSide?: 'top' | 'bottom' | 'left' | 'right'
  }
>(function IconButton(
  { icon: I, label, size = 'md', active, shortcut, weight, tooltipSide, className, type = 'button', ...rest }, ref,
) {
  return (
    <Tooltip label={label} shortcut={shortcut} side={tooltipSide}>
      <button
        ref={ref} type={type} aria-label={label} aria-pressed={active}
        className={cx(
          'grid shrink-0 place-items-center rounded-md text-ink-3 transition-colors hover:bg-hover hover:text-ink active:bg-active disabled:pointer-events-none disabled:opacity-40 aria-expanded:bg-active aria-expanded:text-ink',
          size === 'sm' ? 'size-6 touch:size-9' : 'size-8 touch:size-10',
          active && 'bg-active text-ink',
          className,
        )}
        {...rest}
      >
        <I size={size === 'sm' ? 15 : 17} weight={weight ?? 'regular'} />
      </button>
    </Tooltip>
  )
})
