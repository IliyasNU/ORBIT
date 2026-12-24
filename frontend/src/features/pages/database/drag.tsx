import { type PointerEvent as Press, type ReactNode, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { cx } from '@/lib/cx'
import { shiftOf } from './logic'

type Point = { x: number; y: number }
type Drag = {
  start?: () => void
  move: (p: Point) => void
  /** `done` is false when the drag was cancelled. */
  end: (done: boolean, p: Point) => void
  /** What scrolls by itself while the pointer is near its edge. */
  scroll?: () => [Element | null | undefined, 'x' | 'y'][]
}

const EDGE = 52
export const SETTLE = 170
let running = false
// Whether a touch may be kept from scrolling is decided when it starts, so this listener has to be there beforehand.
if (typeof window !== 'undefined') window.addEventListener('touchmove', (e) => { if (running) e.preventDefault() }, { passive: false })

/** Follows a pointer from the press: a mouse after a few pixels, a finger after a short hold, so that lists still scroll. */
export function drag(e: Press, d: Drag) {
  if (e.button !== 0 || !e.isPrimary || running) return
  const from = { x: e.clientX, y: e.clientY }
  const touch = e.pointerType !== 'mouse'
  let at: Point = from
  let on = false
  let frame = 0
  const roll = () => {
    let moved = false
    for (const [el, axis] of d.scroll?.() ?? []) {
      if (!el) continue
      const r = el.getBoundingClientRect()
      const [p, a, b] = axis === 'x' ? [at.x, r.left, r.right] : [at.y, r.top, r.bottom]
      const by = p < a + EDGE ? Math.max(-1, (p - a - EDGE) / EDGE) : p > b - EDGE ? Math.min(1, (p - b + EDGE) / EDGE) : 0
      if (!by) continue
      const was = axis === 'x' ? el.scrollLeft : el.scrollTop
      const step = Math.sign(by) * Math.ceil(by * by * 18)
      el.scrollBy({ [axis === 'x' ? 'left' : 'top']: step, behavior: 'instant' })
      moved ||= was !== (axis === 'x' ? el.scrollLeft : el.scrollTop)
    }
    if (moved) d.move(at)
    frame = requestAnimationFrame(roll)
  }
  const begin = () => {
    on = running = true
    document.body.style.cursor = 'grabbing'
    document.body.style.userSelect = 'none'
    getSelection()?.removeAllRanges()
    if (touch) navigator.vibrate?.(8)
    d.start?.()
    d.move(at)
    frame = requestAnimationFrame(roll)
  }
  const onMove = (m: PointerEvent) => {
    if (m.pointerId !== e.pointerId) return
    at = { x: m.clientX, y: m.clientY }
    if (on) d.move(at)
    else {
      const far = Math.hypot(at.x - from.x, at.y - from.y)
      if (touch ? far > 8 : far > 4) { if (touch) stop(false); else begin() }
    }
  }
  const onUp = (u: PointerEvent) => { if (u.pointerId === e.pointerId) stop(true) }
  const onCancel = () => stop(false)
  const onKey = (k: KeyboardEvent) => { if (on && k.key === 'Escape') { k.preventDefault(); k.stopImmediatePropagation(); stop(false) } }
  const onMenu = (m: Event) => { if (on) m.preventDefault() }
  const timer = touch ? setTimeout(begin, 240) : undefined
  const stop = (done: boolean) => {
    clearTimeout(timer)
    cancelAnimationFrame(frame)
    window.removeEventListener('pointermove', onMove)
    window.removeEventListener('pointerup', onUp)
    window.removeEventListener('pointercancel', onCancel)
    window.removeEventListener('keydown', onKey, true)
    window.removeEventListener('contextmenu', onMenu, true)
    if (!on) return
    on = running = false
    document.body.style.cursor = document.body.style.userSelect = ''
    // The click that comes with the release belongs to the drag.
    const swallow = (c: Event) => { c.preventDefault(); c.stopPropagation() }
    window.addEventListener('click', swallow, { capture: true, once: true })
    setTimeout(() => window.removeEventListener('click', swallow, true), 50)
    d.end(done, at)
  }
  window.addEventListener('pointermove', onMove)
  window.addEventListener('pointerup', onUp)
  window.addEventListener('pointercancel', onCancel)
  window.addEventListener('keydown', onKey, true)
  window.addEventListener('contextmenu', onMenu, true)
}

/** A short row or column of things that can be put into another order; the others step aside. */
export function Sortable<T extends { id: string }>({ items, onMove, children, axis = 'y', className, disabled }: {
  items: T[]; onMove: (from: number, gap: number) => void; axis?: 'x' | 'y'; className?: string; disabled?: boolean
  children: (item: T, grip: { onPointerDown: (e: Press) => void }, dragged: boolean) => ReactNode
}) {
  const box = useRef<HTMLDivElement>(null)
  const [state, setState] = useState<{ from: number; gap: number; size: number } | null>(null)
  const begin = (e: Press, from: number) => {
    if (disabled || items.length < 2) return
    const nodes = [...box.current!.children] as HTMLElement[]
    const el = nodes[from]!
    const start = nodes.map((n) => (axis === 'x' ? n.offsetLeft : n.offsetTop))
    const size = nodes.map((n) => (axis === 'x' ? n.offsetWidth : n.offsetHeight))
    const step = (start[from + 1] ?? start[from]! + size[from]!) - start[from]! || size[from]!
    let scroller: Element | null = el.parentElement
    while (scroller && (axis === 'x' ? scroller.scrollWidth <= scroller.clientWidth + 1 : scroller.scrollHeight <= scroller.clientHeight + 1)) scroller = scroller.parentElement
    const scrolled = () => (axis === 'x' ? (scroller?.scrollLeft ?? 0) : (scroller?.scrollTop ?? 0))
    const origin = (axis === 'x' ? e.clientX : e.clientY) - -scrolled()
    const put = (by: number) => { el.style.transform = axis === 'x' ? `translateX(${by}px)` : `translateY(${by}px)` }
    let gap = from
    drag(e, {
      scroll: () => [[scroller, axis]],
      start: () => setState({ from, gap, size: step }),
      move(p) {
        const by = (axis === 'x' ? p.x : p.y) + scrolled() - origin
        put(by)
        const [head, tail] = [start[from]! + by, start[from]! + size[from]! + by]
        const place = start.filter((s, i) => (i < from ? head >= s + size[i]! / 2 : i > from && tail > s + size[i]! / 2)).length
        const next = place > from ? place + 1 : place
        if (next !== gap) { gap = next; setState({ from, gap, size: step }) }
      },
      end(done) {
        if (!done) { gap = from; setState({ from, gap, size: step }) }
        el.style.transition = `transform ${SETTLE}ms var(--ease-out)`
        put(gap > from ? start[gap - 1]! + size[gap - 1]! - start[from]! - size[from]! : start[gap]! - start[from]!)
        setTimeout(() => {
          flushSync(() => { setState(null); if (gap !== from) onMove(from, gap) })
          el.style.transform = el.style.transition = ''
        }, SETTLE)
      },
    })
  }
  return (
    <div ref={box} className={className}>
      {items.map((item, i) => {
        const by = state && i !== state.from ? shiftOf(i, state.from, state.gap, state.size) : 0
        const dragged = state?.from === i
        return (
          <div
            key={item.id} className={cx('relative shrink-0', dragged && 'z-10')}
            style={state && !dragged ? { transform: axis === 'x' ? `translateX(${by}px)` : `translateY(${by}px)`, transition: `transform ${SETTLE}ms var(--ease-out)` } : undefined}
          >
            {children(item, { onPointerDown: (e) => begin(e, i) }, dragged)}
          </div>
        )
      })}
    </div>
  )
}
