import { Plus } from '@phosphor-icons/react'
import { memo, useRef } from 'react'
import { cx } from '@/lib/cx'
import type { Direction } from './layout'
import type { State } from './model'

/**
 * A step on the map. The ring is the same as the task checkbox: filled once it is done, half filled while it is being worked
 * on. Only a step that can be taken now carries the satellite, so the eye finds it first; `bare` leaves it out where that
 * says nothing new.
 */
export function Mark({ state, size = 30, bare, className }: { state: State; size?: number; bare?: boolean; className?: string }) {
  const first = useRef(state)
  const live = state === 'done' && first.current !== 'done'
  const open = state === 'ready' || state === 'doing'
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" aria-hidden className={cx('overflow-visible', className)}>
      <circle cx="10" cy="10" r={open ? 8.2 : 7} strokeWidth={open ? 1.7 : 1.2} className={cx('fill-canvas transition-[r,stroke]', open || state === 'done' ? 'stroke-hue' : 'stroke-ink-4')} />
      {state === 'doing' && <path d="M10 5.4a4.6 4.6 0 0 1 0 9.2Z" className="fill-hue" />}
      {open && !bare && <circle cx="15.8" cy="4.2" r="2.75" strokeWidth="1.6" className="fill-sun stroke-canvas" />}
      {state === 'dropped' && <path d="M7.2 10h5.6" strokeWidth="1.3" strokeLinecap="round" className="stroke-ink-4" />}
      {state === 'done' && (
        <>
          {live && <g className="check-orbit"><circle cx="10" cy="2.4" r="2" className="fill-sun" /></g>}
          <circle cx="10" cy="10" r="7.6" className={cx('fill-hue', live && 'check-fill')} />
          <path d="m6.9 10.2 2.1 2 4.1-4.4" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" className={cx('stroke-canvas', live && 'check-mark')} />
        </>
      )}
    </svg>
  )
}

export const MapNodeView = memo(function MapNodeView({
  id, title, label, state, meta, x, y, room, direction, dim, on, tab, hint,
}: { id: string; title: string; label: string; state: State; meta: string; x: number; y: number; room: number; direction: Direction; dim: boolean; on: boolean; tab: boolean; hint: string }) {
  const down = direction === 'down'
  const open = state === 'ready' || state === 'doing'
  return (
    <div
      data-node={id} data-state={state} data-on={on || undefined} role="button" tabIndex={tab ? 0 : -1} aria-label={label} aria-pressed={on} style={{ transform: `translate(${x}px,${y}px)` }}
      className={cx('group/node absolute left-0 top-0 size-0 outline-none transition-[transform,opacity] duration-240 ease-out', dim && 'opacity-25')}
    >
      <span className="absolute -left-5.5 -top-5.5 size-11 rounded-full" />
      <span className="pointer-events-none absolute -left-5 -top-5 size-10 rounded-full opacity-0 shadow-[inset_0_0_0_1.5px_var(--ink)] transition-opacity group-focus-visible/node:opacity-100 group-data-on/node:opacity-100 group-data-target/node:opacity-100 group-data-target/node:shadow-[inset_0_0_0_2px_var(--sun)] group-data-far/map:scale-150" />
      <Mark state={state} className="pointer-events-none absolute -left-3.75 -top-3.75 transition-transform duration-200 group-hover/node:scale-108 group-data-far/map:scale-160" />
      <div
        style={down ? { width: room } : undefined}
        className={cx('absolute text-sm leading-[17px] transition-opacity duration-150 group-data-far/map:opacity-0', down ? 'left-6.5 top-0 -translate-y-1/2 pr-2' : '-left-18 top-5.5 w-36 px-0.5 text-center')}
      >
        <span className={cx('line-clamp-3 break-words text-balance hyphens-auto', open ? 'font-medium text-ink' : state === 'done' ? 'text-ink-2' : 'text-ink-3', state === 'dropped' && 'line-through')}>{title}</span>
        {open && meta && <span className="mt-0.5 block truncate text-xs text-ink-3 tabular-nums">{meta}</span>}
      </div>
      <span
        data-handle title={hint}
        className={cx(
          'absolute grid size-5 cursor-crosshair place-items-center rounded-full bg-raised text-ink-2 opacity-0 shadow-lift transition-[opacity,transform] before:absolute before:-inset-2 hover:scale-115 hover:text-ink group-hover/node:opacity-100 group-focus-visible/node:opacity-100 group-data-on/node:opacity-100 group-data-far/map:hidden group-data-linking/map:hidden touch:hidden',
          down ? '-left-2.5 top-5' : 'left-5 -top-2.5',
        )}
      >
        <Plus size={11} weight="bold" />
      </span>
    </div>
  )
})
