import {
  ArrowDown, ArrowLeft, ArrowUp, CaretDown, CaretRight, Check, DotsSixVertical, Eye, EyeSlash, Funnel, Plus, Rows, SortAscending, Trash, X,
} from '@phosphor-icons/react'
import { startOfMonth } from 'date-fns'
import { type KeyboardEvent, type ReactNode, useEffect, useRef, useState } from 'react'
import type { Filter, Prop, PropType, Schema, Sort, View } from '@/api/pages'
import { type Dictionary, useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { toDate, useFormat } from '@/lib/format'
import { useToday } from '@/lib/now'
import { IconButton, Input, Menu, type MenuEntry, MonthGrid, Select } from '@/ui'
import { Sortable } from './drag'
import { isReady, type Kind, needsValue, OPS, optionOf, readNumber } from './logic'
import { type Actions, groupable } from './model'
import { fine, line, OptionList } from './options'
import { Box, Chip, dateText, DraftInput, TYPE_ICON, VIEW_ICON } from './values'

export type Field = { id: string; name: string; kind: Kind; prop?: Prop }
/** Everything a view can be sorted and filtered by. */
export const fieldsOf = (schema: Schema, t: Dictionary): Field[] => [
  { id: 'title', name: t.databases.name, kind: 'title' },
  ...schema.properties.map((p): Field => ({ id: p.id, name: p.name, kind: p.type, prop: p })),
  { id: 'created_at', name: t.databases.created_at, kind: 'date' }, { id: 'updated_at', name: t.databases.updated_at, kind: 'date' },
]
const typeIcon = (kind: Kind) => TYPE_ICON[kind]
export const TYPES: PropType[] = ['text', 'number', 'select', 'multi_select', 'date', 'checkbox', 'url']
const rule = <div className="mx-2 my-1 h-px bg-line" />

/** Arrow keys walk through the lines of a panel. */
export function walk(e: KeyboardEvent<HTMLElement>) {
  const by = { ArrowDown: 1, ArrowUp: -1 }[e.key]
  if (!by || e.defaultPrevented) return
  const all = [...e.currentTarget.querySelectorAll<HTMLElement>('button:not([tabindex="-1"]):not(:disabled),input')]
  e.preventDefault()
  all[(all.indexOf(document.activeElement as HTMLElement) + by + all.length) % all.length]?.focus()
}

export function FieldList({ fields, onPick, title }: { fields: Field[]; onPick: (f: Field) => void; title: string }) {
  const [text, setText] = useState('')
  const found = fields.filter((f) => f.name.toLowerCase().includes(text.trim().toLowerCase()))
  return (
    <div className="flex max-h-90 w-60 flex-col" onKeyDown={walk}>
      <input
        autoFocus={fine()} value={text} onChange={(e) => setText(e.target.value)} placeholder={title} aria-label={title} className="h-10 shrink-0 border-b border-line bg-transparent px-3 outline-none"
        onKeyDown={(e) => { if (e.key === 'Enter' && found[0]) { e.preventDefault(); onPick(found[0]) } }}
      />
      <div className="scroll-area min-h-0 p-1">
        {found.map((f) => { const I = typeIcon(f.kind); return <button key={f.id} type="button" onClick={() => onPick(f)} className={line}><I size={16} className="shrink-0 text-ink-3" /><span className="truncate">{f.name}</span></button> })}
      </div>
    </div>
  )
}

// -- filters ---------------------------------------------------------------------------------------------------

export const opName = (kind: Kind, op: Filter['op'], t: Dictionary) =>
  (kind === 'checkbox' ? '' : t.databases.ops[kind === 'select' || kind === 'multi_select' ? 'select' : kind === 'number' ? 'number' : kind === 'date' ? 'date' : 'text'][op])
export const freshFilter = (f: Field): Filter => ({ prop: f.id, op: OPS[f.kind][0]!, value: f.kind === 'checkbox' ? true : f.kind === 'select' || f.kind === 'multi_select' ? [] : null })

/** What a condition says after the name of its property. */
export function useFilterText() {
  const t = useT()
  const f = useFormat()
  return ({ kind, prop }: Field, x: Filter): string => {
    if (kind === 'checkbox') return x.value === true ? t.databases.checked.toLowerCase() : t.databases.unchecked.toLowerCase()
    const op = opName(kind, x.op, t)
    if (!needsValue(x.op)) return op
    if (!isReady(x)) return ''
    const value = Array.isArray(x.value) ? x.value.map((v) => optionOf(prop, v)?.name).filter(Boolean).join(', ') : kind === 'select' || kind === 'multi_select' ? (optionOf(prop, x.value as string)?.name ?? '')
      : kind === 'date' ? (x.value === 'today' ? t.databases.today.toLowerCase() : dateText(f, x.value)) : kind === 'number' ? f.number(Number(x.value), 8) : `«${x.value}»`
    const plain = (x.op === 'is' && kind !== 'number') || x.op === 'contains'
    return plain ? value : `${op} ${value}`
  }
}

function Typed({ value, onChange, number }: { value: string; onChange: (v: string) => void; number?: boolean }) {
  const t = useT()
  const [text, setText] = useState(value)
  const send = useRef({ text, onChange })
  send.current = { text, onChange }
  // A pause in typing is enough to filter by; closing the panel does not wait for it.
  useEffect(() => { const timer = setTimeout(() => { if (text !== value) send.current.onChange(text) }, 220); return () => clearTimeout(timer) }, [text, value])
  // biome-ignore lint: only when it goes away
  useEffect(() => () => { if (send.current.text !== value) send.current.onChange(send.current.text) }, [])
  return <Input autoFocus={fine()} value={text} inputMode={number ? 'decimal' : undefined} placeholder={t.databases.value} aria-label={t.databases.value} onChange={(e) => setText(e.target.value)} />
}

export function FilterPanel({ field, filter, onChange, onRemove }: { field: Field; filter: Filter; onChange: (f: Filter) => void; onRemove: () => void }) {
  const t = useT()
  const today = useToday()
  const [month, setMonth] = useState(() => startOfMonth(filter.value && filter.value !== 'today' && field.kind === 'date' ? toDate(String(filter.value)) : today))
  const { kind, prop } = field
  const chosen = Array.isArray(filter.value) ? filter.value : filter.value ? [String(filter.value)] : []
  const set = (value: Filter['value']) => onChange({ ...filter, value })
  const calendar = kind === 'date' && needsValue(filter.op)
  return (
    <div className={calendar ? 'w-64 touch:w-80' : 'w-66'}>
      <div className="flex items-center gap-1 p-1.5 pb-0">
        <span className="min-w-0 truncate pl-1.5 text-sm text-ink-3">{field.name}</span>
        {OPS[kind].length > 1 && <Select quiet label={t.databases.filter} value={filter.op} onChange={(op) => onChange({ ...filter, op })} options={OPS[kind].map((op) => ({ value: op, label: opName(kind, op, t) }))} className="h-7! px-1.5! text-sm" />}
        <span className="flex-1" />
        <IconButton icon={Trash} size="sm" label={t.databases.removeFilter} onClick={onRemove} />
      </div>
      <div className="p-1.5">
        {kind === 'checkbox' ? [true, false].map((v) => (
          <button key={String(v)} type="button" onClick={() => set(v)} className={line}><Box on={v} /><span className="flex-1">{v ? t.databases.checked : t.databases.unchecked}</span>{filter.value === v && <Check size={14} weight="bold" />}</button>
        )) : !needsValue(filter.op) ? null : prop && (kind === 'select' || kind === 'multi_select') ? (
          <div className="scroll-area -mx-0.5 max-h-64" onKeyDown={walk}>
            {prop.options.map((o) => (
              <button key={o.id} type="button" role="checkbox" aria-checked={chosen.includes(o.id)} onClick={() => set(chosen.includes(o.id) ? chosen.filter((x) => x !== o.id) : [...chosen, o.id])} className={line}>
                <Box on={chosen.includes(o.id)} /><Chip option={o} />
              </button>
            ))}
            {!prop.options.length && <p className="px-2 py-2 text-sm text-ink-3">{t.databases.notFound}</p>}
          </div>
        ) : calendar ? (
          <>
            <button type="button" onClick={() => set('today')} className={cx(line, 'mb-1')}><span className="flex-1">{t.databases.today}</span>{filter.value === 'today' && <Check size={14} weight="bold" />}</button>
            <MonthGrid value={filter.value === 'today' ? null : (filter.value as string)} month={month} onMonth={setMonth} onPick={set} />
          </>
        ) : <Typed value={filter.value === null ? '' : String(filter.value)} number={kind === 'number'} onChange={(s) => set(kind === 'number' ? readNumber(s) : s || null)} />}
      </div>
    </div>
  )
}

// -- sorting ---------------------------------------------------------------------------------------------------

export function SortPanel({ db, view, fields }: { db: Actions; view: View; fields: Field[] }) {
  const t = useT()
  const save = (change: (all: Sort[]) => Sort[]) => void db.patchView(view.id, (v) => ({ sort: change(v.sort) }))
  const free = fields.filter((f) => !view.sort.some((s) => s.prop === f.id))
  const menu = (list: Field[], onPick: (id: string) => void, current?: string): MenuEntry[] => list.map((f) => ({ type: 'check', label: f.name, icon: typeIcon(f.kind), checked: f.id === current, onSelect: () => onPick(f.id) }))
  return (
    <div className="p-1">
      {view.sort.map((s, i) => {
        const field = fields.find((f) => f.id === s.prop)
        if (!field) return null
        const I = typeIcon(field.kind)
        return (
          <div key={s.prop} className="flex items-center gap-0.5">
            <Menu align="start" items={menu([field, ...free], (id) => save((all) => all.map((x, n) => (n === i ? { ...x, prop: id } : x))), s.prop)}>
              <button type="button" className={cx(line, 'min-w-0 flex-1')}><I size={16} className="shrink-0 text-ink-3" /><span className="min-w-0 flex-1 truncate">{field.name}</span><CaretDown size={12} className="text-ink-4" /></button>
            </Menu>
            <button type="button" aria-label={s.dir === 'asc' ? t.databases.asc : t.databases.desc} onClick={() => save((all) => all.map((x, n) => (n === i ? { ...x, dir: x.dir === 'asc' ? 'desc' : 'asc' } : x)))} className={cx(line, 'w-auto shrink-0 text-ink-2')}>
              {s.dir === 'asc' ? <ArrowUp size={14} /> : <ArrowDown size={14} />}<span className="text-sm">{s.dir === 'asc' ? t.databases.asc : t.databases.desc}</span>
            </button>
            <IconButton icon={X} size="sm" label={t.databases.removeSort} onClick={() => save((all) => all.filter((_, n) => n !== i))} />
          </div>
        )
      })}
      <Menu align="start" items={menu(free, (id) => save((all) => [...all, { prop: id, dir: 'asc' }]))}>
        <button type="button" disabled={!free.length || view.sort.length >= 10} className={cx(line, 'text-ink-2')}><Plus size={14} className="text-ink-3" />{view.sort.length ? t.databases.addSort : t.databases.findProperty}</button>
      </Menu>
    </div>
  )
}

// -- properties ------------------------------------------------------------------------------------------------

export function NewProperty({ onPick }: { onPick: (type: PropType, name: string) => void }) {
  const t = useT()
  const [name, setName] = useState('')
  return (
    <div className="p-1" onKeyDown={walk}>
      <div className="p-1 pb-1.5"><Input autoFocus={fine()} value={name} maxLength={100} onChange={(e) => setName(e.target.value)} placeholder={t.databases.propertyName} aria-label={t.databases.propertyName} onKeyDown={(e) => { if (e.key === 'Enter' && name.trim()) { e.preventDefault(); onPick('text', name) } }} /></div>
      {TYPES.map((type) => { const I = typeIcon(type); return <button key={type} type="button" onClick={() => onPick(type, name)} className={line}><I size={16} className="text-ink-3" />{t.databases.types[type]}</button> })}
    </div>
  )
}

/** Name, type and options of a property, and what can be done with it in the current view. */
export function PropertyPanel({ db, prop, view, onClose, onFilter, column }: {
  db: Actions; prop: Prop; view?: View; onClose: () => void; onFilter?: (f: Field) => void; column?: { index: number; onInsert: (at: number) => void }
}) {
  const t = useT()
  const I = typeIcon(prop.type)
  const sorted = view?.sort.length === 1 && view.sort[0]!.prop === prop.id ? view.sort[0]!.dir : null
  const run = (fn: () => unknown) => () => { onClose(); void fn() }
  const sort = (dir: Sort['dir']) => run(() => db.patchView(view!.id, { sort: sorted === dir ? [] : [{ prop: prop.id, dir }] }))
  const choice = prop.type === 'select' || prop.type === 'multi_select'
  return (
    <div className="p-1" onKeyDown={walk}>
      <div className="p-1 pb-1.5"><DraftInput autoFocus={fine()} value={prop.name} maxLength={100} aria-label={t.databases.propertyName} onSave={(name) => void db.patchProp(prop.id, () => ({ name }))} onEnter={onClose} /></div>
      <Menu align="start" side="right" items={TYPES.map((type): MenuEntry => ({ type: 'check', icon: typeIcon(type), label: t.databases.types[type], checked: type === prop.type, onSelect: () => { if (type !== prop.type) void db.retype(prop, type) } }))}>
        <button type="button" className={line}><I size={16} className="text-ink-3" /><span className="flex-1">{t.databases.type}</span><span className="text-sm text-ink-3">{t.databases.types[prop.type]}</span><CaretRight size={12} className="text-ink-4" /></button>
      </Menu>
      {choice && <>{rule}<div className="px-2 pb-1 pt-1 text-xs text-ink-3">{t.databases.options}</div><OptionList db={db} prop={prop} /></>}
      {view && (
        <>
          {rule}
          <button type="button" className={line} onClick={sort('asc')}><ArrowUp size={16} className="text-ink-3" /><span className="flex-1">{t.databases.asc}</span>{sorted === 'asc' && <Check size={14} weight="bold" />}</button>
          <button type="button" className={line} onClick={sort('desc')}><ArrowDown size={16} className="text-ink-3" /><span className="flex-1">{t.databases.desc}</span>{sorted === 'desc' && <Check size={14} weight="bold" />}</button>
          {onFilter && <button type="button" className={line} onClick={run(() => onFilter({ id: prop.id, name: prop.name, kind: prop.type, prop }))}><Funnel size={16} className="text-ink-3" />{t.databases.filterBy}</button>}
          {view.type !== 'calendar' && view.group !== prop.id && (prop.type === 'select' || prop.type === 'checkbox') && <button type="button" className={line} onClick={run(() => db.patchView(view.id, { group: prop.id }))}><Rows size={16} className="text-ink-3" />{t.databases.groupBy}</button>}
          {column && (
            <>
              {rule}
              <button type="button" className={line} onClick={run(() => column.onInsert(column.index))}><ArrowLeft size={16} className="text-ink-3" />{t.databases.insertLeft}</button>
              <button type="button" className={line} onClick={run(() => column.onInsert(column.index + 1))}><ArrowLeft size={16} className="rotate-180 text-ink-3" />{t.databases.insertRight}</button>
            </>
          )}
          {column && <button type="button" className={line} onClick={run(() => db.patchView(view.id, (v) => ({ hidden: [...v.hidden, prop.id] })))}><EyeSlash size={16} className="text-ink-3" />{t.databases.hide}</button>}
        </>
      )}
      {!view && rule}
      <button type="button" className={cx(line, 'hover:bg-danger-soft hover:text-danger')} onClick={run(() => db.removeProp(prop))}><Trash size={16} />{t.databases.deleteProperty}</button>
    </div>
  )
}

// -- options of the view ---------------------------------------------------------------------------------------

type Pane = 'main' | 'sort' | 'new' | { prop: string }

/** Layout, grouping, order and visible properties in one place. */
export function DisplayPanel({ db, view, schema }: { db: Actions; view: View; schema: Schema }) {
  const t = useT()
  const [pane, setPane] = useState<Pane>('main')
  const fields = fieldsOf(schema, t)
  const back = (title: ReactNode) => (
    <div className="flex h-10 items-center gap-1 border-b border-line px-1.5"><IconButton icon={ArrowLeft} size="sm" label={t.common.back} onClick={() => setPane('main')} /><span className="truncate font-medium">{title}</span></div>
  )
  if (pane === 'sort') return <>{back(t.databases.sort)}<SortPanel db={db} view={view} fields={fields} /></>
  if (pane === 'new') return <>{back(t.databases.newProperty)}<NewProperty onPick={(type, name) => { const id = db.addProp(type, name); setPane(type === 'select' || type === 'multi_select' ? { prop: id } : 'main') }} /></>
  if (typeof pane === 'object') {
    const prop = schema.properties.find((p) => p.id === pane.prop)
    if (prop) return <>{back(prop.name)}<PropertyPanel key={prop.id} db={db} prop={prop} onClose={() => setPane('main')} /></>
  }

  const by = schema.properties.find((p) => p.id === view.group)
  const groups = groupable(view.type, schema)
  const free = view.type === 'table' || view.type === 'list'
  const shown = schema.properties.filter((p) => !view.hidden.includes(p.id)).length
  const sorts = view.sort.map((s) => fields.find((f) => f.id === s.prop)?.name).filter(Boolean)
  const toggle = (id: string) => void db.patchView(view.id, (v) => ({ hidden: v.hidden.includes(id) ? v.hidden.filter((x) => x !== id) : [...v.hidden, id] }))
  return (
    <div className="flex max-h-[min(560px,var(--radix-popover-content-available-height))] flex-col">
      <div className="grid shrink-0 grid-cols-4 gap-1 p-2 pb-1">
        {(['table', 'board', 'list', 'calendar'] as const).map((type) => {
          const I = VIEW_ICON[type]
          const on = view.type === type
          return (
            <button key={type} type="button" aria-pressed={on} onClick={() => { if (!on) void db.layout(view, type) }} className={cx('flex h-14 flex-col items-center justify-center gap-1 rounded-lg text-xs transition-colors', on ? 'bg-active text-ink' : 'text-ink-2 hover:bg-hover hover:text-ink')}>
              <I size={18} />{t.databases.views[type]}
            </button>
          )
        })}
      </div>
      <div className="shrink-0 p-1" onKeyDown={walk}>
        {(free || groups.length > 0) && (
          <Menu align="end" items={[
            free && { type: 'check', label: t.databases.noGroup, checked: !by, onSelect: () => void db.patchView(view.id, { group: null }) },
            ...groups.map((p): MenuEntry => ({ type: 'check', icon: typeIcon(p.type), label: p.name, checked: p.id === view.group, onSelect: () => void db.patchView(view.id, { group: p.id }) })),
          ]}>
            <button type="button" className={line}><Rows size={16} className="shrink-0 text-ink-3" /><span className="flex-1">{view.type === 'calendar' ? t.databases.dateBy : view.type === 'board' ? t.databases.columnsBy : t.databases.group}</span><span className="max-w-32 truncate text-ink-3">{by?.name ?? t.common.none}</span><CaretDown size={12} className="shrink-0 text-ink-4" /></button>
          </Menu>
        )}
        {view.type !== 'calendar' && (
          <button type="button" className={line} onClick={() => setPane('sort')}><SortAscending size={16} className="shrink-0 text-ink-3" /><span className="flex-1">{t.databases.sort}</span><span className="max-w-32 truncate text-ink-3">{sorts.join(', ') || t.databases.manual}</span><CaretRight size={12} className="shrink-0 text-ink-4" /></button>
        )}
      </div>
      <div className="flex shrink-0 items-center justify-between border-t border-line pb-0.5 pl-3 pr-2 pt-1.5 text-xs text-ink-3">
        {t.databases.properties}
        {schema.properties.length > 1 && <button type="button" className="rounded-sm px-1 py-0.5 hover:text-ink touch:py-2" onClick={() => void db.patchView(view.id, { hidden: shown ? schema.properties.map((p) => p.id) : [] })}>{shown ? t.databases.hideAll : t.databases.showAll}</button>}
      </div>
      <div className="scroll-area min-h-0 px-1">
        <Sortable items={schema.properties} onMove={(from, gap) => void db.moveProp(from, gap)}>
          {(p, grip, dragged) => {
            const I = typeIcon(p.type)
            const off = view.hidden.includes(p.id)
            return (
              <div className={cx('group/prop flex min-h-8 items-center rounded-md pr-0.5 touch:min-h-11', dragged ? 'bg-raised shadow-pop' : 'hover:bg-hover')}>
                <span {...grip} aria-label={t.databases.reorder} className="grid h-8 w-6 shrink-0 cursor-grab touch-none place-items-center text-ink-4 touch:w-8"><DotsSixVertical size={14} weight="bold" /></span>
                <button type="button" onClick={() => setPane({ prop: p.id })} className={cx('flex min-w-0 flex-1 items-center gap-2 self-stretch text-left outline-offset-[-2px]', off && 'text-ink-3')}><I size={16} className="shrink-0 text-ink-3" /><span className="truncate">{p.name}</span></button>
                <button type="button" aria-pressed={!off} aria-label={`${off ? t.databases.show : t.databases.hide}: ${p.name}`} onClick={() => toggle(p.id)} className={cx('grid size-7 shrink-0 place-items-center rounded-md hover:bg-active touch:size-10', off ? 'text-ink-4' : 'text-ink-2')}>{off ? <EyeSlash size={16} /> : <Eye size={16} />}</button>
              </div>
            )
          }}
        </Sortable>
      </div>
      <div className="shrink-0 p-1"><button type="button" className={cx(line, 'text-ink-2')} onClick={() => setPane('new')}><Plus size={14} className="mx-px text-ink-3" />{t.databases.newProperty}</button></div>
    </div>
  )
}

