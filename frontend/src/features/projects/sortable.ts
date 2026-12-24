import { useCallback, useEffect, useLayoutEffect, useRef } from 'react'

/**
 * Sorting by hand, shared by the board, the lists and the columns.
 *
 * Markup: every sequence is a `data-flow`. Inside it `data-item` can be picked up, `data-end` closes a list and accepts
 * drops, `data-head` only makes room. `data-in` names the list an element belongs to, so one flow can hold several groups.
 * `data-of` ties an element to an outer flow by name when another one lies in between. `data-lift="fit"` makes the copy in
 * the hand only as wide as its content, `"pad"` gives a copy without a surface of its own some room around it. The root carries `data-sorting` meanwhile, for things that should step aside.
 * While something is held, elements move with transforms alone and React does not render at all.
 */
export type Drop = { id: string; list: string; index: number }
type Options = {
  /** Changes together with the rows on screen: the moment to let go of the dropped element and to glide the others. */
  version: unknown
  onDrop: (drop: Drop) => void
  flow?: string
  axis?: 'x' | 'y'
  /** Stay on the axis: calmer for single lists. */
  lock?: boolean
  /** Neighbours stand still and a line shows the place. For large blocks that would otherwise jump around. */
  line?: boolean
  glide?: boolean
}
type Mover = { el: HTMLElement; id?: string; list: string; gate: boolean; at: number; size: number; shift: number }
type Flow = { el: HTMLElement; movers: Mover[] }
type Place = { el: HTMLElement; flow: HTMLElement; x: number; y: number; w: number; h: number }

const EASE = 'cubic-bezier(.2,.8,.2,1)'
const HOLD = 230
const still = () => matchMedia('(prefers-reduced-motion: reduce)').matches

/** A copy that floats above everything; the original keeps its place in the document. */
function lift(el: HTMLElement, held: boolean) {
  const box = el.getBoundingClientRect()
  const layer = document.createElement('div')
  layer.dataset.hue = el.closest<HTMLElement>('[data-hue]')?.dataset.hue ?? 'slate'
  layer.className = 'pointer-events-none fixed left-0 top-0 z-100'
  Object.assign(layer.style, { width: `${box.width}px`, height: `${box.height}px`, transform: `translate3d(${box.left}px,${box.top}px,0)` })
  const copy = el.cloneNode(true) as HTMLElement
  const { lift: how } = el.dataset
  for (const x of [copy, ...copy.querySelectorAll<HTMLElement>('*')]) for (const a of ['id', 'data-item', 'data-in', 'data-row', 'tabindex']) x.removeAttribute(a)
  Object.assign(copy.style, { margin: '0', width: how === 'fit' ? 'max-content' : '100%', transform: 'none', visibility: 'visible' })
  copy.setAttribute('aria-hidden', 'true')
  if (held) copy.classList.add('rounded-lg', 'bg-raised', 'shadow-pop')
  if (held && how === 'pad') Object.assign(copy.style, { boxSizing: 'content-box', maxWidth: 'none', padding: '0 10px 4px', marginLeft: '-10px' })
  const inner = [...copy.querySelectorAll('*')]
  layer.append(copy)
  document.body.append(layer)
  // A clone starts at its top; a scrolled column has to look the way it did.
  el.querySelectorAll('*').forEach((x, i) => { if (x.scrollTop) inner[i]!.scrollTop = x.scrollTop })
  return { layer, box }
}

function scrollerOf(el: HTMLElement | null, axis: 'x' | 'y'): HTMLElement | null {
  for (let x = el; x && x !== document.body; x = x.parentElement) {
    const style = getComputedStyle(x)
    if (/auto|scroll/.test(axis === 'y' ? style.overflowY : style.overflowX) && (axis === 'y' ? x.scrollHeight > x.clientHeight + 1 : x.scrollWidth > x.clientWidth + 1)) return x
  }
  return null
}

export function useSortable({ version, onDrop, flow: name = 'rows', axis = 'y', lock, line, glide = true }: Options) {
  const root = useRef<HTMLDivElement>(null)
  const live = useRef<{ dropped: boolean; clear: () => void; again: () => void } | null>(null)
  const seen = useRef(new Map<string, Place>())
  const wanted = useRef<string | null>(null)
  const drop = useRef(onDrop)
  drop.current = onDrop

  const flows = useCallback((): HTMLElement[] => {
    const host = root.current
    if (!host) return []
    const own = `[data-flow="${name}"]`
    return host.matches(own) ? [host] : [...host.querySelectorAll<HTMLElement>(own)]
  }, [name])
  const inside = useCallback((flow: HTMLElement) => [...flow.querySelectorAll<HTMLElement>('[data-item],[data-head],[data-end]')].filter((el) =>
    el.dataset.of ? el.dataset.of === name && el.closest(`[data-flow="${name}"]`) === flow : el.closest('[data-flow]') === flow || el.parentElement?.closest('[data-flow]') === flow), [name])

  const start = useCallback((e: React.PointerEvent, id: string) => {
    const host = root.current
    if (e.button !== 0 || live.current || !host) return
    if ((e.target as HTMLElement).closest('input,textarea,[contenteditable=true],[data-nodrag]')) return
    const touch = e.pointerType !== 'mouse'
    const from = { x: e.clientX, y: e.clientY }
    let at = from
    let frame = 0
    let active = false
    let held: ReturnType<typeof lift> | null = null
    let all: Flow[] = []
    let home: Flow | null = null
    let index = -1
    let source: HTMLElement | null = null
    let extent = 0
    let cross = 0
    let target: { flow: Flow; i: number } | null = null
    let since = 0
    const slot = document.createElement('div')
    const along = (r: DOMRect) => (axis === 'y' ? { at: r.top, size: r.height } : { at: r.left, size: r.width })

    const measure = () => {
      for (const f of all) for (const m of f.movers) { m.el.style.transition = 'none'; m.el.style.transform = '' }
      all = flows().map((el) => {
        const zero = along(el.getBoundingClientRect()).at
        return { el, movers: inside(el).map((m) => { const r = along(m.getBoundingClientRect()); return { el: m, id: m.dataset.item, list: m.dataset.in ?? '', gate: m.dataset.head === undefined, at: r.at - zero, size: r.size, shift: 0 } }) }
      })
      home = all.find((f) => f.movers.some((m) => m.id === id)) ?? null
      index = home?.movers.findIndex((m) => m.id === id) ?? -1
      if (!home || index < 0) return false
      const me = home.movers[index]!
      source = me.el
      source.style.visibility = line ? '' : 'hidden'
      if (line) source.style.opacity = '0.4'
      extent = (home.movers[index + 1]?.at ?? me.at + me.size) - me.at
      void host.offsetWidth
      if (!line) for (const f of all) for (const m of f.movers) m.el.style.transition = still() ? '' : `transform 180ms ${EASE}`
      target = null
      return true
    }
    /** Where an element stands once the held one has left. */
    const rest = (f: Flow, i: number) => f.movers[i]!.at - (!line && f === home && i > index ? extent : 0)

    const aim = () => {
      if (!held || !home) return
      const x = lock && axis === 'y' ? held.box.left : held.box.left + at.x - from.x
      const y = lock && axis === 'x' ? held.box.top : held.box.top + at.y - from.y
      held.layer.style.transform = `translate3d(${x}px,${y}px,0)`
      const centre = axis === 'y' ? x + held.box.width / 2 : y + held.box.height / 2
      // With a finger at the edge the column in view is meant, not the one that peeks in behind it.
      const mid = touch && axis === 'y' ? Math.min(window.innerWidth - 60, Math.max(60, centre)) : centre
      let best: Flow = home
      let gap = Number.POSITIVE_INFINITY
      let zero = 0
      for (const f of all) {
        const r = f.el.getBoundingClientRect()
        const [a, b] = axis === 'y' ? [r.left, r.right] : [r.top, r.bottom]
        const d = mid < a ? a - mid : mid > b ? mid - b : 0
        if (d < gap) { gap = d; best = f; zero = along(r).at }
      }
      const lead = (axis === 'y' ? (line ? at.y : y) : x) - zero
      let i = -1
      let off = Number.POSITIVE_INFINITY
      best.movers.forEach((m, k) => {
        if (!m.gate || (best === home && k === index)) return
        const d = Math.abs(lead - rest(best, k))
        if (d < off) { off = d; i = k }
      })
      if (i < 0 || (target?.flow === best && target.i === i)) return
      const jump = target?.flow !== best
      target = { flow: best, i }
      if (!line) {
        for (const f of all) {
          f.movers.forEach((m, k) => {
            if (f === home && k === index) return
            const shift = (f === home && k > index ? -extent : 0) + (f === best && k >= i ? extent : 0)
            if (shift === m.shift) return
            m.shift = shift
            m.el.style.transform = shift ? (axis === 'y' ? `translate3d(0,${shift}px,0)` : `translate3d(${shift}px,0,0)`) : ''
          })
        }
      }
      if (jump) { slot.style.transition = 'none'; best.el.append(slot) }
      const to = rest(best, i)
      slot.style.transform = axis === 'y' ? `translate3d(0,${line ? to - 1 : to}px,0)` : `translate3d(${to}px,0,0)`
      if (jump) { void slot.offsetWidth; slot.style.transition = `transform 180ms ${EASE}` }
    }

    const roll = () => {
      if (!active) return
      frame = requestAnimationFrame(roll)
      const push = (el: HTMLElement | null, dir: 'x' | 'y') => {
        if (!el) return
        const r = el.getBoundingClientRect()
        const [p, a, b] = dir === 'y' ? [at.y, r.top, r.bottom] : [at.x, r.left, r.right]
        const edge = Math.min(64, (b - a) / 5)
        const v = p < a + edge ? -(a + edge - p) : p > b - edge ? p - (b - edge) : 0
        if (!v) return
        const by = Math.sign(v) * Math.min(18, 1 + (Math.abs(v) / edge) * 13)
        if (dir === 'y') el.scrollTop += by
        else el.scrollLeft += by
        aim()
      }
      /** On a phone one column fills the screen, so holding at the edge turns them one at a time, like pages. */
      const turn = (el: HTMLElement | null) => {
        const r = el?.getBoundingClientRect()
        const dir = !r ? 0 : at.x > r.right - 40 ? 1 : at.x < r.left + 40 ? -1 : 0
        if (!el || !dir) { since = 0; return }
        if (!since) since = performance.now() - 450
        else if (performance.now() - since > 700) {
          since = performance.now()
          const [a, b] = [all[0]?.el.getBoundingClientRect().left ?? 0, all[1]?.el.getBoundingClientRect().left]
          el.scrollBy({ left: dir * (b === undefined ? el.clientWidth : b - a), behavior: still() ? 'auto' : 'smooth' })
        }
        aim()
      }
      push(scrollerOf(target?.flow.el ?? null, 'y'), 'y')
      if (axis === 'y' && touch && !lock) turn(scrollerOf(target?.flow.el ?? null, 'x'))
      else if (!lock || axis === 'x') push(scrollerOf(target?.flow.el ?? null, 'x'), 'x')
    }

    const activate = () => {
      const el = host.querySelector<HTMLElement>(`[data-item="${CSS.escape(id)}"]`)
      if (!el) { stop(); return }
      active = true
      held = lift(el, true)
      if (!measure() || !home) { held.layer.remove(); active = false; stop(); return }
      const zero = home.el.getBoundingClientRect()
      cross = axis === 'y' ? held.box.left - zero.left : held.box.top - zero.top
      slot.className = line ? 'pointer-events-none absolute z-20 rounded-full bg-ink' : 'pointer-events-none absolute rounded-lg bg-hover'
      Object.assign(slot.style, axis === 'y'
        ? { left: `${cross}px`, top: '0', width: `${held.box.width}px`, height: line ? '2px' : `${held.box.height}px` }
        : { top: `${cross}px`, left: '0', width: `${held.box.width}px`, height: `${Math.min((held.layer.firstElementChild as HTMLElement).offsetHeight, window.innerHeight)}px` })
      host.style.pointerEvents = 'none'
      host.dataset.sorting = ''
      const wide = scrollerOf(home.el, 'x')
      if (wide) wide.style.scrollSnapType = 'none'
      document.body.style.userSelect = 'none'
      document.documentElement.style.cursor = 'grabbing'
      if (touch) {
        navigator.vibrate?.(8)
        // Without this the browser adds a mouse press after the finger is gone; it would take the focus and close an open menu.
        window.addEventListener('touchend', (ev) => ev.preventDefault(), { once: true, passive: false })
      }
      live.current = { dropped: false, again: () => { if (measure()) aim(); else finish(false) }, clear: () => {} }
      aim()
      frame = requestAnimationFrame(roll)
    }

    const tidy = () => {
      for (const f of all) for (const m of f.movers) { m.el.style.transition = ''; m.el.style.transform = '' }
      if (source) { source.style.visibility = ''; source.style.opacity = '' }
      slot.remove()
      held?.layer.remove()
      host.style.pointerEvents = ''
      delete host.dataset.sorting
      const wide = scrollerOf(home?.el ?? null, 'x')
      if (wide) wide.style.scrollSnapType = ''
      live.current = null
    }

    const hold = touch ? setTimeout(activate, HOLD) : undefined
    const move = (ev: PointerEvent) => {
      if (ev.pointerId !== e.pointerId) return
      at = { x: ev.clientX, y: ev.clientY }
      if (active) {
        // The press has turned into the menu of the element: from then on nothing is in the hand.
        if (touch && document.querySelector('[role=menu][data-state=open]')) finish(false)
        else aim()
        return
      }
      const far = Math.hypot(at.x - from.x, at.y - from.y)
      if (touch ? far > 8 : far > 4) { if (touch) stop(); else activate() }
    }
    const stop = () => {
      clearTimeout(hold)
      cancelAnimationFrame(frame)
      window.removeEventListener('pointermove', move)
      window.removeEventListener('pointerup', up)
      window.removeEventListener('pointercancel', cancel)
      window.removeEventListener('keydown', escape, true)
      window.removeEventListener('touchmove', block)
      window.removeEventListener('wheel', wheel)
      document.body.style.userSelect = ''
      document.documentElement.style.cursor = ''
    }
    const finish = (commit: boolean) => {
      stop()
      if (!active || !held || !home || !live.current) return
      active = false
      const same = !commit || !target || (target.flow === home && target.i === index + 1)
      const f = same ? home : target!.flow
      const zero = f.el.getBoundingClientRect()
      const to = same ? home.movers[index]!.at : rest(f, target!.i)
      const end = axis === 'y' ? { x: zero.left + cross, y: zero.top + to } : { x: zero.left + to, y: zero.top + cross }
      // The click that follows a drag must not open the element.
      const swallow = (ev: MouseEvent) => { ev.stopPropagation(); ev.preventDefault() }
      window.addEventListener('click', swallow, { capture: true, once: true })
      setTimeout(() => window.removeEventListener('click', swallow, { capture: true }), 60)
      if (same && !line) for (const m of home.movers) m.el.style.transform = ''
      const time = still() || line ? 0 : 150
      const copy = held.layer.firstElementChild as HTMLElement
      held.layer.style.transition = `transform ${time}ms ${EASE}, opacity 120ms`
      copy.style.transition = `box-shadow ${time}ms ${EASE}`
      if (line) held.layer.style.opacity = '0'
      else { held.layer.style.transform = `translate3d(${end.x}px,${end.y}px,0)`; copy.classList.remove('shadow-pop') }
      const now = live.current
      const list = same ? '' : f.movers[target!.i]!.list
      const place = same ? 0 : f.movers.slice(0, target!.i).filter((m) => m.id && m.id !== id && m.list === list).length
      setTimeout(() => {
        now.clear = tidy
        if (same) { tidy(); return }
        now.dropped = true
        drop.current({ id, list, index: place })
        // Nothing changed on screen after all, for example because the server refused.
        setTimeout(() => { if (live.current === now) tidy() }, 700)
      }, time)
    }
    const up = (ev: PointerEvent) => { if (ev.pointerId === e.pointerId) finish(true) }
    const cancel = (ev: PointerEvent) => { if (ev.pointerId === e.pointerId) finish(false) }
    const escape = (ev: KeyboardEvent) => { if (ev.key === 'Escape' && active) { ev.stopPropagation(); ev.preventDefault(); finish(false) } }
    const block = (ev: TouchEvent) => { if (active) ev.preventDefault() }
    const wheel = (ev: WheelEvent) => {
      if (!active) return
      const [v, h] = [scrollerOf(target?.flow.el ?? null, 'y'), scrollerOf(target?.flow.el ?? null, 'x')]
      if (v) v.scrollTop += ev.deltaY
      if (h) h.scrollLeft += ev.deltaX
      aim()
    }
    window.addEventListener('pointermove', move)
    window.addEventListener('pointerup', up)
    window.addEventListener('pointercancel', cancel)
    window.addEventListener('keydown', escape, true)
    window.addEventListener('touchmove', block, { passive: false })
    window.addEventListener('wheel', wheel, { passive: true })
  }, [axis, flows, inside, line, lock])

  // biome-ignore lint: runs once per change of the rows
  useLayoutEffect(() => {
    const now = live.current
    if (now && !now.dropped) { now.again(); return }
    now?.clear()
    const next = new Map<string, Place>()
    for (const flow of flows()) {
      const zero = flow.getBoundingClientRect()
      for (const el of inside(flow)) {
        const key = el.dataset.item ?? (el.dataset.head !== undefined ? `head:${el.dataset.in}` : `end:${el.dataset.in}`)
        const r = el.getBoundingClientRect()
        next.set(key, { el, flow, x: r.left - zero.left, y: r.top - zero.top, w: r.width, h: r.height })
      }
    }
    if (!now && glide && seen.current.size && !still()) settle(seen.current, next)
    seen.current = next
    if (wanted.current) {
      const el = root.current?.querySelector<HTMLElement>(`[data-item="${CSS.escape(wanted.current)}"]`)
      const target = el?.matches('[tabindex]') ? el : el?.querySelector<HTMLElement>('[tabindex="0"]')
      target?.focus({ preventScroll: true })
      target?.scrollIntoView({ block: 'nearest', inline: 'nearest' })
      wanted.current = null
    }
  }, [version, glide])
  useEffect(() => () => live.current?.clear(), [])

  return {
    root, start,
    /** After a move made with the keyboard the focus stays on the moved element. */
    follow: useCallback((id: string) => { wanted.current = id }, []),
  }
}

/** After a change every row glides from where it was to where it is; new ones fade in. */
function settle(before: Map<string, Place>, after: Map<string, Place>) {
  const near = (y: number, h: number) => y + h > -200 && y < window.innerHeight + 200
  for (const [key, now] of after) {
    const was = before.get(key)
    if (!was) {
      now.el.animate([{ opacity: 0, transform: 'translateY(-4px)' }, { opacity: 1, transform: 'none' }], { duration: 180, easing: EASE })
      continue
    }
    if (!was.flow.isConnected) continue
    const [a, b] = [was.flow.getBoundingClientRect(), now.flow.getBoundingClientRect()]
    const [dx, dy] = [a.left + was.x - b.left - now.x, a.top + was.y - b.top - now.y]
    if (Math.abs(dx) + Math.abs(dy) < 1 || !(near(a.top + was.y, was.h) || near(b.top + now.y, now.h))) continue
    const from = [{ transform: `translate(${dx}px,${dy}px)` }, { transform: 'none' }]
    if (was.flow === now.flow) { now.el.animate(from, { duration: 200, easing: EASE }); continue }
    // Between two scrolling lists the row travels above them, otherwise their edges would cut it.
    const { layer } = lift(now.el, false)
    // Transparent rather than hidden: a hidden element could not take the focus that follows it.
    now.el.style.opacity = '0'
    layer.animate([{ transform: `translate3d(${b.left + now.x + dx}px,${b.top + now.y + dy}px,0)` }, { transform: `translate3d(${b.left + now.x}px,${b.top + now.y}px,0)` }], { duration: 240, easing: EASE }).onfinish = () => {
      now.el.style.opacity = ''
      layer.remove()
    }
  }
}
