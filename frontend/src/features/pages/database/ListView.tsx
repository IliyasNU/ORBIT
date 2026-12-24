import { FileText } from '@phosphor-icons/react'
import { type KeyboardEvent, memo, type PointerEvent, useImperativeHandle, useLayoutEffect, useMemo, useRef, useState } from 'react'
import type { Prop, PropType, Row } from '@/api/pages'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { useFormat } from '@/lib/format'
import { useMediaQuery } from '@/lib/media'
import { ContextMenu, Glyph, Skeleton, useCompact } from '@/ui'
import { type Leave, TextEditor } from './editors'
import { AddLine, GroupLine, Margin, placed, useLines, useMarks, useRowMenu, type ViewProps } from './lines'
import { type Group, isEmpty, optionOf, plain, shortUrl } from './logic'
import { useStable } from './model'
import { dateText, Value } from './values'

const SIZE: Record<PropType, number> = { text: 168, url: 150, number: 72, select: 132, multi_select: 176, date: 96, checkbox: 20 }

/** Titles with a few facts at the right: as quiet as a list of tasks. */
export function ListView(props: ViewProps) {
  const { db, schema, view, pending, selected, select, selecting, opened, open, add, nothing, handle } = props
  const compact = useCompact()
  const touch = useMediaQuery('(hover: none)')
  const scroller = useRef<HTMLDivElement>(null)
  const [at, setAt] = useState<string | null>(null)
  const [edit, setEdit] = useState<string | null>(null)
  const [menuRow, setMenuRow] = useState<string | null>(null)
  const [room, setRoom] = useState(0)
  const follow = useRef(false)
  const fresh = useRef<{ key: string; values: string } | null>(null)
  const facts = useMemo(() => schema.properties.filter((p) => !view.hidden.includes(p.id) && p.id !== view.group), [schema, view.hidden, view.group])
  const row = compact ? (facts.length ? 58 : 44) : touch ? 44 : 36
  const { lines, height, drawn, moving, grab, toggle, glide, at: placeOf, order, prop: by } = useLines({ ...props, held: at, keep: edit, scroller, size: { row, group: touch ? 52 : 46, add: touch ? 44 : 36 } })
  const margin = compact ? (selecting ? 44 : 8) : 32
  const mark = useMarks({ selected, select, order })
  const rowMenu = useRowMenu(props)

  useLayoutEffect(() => {
    const el = scroller.current!
    const watch = new ResizeObserver(() => setRoom(el.clientWidth))
    watch.observe(el)
    return () => watch.disconnect()
  }, [])
  // Only as many facts as leave the title enough room, in columns, so that the eye can run down them.
  const first = view.sort[0]?.prop
  const shown = useMemo(() => {
    let left = room * 0.6
    // What the list is sorted by comes before everything else, otherwise its order would be a riddle.
    const fit = new Set([...facts.filter((p) => p.id === first), ...facts.filter((p) => p.id !== first)].filter((p) => (left -= SIZE[p.type] + 16) > 0))
    return facts.filter((p) => fit.has(p))
  }, [facts, room, first])

  useLayoutEffect(() => {
    const el = scroller.current
    const line = follow.current && at && lines.find((l) => l.key === at)
    if (!el || !line) return
    follow.current = false
    if (line.at < el.scrollTop) el.scrollTop = line.at
    else if (line.at + line.size > el.scrollTop + el.clientHeight - 8) el.scrollTop = line.at + line.size - el.clientHeight + 8
  })
  const index = (key: string | null) => order.findIndex((r) => r.key === key)
  const go = (i: number) => { const r = order[Math.max(0, Math.min(order.length - 1, i))]; if (r) { follow.current = true; setAt(r.key) } }

  const startNew = (group?: Group, after?: string) => {
    const key = add(group && by ? { [by.id]: group.value } : {}, after ?? (by && !view.sort.length ? group?.rows.at(-1)?.key : undefined))
    if (touch) { open(key, true); return }
    fresh.current = { key, values: JSON.stringify(db.rows().find((r) => r.key === key)?.properties ?? {}) }
    follow.current = true
    setAt(key)
    setEdit(key)
  }
  useImperativeHandle(handle, () => ({ add: () => startNew(by ? lines.findLast((l) => l.kind === 'add')?.group : undefined) }))
  const shiftRow = (key: string, dir: 1 | -1) => {
    const next = order[index(key) + dir]
    const groupOf = (k: string) => lines.find((l) => l.key === k)?.group.key
    if (next && !view.sort.length && groupOf(next.key) === groupOf(key)) { follow.current = true; void db.move(key, dir > 0 ? { after: next.key } : { before: next.key }) }
  }
  const act = useStable({
    leave(how: Leave, text: string) {
      const key = edit
      setEdit(null)
      if (how !== 'away') scroller.current?.focus({ preventScroll: true })
      const r = db.rows().find((x) => x.key === key)
      const isNew = !!key && fresh.current?.key === key
      if (!isNew || !r) return
      if (!text.trim()) { if (JSON.stringify(r.properties) === fresh.current!.values) { go(index(key) - 1); void db.discard(key) } }
      else if (how === 'down') { const line = lines.find((l) => l.key === key); startNew(by ? line?.group : undefined, by && !view.sort.length ? key : undefined); return }
      fresh.current = null
    },
    save: (key: string, title: string) => void db.set(key, 'title', title), grab, check: mark,
    press: (key: string, shift: boolean) => { if (touch && selecting) mark(key, false); else if (shift) mark(key, true); else { setAt(key); open(opened === key ? null : key) } },
  })
  const onKey = (e: KeyboardEvent) => {
    if (e.target !== e.currentTarget) return
    const used = () => { e.preventDefault(); e.stopPropagation() }
    const mod = e.metaKey || e.ctrlKey
    if (mod && e.code === 'KeyA') { used(); select(order.map((r) => r.key)); return }
    if (e.key === 'Escape') { if (selected.size) { used(); select([]) } return }
    if (mod) return
    const by = { ArrowDown: 1, KeyJ: 1, ArrowUp: -1, KeyK: -1, PageDown: 12, PageUp: -12 }[e.code]
    if (by) {
      used()
      if (e.altKey && at && Math.abs(by) === 1) shiftRow(at, by as 1 | -1)
      else { if (e.shiftKey && at) { if (!selected.has(at)) mark(at, false) } go(at ? index(at) + by : 0); if (e.shiftKey && at) mark(order[Math.max(0, Math.min(order.length - 1, index(at) + by))]!.key, true) }
      return
    }
    if (!at) return
    if (e.key === 'Enter' || e.key === ' ') { used(); open(opened === at ? null : at) }
    else if (e.key === 'F2') { used(); setEdit(at) }
    else if (e.code === 'KeyX') { used(); mark(at, false) }
    else if (e.key === 'Backspace' || e.key === 'Delete') { used(); const keys = selected.size ? [...selected] : [at]; go(index(at) + 1); void db.remove(keys); select([]) }
  }

  return (
    <div ref={scroller} tabIndex={0} role="list" aria-label={view.name} onKeyDown={onKey} className="group/grid relative min-h-0 flex-1 overflow-y-auto overflow-x-hidden pt-1 outline-none">
      {pending ? <Lines row={row} margin={margin} /> : (
        <ContextMenu disabled={touch} items={rowMenu(menuRow, { insert: (after) => startNew(by ? lines.find((l) => l.key === after)?.group : undefined, after), move: (dir) => menuRow && shiftRow(menuRow, dir) })}>
          <div
            className="relative" style={{ height }}
            onContextMenuCapture={(e) => { const key = (e.target as Element).closest<HTMLElement>('[data-key]')?.dataset.key; if (key) setMenuRow(key); else e.stopPropagation() }}
          >
            {drawn.map(({ line, index: n }) => {
              const top = placeOf(line, n)
              return line.kind === 'row' ? (
                <ListRow
                  key={line.key} row={line.row} top={top} size={line.size} facts={compact ? facts : shown} margin={margin} touch={touch} compact={compact} selecting={selecting || selected.size > 0} focus={at === line.key} edit={edit === line.key}
                  selected={selected.has(line.key)} opened={opened === line.key} state={placed(glide, moving?.key === line.key ? moving : null)} act={act}
                />
              ) : (
                <div key={line.key} className={placed(glide)} style={{ height: line.size, transform: `translateY(${top}px)` }}>
                  {line.kind === 'group' ? <GroupLine line={line} onToggle={toggle} inset={margin + 2} /> : <AddLine inset={margin + 9} onAdd={() => startNew(by ? line.group : undefined)} />}
                </div>
              )
            })}
          </div>
        </ContextMenu>
      )}
      {!pending && !order.length && nothing}
      <div className="h-14" />
    </div>
  )
}

type Act = { leave: (how: Leave, text: string) => void; save: (key: string, title: string) => void; grab: (e: PointerEvent, key: string) => void; check: (key: string, shift: boolean) => void; press: (key: string, shift: boolean) => void }

const ListRow = memo(function ListRow({ row, top, size, facts, margin, touch, compact, selecting, focus, edit, selected, opened, state, act }: {
  row: Row; top: number; size: number; facts: Prop[]; margin: number; touch: boolean; compact: boolean; selecting: boolean; focus: boolean; edit: boolean; selected: boolean; opened: boolean; state: string; act: Act
}) {
  const t = useT()
  const icon = !!row.icon || row.has_content
  return (
    <div
      role="listitem" data-key={row.key} style={{ height: size, transform: `translateY(${top}px)` }}
      className={cx('group/row flex select-none', state, edit && 'z-20', selected || opened ? '[--wash:var(--active)]' : '[--wash:transparent] hover:[--wash:var(--hover)] touch:hover:[--wash:transparent] touch:active:[--wash:var(--hover)]')}
    >
      <Margin row={row.key} selected={selected} selecting={selecting} width={margin} onGrab={act.grab} onCheck={act.check} touch={touch} />
      <div
        onClick={(e) => { if (!edit && !(e.target as Element).closest('a,button,textarea')) act.press(row.key, e.shiftKey) }}
        className={cx('relative mr-2 flex min-w-0 flex-1 items-center gap-2 rounded-md bg-(--wash) px-2 transition-colors md:mr-8', focus && 'group-focus/grid:shadow-[inset_0_0_0_1.5px_var(--ink)]')}
      >
        {icon && <Glyph name={row.icon} fallback={FileText} size={16} className={cx('text-ink-3', compact && facts.length > 0 && 'mt-[9px] self-start')} />}
        <div className="min-w-0 flex-1">
          <div className={cx('truncate', !row.title && 'text-ink-4')}>{row.title || t.common.untitled}</div>
          {compact && facts.length > 0 && <Summary row={row} facts={facts} />}
        </div>
        {!compact && facts.map((p) => <span key={p.id} title={p.name} style={{ width: SIZE[p.type] }} className="ml-2 flex min-w-0 shrink-0 text-sm text-ink-2">{!(p.type === 'checkbox' && !row.properties[p.id]) && <Value prop={p} value={row.properties[p.id]} />}</span>)}
        {edit && <TextEditor single label={t.databases.name} value={row.title} inset={icon ? 24 : 0} onSave={(s) => act.save(row.key, s.trim())} onLeave={act.leave} />}
      </div>
    </div>
  )
})

/** The facts of a row in one line of text, for narrow screens. */
export function Summary({ row, facts }: { row: Row; facts: Prop[] }) {
  const f = useFormat()
  const filled = facts.filter((p) => !isEmpty(row.properties[p.id]))
  if (!filled.length) return null
  return (
    <div className="mt-px truncate text-sm text-ink-3">
      {filled.map((p, i) => {
        const v = row.properties[p.id]
        const o = p.type === 'select' ? optionOf(p, v) : undefined
        return <span key={p.id}>{i > 0 && ' · '}{o ? <span data-hue={o.color} className="text-hue-ink">{o.name}</span> : p.type === 'date' ? dateText(f, v) : p.type === 'checkbox' ? p.name : p.type === 'url' ? shortUrl(String(v)) : p.type === 'number' ? f.number(Number(v), 8) : plain(p, v)}</span>
      })}
    </div>
  )
}

function Lines({ row, margin }: { row: number; margin: number }) {
  return (
    <div aria-busy="true">
      {/* biome-ignore lint: static placeholder rows */}
      {Array.from({ length: 10 }, (_, i) => <div key={i} style={{ height: row, paddingLeft: margin + 8 }} className="flex items-center gap-8 pr-10"><div style={{ width: `${46 - ((i * 17) % 24)}%` }}><Skeleton className="h-3" /></div><span className="flex-1" /><Skeleton className="h-3 w-20 max-md:hidden" /><Skeleton className="h-3 w-14" /></div>)}
    </div>
  )
}
