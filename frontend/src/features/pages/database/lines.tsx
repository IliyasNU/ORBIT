import { ArrowBendDownRight, ArrowSquareOut, ArrowUp, ArrowDown, CaretRight, Copy, CopySimple, DotsSixVertical, Plus, SidebarSimple, SlidersHorizontal, Trash } from '@phosphor-icons/react'
import { AnimatePresence } from 'motion/react'
import * as motion from 'motion/react-m'
import { type MouseEvent, type PointerEvent, type ReactNode, type RefObject, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { resolveRow, type Row, type Schema, type Values, type View } from '@/api/pages'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { spring } from '@/lib/motion'
import { Button, IconButton, type MenuEntry, Popover, toast } from '@/ui'
import { drag, SETTLE } from './drag'
import { gapIn, glides, type Group, groupRows, holdPlace, type Line, linesOf, placeIn, rangeOf, shiftOf } from './logic'
import { type Actions, useClosed } from './model'
import { fieldsOf, FieldList } from './panels'
import { Box, Chip } from './values'

export type ViewProps = {
  db: Actions; schema: Schema; view: View
  /** What the view shows, in its order, and everything there is. */
  rows: Row[]; all: Row[]; pending: boolean
  today: string
  /** Changes whenever other rows or another order were asked for. */
  basis: string
  selected: ReadonlySet<string>; select: (keys: Iterable<string>) => void; selecting: boolean
  opened: string | null; open: (key: string | null, fresh?: boolean) => void; openPage: (key: string) => void
  add: (values?: Values, after?: string, title?: string) => string
  /** Said when there are no rows to show. */
  nothing: ReactNode
  /** The button above the view adds in the way of the view. */
  handle: RefObject<{ add: () => void } | null>
  onFilter: (id: string) => void
}

type Moving = { key: string; from: number; gap: number; landing: boolean }

/** Lines of a table or a list: groups, a window for scrolling through many, and dragging into another place. */
export function useLines({ db, schema, view, rows, all, basis, pending, held, size, scroller, keep }: Pick<ViewProps, 'db' | 'schema' | 'view' | 'rows' | 'all' | 'basis' | 'pending'> & {
  /** The row being worked in: it stays where it is until it is left. */
  held: string | null
  size: { row: number; group: number; add: number }; scroller: RefObject<HTMLDivElement | null>
  /** A line that is drawn even when it is out of sight, because it is being typed in. */
  keep: string | null
}) {
  const t = useT()
  const [closed, toggle] = useClosed(view.id)
  const prop = schema.properties.find((p) => p.id === view.group && (p.type === 'select' || p.type === 'checkbox'))
  const memory = useRef<{ basis: string; order: string[] }>({ basis, order: [] })
  const shown = useMemo(() => (held && memory.current.basis === basis ? holdPlace(rows, memory.current.order, all.find((r) => r.key === held)) : rows), [rows, held, basis, all])
  useEffect(() => { memory.current = { basis, order: shown.map((r) => r.key) } }, [shown, basis])

  const { row: rowSize, group: groupSize, add: addSize } = size
  const { lines, height } = useMemo(() => linesOf(groupRows(shown, prop), !!prop, closed, { row: rowSize, group: groupSize, add: addSize }), [shown, prop, closed, rowSize, groupSize, addSize])
  const from = pending ? 'pending' : basis
  const [last, setLast] = useState({ lines, from, glide: false })
  if (last.lines !== lines || last.from !== from) setLast({ lines, from, glide: last.from === from && glides(last.lines.map((l) => l.key), lines.map((l) => l.key)) })

  const [range, setRange] = useState<[number, number]>([0, 32])
  useLayoutEffect(() => {
    const el = scroller.current
    if (!el) return
    const update = () => {
      el.toggleAttribute('data-aside', el.scrollLeft > 0)
      const next = rangeOf(lines, el.scrollTop, el.clientHeight, 12)
      setRange((old) => (old[0] === next[0] && old[1] === next[1] ? old : next))
    }
    update()
    el.addEventListener('scroll', update, { passive: true })
    const watch = new ResizeObserver(update)
    watch.observe(el)
    return () => { el.removeEventListener('scroll', update); watch.disconnect() }
  }, [lines, scroller])

  const [moving, setMoving] = useState<Moving | null>(null)
  const sorted = view.sort.length > 0
  const removeSort = () => void db.patchView(view.id, { sort: [] })
  const grab = (e: PointerEvent, key: string) => {
    const box = scroller.current!
    const from = lines.findIndex((l) => l.key === key)
    const line = lines[from]
    const el = box.querySelector<HTMLElement>(`[data-key="${CSS.escape(key)}"]`)
    if (!line || !el) return
    if (sorted) {
      let said = false
      drag(e, { move: () => { if (!said) { said = true; toast.action(t.databases.sorted, t.databases.removeSort, removeSort) } }, end: () => undefined })
      return
    }
    const zero = () => el.parentElement!.getBoundingClientRect().top
    const hold = e.clientY - zero() - line.at
    const put = (y: number) => { el.style.transform = `translateY(${y}px)` }
    let gap = from
    drag(e, {
      scroll: () => [[box, 'y']],
      start: () => setMoving({ key, from, gap, landing: false }),
      move(p) {
        const y = Math.max(-8, Math.min(height, p.y - zero() - hold))
        put(y)
        const next = gapIn(lines, y > line.at ? y + line.size : y)
        if (next !== gap) { gap = next; setMoving({ key, from, gap, landing: false }) }
      },
      end(done) {
        const place = done && gap !== from && gap !== from + 1 ? placeIn(lines, from, gap) : null
        if (!place) gap = from
        setMoving({ key, from, gap, landing: true })
        requestAnimationFrame(() => put(gap > from ? (lines[gap]?.at ?? height) - line.size : lines[gap]!.at))
        setTimeout(() => {
          flushSync(() => {
            setMoving(null)
            if (!place) return
            const { group, ...anchor } = place
            const regroup = prop && line.group.key !== group.key ? { [prop.id]: group.value } : undefined
            void db.move(key, anchor, regroup)
          })
        }, SETTLE + 20)
      },
    })
  }

  const drawn = useMemo(() => {
    const [a, b] = range
    const list = lines.slice(a, b).map((line, i) => ({ line, index: a + i }))
    for (const key of [keep, moving?.key]) {
      if (!key || list.some((x) => x.line.key === key)) continue
      const index = lines.findIndex((l) => l.key === key)
      if (index >= 0) list.push({ line: lines[index]!, index })
    }
    return list
  }, [lines, range, keep, moving?.key])

  return {
    lines, height, drawn, moving, grab, toggle, prop, sorted,
    /** Lines slide to their places after small changes and while another one is carried over them. */
    glide: last.glide || !!moving,
    at: (line: Line, index: number) => line.at + (moving && index !== moving.from ? shiftOf(index, moving.from, moving.gap, lines[moving.from]!.size) : 0),
    order: useMemo(() => lines.flatMap((l) => (l.kind === 'row' ? [l.row] : [])), [lines]),
  }
}

/** Class of an absolutely placed line. */
export const placed = (glide: boolean, carried?: Moving | null) => cx(
  'absolute inset-x-0 top-0', carried ? 'z-20 rounded-lg bg-raised shadow-pop' : '', carried?.landing || (glide && !carried) ? 'transition-transform duration-170 ease-out' : '',
)

export function GroupLabel({ group, className }: { group: Group; className?: string }) {
  const t = useT()
  if (group.option) return <Chip option={group.option} className={className} />
  if (typeof group.value === 'boolean') return <span className={cx('flex items-center gap-1.5', className)}><Box on={group.value} />{group.value ? t.databases.checked : t.databases.unchecked}</span>
  return <span className={cx('text-ink-2', className)}>{t.databases.noValue}</span>
}

export function GroupLine({ line, onToggle, inset }: { line: Line & { kind: 'group' }; onToggle: (key: string) => void; inset: number }) {
  return (
    <button type="button" aria-expanded={line.open} onClick={() => onToggle(line.group.key)} style={{ paddingLeft: inset }} className="group/head sticky left-0 flex h-full w-fit items-end gap-1.5 pb-2 pr-4 outline-offset-[-2px]">
      <span className="grid size-5 place-items-center rounded-sm text-ink-3 transition-colors group-hover/head:bg-hover group-hover/head:text-ink"><CaretRight size={12} weight="bold" className={cx('transition-transform duration-150', line.open && 'rotate-90')} /></span>
      <GroupLabel group={line.group} />
      <span className="text-sm text-ink-3 tabular-nums">{line.group.rows.length.toLocaleString()}</span>
    </button>
  )
}

export function AddLine({ onAdd, inset }: { onAdd: () => void; inset: number }) {
  const t = useT()
  return (
    <button type="button" onClick={onAdd} className="group/add flex size-full items-center text-left text-ink-3 outline-offset-[-2px] transition-colors hover:text-ink">
      <span style={{ paddingLeft: inset }} className="sticky left-0 flex items-center gap-2"><Plus size={14} />{t.databases.newEntry}</span>
    </button>
  )
}

/** Handle and checkbox in the margin; they appear when the line is pointed at. */
export function Margin({ row, selected, selecting, width, onGrab, onCheck, touch }: {
  row: string; selected: boolean; selecting: boolean; width: number; onGrab: (e: PointerEvent, key: string) => void; onCheck: (key: string, shift: boolean) => void; touch: boolean
}) {
  const t = useT()
  if (touch) {
    return selecting ? (
      <button type="button" role="checkbox" aria-checked={selected} aria-label={t.databases.selectRow} onClick={() => onCheck(row, false)} style={{ width }} className="grid shrink-0 place-items-center"><Box on={selected} className="size-5!" /></button>
    ) : <span style={{ width }} className="shrink-0" />
  }
  return (
    <span style={{ width }} className="flex shrink-0 items-center justify-end">
      <button
        type="button" tabIndex={-1} aria-label={t.databases.rowMenu} onPointerDown={(e) => onGrab(e, row)}
        onClick={(e: MouseEvent) => { const r = e.currentTarget.getBoundingClientRect(); e.currentTarget.dispatchEvent(new window.MouseEvent('contextmenu', { bubbles: true, clientX: r.left, clientY: r.bottom + 2 })) }}
        className="grid h-6 w-3.5 cursor-grab touch-none place-items-center rounded-sm text-ink-4 opacity-0 hover:bg-hover hover:text-ink-2 group-hover/row:opacity-100"
      >
        <DotsSixVertical size={14} weight="bold" />
      </button>
      <button
        type="button" role="checkbox" tabIndex={-1} aria-checked={selected} aria-label={t.databases.selectRow} onClick={(e) => onCheck(row, e.shiftKey)}
        className={cx('grid h-full w-5 place-items-center', !selected && !selecting && 'opacity-0 group-hover/row:opacity-100')}
      >
        <Box on={selected} className="size-3.5!" />
      </button>
    </span>
  )
}

/** Marks rows one by one or, with Shift, up to the last one that was marked. */
export function useMarks({ selected, select, order }: { selected: ReadonlySet<string>; select: (keys: Iterable<string>) => void; order: Row[] }) {
  const last = useRef<string | null>(null)
  return (key: string, shift: boolean) => {
    const next = new Set(selected)
    const [a, b] = [order.findIndex((r) => r.key === last.current), order.findIndex((r) => r.key === key)]
    if (shift && a >= 0 && b >= 0) for (const r of order.slice(Math.min(a, b), Math.max(a, b) + 1)) next.add(r.key)
    else if (!next.delete(key)) next.add(key)
    last.current = key
    select(next)
  }
}

/** What can be done with a row, from its handle, the right mouse button or the panel. */
export function useRowMenu({ db, view, open, openPage, selected, select }: Pick<ViewProps, 'db' | 'view' | 'open' | 'openPage' | 'selected' | 'select'>) {
  const t = useT()
  return (key: string | null, more: { insert?: (after: string | undefined, before: string) => void; move?: (by: 1 | -1) => void; extra?: MenuEntry[]; panel?: boolean } = {}): MenuEntry[] => {
    if (!key) return []
    if (selected.has(key) && selected.size > 1) {
      return [
        { type: 'label', label: t.databases.selected(selected.size) },
        { icon: Trash, label: t.common.delete, danger: true, onSelect: () => { void db.remove([...selected]); select([]) } },
      ]
    }
    return [
      !more.panel && { icon: SidebarSimple, label: t.databases.openEntry, onSelect: () => open(key) },
      { icon: ArrowSquareOut, label: t.databases.openPage, onSelect: () => openPage(key) },
      { icon: Copy, label: t.databases.copyLink, onSelect: () => void resolveRow(key).then((id) => navigator.clipboard.writeText(`${location.origin}/p/${id}`)).then(() => toast.show(t.common.copied)) },
      { type: 'separator' },
      ...(more.extra ?? []),
      more.insert && !view.sort.length && { icon: ArrowBendDownRight, label: t.databases.insertBelow, onSelect: () => more.insert!(key, key) },
      more.move && !view.sort.length && { icon: ArrowUp, label: t.databases.moveUp, onSelect: () => more.move!(-1) },
      more.move && !view.sort.length && { icon: ArrowDown, label: t.databases.moveDown, onSelect: () => more.move!(1) },
      { icon: CopySimple, label: t.common.duplicate, onSelect: () => void db.duplicate(key) },
      { type: 'separator' },
      { icon: Trash, label: t.common.delete, danger: true, onSelect: () => { if (more.panel) open(null); void db.remove([key]) } },
    ]
  }
}

/** Appears while rows are selected; `setter` draws the editor for one property. */
export function SelectionBar({ db, schema, keys, onClear, setter }: { db: Actions; schema: Schema; keys: string[]; onClear: () => void; setter: (id: string, onDone: () => void) => ReactNode }) {
  const t = useT()
  const [open, setOpen] = useState(false)
  const [field, setField] = useState<string | null>(null)
  const fields = fieldsOf(schema, t).filter((f) => f.prop)
  return (
    <AnimatePresence>
      {keys.length > 0 && (
        <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 10 }} transition={spring} className="absolute inset-x-0 bottom-5 z-30 mx-auto flex w-max max-w-[calc(100%-24px)] items-center gap-0.5 rounded-xl bg-raised p-1.5 shadow-pop">
          <span className="px-2.5 text-ink-2 tabular-nums">{t.databases.selected(keys.length)}</span>
          {fields.length > 0 && (
            <Popover open={open} onOpenChange={(o) => { setOpen(o); if (o) setField(null) }} side="top" className="overflow-hidden p-0" trigger={<IconButton icon={SlidersHorizontal} label={t.databases.setValue} tooltipSide="top" />}>
              {field ? setter(field, () => setOpen(false)) : <FieldList fields={fields} title={t.databases.setValue} onPick={(f) => setField(f.id)} />}
            </Popover>
          )}
          <IconButton icon={Trash} label={t.common.delete} tooltipSide="top" onClick={() => { void db.remove(keys); onClear() }} />
          <span className="mx-1 h-5 w-px bg-line" />
          <Button size="sm" variant="ghost" onClick={onClear}>{t.databases.clearSelection}</Button>
        </motion.div>
      )}
    </AnimatePresence>
  )
}
