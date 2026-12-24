import type { Icon } from '@phosphor-icons/react'
import * as motion from 'motion/react-m'
import { type ReactNode, useId } from 'react'
import { cx } from '@/lib/cx'
import { spring } from '@/lib/motion'

/** Switches between a few equal views. The marker slides, the content does not move. */
export function Segmented<T extends string>({
  value, onChange, options, label, size = 'md', className,
}: {
  value: T; onChange: (v: T) => void; options: { value: T; label: ReactNode; icon?: Icon }[]; label: string; size?: 'sm' | 'md'; className?: string
}) {
  const id = useId()
  return (
    <div role="radiogroup" aria-label={label} className={cx('inline-flex shrink-0 rounded-lg bg-hover p-0.5', className)}>
      {options.map((o) => {
        const on = o.value === value
        return (
          <button
            key={o.value} type="button" role="radio" aria-checked={on} onClick={() => onChange(o.value)}
            className={cx(
              'relative flex items-center justify-center gap-1.5 whitespace-nowrap rounded-md px-2.5 transition-colors',
              size === 'sm' ? 'h-6 text-sm touch:h-8.5' : 'h-7 text-sm touch:h-9', on ? 'text-ink' : 'text-ink-2 hover:text-ink',
            )}
          >
            {on && <motion.span layoutId={id} transition={spring} className="absolute inset-0 rounded-md bg-canvas shadow-lift dark:bg-active dark:shadow-none" />}
            {o.icon && <o.icon size={15} className="relative" />}
            <span className="relative">{o.label}</span>
          </button>
        )
      })}
    </div>
  )
}
