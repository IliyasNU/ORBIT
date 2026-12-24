import type { CSSProperties, PointerEvent as ReactPointerEvent } from 'react'

export type Spot = { x: number; y: number }
const HOLD = 230

/**
 * One drag from pressing to letting go. With a mouse it begins after a few pixels, with a finger after a short hold, so that
 * scrolling still works. Escape gives up. The click that ends a drag never reaches the element.
 */
export function drag(e: ReactPointerEvent, on: { start?: () => void; move: (at: Spot, from: Spot) => void; end: (commit: boolean) => void }) {
  if (e.button !== 0) return
  const touch = e.pointerType !== 'mouse'
  const from = { x: e.clientX, y: e.clientY }
  let at = from
  let active = false
  let frame = 0
  // Moves arrive more often than the screen changes; one answer per frame is enough.
  const begin = () => { active = true; document.body.style.userSelect = 'none'; if (touch) { navigator.vibrate?.(8); window.addEventListener('touchend', (ev) => ev.preventDefault(), { once: true, passive: false }) } on.start?.(); on.move(at, from) }
  const hold = touch ? setTimeout(begin, HOLD) : undefined
  const move = (ev: PointerEvent) => {
    if (ev.pointerId !== e.pointerId) return
    at = { x: ev.clientX, y: ev.clientY }
    if (active) { cancelAnimationFrame(frame); frame = requestAnimationFrame(() => { if (active) on.move(at, from) }); return }
    const far = Math.hypot(at.x - from.x, at.y - from.y)
    if (touch ? far > 8 : far > 4) { if (touch) finish(false); else begin() }
  }
  const finish = (commit: boolean) => {
    clearTimeout(hold)
    cancelAnimationFrame(frame)
    window.removeEventListener('pointermove', move)
    window.removeEventListener('pointerup', up)
    window.removeEventListener('pointercancel', cancel)
    window.removeEventListener('keydown', escape, true)
    window.removeEventListener('touchmove', block)
    document.body.style.userSelect = ''
    if (!active) return
    if (commit) on.move(at, from)
    active = false
    const swallow = (ev: MouseEvent) => { ev.stopPropagation(); ev.preventDefault() }
    window.addEventListener('click', swallow, { capture: true, once: true })
    setTimeout(() => window.removeEventListener('click', swallow, { capture: true }), 60)
    on.end(commit)
  }
  const up = (ev: PointerEvent) => { if (ev.pointerId === e.pointerId) finish(true) }
  const cancel = (ev: PointerEvent) => { if (ev.pointerId === e.pointerId) finish(false) }
  const escape = (ev: KeyboardEvent) => { if (ev.key === 'Escape' && active) { ev.stopPropagation(); ev.preventDefault(); finish(false) } }
  const block = (ev: TouchEvent) => { if (active) ev.preventDefault() }
  window.addEventListener('pointermove', move)
  window.addEventListener('pointerup', up)
  window.addEventListener('pointercancel', cancel)
  window.addEventListener('keydown', escape, true)
  window.addEventListener('touchmove', block, { passive: false })
}

/** Where an element lies inside its scrolling plane, for an editor that many cells share. */
export function spotIn(el: HTMLElement, plane: HTMLElement): CSSProperties {
  const [a, b] = [el.getBoundingClientRect(), plane.getBoundingClientRect()]
  return { left: a.left - b.left, top: a.top - b.top, width: a.width, height: a.height }
}
/** The focus goes back to where the editor was opened, unless something else has been chosen meanwhile. */
export const giveBack = (el: HTMLElement | null) => requestAnimationFrame(() => { if (!document.activeElement || document.activeElement === document.body) el?.focus({ preventScroll: true }) })
