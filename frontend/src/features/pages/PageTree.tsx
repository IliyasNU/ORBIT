import { CaretRight, Copy, CopySimple, DotsThree, FileText, FolderSimple, PencilSimple, Plus, Smiley, Star, Table, Trash } from '@phosphor-icons/react'
import { type CollisionDetection, DndContext, type DragMoveEvent, DragOverlay, MouseSensor, pointerWithin, TouchSensor, useDraggable, useDroppable, useSensor, useSensors } from '@dnd-kit/core'
import { type CSSProperties, type KeyboardEvent, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { NavLink, useLocation } from 'react-router'
import { type PageNode, prefetchPage, useMovePage, usePageTree, useUpdatePage } from '@/api/pages'
import { NavGroup } from '@/app/Sidebar'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { useGrowing } from '@/lib/growing'
import { ContextMenu, IconButton, Menu, type MenuEntry, Popover, Skeleton, toast } from '@/ui'
import { IconChoice, MoveDialog, openPageId, PageGlyph, usePageActions } from './actions'
import { sweepDrafts } from './savers'
import { ancestorsOf, type Drop, dropAt, flatten, type Line, placed } from './tree'

const INDENT = 14
const KEY = 'orbit.pages.open'
const readOpen = () => { try { return new Set(JSON.parse(localStorage.getItem(KEY) ?? '[]') as string[]) } catch { return new Set<string>() } }

/** Favourites and the tree of all pages in the sidebar. */
export function PageTree() {
  const t = useT()
  const { data: nodes, isPending } = usePageTree()
  const actions = usePageActions()
  const move = useMovePage()
  const active = openPageId(useLocation().pathname)
  const [open, setOpenSet] = useState(readOpen)
  const [moving, setMoving] = useState<PageNode | null>(null)
  const [dragged, setDragged] = useState<string | null>(null)
  const [drop, setDrop] = useState<Drop | null>(null)
  const box = useRef<HTMLDivElement>(null)

  const setOpen = useCallback((id: string, on: boolean) => setOpenSet((old) => {
    if (old.has(id) === on) return old
    const next = new Set(old)
    if (on) next.add(id)
    else next.delete(id)
    localStorage.setItem(KEY, JSON.stringify([...next]))
    return next
  }), [])

  // The page being read is always visible in the tree.
  const loaded = !!nodes
  // biome-ignore lint: only when another page is opened, so that folding a branch by hand stays respected
  useEffect(() => { if (active && nodes) for (const id of ancestorsOf(nodes, active)) setOpen(id, true) }, [active, loaded])
  useEffect(() => {
    const timer = setTimeout(() => { void sweepDrafts(); void import('./editor/Editor') }, 2500)
    return () => clearTimeout(timer)
  }, [])

  const lines = useMemo(() => flatten(nodes ?? [], open), [nodes, open])
  const favorites = useMemo(() => (nodes ?? []).filter((n) => n.favorite && !n.is_template), [nodes])
  const shown = useMemo(() => (dragged ? lines.filter((l) => l.node.id === dragged || !ancestorsOf(nodes ?? [], l.node.id).includes(dragged)) : lines), [lines, dragged, nodes])

  const { limit, more, reveal } = useGrowing(shown.length, 60)
  const reading = active ? shown.findIndex((l) => l.node.id === active) : -1
  useEffect(() => { if (reading >= 0) reveal(reading) }, [reading, reveal])
  // Opened from the search or a link, a page may stand far below in the sidebar.
  const there = reading >= 0 && reading < limit
  useEffect(() => { if (active && there) box.current?.querySelector(`a[data-node="${active}"]`)?.scrollIntoView({ block: 'nearest' }) }, [active, there])

  const sensors = useSensors(useSensor(MouseSensor, { activationConstraint: { distance: 5 } }), useSensor(TouchSensor, { activationConstraint: { delay: 300, tolerance: 8 } }))
  const onMove = (e: DragMoveEvent) => {
    const start = e.activatorEvent as MouseEvent & TouchEvent
    const from = start.touches?.[0] ?? start
    const [x, y] = [from.clientX + e.delta.x, from.clientY + e.delta.y]
    const rect = e.over?.rect
    if (!rect || !e.over) { setDrop(null); return }
    const left = box.current?.getBoundingClientRect().left ?? 0
    const next = dropAt(shown, nodes ?? [], String(e.active.id), String(e.over.id), (y - rect.top) / rect.height, Math.max(0, Math.floor((x - left - 8) / INDENT)))
    setDrop((old) => (JSON.stringify(old) === JSON.stringify(next) ? old : next))
  }
  const finish = (apply: boolean) => {
    const id = dragged
    const at = drop
    setDragged(null)
    setDrop(null)
    // The browser would follow the link under the pointer when the button is released.
    const stop = (e: Event) => { e.preventDefault(); e.stopPropagation() }
    window.addEventListener('click', stop, { capture: true, once: true })
    setTimeout(() => window.removeEventListener('click', stop, { capture: true }), 60)
    const page = nodes?.find((n) => n.id === id)
    if (!apply || !page || !at || !nodes) return
    const { place } = at
    const siblings = nodes.filter((n) => n.parent_id === page.parent_id)
    const next = siblings[siblings.indexOf(page) + 1]
    const back = { parent_id: page.parent_id, ...(next && { before: next.id }) }
    if (place.parent_id) setOpen(place.parent_id, true)
    const target = nodes.find((n) => n.id === place.parent_id)
    move.mutate({ id: page.id, place, show: (all) => placed(all, page.id, place) }, {
      onSuccess: () => {
        if (target?.kind === 'database') toast.undo(t.pages.becameRow(page.title || t.common.untitled, target.title || t.common.untitled), () => move.mutate({ id: page.id, place: back }))
      },
    })
  }
  // A branch under the pointer opens by itself after a moment.
  const inside = drop?.mark.edge === 'inside' ? drop.mark.id : null
  useEffect(() => {
    if (!inside) return
    const timer = setTimeout(() => setOpen(inside, true), 600)
    return () => clearTimeout(timer)
  }, [inside, setOpen])

  const row = (l: Line, tree: boolean) => (
    <TreeRow
      key={l.node.id} line={l} tree={tree} active={active === l.node.id} actions={actions} setOpen={setOpen} onMove={setMoving}
      mark={tree && drop?.mark.id === l.node.id ? drop.mark : undefined} faded={tree && dragged === l.node.id}
    />
  )
  const ghost = nodes?.find((n) => n.id === dragged)

  return (
    <div onKeyDown={walk(lines, setOpen)}>
      {favorites.length > 0 && (
        <NavGroup id="favorites" icon={Star} label={t.nav.favorites}>
          {favorites.map((node) => row({ node, depth: 0, open: false, parent: false, last: false }, false))}
        </NavGroup>
      )}
      <NavGroup id="pages" to="/pages" icon={FileText} label={t.nav.pages} empty={!isPending && !lines.length} add={{ label: t.nav.newPage, onClick: () => void actions.create() }}>
        {isPending ? [70, 52, 61].map((w) => <div key={w} className="flex h-7.5 items-center gap-2 px-2 touch:h-10"><Skeleton className="size-4" /><div className="skeleton h-3" style={{ width: `${w}%` }} /></div>) : (
          <DndContext accessibility={{ screenReaderInstructions: { draggable: t.pages.dragHint } }} sensors={sensors} collisionDetection={nearest} onDragStart={(e) => setDragged(String(e.active.id))} onDragMove={onMove} onDragOver={onMove} onDragEnd={() => finish(true)} onDragCancel={() => finish(false)}>
            <div ref={box}>{shown.slice(0, limit).map((l) => row(l, true))}{more}</div>
            <DragOverlay dropAnimation={null} zIndex={90}>
              {ghost && <div className="flex h-7.5 w-fit max-w-52 items-center gap-2 rounded-md bg-raised px-2 text-sm shadow-pop"><PageGlyph page={ghost} className="text-ink-3" /><span className="truncate">{ghost.title || t.common.untitled}</span></div>}
            </DragOverlay>
          </DndContext>
        )}
      </NavGroup>
      {moving && <MoveDialog page={moving} onClose={() => setMoving(null)} />}
    </div>
  )
}

/** The line under the pointer; above and below the list, the first or the last one. */
const nearest: CollisionDetection = (args) => {
  const hit = pointerWithin(args)
  if (hit.length || !args.pointerCoordinates) return hit
  const { y } = args.pointerCoordinates
  const rects = args.droppableContainers.map((c) => ({ id: c.id, rect: args.droppableRects.get(c.id)! })).filter((c) => c.rect)
  const best = rects.sort((a, b) => Math.abs(a.rect.top + a.rect.height / 2 - y) - Math.abs(b.rect.top + b.rect.height / 2 - y))[0]
  return best ? [{ id: best.id }] : []
}

/** Arrows walk through the tree, right and left open and fold it, as in a file manager. */
const walk = (lines: Line[], setOpen: (id: string, on: boolean) => void) => (e: KeyboardEvent<HTMLDivElement>) => {
  const from = (e.target as HTMLElement).closest<HTMLElement>('a[data-node]')
  if (!from) return
  const all = [...e.currentTarget.querySelectorAll<HTMLElement>('a[data-node]')]
  const go = (el?: HTMLElement) => { e.preventDefault(); el?.focus() }
  const line = lines.find((l) => l.node.id === from.dataset.node)
  if (e.key === 'ArrowDown') go(all[all.indexOf(from) + 1])
  else if (e.key === 'ArrowUp') go(all[all.indexOf(from) - 1])
  else if (e.key === 'ArrowRight' && line?.parent) { if (line.open) go(all[all.indexOf(from) + 1]); else { e.preventDefault(); setOpen(line.node.id, true) } }
  else if (e.key === 'ArrowLeft' && line) { if (line.open) { e.preventDefault(); setOpen(line.node.id, false) } else go(all.find((a) => a.dataset.node === line.node.parent_id)) }
}

function TreeRow({ line, tree, active, actions, setOpen, onMove, mark, faded }: {
  line: Line; tree: boolean; active: boolean; actions: ReturnType<typeof usePageActions>; setOpen: (id: string, on: boolean) => void
  onMove: (p: PageNode) => void; mark?: Drop['mark']; faded?: boolean
}) {
  const t = useT()
  const { node, depth, parent } = line
  const update = useUpdatePage()
  const [renaming, setRenaming] = useState(false)
  const [picking, setPicking] = useState(false)
  const drag = useDraggable({ id: node.id, disabled: !tree || renaming })
  const { setNodeRef } = useDroppable({ id: node.id, disabled: !tree })
  const add = (kind: 'page' | 'database') => {
    setOpen(node.id, true)
    void actions.create({ parent_id: node.id, kind, course_id: node.course_id, project_id: node.project_id })
  }
  const menu: MenuEntry[] = [
    node.kind === 'page' && { icon: Plus, label: t.pages.newInside, onSelect: () => add('page') },
    node.kind === 'page' && { icon: Table, label: t.pages.newDatabaseInside, onSelect: () => add('database') },
    node.kind === 'page' && { type: 'separator' },
    { icon: PencilSimple, label: t.common.rename, onSelect: () => setTimeout(() => setRenaming(true)) },
    { icon: Smiley, label: t.common.icon, onSelect: () => setTimeout(() => setPicking(true)) },
    { icon: Star, label: node.favorite ? t.pages.unfavorite : t.pages.favorite, onSelect: () => actions.favorite(node) },
    { type: 'separator' },
    { icon: CopySimple, label: t.common.duplicate, onSelect: () => void actions.duplicate(node) },
    { icon: Copy, label: t.pages.copyLink, onSelect: () => actions.copyLink(node) },
    { icon: FolderSimple, label: t.pages.move, onSelect: () => onMove(node) },
    { type: 'separator' },
    { icon: Trash, label: t.common.delete, danger: true, onSelect: () => void actions.remove(node) },
  ]
  const indent: CSSProperties = { paddingLeft: depth * INDENT }
  if (renaming) {
    return (
      <div style={indent}>
        <div className="flex h-7.5 items-center gap-2 rounded-md bg-canvas px-2 text-sm shadow-[inset_0_0_0_1.5px_var(--ink)] touch:h-10">
          <PageGlyph page={node} className="text-ink-3" />
          <input
            autoFocus defaultValue={node.title} aria-label={t.common.title} placeholder={t.common.untitled} className="min-w-0 flex-1 bg-transparent"
            onFocus={(e) => e.target.select()}
            onBlur={(e) => { setRenaming(false); if (e.target.value.trim() !== node.title) update.mutate({ id: node.id, title: e.target.value.trim() }) }}
            onKeyDown={(e) => {
              e.stopPropagation()
              if (e.key === 'Enter') e.currentTarget.blur()
              if (e.key === 'Escape') { e.currentTarget.value = node.title; e.currentTarget.blur() }
            }}
          />
        </div>
      </div>
    )
  }
  return (
    <ContextMenu items={menu}>
      <div ref={setNodeRef} style={indent} className={cx('relative', faded && 'opacity-40')}>
        {mark && mark.edge !== 'inside' && (
          <span className={cx('pointer-events-none absolute right-0 z-10 h-0.5 rounded-full bg-ink', mark.edge === 'top' ? '-top-px' : '-bottom-px')} style={{ left: mark.depth * INDENT + 6 }} />
        )}
        <div
          ref={drag.setNodeRef} {...drag.listeners}
          className={cx(
            'group/node flex h-7.5 min-w-0 items-center rounded-md pr-0.5 text-sm text-ink-2 transition-colors hover:bg-hover hover:text-ink touch:h-10',
            (active || mark?.edge === 'inside') && 'bg-active font-medium text-ink', mark?.edge === 'inside' && 'shadow-[inset_0_0_0_1.5px_var(--ink)]',
          )}
        >
          <NavLink
            to={`/p/${node.id}`} data-node={node.id} draggable={false} title={node.title || undefined} onPointerEnter={() => prefetchPage(node.id)}
            onKeyDown={(e) => { if (e.key === 'F2') { e.preventDefault(); setRenaming(true) } if (e.key === 'Delete') { e.preventDefault(); void actions.remove(node) } }}
            className="flex min-w-0 flex-1 items-center gap-2 self-stretch pl-2 outline-offset-[-2px]"
          >
            <PageGlyph page={node} className={active ? 'text-ink-2' : 'text-ink-3'} />
            <span className={cx('truncate', !node.title && 'text-ink-3')}>{node.title || t.common.untitled}</span>
          </NavLink>
          <span className="hidden items-center group-hover/node:flex has-aria-expanded:flex touch:hidden!">
            <Menu items={menu} align="start"><IconButton icon={DotsThree} size="sm" weight="bold" label={t.common.more} /></Menu>
            {tree && node.kind === 'page' && <IconButton icon={Plus} size="sm" label={t.pages.newInside} onClick={() => add('page')} />}
          </span>
          {tree && parent && (
            <button type="button" aria-expanded={line.open} aria-label={line.open ? t.common.showLess : t.pages.expand} onClick={() => setOpen(node.id, !line.open)} className="grid size-6 shrink-0 place-items-center rounded-md text-ink-4 hover:text-ink touch:size-9">
              <CaretRight size={10} weight="bold" className={cx('transition-transform', line.open && 'rotate-90')} />
            </button>
          )}
        </div>
        <IconGrid open={picking} onOpenChange={setPicking} value={node.icon} onChange={(icon) => update.mutate({ id: node.id, icon })} />
      </div>
    </ContextMenu>
  )
}

/** Opened from a menu instead of a button. */
function IconGrid({ open, onOpenChange, value, onChange }: { open: boolean; onOpenChange: (o: boolean) => void; value: string; onChange: (icon: string) => void }) {
  if (!open) return null
  return (
    <Popover open onOpenChange={onOpenChange} anchor={<span className="pointer-events-none absolute inset-0" />} className="w-71 p-3">
      <IconChoice value={value} onPick={(icon) => { onChange(icon); onOpenChange(false) }} />
    </Popover>
  )
}
