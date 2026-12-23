import { useState } from 'react'
import { cx } from '@/lib/cx'

/** Task checkbox. On completion the satellite makes one lap, then the ring fills with sun. */
export function TaskCheck({
  done, dropped, doing, onChange, label, size = 18, disabled,
}: {
  done: boolean; dropped?: boolean; doing?: boolean; onChange?: (done: boolean) => void
  label: string; size?: number; disabled?: boolean
}) {
  const [celebrate, setCelebrate] = useState(false)
  return (
    <button
      type="button" role="checkbox" aria-checked={done} aria-label={label} disabled={disabled}
      onClick={(e) => {
        e.stopPropagation()
        setCelebrate(!done)
        onChange?.(!done)
      }}
      className={cx(
        'group/check relative grid shrink-0 place-items-center rounded-full outline-offset-1',
        'before:absolute before:-inset-2 touch:before:-inset-3',
      )}
      style={{ width: size, height: size }}
    >
      <svg width={size} height={size} viewBox="0 0 20 20" fill="none" aria-hidden className="overflow-visible">
        <circle
          cx="10" cy="10" r="8.1" strokeWidth="1.7"
          className={cx(
            'transition-[stroke]',
            done ? 'stroke-sun' : dropped ? 'stroke-ink-4' : 'stroke-(--hue,var(--ink-4)) group-hover/check:stroke-(--hue,var(--ink-3))',
          )}
        />
        {!done && !dropped && (
          <circle cx="10" cy="10" r="4.6" className="fill-(--hue,var(--ink-3)) opacity-0 transition-opacity group-hover/check:opacity-20" />
        )}
        {doing && !done && <path d="M10 5.2a4.8 4.8 0 0 1 0 9.6Z" className="fill-(--hue,var(--ink-3))" />}
        {done && (
          <>
            {celebrate && (
              <g className="check-orbit"><circle cx="10" cy="1.9" r="2.3" className="fill-sun" /></g>
            )}
            <circle cx="10" cy="10" r="8.9" className={cx('fill-sun', celebrate && 'check-fill')} />
            <path
              d="m6.3 10.3 2.5 2.4 4.9-5.2" stroke="#2b1c00" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"
              className={cx(celebrate && 'check-mark')}
            />
          </>
        )}
        {dropped && <path d="M6.5 10h7" className="stroke-ink-4" strokeWidth="1.7" strokeLinecap="round" />}
      </svg>
    </button>
  )
}
