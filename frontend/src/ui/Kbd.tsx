import { cx } from '@/lib/cx'

export const isMac = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform)

/** `mod+k` → ⌘K on Apple devices, Ctrl K elsewhere. Where there is no keyboard it is not shown, unless keys are the subject. */
export function Kbd({ keys, inverse, always, className }: { keys: string; inverse?: boolean; always?: boolean; className?: string }) {
  const parts = keys.split('+').map((k) => {
    if (k === 'mod') return isMac ? '⌘' : 'Ctrl'
    if (k === 'shift') return '⇧'
    if (k === 'enter') return '↵'
    if (k === 'space') return '␣'
    if (k === 'del') return '⌫'
    return k.length === 1 ? k.toUpperCase() : k
  })
  return (
    <span className={cx('inline-flex gap-0.5 font-sans text-xs', !always && 'touch:hidden', inverse ? 'text-inverse/60' : 'text-ink-3', className)} aria-hidden>
      {parts.map((p) => <kbd key={p} className="font-sans">{p}</kbd>)}
    </span>
  )
}
