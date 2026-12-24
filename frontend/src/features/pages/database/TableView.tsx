import { ArrowDown, ArrowUp, FileText, Plus, SidebarSimple } from '@phosphor-icons/react'
import { type CSSProperties, type KeyboardEvent, memo, type MouseEvent, type PointerEvent, useEffect, useImperativeHandle, useLayoutEffect, useMemo, useRef, useState } from 'react'
import type { Prop, Row, Value as Raw } from '@/api/pages'
import { useLocale, useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { toDate, useFormat } from '@/lib/format'
import { useMediaQuery } from '@/lib/media'
import { ContextMenu, Glyph, Menu, type MenuEntry, Popover, Skeleton, toast, useCompact } from '@/ui'
import { drag } from './drag'
import { CellEditor, CellSheet, type Leave, TextEditor } from './editors'
import { AddLine, GroupLine, Margin, placed, useLines, useMarks, useRowMenu, type ViewProps } from './lines'
import { type Cell, type Group, isEmpty, type Kind, MIN_WIDTH, plain, step, toTsv, widthOf } from './logic'
import { type Actions, type Change, type Spot, useStable } from './model'
import { NewProperty, PropertyPanel } from './panels'
import { Box, dateText, TYPE_ICON, Value } from './values'

type Column = { id: string; kind: Kind; name: string; prop?: Prop }
const HEAD = 34
const cellText = (row: Row, col: Column) => (col.prop ? plain(col.prop, row.properties[col.id]) : row.title)

/** A table with the feel of a spreadsheet: every cell is reached and edited from the keyboard. */
export function TableView(props: ViewProps) {
  const { db, schema, view, all, pending, today, selected, select, selecting, opened, open, add, nothing, handle, onFilter } = props
  const t = useT()
  const f = useFormat()
  const comma = useLocale() === 'ru'
  const compact = useCompact()
  const touch = useMediaQuery('(hover: none)')
  const scroller = useRef<HTMLDivElement>(null)
  const [at, setAt] = useState<Spot | null>(null)
  const [anchor, setAnchor] = useState<Spot | null>(null)
  const [edit, setEdit] = useState<{ seed?: string } | null>(null)
  const [sheet, setSheet] = useState<Spot | null>(null)
  const [menuRow, setMenuRow] = useState<string | null>(null)
  const [panel, setPanel] = useState<string | null>(null)
  const [adding, setAdding] = useState<number | null>(null)
  const [carried, setCarried] = useState<{ index: number; gap: number } | null>(null)
  const ghost = useRef<HTMLDivElement>(null)
  const fresh = useRef<{ key: string; values: string } | null>(null)
  const follow = useRef(false)
  const dragged = useRef(false)

  const row = touch ? 44 : 36
  const { lines, height, drawn, moving, grab, toggle, glide, at: placeOf, order, prop: by } = useLines({
    ...props, held: at?.row ?? null, keep: edit ? (at?.row ?? null) : null, scroller, size: { row, group: touch ? 52 : 46, add: row },
  })
  const cols = useMemo<Column[]>(() => [{ id: 'title', kind: 'title', name: t.databases.name }, ...schema.properties.filter((p) => !view.hidden.includes(p.id)).map((p) => ({ id: p.id, kind: p.type, name: p.name, prop: p }))], [schema, view.hidden, t])
  const widths = cols.map((c) => (c.id === 'title' && compact ? Math.min(widthOf(view, c.id, c.kind), 176) : widthOf(view, c.id, c.kind)))
  const margin = compact ? (selecting ? 44 : 8) : 32
  const template = (list: number[]) => `${list.map((w, i) => `${i ? w : w + margin}px`).join(' ')} minmax(${compact ? 56 : 96}px, 1fr)`
  const index = useMemo(() => new Map(order.map((r, i) => [r.key, i])), [order])
  const cell = (s: Spot | null): Cell | null => {
    const [r, c] = [s ? index.get(s.row) : undefined, s ? cols.findIndex((x) => x.id === s.col) : -1]
    return r === undefined || c < 0 ? null : { row: r, col: c }
  }
  const here = cell(at)
  const other = cell(anchor) ?? here
  const range = here && other ? { r0: Math.min(here.row, other.row), r1: Math.max(here.row, other.row), c0: Math.min(here.col, other.col), c1: Math.max(here.col, other.col) } : null
  const many = !!range && (range.r1 > range.r0 || range.c1 > range.c0)
  const mark = useMarks({ selected, select, order })
  const rowMenu = useRowMenu(props)

  // -- moving around ---------------------------------------------------------------------------------------------
  useLayoutEffect(() => {
    const el = scroller.current
    const line = follow.current && at && lines.find((l) => l.key === at.row)
    if (!el || !line) return
    follow.current = false
    const space = el.clientHeight - HEAD
    if (line.at < el.scrollTop) el.scrollTop = line.at
    else if (line.at + line.size > el.scrollTop + space) el.scrollTop = line.at + line.size - space
    const c = cols.findIndex((x) => x.id === at.col)
    if (c < 1) return
    const frozen = margin + widths[0]!
    const left = margin + widths.slice(0, c).reduce((a, b) => a + b, 0)
    if (left - frozen < el.scrollLeft) el.scrollLeft = left - frozen
    else if (left + widths[c]! > el.scrollLeft + el.clientWidth) el.scrollLeft = left + widths[c]! - el.clientWidth
  })
  const go = (to: Cell | null, extend = false) => {
    if (!to || !order[to.row]) return
    const spot = { row: order[to.row]!.key, col: cols[to.col]!.id }
    follow.current = true
    setAt(spot)
    if (!extend) setAnchor(spot)
  }
  const start = (s: Spot, seed?: string) => {
    const col = cols.find((c) => c.id === s.col)
    const r = order[index.get(s.row) ?? -1]
    if (!col || !r) return
    if (col.kind === 'checkbox') { if (seed === undefined) void db.set(s.row, s.col, r.properties[s.col] !== true); return }
    if (touch) { if (col.kind === 'title') open(s.row); else setSheet(s); return }
    follow.current = true
    setAt(s)
    setAnchor(s)
    setEdit({ seed })
  }

  // -- adding ----------------------------------------------------------------------------------------------------
  const startNew = (group?: Group, after?: string) => {
    const values = group && by ? { [by.id]: group.value } : {}
    const key = add(values, after ?? (by && !view.sort.length ? group?.rows.at(-1)?.key : undefined))
    if (touch) { open(key, true); return }
    fresh.current = { key, values: JSON.stringify(db.rows().find((r) => r.key === key)?.properties ?? {}) }
    select([])
    follow.current = true
    setAt({ row: key, col: 'title' })
    setAnchor({ row: key, col: 'title' })
    setEdit({})
  }
  useImperativeHandle(handle, () => ({ add: () => startNew(by ? lines.findLast((l) => l.kind === 'add')?.group : undefined) }))
  /** A new row that was left without a word is taken back. */
  const abandon = (key: string) => {
    const r = db.rows().find((x) => x.key === key)
    const empty = fresh.current?.key === key && r && !r.title && JSON.stringify(r.properties) === fresh.current.values
    if (fresh.current?.key === key) fresh.current = null
    if (!empty) return false
    void db.discard(key)
    return true
  }

  const act = useStable({
    leave(how: Leave, text?: string) {
      if (!at) return
      setEdit(null)
      const isNew = fresh.current?.key === at.row && at.col === 'title'
      if (how === 'away') {
        // Going on to another cell of the same new row keeps it.
        if (isNew && !text?.trim()) setTimeout(() => { if (!scroller.current?.contains(document.activeElement) || !document.querySelector(`[data-key="${CSS.escape(at.row)}"] [data-focus]`)) abandon(at.row) })
        return
      }
      scroller.current?.focus({ preventScroll: true })
      if (isNew && !text?.trim() && how !== 'right') {
        const above = order[(index.get(at.row) ?? 0) - 1]
        if (abandon(at.row)) { const spot = above ? { row: above.key, col: 'title' } : null; setAt(spot); setAnchor(spot) }
        return
      }
      // Writing one title after another: Enter goes straight to the next new row.
      if (isNew && how === 'down') {
        const line = lines.find((l) => l.key === at.row)
        const last = line?.group.rows.at(-1)?.key === at.row || view.sort.length > 0
        if (last) { startNew(by ? line?.group : undefined, by && !view.sort.length ? at.row : undefined); return }
      }
      const key = { down: 'Enter', up: 'ArrowUp', right: 'Tab', left: 'BackTab', stay: '' }[how]
      const from = cell(at)
      if (key && from) go(step(from, key, order.length, cols.length))
    },
    save: (key: string, col: string, value: Raw) => void db.set(key, col, value),
    grab, check: mark, open: (key: string) => open(key),
  })

  // -- clipboard and keys ----------------------------------------------------------------------------------------
  const cells = () => {
    if (selected.size) return { rows: order.filter((r) => selected.has(r.key)), cols }
    return range ? { rows: order.slice(range.r0, range.r1 + 1), cols: cols.slice(range.c0, range.c1 + 1) } : null
  }
  const clear = () => {
    const area = cells()
    if (!area) return
    const changes = area.rows.flatMap((r): Change[] => {
      const values = Object.fromEntries(area.cols.filter((c) => c.prop && !isEmpty(r.properties[c.id])).map((c) => [c.id, null]))
      const title = area.cols.some((c) => !c.prop) && r.title ? '' : undefined
      return title === undefined && !Object.keys(values).length ? [] : [{ key: r.key, title, values }]
    })
    const count = changes.reduce((n, c) => n + Object.keys(c.values!).length + (c.title === undefined ? 0 : 1), 0)
    if (!count) return
    void db.edit(changes)
    if (count > 1) toast.undo(t.databases.cleared(count), () => db.undo())
  }
  const copy = (e: ClipboardEvent, cut: boolean) => {
    const area = cells()
    if (!area || !e.clipboardData) return
    e.preventDefault()
    e.clipboardData.setData('text/plain', toTsv(area.rows.map((r) => area.cols.map((c) => (comma && c.kind === 'number' ? cellText(r, c).replace('.', ',') : cellText(r, c))))))
    if (cut) clear()
  }
  const paste = async (e: ClipboardEvent) => {
    const text = e.clipboardData?.getData('text/plain')
    if (!range || !text) return
    e.preventDefault()
    const out = await db.paste(text, order, cols, { row: range.r0, col: range.c0 }, { row: range.r1, col: range.c1 }, toDate(today), (after) => add({}, after))
    if (out.count > 1) toast.undo(t.databases.pasted(out.count), out.undo)
  }
  const clip = useStable({ copy, paste })
  useEffect(() => {
    // Without selected text these events go to the document, whatever has the focus.
    const on = (e: ClipboardEvent) => {
      if (document.activeElement !== scroller.current) return
      if (e.type === 'paste') void clip.paste(e)
      else clip.copy(e, e.type === 'cut')
    }
    const types = ['copy', 'cut', 'paste'] as const
    for (const type of types) document.addEventListener(type, on)
    return () => { for (const type of types) document.removeEventListener(type, on) }
  }, [clip])
  const onKey = (e: KeyboardEvent) => {
    if (e.target !== e.currentTarget) return
    const mod = e.metaKey || e.ctrlKey
    const used = () => { e.preventDefault(); e.stopPropagation() }
    if (mod && e.code === 'KeyZ') { used(); if (e.shiftKey) db.redo(); else db.undo(); return }
    if (mod && e.code === 'KeyA') { used(); select(order.map((r) => r.key)); return }
    if (e.key === 'Escape') {
      if (many || selected.size) { used(); setAnchor(at); select([]) } else if (at) { if (!opened) { used(); setAt(null); setAnchor(null) } }
      return
    }
    if (!here || !at) { if (['ArrowDown', 'ArrowRight', 'Tab'].includes(e.key) && !e.shiftKey && order.length) { used(); go({ row: 0, col: 0 }) } return }
    if (e.altKey && (e.key === 'ArrowUp' || e.key === 'ArrowDown')) { used(); shiftRow(at.row, e.key === 'ArrowDown' ? 1 : -1); return }
    if (mod && e.key === 'Enter') { used(); open(at.row); return }
    if (mod && e.key.startsWith('Arrow')) {
      used()
      const to = { ArrowUp: { row: 0, col: here.col }, ArrowDown: { row: order.length - 1, col: here.col }, ArrowLeft: { row: here.row, col: 0 }, ArrowRight: { row: here.row, col: cols.length - 1 } }[e.key as 'ArrowUp']
      go(to, e.shiftKey)
      return
    }
    if (mod) return
    if (e.key === 'Backspace' || e.key === 'Delete') { used(); if (selected.size) { void db.remove([...selected]); select([]) } else clear(); return }
    if (e.key === ' ') { used(); if (e.shiftKey) mark(at.row, false); else if (cols[here.col]!.kind === 'checkbox') start(at); else open(at.row); return }
    if (e.key === 'Enter' || e.key === 'F2') { used(); start(at); return }
    const to = step(here, e.key === 'Tab' && e.shiftKey ? 'BackTab' : e.key, order.length, cols.length)
    if (to || e.key === 'Tab') { if (to) { used(); go(to, e.shiftKey && e.key.startsWith('Arrow')) } return }
    if (e.key.length === 1 && !e.altKey) { used(); start(at, e.key) }
  }
  const shiftRow = (key: string, dir: 1 | -1) => {
    if (view.sort.length) { toast.action(t.databases.sorted, t.databases.removeSort, () => void db.patchView(view.id, { sort: [] })); return }
    const next = order[(index.get(key) ?? 0) + dir]
    const same = (r?: Row) => !by || lines.find((l) => l.key === r?.key)?.group.key === lines.find((l) => l.key === key)?.group.key
    if (next && same(next)) { follow.current = true; void db.move(key, dir > 0 ? { after: next.key } : { before: next.key }) }
  }

  // -- pointer ---------------------------------------------------------------------------------------------------
  const spotAt = (target: EventTarget | null): Spot | null => {
    const c = (target as Element | null)?.closest?.<HTMLElement>('[data-col]')
    const r = c?.closest<HTMLElement>('[data-key]')
    return c && r ? { row: r.dataset.key!, col: c.dataset.col! } : null
  }
  const busy = (target: EventTarget) => !!(target as Element).closest('button,a,textarea,input')
  const onDown = (e: PointerEvent) => {
    const s = e.button === 0 && e.pointerType === 'mouse' && !busy(e.target) ? spotAt(e.target) : null
    if (!s) return
    e.preventDefault()
    scroller.current?.focus({ preventScroll: true })
    dragged.current = e.shiftKey && !!at
    setAt(s)
    if (dragged.current) return
    setAnchor(s)
    const over = (m: globalThis.PointerEvent) => {
      const to = spotAt(document.elementFromPoint(m.clientX, m.clientY))
      if (!to || (!dragged.current && to.row === s.row && to.col === s.col)) return
      dragged.current = true
      setAt(to)
    }
    window.addEventListener('pointermove', over)
    window.addEventListener('pointerup', () => window.removeEventListener('pointermove', over), { once: true })
  }
  const onClick = (e: MouseEvent) => {
    if (busy(e.target) || dragged.current) { dragged.current = false; return }
    const s = spotAt(e.target)
    if (!s) return
    if (touch && selecting) mark(s.row, false)
    else start(s)
  }

  // -- columns ---------------------------------------------------------------------------------------------------
  const edges = widths.reduce<number[]>((list, w) => [...list, list.at(-1)! + w], [margin])
  const carry = (e: PointerEvent, i: number) => {
    const el = scroller.current!
    let gap = i
    drag(e, {
      scroll: () => [[el, 'x']],
      start: () => { setPanel(null); setCarried({ index: i, gap }) },
      move(p) {
        if (ghost.current) ghost.current.style.transform = `translate(${p.x + 10}px, ${p.y + 8}px)`
        const x = p.x - el.getBoundingClientRect().left + el.scrollLeft
        let next = widths.findIndex((w, n) => n > 0 && x < edges[n]! + w / 2)
        if (next < 0) next = cols.length
        if (next !== gap) { gap = next; setCarried({ index: i, gap }) }
      },
      end(done) {
        setCarried(null)
        if (!done || gap === i || gap === i + 1) return
        const place = (id: string) => schema.properties.findIndex((p) => p.id === id)
        void db.moveProp(place(cols[i]!.id), gap < cols.length ? place(cols[gap]!.id) : place(cols.at(-1)!.id) + 1)
      },
    })
  }
  const resize = (e: PointerEvent, i: number) => {
    e.preventDefault()
    e.stopPropagation()
    let w = widths[i]!
    const from = e.clientX - w
    const move = (m: globalThis.PointerEvent) => {
      w = Math.round(Math.max(MIN_WIDTH, Math.min(900, m.clientX - from)))
      scroller.current?.style.setProperty('--cols', template(widths.map((x, n) => (n === i ? w : x))))
    }
    const up = () => {
      window.removeEventListener('pointermove', move)
      document.body.style.cursor = ''
      if (w !== widths[i]) void db.patchView(view.id, (v) => ({ widths: { ...v.widths, [cols[i]!.id]: w } }))
    }
    document.body.style.cursor = 'col-resize'
    window.addEventListener('pointermove', move)
    window.addEventListener('pointerup', up, { once: true })
  }
  /** As wide as the longest value. */
  const fit = (i: number) => {
    const c = cols[i]!
    const pen = document.createElement('canvas').getContext('2d')!
    const measure = (s: string, font = 400) => { pen.font = `${font} 14px "Golos Text Variable"`; return pen.measureText(s).width }
    const chips = c.kind === 'select' || c.kind === 'multi_select'
    const text = (r: Row) => (c.kind === 'date' ? dateText(f, r.properties[c.id]) : c.kind === 'number' ? f.number(Number(r.properties[c.id] ?? 0), 8) : cellText(r, c))
    const longest = order.reduce((max, r) => { const s = text(r); return Math.max(max, measure(s, c.prop ? 400 : 500) + (chips ? 12 + 10 * (s.split(', ').length - 1) : 0) + (!c.prop && (r.icon || r.has_content) ? 24 : 0)) }, measure(c.name) + 26)
    void db.patchView(view.id, (v) => ({ widths: { ...v.widths, [c.id]: Math.round(Math.max(MIN_WIDTH, Math.min(560, longest + 20))) } }))
  }

  const sortOf = (id: string) => view.sort.find((s) => s.prop === id)?.dir
  const titleMenu: MenuEntry[] = (['asc', 'desc'] as const).map((dir) => ({ type: 'check', icon: dir === 'asc' ? ArrowUp : ArrowDown, label: t.databases[dir], checked: sortOf('title') === dir, onSelect: () => void db.patchView(view.id, { sort: sortOf('title') === dir ? [] : [{ prop: 'title', dir }] }) }))
  const headClass = 'flex h-full min-w-0 flex-1 select-none items-center gap-1.5 px-2 text-left text-sm text-ink-3 outline-offset-[-2px] transition-colors hover:text-ink aria-expanded:text-ink'
  const allOn = order.length > 0 && order.every((r) => selected.has(r.key))
  const sheetProp = sheet && schema.properties.find((p) => p.id === sheet.col)
  const sheetRow = sheet && all.find((r) => r.key === sheet.row)

  return (
    <div
      ref={scroller} role="grid" tabIndex={0} aria-rowcount={order.length + 1} aria-colcount={cols.length} aria-label={view.name} aria-activedescendant={at ? `cell-${at.row}-${at.col}` : undefined}
      onKeyDown={onKey}
      className="group/grid relative min-h-0 flex-1 overflow-auto overscroll-x-contain outline-none [scrollbar-gutter:auto]" style={{ '--cols': template(widths) } as CSSProperties}
    >
      <div className="relative min-h-full w-max min-w-full pb-16">
        <div role="row" className="sticky top-0 z-20 grid bg-canvas shadow-[0_1px_0_var(--line)]" style={{ gridTemplateColumns: 'var(--cols)', gridTemplateRows: `${HEAD}px`, height: HEAD }}>
          {cols.map((c, i) => {
            const I = TYPE_ICON[c.kind]
            const dir = sortOf(c.id)
            const label = <><I size={14} className="shrink-0" /><span className="truncate">{c.name}</span>{dir && (dir === 'asc' ? <ArrowUp size={12} className="shrink-0" /> : <ArrowDown size={12} className="shrink-0" />)}</>
            return (
              <div key={c.id} role="columnheader" aria-sort={dir ? (dir === 'asc' ? 'ascending' : 'descending') : undefined} className={cx('group/col relative flex min-w-0', i === 0 && 'sticky left-0 z-10 bg-canvas group-data-aside/grid:shadow-[1px_0_0_var(--line)]', carried?.index === i && 'opacity-40')}>
                {i === 0 ? (
                  <>
                    {compact ? <span style={{ width: margin }} className="shrink-0" /> : (
                      <span style={{ width: margin }} className="flex shrink-0 items-center justify-end">
                        <button type="button" role="checkbox" tabIndex={-1} aria-checked={allOn} aria-label={t.databases.selectAll} onClick={() => select(allOn ? [] : order.map((r) => r.key))} className={cx('grid h-full w-5 place-items-center', !selected.size && 'opacity-0 group-hover/col:opacity-100')}><Box on={allOn} some={selected.size > 0} className="size-3.5!" /></button>
                      </span>
                    )}
                    <Menu align="start" items={[...titleMenu, { type: 'separator' }, { icon: TYPE_ICON.title, label: t.databases.filterBy, onSelect: () => onFilter('title') }]}><button type="button" tabIndex={-1} className={headClass}>{label}</button></Menu>
                  </>
                ) : (
                  <Popover
                    open={panel === c.id} onOpenChange={(o) => setPanel(o ? c.id : null)} className="w-64 p-0"
                    trigger={<button type="button" tabIndex={-1} className={cx(headClass, c.kind === 'number' && 'justify-end')} onPointerDown={(e) => { if (!touch || e.pointerType !== 'mouse') carry(e, i) }}>{label}</button>}
                  >
                    <div className="scroll-area max-h-(--radix-popover-content-available-height)">
                      <PropertyPanel db={db} prop={c.prop!} view={view} onClose={() => setPanel(null)} onFilter={() => onFilter(c.id)} column={{ index: schema.properties.indexOf(c.prop!), onInsert: setAdding }} />
                    </div>
                  </Popover>
                )}
                {!touch && <span role="separator" aria-label={t.databases.resize} onPointerDown={(e) => resize(e, i)} onDoubleClick={() => fit(i)} className="absolute -right-1 inset-y-0 z-10 w-2 cursor-col-resize after:absolute after:inset-y-1.5 after:left-[3px] after:w-0.5 after:rounded-full after:bg-line-strong after:opacity-0 hover:after:opacity-100 active:after:bg-ink active:after:opacity-100" />}
              </div>
            )
          })}
          <div className="flex items-center">
            <Popover open={adding !== null} onOpenChange={(o) => setAdding(o ? schema.properties.length : null)} align="start" className="w-60 p-0" trigger={<button type="button" tabIndex={-1} aria-label={t.databases.newProperty} title={t.databases.newProperty} className="ml-1 grid size-7 place-items-center rounded-md text-ink-3 hover:bg-hover hover:text-ink aria-expanded:bg-active touch:size-9"><Plus size={14} /></button>}>
              <NewProperty onPick={(type, name) => { const id = db.addProp(type, name, adding ?? undefined); setAdding(null); if (type === 'select' || type === 'multi_select') setTimeout(() => setPanel(id), 60) }} />
            </Popover>
          </div>
        </div>

        {pending ? <Lines cols={cols} row={row} margin={margin} /> : (
          <ContextMenu disabled={touch} items={rowMenu(menuRow, { insert: (after) => startNew(by ? lines.find((l) => l.key === after)?.group : undefined, after), move: (dir) => menuRow && shiftRow(menuRow, dir) })}>
            <div
              className="relative" style={{ height }} onPointerDown={onDown} onClick={onClick}
              onContextMenuCapture={(e) => { const key = (e.target as Element).closest<HTMLElement>('[data-key]')?.dataset.key; if (key) setMenuRow(key); else e.stopPropagation() }}
            >
              {drawn.map(({ line, index: n }) => {
                const top = placeOf(line, n)
                if (line.kind !== 'row') {
                  return (
                    <div key={line.key} className={placed(glide)} style={{ height: line.size, transform: `translateY(${top}px)` }}>
                      {line.kind === 'group' ? <GroupLine line={line} onToggle={toggle} inset={margin + 2} /> : <AddLine inset={margin + 9} onAdd={() => startNew(by ? line.group : undefined)} />}
                    </div>
                  )
                }
                const i = index.get(line.key)!
                const inRange = many && range && i >= range.r0 && i <= range.r1
                return (
                  <TableRow
                    key={line.key} db={db} row={line.row} index={i} top={top} size={line.size} cols={cols} margin={margin} touch={touch} selecting={selecting || selected.size > 0} comma={comma}
                    focus={at?.row === line.key ? at.col : null} edit={at?.row === line.key ? edit : null} from={inRange ? range.c0 : -1} to={inRange ? range.c1 : -1}
                    selected={selected.has(line.key)} opened={opened === line.key} state={placed(glide, moving?.key === line.key ? moving : null)} act={act}
                  />
                )
              })}
            </div>
          </ContextMenu>
        )}
        {!pending && !order.length && nothing}
        {carried && carried.gap !== carried.index && carried.gap !== carried.index + 1 && <div className="pointer-events-none absolute inset-y-0 z-20 w-0.5 rounded-full bg-ink" style={{ left: edges[carried.gap]! - 1 }} />}
      </div>
      {carried && <div ref={ghost} className="pointer-events-none fixed left-0 top-0 z-90 flex h-8 max-w-52 items-center rounded-md bg-raised px-2.5 text-sm shadow-pop"><span className="truncate">{cols[carried.index]!.name}</span></div>}
      {sheet && sheetProp && sheetRow && <CellSheet key={sheet.row + sheet.col} db={db} prop={sheetProp} value={sheetRow.properties[sheet.col]} title={sheetRow.title} comma={comma} onChange={(v) => void db.set(sheet.row, sheet.col, v)} onClose={() => setSheet(null)} />}
    </div>
  )
}

type Act = { leave: (how: Leave, text?: string) => void; save: (key: string, col: string, value: Raw) => void; grab: (e: PointerEvent, key: string) => void; check: (key: string, shift: boolean) => void; open: (key: string) => void }

const TableRow = memo(function TableRow({ db, row, index, top, size, cols, margin, touch, selecting, comma, focus, edit, from, to, selected, opened, state, act }: {
  db: Actions; row: Row; index: number; top: number; size: number; cols: Column[]; margin: number; touch: boolean; selecting: boolean; comma: boolean
  focus: string | null; edit: { seed?: string } | null; from: number; to: number; selected: boolean; opened: boolean; state: string; act: Act
}) {
  const t = useT()
  const look = (c: Column, i: number) => cx(
    'relative flex min-w-0 items-center px-2', i >= from && i <= to ? 'bg-active' : 'bg-(--wash)',
    focus === c.id && (edit ? 'z-20' : 'group-focus/grid:rounded-md group-focus/grid:shadow-[inset_0_0_0_1.5px_var(--ink)]!'),
  )
  const cellProps = (c: Column, i: number) => ({ role: 'gridcell', id: `cell-${row.key}-${c.id}`, 'data-col': c.id, 'data-focus': focus === c.id || undefined, 'aria-colindex': i + 1 })
  const icon = !!row.icon || row.has_content
  return (
    <div
      role="row" data-key={row.key} aria-rowindex={index + 2} aria-selected={selected} style={{ gridTemplateColumns: 'var(--cols)', height: size, transform: `translateY(${top}px)` }}
      className={cx('group/row grid select-none', state, edit && 'z-20', selected || opened ? '[--wash:var(--active)]' : '[--wash:transparent] hover:[--wash:var(--hover)] touch:hover:[--wash:transparent] touch:active:[--wash:var(--hover)]')}
    >
      <div className={cx('sticky left-0 z-10 flex min-w-0 bg-canvas group-data-aside/grid:shadow-[1px_0_0_var(--line)]', state.includes('bg-raised') && 'rounded-l-lg bg-raised!', edit && focus === 'title' && 'z-30')}>
        <Margin row={row.key} selected={selected} selecting={selecting} width={margin} onGrab={act.grab} onCheck={act.check} touch={touch} />
        <div {...cellProps(cols[0]!, 0)} className={cx(look(cols[0]!, 0), 'flex-1 gap-2 rounded-l-md font-medium after:pointer-events-none after:absolute after:inset-x-0 after:bottom-0 after:left-2 after:h-px after:bg-line')}>
          {icon && <Glyph name={row.icon} fallback={FileText} size={16} className="text-ink-3" />}
          <span className={cx('truncate', !row.title && 'font-normal text-ink-4')}>{row.title || t.common.untitled}</span>
          {!touch && !edit && <button type="button" tabIndex={-1} onClick={() => act.open(row.key)} className="absolute right-1.5 top-1/2 hidden h-6 -translate-y-1/2 items-center gap-1 rounded-md bg-raised px-1.5 text-xs font-normal text-ink-2 shadow-lift hover:text-ink group-hover/row:flex"><SidebarSimple size={13} className="-scale-x-100" />{t.databases.openEntry}</button>}
          {edit && focus === 'title' && <TextEditor single label={t.databases.name} value={row.title} seed={edit.seed} inset={icon ? 24 : 0} className="font-medium" onSave={(s) => act.save(row.key, 'title', s.trim())} onLeave={act.leave} />}
        </div>
      </div>
      {cols.slice(1).map((c, n) => (
        <div key={c.id} {...cellProps(c, n + 1)} className={cx(look(c, n + 1), 'text-ink-2 shadow-[inset_0_-1px_0_var(--line)]', c.kind === 'number' && 'justify-end')}>
          <Value prop={c.prop!} value={row.properties[c.id]} link={!touch} />
          {edit && focus === c.id && <CellEditor db={db} prop={c.prop!} value={row.properties[c.id]} seed={edit.seed} comma={comma} onChange={(v) => act.save(row.key, c.id, v)} onLeave={act.leave} />}
        </div>
      ))}
      <div className="bg-(--wash) shadow-[inset_0_-1px_0_var(--line)]" />
    </div>
  )
})

/** Keeps the shape of the table while its rows are on their way. */
function Lines({ cols, row, margin }: { cols: Column[]; row: number; margin: number }) {
  return (
    <div aria-busy="true">
      {Array.from({ length: 12 }, (_, i) => (
        // biome-ignore lint: static placeholder rows
        <div key={i} className="grid" style={{ gridTemplateColumns: 'var(--cols)', height: row }}>
          {cols.map((c, n) => <div key={c.id} style={{ paddingLeft: n ? 8 : margin + 8 }} className="flex items-center pr-6"><div className="w-full" style={{ maxWidth: `${n ? 62 - ((i * 13 + n * 29) % 34) : 78 - ((i * 17) % 40)}%` }}>{(n === 0 || (i + n) % 3 > 0) && <Skeleton className="h-3" />}</div></div>)}
        </div>
      ))}
    </div>
  )
}
