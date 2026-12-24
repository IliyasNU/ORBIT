import { ArrowsOut, CheckCircle, Crosshair, LinkSimple, Minus, Plus, X } from '@phosphor-icons/react'
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { ApiError } from '@/api/client'
import { isDraft, keyOf } from '@/api/projects'
import { useDeleteTasks, useToggleTask, useUpdateTask } from '@/api/tasks'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { useFormat } from '@/lib/format'
import { useMediaQuery } from '@/lib/media'
import { useToday } from '@/lib/now'
import { Button, ContextMenu, Empty, IconButton, type MenuEntry, Popover, toast, useCompact } from '@/ui'
import { dueLabel } from '../tasks/due'
import { useOpenTask } from '../tasks/TaskRow'
import { AddRow } from './AddTask'
import { type Bounds, type Camera, useCamera } from './camera'
import { type Direction, layoutMap, type MapEdge, METRICS, middle, trace } from './layout'
import { Mark, MapNodeView } from './MapNode'
import { linesOf } from './measure'
import { useStepMenu } from './menu'
import { isOpen, passes, stagedStates, type State, stateOf } from './model'
import type { ViewProps } from './Project'

type Composer = { from: string | null; milestone: string | null; x: number; y: number }
const STRIP = 40
const rank = { ahead: 0, next: 1, walked: 2 }
const FAR = 0.6

export function MapView(props: ViewProps) {
  const t = useT()
  if (props.all.length) return <StepMap {...props} />
  return (
    <Empty className="max-w-100" title={t.projects.map.empty} text={t.projects.map.emptyText}>
      <div className="w-72 max-w-full rounded-lg px-3 text-left shadow-lift"><AddRow project={props.project} defaults={{ milestone_id: props.milestones[0]?.id ?? null }} placeholder={t.projects.map.first} autoFocus /></div>
    </Empty>
  )
}

function StepMap({ project, milestones, all, filter }: ViewProps) {
  const t = useT()
  const f = useFormat()
  const today = useToday()
  const compact = useCompact()
  const floating = !useMediaQuery('(min-width: 1240px)') && !compact
  const direction: Direction = compact ? 'down' : 'right'
  const { open, show } = useOpenTask()
  const update = useUpdateTask()
  const remove = useDeleteTasks()
  const toggle = useToggleTask()

  const frame = useRef<HTMLDivElement>(null)
  const world = useRef<HTMLDivElement>(null)
  const wire = useRef<SVGPathElement>(null)
  const heads = useRef<(HTMLDivElement | null)[]>([])
  const lines = useRef<(HTMLDivElement | null)[]>([])
  const [picked, setPicked] = useState<string | null>(null)
  const [connecting, setConnecting] = useState<string | null>(null)
  const [composer, setComposer] = useState<Composer | null>(null)
  const [subject, setSubject] = useState<string | null>(null)
  const awaited = useRef(false)

  // --- what is on the map

  const byId = useMemo(() => new Map(all.map((x) => [x.id, x])), [all])
  const shown = useMemo(() => all.filter((x) => passes({ ...filter, text: '' }, x)), [all, filter])
  const bands = useMemo(() => {
    const own = milestones.filter((m) => !filter.milestones.length || filter.milestones.includes(m.id)).map((m) => m.id as string | null)
    const known = new Set(milestones.map((m) => m.id))
    return !own.length || shown.some((x) => !x.milestone_id || !known.has(x.milestone_id)) ? [null, ...own] : own
  }, [milestones, shown, filter.milestones])
  // Places depend only on structure: finishing a step never moves the map.
  const height = (x: { title: string }) => (direction === 'right' ? linesOf(x.title, METRICS.right.label - 6, 3) : 1)
  const shape = shown.map((x) => `${height(x)}:${x.id}:${x.milestone_id}:${x.position}:${(x.depends_on ?? []).join()}`).join('|')
  // biome-ignore lint: `shape` stands for the parts of `shown` that matter here
  const layout = useMemo(() => layoutMap(shown.map((x) => ({ id: x.id, band: x.milestone_id, deps: x.depends_on ?? [], order: x.position, lines: height(x) })), bands, direction), [shape, bands, direction])
  const nodes = useMemo(() => new Map(layout.nodes.map((n) => [n.id, n])), [layout])
  const states = useMemo(() => (project.kind === 'roadmap' ? stagedStates(shown, byId, milestones) : new Map(shown.map((x) => [x.id, stateOf(x, byId)] as const))), [shown, byId, milestones, project.kind])
  const available = useMemo(() => layout.nodes.filter((n) => { const s = states.get(n.id); return s === 'ready' || s === 'doing' }).sort((a, b) => Number(states.get(b.id) === 'doing') - Number(states.get(a.id) === 'doing') || a.layer - b.layer || a.y - b.y || a.x - b.x), [layout, states])
  const strip = direction === 'right' && milestones.length > 0

  /** The way to the chosen step: everything unfinished before it, and what it opens. */
  const route = useMemo(() => {
    if (!open || !nodes.has(open)) return null
    const steps = new Set([open])
    const links = new Set<string>()
    const back = (id: string) => {
      for (const d of byId.get(id)?.depends_on ?? []) {
        if (!nodes.has(d)) continue
        links.add(`${d}>${id}`)
        if (steps.has(d)) continue
        steps.add(d)
        if (isOpen(byId.get(d)!)) back(d)
      }
    }
    back(open)
    for (const x of shown) if (x.depends_on?.includes(open)) { steps.add(x.id); links.add(`${open}>${x.id}`) }
    return { steps, links }
  }, [open, nodes, byId, shown])

  // --- camera

  const bounds = useRef<Bounds>({ left: 0, top: 0, right: 0, bottom: 0 })
  bounds.current = direction === 'right' ? { left: 0, top: -34, right: layout.width, bottom: layout.height + 96 } : { left: -34, top: 0, right: layout.width + 260, bottom: layout.height + 20 }
  const rest = useRef<ReturnType<typeof setTimeout>>(undefined)
  const paint = (c: Camera, moving: boolean) => {
    const w = world.current
    const el = frame.current
    if (!w || !el) return
    w.style.transform = `translate3d(${c.x}px,${c.y}px,0) scale(${c.k})`
    // A separate layer keeps motion smooth; without it the text is sharp again at any scale.
    clearTimeout(rest.current)
    if (moving) { w.style.willChange = 'transform'; rest.current = setTimeout(() => { w.style.willChange = '' }, 160) } else w.style.willChange = ''
    const far = c.k < FAR
    if (far !== (el.dataset.far !== undefined)) { if (far) el.dataset.far = ''; else delete el.dataset.far }
    layout.bands.forEach((b, i) => {
      const head = heads.current[i]
      const line = lines.current[i]
      if (direction === 'right') {
        const [a, z] = [b.from * c.k + c.x, b.to * c.k + c.x]
        if (line) line.style.transform = `translateX(${Math.round(a)}px)`
        if (!head) return
        const x = Math.max(20, a + 20)
        const room = Math.min(z, el.clientWidth) - x - 12
        head.style.transform = `translateX(${x}px)`
        head.style.maxWidth = `${Math.max(0, room)}px`
        head.style.visibility = room < 64 ? 'hidden' : 'visible'
        head.dataset.tight = room < 190 ? 'yes' : 'no'
      } else {
        const [a, z] = [b.from * c.k + c.y, b.to * c.k + c.y]
        if (line) line.style.transform = `translateY(${Math.round(a)}px)`
        if (!head) return
        const y = Math.min(Math.max(0, a + 4), z - 38)
        head.style.transform = `translateY(${y}px)`
        head.style.visibility = z < 0 || y > el.clientHeight ? 'hidden' : 'visible'
      }
    })
  }
  const camera = useCamera({ frame, bounds, paint, sideways: direction === 'right' })

  /** A comfortable view around a point: no empty space beyond the edges of the map, everything centred when it fits. */
  const around = useCallback((x: number, y: number, k = 1): Camera => {
    const el = frame.current!
    const b = bounds.current
    const top = strip ? STRIP : 0
    const width = el.clientWidth - (floating && open ? 420 : 0)
    const fit = (want: number, a: number, z: number, from: number, to: number, start: boolean) => {
      const [size, room] = [(z - a) * k, to - from]
      if (size <= room) return start ? from - a * k : from + (room - size) / 2 - a * k
      return Math.min(from - a * k, Math.max(to - z * k, want))
    }
    return direction === 'right'
      ? { k, x: fit(width * 0.36 - x * k, b.left, b.right, 0, width, false), y: fit(top + (el.clientHeight - top) * 0.42 - y * k, b.top, b.bottom, top, el.clientHeight, false) }
      : { k, x: fit(width * 0.4 - x * k, b.left, b.right, 8, width, true), y: fit(el.clientHeight * 0.32 - y * k, b.top, b.bottom, 0, el.clientHeight - 24, true) }
  }, [direction, strip, floating, open])
  const whole = useCallback((): Camera => {
    const el = frame.current!
    const b = bounds.current
    const top = strip ? STRIP : 0
    const k = Math.min(1, (el.clientWidth - 24) / (b.right - b.left), (el.clientHeight - top - 24) / (b.bottom - b.top))
    return around((b.left + b.right) / 2, (b.top + b.bottom) / 2, k)
  }, [around, strip])
  const here = useCallback((n = available[0] ?? layout.nodes.at(-1)): Camera => {
    if (!n) return whole()
    const c = around(n.x, n.y, 1)
    // From the first row if the step can be seen from there: half a label under the header looks like a mistake.
    const [top, first] = [strip ? STRIP : 0, bounds.current.top]
    return direction === 'right' && n.y - first + top < frame.current!.clientHeight - 120 ? { ...c, y: Math.max(c.y, top - first) } : c
  }, [available, layout, around, whole, strip, direction])

  const reveal = useCallback((id: string) => {
    const n = nodes.get(id)
    const el = frame.current
    if (!n || !el) return
    const c = camera.cam.current
    const [x, y] = [n.x * c.k + c.x, n.y * c.k + c.y]
    const right = el.clientWidth - (floating && open ? 420 : 0)
    const [l, r, u, d] = direction === 'right' ? [96, right - 110, STRIP + 44, el.clientHeight - 110] : [30, right - 150, 70, el.clientHeight - 70]
    const dx = x < l ? l - x : x > r ? Math.max(l - x, r - x) : 0
    const dy = y < u ? u - y : y > d ? d - y : 0
    if (dx || dy || c.k < FAR) camera.fly(c.k < FAR ? around(n.x, n.y, 1) : { ...c, x: c.x + dx, y: c.y + dy })
  }, [nodes, camera, direction, floating, open, around])

  // Opens at the current step; a map that nearly fits is shown whole.
  const started = useRef<Direction | null>(null)
  // biome-ignore lint: only the first time and when the direction changes
  useLayoutEffect(() => {
    if (!frame.current?.clientWidth || !layout.nodes.length) return
    if (started.current !== direction) {
      const all = whole()
      camera.set(all.k >= 0.86 ? all : here(), false)
      started.current = direction
    } else camera.set(camera.cam.current, false)
  }, [layout, direction])
  // biome-ignore lint: follow the choice, not every change of the map
  useEffect(() => { if (open) { const timer = setTimeout(() => reveal(open), 30); return () => clearTimeout(timer) } }, [open])
  useEffect(() => {
    const el = frame.current
    if (!el) return
    const watch = new ResizeObserver(() => { camera.set(camera.cam.current, false) })
    watch.observe(el)
    return () => watch.disconnect()
  }, [camera])
  // A step that was just written down becomes the current one, so the next can follow it right away.
  useEffect(() => {
    if (!awaited.current) return
    const fresh = layout.nodes.find((n) => isDraft(n.id))
    if (!fresh) return
    awaited.current = false
    reveal(fresh.id)
    frame.current?.querySelector<HTMLElement>(`[data-node="${fresh.id}"]`)?.focus({ preventScroll: true })
  }, [layout, reveal])

  // --- links

  const reaches = (from: string, to: string): boolean => {
    const seen = new Set<string>()
    const walk = (id: string): boolean => id === to || (!seen.has(id) && (seen.add(id), (byId.get(id)?.depends_on ?? []).some(walk)))
    return walk(from)
  }
  const connect = (from: string, to: string) => {
    const target = byId.get(to)
    if (!target || from === to || target.depends_on?.includes(from)) return
    if (reaches(from, to)) { toast.error(new ApiError('dependency_cycle', 400)); return }
    update.mutate({ id: to, depends_on: [...(target.depends_on ?? []), from] })
  }
  const disconnect = (id: string) => {
    const [from, to] = id.split('>') as [string, string]
    const before = byId.get(to)?.depends_on ?? []
    setPicked(null)
    update.mutate({ id: to, depends_on: before.filter((d) => d !== from) })
    toast.undo(t.projects.map.disconnected, () => update.mutate({ id: to, depends_on: before }))
  }
  const compose = (from: string | null, at?: { x: number; y: number }) => {
    const el = from ? frame.current?.querySelector(`[data-node="${from}"]`)?.getBoundingClientRect() : undefined
    const spot = at ?? (el ? (direction === 'right' ? { x: el.left + 34, y: el.top - 8 } : { x: el.left, y: el.top + 28 }) : { x: window.innerWidth / 2, y: window.innerHeight / 3 })
    setComposer({ from, milestone: from ? (byId.get(from)?.milestone_id ?? null) : null, ...spot })
  }
  /** Pulls a link out of a step. Over another step it connects them, over free space it starts a new one there. */
  const pull = (from: string, e: React.PointerEvent) => {
    e.stopPropagation()
    e.preventDefault()
    const n = nodes.get(from)!
    const el = frame.current!
    const began = { x: e.clientX, y: e.clientY }
    let far = false
    let target: HTMLElement | null = null
    const aim = (next: HTMLElement | null) => { if (next === target) return; if (target) delete target.dataset.target; target = next; if (target) target.dataset.target = '' }
    const move = (ev: PointerEvent) => {
      if (!far && Math.hypot(ev.clientX - began.x, ev.clientY - began.y) < 5) return
      if (!far) { far = true; el.dataset.linking = '' }
      const over = document.elementFromPoint(ev.clientX, ev.clientY)?.closest<HTMLElement>('[data-node]') ?? null
      aim(over && over.dataset.node !== from ? over : null)
      const r = el.getBoundingClientRect()
      const c = camera.cam.current
      const snap = target ? nodes.get(target.dataset.node!) : undefined
      const [x, y] = snap ? [snap.x, snap.y] : [(ev.clientX - r.left - c.x) / c.k, (ev.clientY - r.top - c.y) / c.k]
      const [a, b] = direction === 'right' ? [`${(n.x + x) / 2} ${n.y}`, `${(n.x + x) / 2} ${y}`] : [`${n.x} ${(n.y + y) / 2}`, `${x} ${(n.y + y) / 2}`]
      wire.current?.setAttribute('d', `M${n.x} ${n.y}C${a} ${b} ${x} ${y}`)
      const push = (p: number, lo: number, hi: number) => (p < lo + 40 ? 10 : p > hi - 40 ? -10 : 0)
      const [px, py] = [push(ev.clientX, r.left, r.right), push(ev.clientY, r.top, r.bottom)]
      if (px || py) camera.pan(px, py)
    }
    const end = (ev: PointerEvent) => {
      const to = target?.dataset.node
      stop()
      if (ev.type === 'pointercancel') return
      if (!far) compose(from)
      else if (to) connect(from, to)
      else compose(from, { x: ev.clientX, y: ev.clientY })
    }
    const escape = (ev: KeyboardEvent) => { if (ev.key === 'Escape') { ev.stopPropagation(); stop() } }
    const stop = () => {
      aim(null)
      delete el.dataset.linking
      wire.current?.removeAttribute('d')
      window.removeEventListener('pointermove', move)
      window.removeEventListener('pointerup', end)
      window.removeEventListener('pointercancel', end)
      window.removeEventListener('keydown', escape, true)
      const swallow = (x: MouseEvent) => { x.stopPropagation(); x.preventDefault() }
      window.addEventListener('click', swallow, { capture: true, once: true })
      setTimeout(() => window.removeEventListener('click', swallow, { capture: true }), 40)
    }
    window.addEventListener('pointermove', move)
    window.addEventListener('pointerup', end)
    window.addEventListener('pointercancel', end)
    window.addEventListener('keydown', escape, true)
  }

  // --- input

  const idOf = (target: EventTarget | null) => (target as HTMLElement | null)?.closest<HTMLElement>('[data-node]')?.dataset.node ?? null
  const choose = (id: string) => {
    if (isDraft(id)) return
    setPicked(null)
    if (connecting) { if (id !== connecting) { connect(connecting, id); setConnecting(null) } return }
    show(open === id ? null : id)
  }
  const step = (from: string, dx: number, dy: number) => {
    const n = nodes.get(from)
    if (!n) return
    let best: string | null = null
    let score = Number.POSITIVE_INFINITY
    for (const x of layout.nodes) {
      const [main, cross] = [(x.x - n.x) * dx + (x.y - n.y) * dy, Math.abs((x.x - n.x) * dy) + Math.abs((x.y - n.y) * dx)]
      if (main > 4 && main + cross * 2.4 < score) { score = main + cross * 2.4; best = x.id }
    }
    if (!best) return
    reveal(best)
    frame.current?.querySelector<HTMLElement>(`[data-node="${best}"]`)?.focus({ preventScroll: true })
  }
  const onKeyDown = (e: React.KeyboardEvent) => {
    if ((e.target as HTMLElement).closest('[data-still]') || e.metaKey || e.ctrlKey) return
    const id = idOf(e.target)
    const task = id ? byId.get(id) : undefined
    const arrow = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key]
    const done = () => { e.preventDefault(); e.stopPropagation() }
    if (arrow) { done(); if (id) step(id, arrow[0]!, arrow[1]!); else camera.pan(-arrow[0]! * 120, -arrow[1]! * 120, true) }
    else if (e.key === '+' || e.key === '=') { done(); camera.zoom(1.3, undefined, true) }
    else if (e.key === '-') { done(); camera.zoom(1 / 1.3, undefined, true) }
    else if (e.key === '0') { done(); camera.fly(whole()) }
    else if (e.key === 'Escape' && (connecting || picked)) { done(); setConnecting(null); setPicked(null) }
    else if ((e.key === 'Delete' || e.key === 'Backspace') && picked) { done(); disconnect(picked) }
    else if (task && id && !isDraft(id)) {
      if (e.key === 'Enter') { done(); choose(id) }
      else if (e.key === ' ') { done(); toggle(task, isOpen(task)) }
      else if (e.code === 'KeyA') { done(); compose(id) }
      else if (e.code === 'KeyL') { done(); setConnecting(id) }
      else if (e.key === 'Delete' || e.key === 'Backspace') { done(); remove.mutate([id]) }
    }
  }
  const cursor = open && nodes.has(open) ? open : (available[0]?.id ?? layout.nodes[0]?.id)
  const visit = useRef(-1)
  const tour = () => {
    if (!available.length) return
    visit.current = (visit.current + 1) % available.length
    const n = available[visit.current]!
    camera.fly(here(n))
    frame.current?.querySelector<HTMLElement>(`[data-node="${n.id}"]`)?.focus({ preventScroll: true })
  }

  const chosen = subject ? byId.get(subject) : undefined
  const stepMenu = useStepMenu(chosen ?? all[0]!, project, milestones, chosen ? [
    { icon: Plus, label: t.projects.map.nextStep, shortcut: 'A', onSelect: () => setTimeout(() => compose(chosen.id), 120) },
    { icon: LinkSimple, label: t.projects.map.connect, shortcut: 'L', onSelect: () => setConnecting(chosen.id) },
  ] : [])
  const spot = useRef({ x: 0, y: 0 })
  const groundMenu: MenuEntry[] = [
    { icon: Plus, label: t.projects.addTask[project.kind], onSelect: () => setTimeout(() => compose(null, spot.current), 120) },
    { type: 'separator' },
    { icon: Crosshair, label: t.projects.map.here, onSelect: () => camera.fly(here()) },
    { icon: ArrowsOut, label: t.projects.map.fit, onSelect: () => camera.fly(whole()) },
  ]


  const kindOf = (e: MapEdge): keyof typeof rank => {
    const [a, b] = [states.get(e.from), states.get(e.to)]
    if (a === 'done' && b === 'done') return 'walked'
    if (a === 'done' && (b === 'doing' || b === 'ready')) return 'next'
    return 'ahead'
  }
  const drawn = layout.edges.map((e) => ({ e, kind: kindOf(e), on: route?.links.has(e.id) ?? false, d: trace(e.points, direction, 9, 9) })).sort((a, b) => Number(a.on) - Number(b.on) || rank[a.kind] - rank[b.kind])
  const quiet = filter.text.trim()
  const edge = picked ? layout.edges.find((e) => e.id === picked) : undefined

  return (
    <>
      <ContextMenu items={chosen ? stepMenu : groundMenu}>
        <div
          ref={frame} tabIndex={-1} role="application" aria-label={t.projects.map.label} onKeyDown={onKeyDown}
          onPointerDownCapture={(e) => { setSubject(idOf(e.target)); spot.current = { x: e.clientX, y: e.clientY } }} onContextMenuCapture={(e) => { const id = idOf(e.target); if (e.clientX || id) setSubject(id) }}
          onClick={(e) => { const id = idOf(e.target); if (id) choose(id); else if (!(e.target as HTMLElement).closest('[data-still],[data-link]')) { setPicked(null); setConnecting(null); if (open) show(null) } }}
          className="group/map relative min-h-0 flex-1 touch-none select-none overflow-hidden outline-none [-webkit-touch-callout:none] data-grab:cursor-grabbing"
        >
          {milestones.length > 0 && layout.bands.map((b, i) => i > 0 && <div key={b.id ?? 'none'} ref={(el) => { lines.current[i] = el }} className={cx('pointer-events-none absolute bg-line', direction === 'right' ? 'inset-y-0 left-0 w-px' : 'inset-x-0 top-0 h-px')} />)}
          <div ref={world} className="absolute left-0 top-0 origin-top-left">
            <svg width="1" height="1" className="pointer-events-none absolute left-0 top-0 overflow-visible" aria-hidden>
              {drawn.map(({ e, kind, on, d }) => (
                <g key={`${keyOf(e.from)}>${keyOf(e.to)}`} data-link={e.id} className={cx('group/link transition-opacity duration-150', ((route && !on) || quiet) && 'opacity-30')} onClick={(ev) => { ev.stopPropagation(); setPicked(picked === e.id ? null : e.id) }}>
                  <path
                    d={d} fill="none" strokeLinecap="round"
                    className={cx('transition-[d,stroke] duration-240 ease-out', picked === e.id ? 'stroke-ink stroke-[2.5] group-data-far/map:stroke-[4]' : kind === 'walked' ? 'stroke-hue stroke-[2.5] group-data-far/map:stroke-[5]' : kind === 'next' ? 'stroke-hue stroke-[1.75] group-data-far/map:stroke-[3.5]' : on ? 'stroke-ink-2 stroke-[1.75]' : 'stroke-line-strong stroke-[1.25] group-hover/link:stroke-ink-3 group-data-far/map:stroke-2')}
                  />
                  {e.back && <path d="M4.5 -5 L-3 0 L4.5 5" transform={`translate(${middle(e.points).join()})${direction === 'down' ? ' rotate(90)' : ''}`} fill="none" strokeWidth="1.5" className="stroke-ink-3" />}
                  <path d={d} fill="none" strokeWidth="16" stroke="transparent" className="[pointer-events:stroke] group-data-grab/map:pointer-events-none" />
                </g>
              ))}
              <path ref={wire} fill="none" strokeWidth="2" strokeDasharray="5 5" strokeLinecap="round" className="stroke-hue" />
            </svg>
            {layout.nodes.map((n) => {
              const x = byId.get(n.id)
              if (!x) return null
              const state: State = states.get(n.id) ?? 'waiting'
              return (
                <MapNodeView
                  key={keyOf(n.id)} id={n.id} title={x.title} state={state} x={n.x} y={n.y} room={n.room} direction={direction} on={open === n.id || connecting === n.id} tab={cursor === n.id} hint={t.projects.map.handle}
                  label={`${x.title}, ${t.projects.map.states[state]}`} meta={[x.estimate_min && f.duration(x.estimate_min), dueLabel(x, f, today)].filter(Boolean).join(' · ')}
                  dim={quiet ? !passes({ text: quiet, milestones: [], hideDone: false }, x) : !!route && !connecting && !route.steps.has(n.id)}
                />
              )
            })}
            {layout.bands.map((b) => b.id && !shown.some((x) => x.milestone_id === b.id) && (
              <button
                key={b.id} type="button" data-link="new" style={{ transform: direction === 'right' ? `translate(${(b.from + b.to) / 2}px,${layout.height / 2}px)` : `translate(0,${(b.from + b.to) / 2 + 10}px)` }}
                onClick={(e) => { e.stopPropagation(); const r = e.currentTarget.getBoundingClientRect(); setComposer({ from: null, milestone: b.id, x: r.left, y: r.top + 24 }) }} className="absolute left-0 top-0 size-0 text-sm text-ink-3 hover:text-ink"
              >
                <span className="absolute -left-3 -top-3 size-6 rounded-full border-[1.5px] border-dashed border-ink-4 before:absolute before:-inset-3" />
                <span className={cx('absolute whitespace-nowrap', direction === 'down' ? 'left-6 top-0 -translate-y-1/2' : 'left-0 top-5 -translate-x-1/2')}>{t.projects.addTask[project.kind]}</span>
              </button>
            ))}
            {edge && (
              <button
                type="button" data-link={edge.id} aria-label={t.projects.map.disconnect} title={t.projects.map.disconnect} onClick={(e) => { e.stopPropagation(); disconnect(edge.id) }}
                style={{ left: middle(edge.points)[0], top: middle(edge.points)[1] }} className="absolute grid size-6 -translate-1/2 animate-fade place-items-center rounded-full bg-ink text-inverse shadow-pop before:absolute before:-inset-2 hover:opacity-85"
              ><X size={12} weight="bold" /></button>
            )}
          </div>
          {strip && <div className="pointer-events-none absolute inset-x-0 top-0 h-10 border-b border-line bg-canvas" />}
          {milestones.length > 0 && layout.bands.map((b, i) => {
            const m = milestones.find((x) => x.id === b.id)
            const mine = shown.filter((x) => (x.milestone_id ?? null) === b.id && x.status !== 'dropped')
            const done = mine.filter((x) => x.status === 'done').length
            const complete = mine.length > 0 && done === mine.length
            const title = m?.title ?? t.projects.noMilestone
            return (
              <div
                key={b.id ? keyOf(b.id) : 'none'} ref={(el) => { heads.current[i] = el }}
                className={cx('group/band pointer-events-none absolute left-0 top-0 flex items-center gap-1', direction === 'right' ? 'h-10' : 'h-9 w-full bg-canvas/94 pl-4 pr-3')}
              >
                <button
                  type="button" title={title} className="tap pointer-events-auto flex min-w-0 items-center gap-2 text-sm"
                  onClick={(e) => { e.stopPropagation(); const el = frame.current!; const k = direction === 'right' ? Math.min(1, el.clientWidth / (b.to - b.from)) : 1; camera.fly(around(direction === 'right' ? b.from + (el.clientWidth * 0.36) / k : 0, direction === 'right' ? layout.height / 2 : b.from + el.clientHeight * 0.32, k)) }}
                >
                  {complete && <CheckCircle size={15} weight="fill" className="shrink-0 text-hue" />}
                  <span className={cx('truncate font-medium', complete ? 'text-ink-2' : 'text-ink')}>{title}</span>
                  <span className="shrink-0 text-ink-3 tabular-nums group-data-[tight=yes]/band:hidden">{t.projects.progress(done, mine.length)}{m?.due_date && ` · ${f.dayShort(m.due_date)}`}</span>
                </button>
                <IconButton
                  icon={Plus} size="sm" label={t.projects.addTask[project.kind]} className="pointer-events-auto opacity-0 focus-visible:opacity-100 group-hover/band:opacity-100 group-data-[tight=yes]/band:hidden touch:opacity-100"
                  onClick={(e) => { e.stopPropagation(); const r = e.currentTarget.getBoundingClientRect(); setComposer({ from: null, milestone: b.id, x: r.left, y: r.bottom }) }}
                />
              </div>
            )
          })}
          {!connecting && (
            <div data-still className="absolute bottom-3 left-4 flex items-center md:left-5">
              {available.length > 0 && <button type="button" onClick={(e) => { e.stopPropagation(); tour() }} className="flex h-8 items-center gap-2 rounded-lg bg-raised pl-2 pr-3 text-sm text-ink-2 shadow-lift hover:text-ink touch:h-10"><Mark state="ready" size={17} />{t.projects.map.open(available.length)}</button>}
            </div>
          )}
          <div data-still className="absolute bottom-3 right-4 flex rounded-lg bg-raised p-0.5 shadow-lift md:right-5">
            {!compact && <><IconButton icon={Minus} size="sm" label={t.projects.map.zoomOut} shortcut="−" tooltipSide="top" onClick={(e) => { e.stopPropagation(); camera.zoom(1 / 1.35, undefined, true) }} /><IconButton icon={Plus} size="sm" label={t.projects.map.zoomIn} shortcut="+" tooltipSide="top" onClick={(e) => { e.stopPropagation(); camera.zoom(1.35, undefined, true) }} /></>}
            <IconButton icon={Crosshair} size="sm" label={t.projects.map.here} tooltipSide="top" onClick={(e) => { e.stopPropagation(); camera.fly(here()) }} />
            <IconButton icon={ArrowsOut} size="sm" label={t.projects.map.fit} shortcut="0" tooltipSide="top" onClick={(e) => { e.stopPropagation(); camera.fly(whole()) }} />
          </div>
          {connecting && byId.has(connecting) && (
            <div data-still className="pointer-events-none absolute inset-x-0 bottom-3 flex justify-center px-4">
              <div className="pointer-events-auto flex min-h-10 max-w-full animate-in items-center gap-2 rounded-xl bg-raised py-1 pl-4 pr-1.5 shadow-pop"><span className="min-w-0">{t.projects.map.connectHint(byId.get(connecting)!.title)}</span><Button size="sm" variant="ghost" onClick={(e) => { e.stopPropagation(); setConnecting(null) }}>{t.common.cancel}</Button></div>
            </div>
          )}
          <Handles frame={frame} onPull={pull} />
        </div>
      </ContextMenu>
      <Popover open={!!composer} onOpenChange={(o) => !o && setComposer(null)} align="start" className="w-80 max-w-[calc(100vw-20px)] px-3.5 py-2" anchor={<span className="fixed size-px" style={{ left: composer?.x ?? 0, top: composer?.y ?? 0 }} />}>
        {composer && (
          <>
            {(composer.from || composer.milestone) && <div className="truncate pt-1 text-xs text-ink-3">{composer.from ? t.projects.map.after(byId.get(composer.from)?.title ?? '') : milestones.find((m) => m.id === composer.milestone)?.title}</div>}
            <AddRow project={project} defaults={{ milestone_id: composer.milestone, depends_on: composer.from ? [composer.from] : [] }} autoFocus onClose={() => setComposer(null)} onAdded={() => { awaited.current = true; setComposer(null) }} />
          </>
        )}
      </Popover>
    </>
  )
}

/** Listens for handles in one place, so that a hundred and fifty steps stay plain markup. */
function Handles({ frame, onPull }: { frame: React.RefObject<HTMLDivElement | null>; onPull: (id: string, e: React.PointerEvent) => void }) {
  const run = useRef(onPull)
  run.current = onPull
  useEffect(() => {
    const el = frame.current
    if (!el) return
    const down = (e: PointerEvent) => {
      const handle = (e.target as HTMLElement).closest('[data-handle]')
      const id = handle?.closest<HTMLElement>('[data-node]')?.dataset.node
      if (id && e.button === 0 && !isDraft(id)) run.current(id, e as unknown as React.PointerEvent)
    }
    el.addEventListener('pointerdown', down, { capture: true })
    return () => el.removeEventListener('pointerdown', down, { capture: true })
  }, [frame])
  return null
}

export function MapSkeleton() {
  const compact = useCompact()
  return (
    <div aria-busy="true" className="relative min-h-0 flex-1 overflow-hidden">
      <div className={cx('absolute flex', compact ? 'inset-y-0 left-7 flex-col gap-17 pt-16' : 'inset-x-0 top-[42%] gap-36 pl-20')}>
        {Array.from({ length: 9 }, (_, i) => (
          // biome-ignore lint: static placeholder rows
          <span key={i} className="skeleton block size-6 shrink-0 rounded-full!" />
        ))}
      </div>
    </div>
  )
}
