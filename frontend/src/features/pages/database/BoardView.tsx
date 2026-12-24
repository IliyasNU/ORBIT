import { ArrowLeft, ArrowRight, DotsThree, FileText, Plus } from '@phosphor-icons/react'
import { type KeyboardEvent, memo, type PointerEvent, type ReactNode, useEffect, useImperativeHandle, useMemo, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import type { Prop, Row, Values } from '@/api/pages'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { useMediaQuery } from '@/lib/media'
import { Button, ContextMenu, Empty, Glyph, IconButton, Input, Popover, Skeleton, TextArea } from '@/ui'
import { drag, SETTLE } from './drag'
import { GroupLabel, useRowMenu, type ViewProps } from './lines'
import { type Group, groupRows, isEmpty, newId } from './logic'
import { type Actions, useStable } from './model'
import { fine, line, OptionForm } from './options'
import { Box, Value, VIEW_ICON } from './values'

type Place = { col: string; index: number }
type Carry = { key: string; from: Place; to: Place; size: number; width: number }

/** Something is missing for this kind of view; one button brings it. */
export function Needs({ view, title, text, action, onAction }: { view: 'board' | 'calendar'; title: string; text: string; action: string; onAction: () => void }) {
  return <Empty icon={VIEW_ICON[view]} title={title} text={text}><Button icon={Plus} onClick={onAction}>{action}</Button></Empty>
}

export function BoardView(props: ViewProps) {
  const { db, schema, view, rows, pending, opened, open, add, nothing, all, handle } = props
  const t = useT()
  const touch = useMediaQuery('(hover: none)')
  const by = schema.properties.find((p) => p.id === view.group && (p.type === 'select' || p.type === 'checkbox'))
  const facts = useMemo(() => schema.properties.filter((p) => !view.hidden.includes(p.id) && p.id !== view.group), [schema, view.hidden, view.group])
  const groups = useMemo(() => (by ? groupRows(rows, by).filter((g) => g.key !== 'none' || g.rows.length) : []), [rows, by])
  const [carry, setCarry] = useState<Carry | null>(null)
  const [composing, setComposing] = useState<string | null>(null)
  const [menuRow, setMenuRow] = useState<string | null>(null)
  const [naming, setNaming] = useState(false)
  const board = useRef<HTMLDivElement>(null)
  const ghost = useRef<HTMLDivElement>(null)
  const refocus = useRef<string | null>(null)
  const rowMenu = useRowMenu(props)
  const sorted = view.sort.length > 0
  useImperativeHandle(handle, () => ({ add: () => setComposing((groups.find((g) => g.key !== 'none') ?? groups[0])?.key ?? null) }))
  useEffect(() => {
    if (!refocus.current) return
    board.current?.querySelector<HTMLElement>(`[data-key="${CSS.escape(refocus.current)}"]`)?.focus()
    refocus.current = null
  })

  const valueOf = (g: Group): Values => ({ [by!.id]: g.value })
  /** Puts a card at a place among the others of a column. */
  const put = (key: string, from: Place, to: Place) => {
    const target = groups.find((g) => g.key === to.col)!
    const rest = target.rows.filter((r) => r.key !== key)
    const regroup = from.col === to.col ? undefined : valueOf(target)
    if (sorted) { if (regroup) void db.set(key, by!.id, target.value); return }
    if (!regroup && from.index === to.index) return
    const [before, after] = [rest[to.index], rest[to.index - 1]]
    void db.move(key, before ? { before: before.key } : after ? { after: after.key } : {}, regroup)
  }
  const lists = () => [...board.current!.querySelectorAll<HTMLElement>('[data-list]')]
  const grab = (e: PointerEvent<HTMLElement>, key: string, col: string, index: number) => {
    if ((e.target as Element).closest('button,a,input,textarea')) return
    const el = e.currentTarget
    const box = el.firstElementChild!.getBoundingClientRect()
    const size = el.offsetHeight
    const hold = { x: e.clientX - box.left, y: e.clientY - box.top }
    const from = { col, index }
    let to = from
    let over: HTMLElement | undefined
    // Heights are read once: while cards step aside, their boxes no longer tell where they belong.
    const heights = new Map<string, number[]>()
    const move = (x: number, y: number) => { if (ghost.current) ghost.current.style.transform = `translate(${x}px, ${y}px)` }
    drag(e, {
      scroll: () => [[board.current, 'x'], [over, 'y']],
      start() {
        for (const list of lists()) heights.set(list.dataset.list!, [...list.querySelectorAll<HTMLElement>('[data-key]')].filter((c) => c.dataset.key !== key).map((c) => c.offsetHeight))
        flushSync(() => setCarry({ key, from, to, size, width: box.width }))
      },
      move(p) {
        move(p.x - hold.x, p.y - hold.y)
        const middle = p.x - hold.x + box.width / 2
        const far = (list: HTMLElement) => { const r = list.getBoundingClientRect(); return Math.abs(r.left + r.width / 2 - middle) }
        over = lists().reduce((a, b) => (far(b) < far(a) ? b : a))
        const id = over.dataset.list!
        const center = p.y - hold.y + size / 2 - over.getBoundingClientRect().top + over.scrollTop
        let [at, top] = [0, 0]
        for (const h of heights.get(id) ?? []) { if (center < top + h / 2) break; top += h; at++ }
        const next = sorted ? { col: id, index: id === col ? index : 0 } : { col: id, index: at }
        if (next.col !== to.col || next.index !== to.index) { to = next; setCarry({ key, from, to, size, width: box.width }) }
      },
      end(done) {
        if (!done) { to = from; setCarry({ key, from, to, size, width: box.width }) }
        const list = lists().find((l) => l.dataset.list === to.col)
        if (ghost.current && list) {
          const r = list.getBoundingClientRect()
          const top = (heights.get(to.col) ?? []).slice(0, to.index).reduce((a, b) => a + b, 0)
          ghost.current.style.transition = `transform ${SETTLE}ms var(--ease-out)`
          move(r.left + list.clientLeft + parseFloat(getComputedStyle(list).paddingLeft), Math.max(r.top - 20, Math.min(r.bottom, r.top - list.scrollTop + top)))
        }
        setTimeout(() => flushSync(() => { setCarry(null); if (done) put(key, from, to) }), SETTLE)
      },
    })
  }
  const onKey = (e: KeyboardEvent<HTMLElement>, key: string, col: string, index: number) => {
    if (e.target !== e.currentTarget) return
    const used = () => { e.preventDefault(); e.stopPropagation() }
    const g = groups.findIndex((x) => x.key === col)
    if (e.key === 'Enter' || e.key === ' ') { used(); open(opened === key ? null : key); return }
    if (e.key === 'Backspace' || e.key === 'Delete') { used(); refocus.current = groups[g]!.rows[index + 1]?.key ?? groups[g]!.rows[index - 1]?.key ?? null; void db.remove([key]); return }
    const [dx, dy] = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key] ?? []
    if (dx === undefined || dy === undefined) return
    used()
    if (e.altKey) {
      const target = groups[g + dx]
      if (!target) return
      refocus.current = key
      if (dx) put(key, { col, index }, { col: target.key, index: Math.min(index, target.rows.length) })
      else if (index + dy >= 0 && index + dy < target.rows.length) put(key, { col, index }, { col, index: index + dy })
      return
    }
    let next = g + dx
    while (dx && groups[next] && !groups[next]!.rows.length) next += dx
    const column = groups[next]
    const row = column?.rows[Math.max(0, Math.min(column.rows.length - 1, index + dy))]
    if (row) { const el = board.current?.querySelector<HTMLElement>(`[data-key="${CSS.escape(row.key)}"]`); el?.focus({ preventScroll: true }); el?.scrollIntoView({ block: 'nearest', inline: 'nearest' }) }
  }
  const act = useStable({ grab, onKey, open: (key: string) => open(opened === key ? null : key), compose: (col: string | null) => setComposing(col), create: (g: Group, title: string) => void add(valueOf(g), undefined, title) })

  if (!by) {
    return <div className="flex-1"><Needs view="board" title={t.databases.boardNeeds} text={t.databases.boardNeedsText} action={t.databases.addStatus} onAction={() => {
      const hues = ['slate', 'blue', 'green'] as const
      const id = db.addProp('select', t.databases.status, undefined, t.databases.statuses.map((name, i) => ({ id: newId(), name, color: hues[i]! })))
      void db.patchView(view.id, { group: id })
    }} /></div>
  }
  const lifted = carry && rows.find((r) => r.key === carry.key)
  const move = (dir: 1 | -1) => { const g = groups.find((x) => x.rows.some((r) => r.key === menuRow)); const i = g?.rows.findIndex((r) => r.key === menuRow) ?? -1; if (g && g.rows[i + dir]) put(menuRow!, { col: g.key, index: i }, { col: g.key, index: i + dir }) }
  const inGroup = groups.find((g) => g.rows.some((r) => r.key === menuRow))?.key
  return (
    <ContextMenu disabled={touch} items={rowMenu(menuRow, {
      move, extra: [{ type: 'sub', icon: ArrowRight, label: t.databases.moveTo, items: groupRows([], by).map((g) => ({ type: 'check', label: <GroupLabel group={g} />, checked: g.key === inGroup, onSelect: () => void db.set(menuRow!, by.id, g.value) })) }],
    })}>
      <div
        ref={board} className={cx('flex min-h-0 flex-1 overflow-x-auto overflow-y-hidden overscroll-x-contain px-2.5 pt-1.5 md:px-8.5', touch && !carry && 'snap-x snap-mandatory scroll-px-2.5')}
        onContextMenuCapture={(e) => { const key = (e.target as Element).closest<HTMLElement>('[data-key]')?.dataset.key; if (key) setMenuRow(key); else e.stopPropagation() }}
      >
        {pending ? [3, 2, 4, 1].map((n, i) => (
          // biome-ignore lint: static placeholder columns
          <div key={i} className="w-71 shrink-0 px-1.5"><div className="flex h-10 items-center"><Skeleton className="h-5 w-24" /></div>{Array.from({ length: n }, (_, k) => <Skeleton key={k} className="mb-2 h-19 rounded-lg" />)}</div>
        )) : (
          <>
            {groups.map((g, i) => (
              <Column
                key={g.key} db={db} by={by} group={g} facts={facts} opened={opened} act={act} composing={composing === g.key} sorted={sorted} carry={carry && (carry.from.col === g.key || carry.to.col === g.key) ? carry : null}
                order={by.type === 'select' && g.option ? { index: by.options.indexOf(g.option), last: i === groups.length - 1 } : null}
              />
            ))}
            {by.type === 'select' && (
              <div className="w-14 shrink-0 px-1.5 pt-1">
                <Popover open={naming} onOpenChange={setNaming} className="w-60 p-2" trigger={<IconButton icon={Plus} label={t.databases.addOption} />}>
                  <Input autoFocus={fine()} placeholder={t.databases.addOption} aria-label={t.databases.addOption} maxLength={100} onKeyDown={(e) => { const name = e.currentTarget.value.trim(); if (e.key === 'Enter' && name) { db.addOption(by.id, name); setNaming(false) } }} />
                </Popover>
              </div>
            )}
          </>
        )}
        {!pending && !rows.length && all.length > 0 && <div className="pointer-events-none absolute inset-x-0 top-1/3 *:pointer-events-auto">{nothing}</div>}
        {carry && lifted && <div ref={ghost} className="pointer-events-none fixed left-0 top-0 z-90" style={{ width: carry.width }}><Card row={lifted} facts={facts} lifted /></div>}
      </div>
    </ContextMenu>
  )
}

type Act = {
  grab: (e: PointerEvent<HTMLElement>, key: string, col: string, index: number) => void; onKey: (e: KeyboardEvent<HTMLElement>, key: string, col: string, index: number) => void
  open: (key: string) => void; compose: (col: string | null) => void; create: (g: Group, title: string) => void
}
const FIRST = 40

const Column = memo(function Column({ db, by, group, facts, opened, act, composing, carry, sorted, order }: {
  db: Actions; by: Prop; group: Group; facts: Prop[]; opened: string | null; act: Act; composing: boolean; carry: Carry | null; sorted: boolean; order: { index: number; last: boolean } | null
}) {
  const t = useT()
  const [limit, setLimit] = useState(FIRST)
  const [form, setForm] = useState(false)
  const end = useRef<HTMLDivElement>(null)
  const more = group.rows.length > limit
  useEffect(() => {
    if (!more || !end.current) return
    const watch = new IntersectionObserver(([e]) => { if (e!.isIntersecting) setLimit((n) => n + 60) }, { root: end.current.parentElement, rootMargin: '600px' })
    watch.observe(end.current)
    return () => watch.disconnect()
  }, [more, limit])
  const { from, to, size } = carry ?? {}
  const target = to?.col === group.key
  // The line below the cards goes along when the column gains or gives away one.
  const below = !from || !size || sorted ? 0 : target && from.col !== group.key ? size : !target && from.col === group.key ? -size : 0
  const shift = (i: number) => {
    if (!from || !to || !size) return 0
    const own = from.col === group.key
    const place = own && i > from.index ? i - 1 : i
    return (own && i > from.index ? -size : 0) + (target && !(sorted && !own) && place >= to.index ? size : 0)
  }
  return (
    <section aria-label={group.option?.name ?? t.databases.noValue} className="group/col flex w-71 shrink-0 snap-start flex-col touch:w-[min(82vw,320px)]">
      <header className="flex h-10 shrink-0 items-center gap-2 px-2">
        <GroupLabel group={group} className="text-sm" />
        <span className="text-sm text-ink-3 tabular-nums">{group.rows.length.toLocaleString()}</span>
        <span className="flex-1" />
        {group.option && order && (
          <Popover open={form} onOpenChange={setForm} align="end" className="p-0" trigger={<IconButton icon={DotsThree} weight="bold" size="sm" label={t.databases.editOption} className="opacity-0 focus-visible:opacity-100 aria-expanded:opacity-100 group-hover/col:opacity-100 touch:opacity-100" />}>
            {(order.index > 0 || !order.last) && (
              <div className="p-1 pb-0">
                {order.index > 0 && <button type="button" className={line} onClick={() => { setForm(false); void db.moveOption(by.id, order.index, order.index - 1) }}><ArrowLeft size={16} className="text-ink-3" />{t.databases.moveLeft}</button>}
                {!order.last && <button type="button" className={line} onClick={() => { setForm(false); void db.moveOption(by.id, order.index, order.index + 2) }}><ArrowRight size={16} className="text-ink-3" />{t.databases.moveRight}</button>}
              </div>
            )}
            <OptionForm db={db} prop={by} option={group.option} onDone={() => setForm(false)} />
          </Popover>
        )}
        <IconButton icon={Plus} size="sm" label={t.databases.newEntry} onClick={() => act.compose(group.key)} className="opacity-0 focus-visible:opacity-100 group-hover/col:opacity-100 touch:opacity-100" />
      </header>
      <div data-list={group.key} className={cx('relative min-h-0 flex-1 overflow-y-auto rounded-lg px-1.5 pt-px transition-colors', target && sorted && from?.col !== group.key && 'bg-hover')}>
        {group.rows.slice(0, limit).map((r, i) => {
          const by = shift(i)
          return (
            <div
              key={r.key} data-key={r.key} tabIndex={0} aria-label={r.title || t.common.untitled} onPointerDown={(e) => act.grab(e, r.key, group.key, i)} onClick={(e) => { if (!(e.target as Element).closest('a')) act.open(r.key) }} onKeyDown={(e) => act.onKey(e, r.key, group.key, i)}
              style={carry ? { transform: `translateY(${by}px)`, transition: `transform ${SETTLE}ms var(--ease-out)`, visibility: carry.key === r.key ? 'hidden' : undefined } : undefined}
              className="group/card select-none pb-2 outline-none [-webkit-touch-callout:none] [contain-intrinsic-size:auto_76px] [content-visibility:auto]"
            >
              <Card row={r} facts={facts} opened={opened === r.key} />
            </div>
          )
        })}
        {more && <div ref={end} className="h-16" />}
        {composing && <Composer onCreate={(title) => act.create(group, title)} onClose={() => act.compose(null)} />}
        {!composing && (
          <button type="button" onClick={() => act.compose(group.key)} style={carry ? { transform: `translateY(${below}px)`, transition: `transform ${SETTLE}ms var(--ease-out)` } : undefined} className="mb-10 flex h-9 w-full items-center gap-2 rounded-lg px-2.5 text-ink-3 outline-offset-[-2px] transition-colors hover:bg-hover hover:text-ink touch:h-11">
            <Plus size={14} />{t.databases.newEntry}
          </button>
        )}
      </div>
    </section>
  )
})

const Card = memo(function Card({ row, facts, lifted, opened }: { row: Row; facts: Prop[]; lifted?: boolean; opened?: boolean }) {
  const t = useT()
  const filled = facts.filter((p) => !isEmpty(row.properties[p.id]))
  // One date speaks for itself, two of them need their names.
  const named = facts.filter((p) => p.type === 'date').length > 1
  const fact = (p: Prop): ReactNode => {
    const value = <Value prop={p} value={row.properties[p.id]} link={false} />
    if (p.type === 'checkbox') return <span key={p.id} className="flex min-w-0 items-center gap-1.5"><Box on className="size-3.5!" /><span className="truncate">{p.name}</span></span>
    if (p.type === 'number' || (p.type === 'date' && named)) return <span key={p.id} className="flex min-w-0 gap-1"><span className="truncate text-ink-3">{p.name}</span>{value}</span>
    return <span key={p.id} title={p.name} className={cx('flex min-w-0 max-w-full', (p.type === 'text' || p.type === 'url') && 'basis-full')}>{value}</span>
  }
  return (
    <div className={cx('rounded-lg bg-raised px-3 py-2.5 transition-shadow duration-150', lifted ? 'shadow-pop' : opened ? 'shadow-[0_0_0_1.5px_var(--ink-3)]' : 'shadow-lift group-hover/card:shadow-[0_0_0_1px_var(--line-strong),0_1px_2px_rgb(0_0_0/0.05)] group-focus-visible/card:shadow-[0_0_0_2px_var(--ink)]')}>
      <div className="flex gap-1.5">
        {(row.icon || row.has_content) && <Glyph name={row.icon} fallback={FileText} size={16} className="mt-0.5 text-ink-3" />}
        <span className={cx('line-clamp-3 min-w-0 font-medium [overflow-wrap:anywhere]', !row.title && 'font-normal text-ink-4')}>{row.title || t.common.untitled}</span>
      </div>
      {filled.length > 0 && <div className="mt-1.5 flex flex-wrap items-center gap-x-2.5 gap-y-1 text-sm text-ink-2">{filled.map(fact)}</div>}
    </div>
  )
})

/** Titles one after another: Enter adds a card and waits for the next. */
function Composer({ onCreate, onClose }: { onCreate: (title: string) => void; onClose: () => void }) {
  const t = useT()
  const [text, setText] = useState('')
  const box = useRef<HTMLDivElement>(null)
  // biome-ignore lint: stays in sight as cards are added above it
  useEffect(() => { box.current?.scrollIntoView({ block: 'nearest', inline: 'nearest' }) }, [text === ''])
  const send = () => { if (text.trim()) onCreate(text.trim()); setText('') }
  return (
    <div ref={box} className="mb-10 scroll-mb-12 rounded-lg bg-raised px-3 py-2.5 shadow-[0_0_0_1.5px_var(--ink)]">
      <TextArea
        plain autoFocus value={text} placeholder={t.databases.name} aria-label={t.databases.newEntry} className="font-medium" onChange={(e) => setText(e.target.value.replace(/\n/g, ' '))} onBlur={() => { send(); onClose() }}
        onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); if (text.trim()) send(); else onClose() } else if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); setText(''); onClose() } }}
      />
    </div>
  )
}
