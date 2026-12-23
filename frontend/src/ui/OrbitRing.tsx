import type { CSSProperties } from 'react'
import { cx } from '@/lib/cx'

/** Progress as a satellite travelling around a ring. `value` is 0–1; null means "nothing to measure yet". */
export function OrbitRing({
  value, size = 18, stroke = 2, className, title,
}: { value: number | null; size?: number; stroke?: number; className?: string; title?: string }) {
  const v = Math.min(1, Math.max(0, value ?? 0))
  const r = size / 2 - stroke / 2 - 1
  const length = 2 * Math.PI * r
  const dot = stroke * 1.15
  const angle = v * 2 * Math.PI - Math.PI / 2
  const style: CSSProperties = { transition: 'stroke-dashoffset 420ms cubic-bezier(.2,.8,.2,1)' }
  return (
    <svg
      width={size} height={size} viewBox={`0 0 ${size} ${size}`} className={cx('shrink-0', className)}
      role={title ? 'img' : undefined} aria-label={title} aria-hidden={title ? undefined : true}
    >
      <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="var(--line-strong)" strokeWidth={stroke} />
      {v > 0 && (
        <circle
          cx={size / 2} cy={size / 2} r={r} fill="none" stroke="var(--hue, var(--ink))" strokeWidth={stroke}
          strokeDasharray={length} strokeDashoffset={length * (1 - v)} strokeLinecap="round"
          transform={`rotate(-90 ${size / 2} ${size / 2})`} style={style}
        />
      )}
      {value !== null && v < 1 && size >= 16 && (
        <circle
          cx={size / 2 + r * Math.cos(angle)} cy={size / 2 + r * Math.sin(angle)} r={dot}
          fill="var(--hue, var(--ink))" stroke="var(--canvas)" strokeWidth={1}
        />
      )}
    </svg>
  )
}

export function Logo({ size = 20, className }: { size?: number; className?: string }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" className={className} aria-hidden>
      <circle cx="12" cy="12" r="7.75" stroke="currentColor" strokeWidth="2" />
      <circle cx="17.6" cy="6.4" r="4.6" fill="var(--logo-gap, var(--sunken))" />
      <circle cx="17.6" cy="6.4" r="2.9" fill="var(--sun)" />
    </svg>
  )
}
