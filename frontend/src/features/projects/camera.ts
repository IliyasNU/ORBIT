import { type RefObject, useCallback, useEffect, useMemo, useRef } from 'react'

export type Camera = { x: number; y: number; k: number }
/** What has to stay reachable, in the coordinates of the drawing. */
export type Bounds = { left: number; top: number; right: number; bottom: number }

export const ZOOM = { min: 0.2, max: 1.8 }
const clamp = (v: number, a: number, b: number) => Math.min(b, Math.max(a, v))
const still = () => matchMedia('(prefers-reduced-motion: reduce)').matches

/**
 * Moves and scales a drawing inside a frame with the wheel, two fingers, dragging and buttons. Every frame goes straight to
 * `paint`, without rendering, so the size of the drawing does not matter.
 */
export function useCamera({ frame, bounds, paint, sideways }: { frame: RefObject<HTMLDivElement | null>; bounds: RefObject<Bounds>; paint: (c: Camera, moving: boolean) => void; sideways: boolean }) {
  const cam = useRef<Camera>({ x: 0, y: 0, k: 1 })
  const flight = useRef(0)
  const draw = useRef(paint)
  draw.current = paint

  const set = useCallback((c: Camera, moving = true) => {
    const el = frame.current
    if (!el) return
    const b = bounds.current
    const k = clamp(c.k, ZOOM.min, ZOOM.max)
    const keep = (v: number, a: number, z: number, room: number) => clamp(v, Math.min(room / 2, 140) - z * k, room - Math.min(room / 2, 140) - a * k)
    cam.current = { k, x: keep(c.x, b.left, b.right, el.clientWidth), y: keep(c.y, b.top, b.bottom, el.clientHeight) }
    draw.current(cam.current, moving)
  }, [frame, bounds])
  const stop = useCallback(() => cancelAnimationFrame(flight.current), [])

  const fly = useCallback((to: Camera, time = 360) => {
    stop()
    const el = frame.current
    if (!el || still() || time === 0) { set(to, false); return }
    const from = { ...cam.current }
    const [w, h] = [el.clientWidth / 2, el.clientHeight / 2]
    // The point in the middle of the frame travels evenly, whatever happens to the scale on the way.
    const mid = (c: Camera) => [(w - c.x) / c.k, (h - c.y) / c.k] as const
    const [a, b] = [mid(from), mid(to)]
    const began = performance.now()
    const step = (now: number) => {
      const p = clamp((now - began) / time, 0, 1)
      const e = 1 - (1 - p) ** 3
      const k = from.k * (to.k / from.k) ** e
      set({ k, x: w - (a[0] + (b[0] - a[0]) * e) * k, y: h - (a[1] + (b[1] - a[1]) * e) * k }, p < 1)
      if (p < 1) flight.current = requestAnimationFrame(step)
    }
    flight.current = requestAnimationFrame(step)
  }, [frame, set, stop])

  /** Scales around a point of the frame, by default its middle. */
  const zoom = useCallback((factor: number, at?: { x: number; y: number }, smooth = false) => {
    const el = frame.current
    if (!el) return
    const { x, y, k } = cam.current
    const p = at ?? { x: el.clientWidth / 2, y: el.clientHeight / 2 }
    const next = clamp(k * factor, ZOOM.min, ZOOM.max)
    const to = { k: next, x: p.x - ((p.x - x) / k) * next, y: p.y - ((p.y - y) / k) * next }
    if (smooth) fly(to, 200)
    else { stop(); set(to) }
  }, [frame, fly, set, stop])
  const pan = useCallback((dx: number, dy: number, smooth = false) => {
    const { x, y, k } = cam.current
    if (smooth) fly({ x: x + dx, y: y + dy, k }, 180)
    else { stop(); set({ x: x + dx, y: y + dy, k }) }
  }, [fly, set, stop])

  useEffect(() => {
    const el = frame.current
    if (!el) return
    const fingers = new Map<number, { x: number; y: number }>()
    let moved = false
    let speed = { x: 0, y: 0, at: 0 }
    let coast = 0
    const spot = (e: { clientX: number; clientY: number }) => { const r = el.getBoundingClientRect(); return { x: e.clientX - r.left, y: e.clientY - r.top } }

    const wheel = (e: WheelEvent) => {
      if ((e.target as HTMLElement).closest('[data-still]')) return
      e.preventDefault()
      const unit = e.deltaMode === 1 ? 18 : 1
      if (e.ctrlKey || e.metaKey) { zoom(Math.exp(-clamp(e.deltaY * unit, -60, 60) * 0.009), spot(e)); return }
      const b = bounds.current
      // With a plain mouse wheel the map moves the way it is read, unless it is taller than the frame.
      const flat = sideways && !e.deltaX && !e.shiftKey && (b.bottom - b.top) * cam.current.k <= el.clientHeight + 40
      if (flat) pan(-e.deltaY * unit, 0)
      else pan(-e.deltaX * unit, -e.deltaY * unit)
    }
    const down = (e: PointerEvent) => {
      if ((e.pointerType === 'mouse' && e.button !== 0 && e.button !== 1) || (e.target as HTMLElement).closest('[data-still]')) return
      stop()
      cancelAnimationFrame(coast)
      if (e.isPrimary) fingers.clear()
      fingers.set(e.pointerId, { x: e.clientX, y: e.clientY })
      if (fingers.size === 1) moved = false
      speed = { x: 0, y: 0, at: e.timeStamp }
    }
    const move = (e: PointerEvent) => {
      const was = fingers.get(e.pointerId)
      if (!was) return
      const now = { x: e.clientX, y: e.clientY }
      if (fingers.size === 1) {
        const [dx, dy] = [now.x - was.x, now.y - was.y]
        if (!moved) {
          if (Math.hypot(dx, dy) < 5) return
          moved = true
          el.setPointerCapture(e.pointerId)
          el.dataset.grab = ''
        }
        const dt = Math.max(1, e.timeStamp - speed.at)
        speed = { x: speed.x * 0.6 + (dx / dt) * 0.4, y: speed.y * 0.6 + (dy / dt) * 0.4, at: e.timeStamp }
        pan(dx, dy)
      } else if (fingers.size === 2) {
        moved = true
        const other = [...fingers.entries()].find(([id]) => id !== e.pointerId)![1]
        const [d0, d1] = [Math.hypot(was.x - other.x, was.y - other.y), Math.hypot(now.x - other.x, now.y - other.y)]
        pan((now.x - was.x) / 2, (now.y - was.y) / 2)
        zoom(d1 / Math.max(1, d0), spot({ clientX: (now.x + other.x) / 2, clientY: (now.y + other.y) / 2 }))
      }
      fingers.set(e.pointerId, now)
    }
    const up = (e: PointerEvent) => {
      if (!fingers.delete(e.pointerId)) return
      if (fingers.size) return
      delete el.dataset.grab
      if (!moved) return
      draw.current(cam.current, false)
      // The click after a drag belongs to the drag.
      const swallow = (ev: MouseEvent) => { ev.stopPropagation(); ev.preventDefault() }
      window.addEventListener('click', swallow, { capture: true, once: true })
      setTimeout(() => window.removeEventListener('click', swallow, { capture: true }), 40)
      if (e.pointerType === 'mouse' || still() || e.timeStamp - speed.at > 60 || Math.hypot(speed.x, speed.y) < 0.25) return
      let last = performance.now()
      const roll = (now: number) => {
        const dt = now - last
        last = now
        const fade = 0.994 ** dt
        speed = { ...speed, x: speed.x * fade, y: speed.y * fade }
        pan(speed.x * dt, speed.y * dt)
        if (Math.hypot(speed.x, speed.y) > 0.03) coast = requestAnimationFrame(roll)
        else draw.current(cam.current, false)
      }
      coast = requestAnimationFrame(roll)
    }
    el.addEventListener('wheel', wheel, { passive: false })
    el.addEventListener('pointerdown', down)
    el.addEventListener('pointermove', move)
    el.addEventListener('pointerup', up)
    el.addEventListener('pointercancel', up)
    return () => {
      stop()
      cancelAnimationFrame(coast)
      el.removeEventListener('wheel', wheel)
      el.removeEventListener('pointerdown', down)
      el.removeEventListener('pointermove', move)
      el.removeEventListener('pointerup', up)
      el.removeEventListener('pointercancel', up)
    }
  }, [frame, bounds, pan, zoom, stop, sideways])

  return useMemo(() => ({ cam, set, fly, zoom, pan }), [set, fly, zoom, pan])
}
