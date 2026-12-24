import { ArrowUpRight, Plus } from '@phosphor-icons/react'
import { useEffect, useRef, useState } from 'react'
import { type PageOut, type Prop, type Schema, usePage, type Value as Raw, type Values } from '@/api/pages'
import { useLocale, useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { useMediaQuery } from '@/lib/media'
import { Popover, TextArea } from '@/ui'
import { CellSheet, fromText, ValuePanel } from './editors'
import { isEmpty } from './logic'
import { type Actions, actionsOf } from './model'
import { NewProperty, PropertyPanel } from './panels'
import { Box, TYPE_ICON, Value } from './values'

/** The properties of a row that is open as a page, between its title and its text. */
export default function RowProperties({ page }: { page: PageOut }) {
  const id = page.database?.id ?? ''
  // The database itself is needed to change its options; the page brings enough to show the values at once.
  const { data } = usePage(id)
  if (!page.database) return null
  return <div className="mb-5 mt-1"><PropertyList db={actionsOf(id)} row={page.id} title={page.title} schema={data?.schema ?? page.database.schema} values={page.properties} /></div>
}

export function PropertyList({ db, row, title, schema, values }: { db: Actions; row: string; title: string; schema: Schema; values: Values }) {
  const t = useT()
  const [adding, setAdding] = useState(false)
  const [panel, setPanel] = useState<string | null>(null)
  return (
    <div>
      {schema.properties.map((p) => {
        const I = TYPE_ICON[p.type]
        return (
          <div key={p.id} className="grid min-h-8 grid-cols-[136px_minmax(0,1fr)] items-start gap-1 touch:min-h-11 touch:grid-cols-[124px_minmax(0,1fr)]">
            <Popover open={panel === p.id} onOpenChange={(o) => setPanel(o ? p.id : null)} className="w-64 p-0" trigger={(
              <button type="button" title={p.name} className="-ml-2 flex h-8 min-w-0 max-w-full items-center gap-2 rounded-md px-2 text-left text-sm text-ink-3 transition-colors hover:bg-hover aria-expanded:bg-active touch:h-11"><I size={15} className="shrink-0" /><span className="truncate">{p.name}</span></button>
            )}>
              <div className="scroll-area max-h-(--radix-popover-content-available-height)"><PropertyPanel db={db} prop={p} onClose={() => setPanel(null)} /></div>
            </Popover>
            <Property db={db} prop={p} value={values[p.id]} title={title} onChange={(v) => void db.set(row, p.id, v)} />
          </div>
        )
      })}
      <Popover open={adding} onOpenChange={setAdding} className="w-60 p-0" trigger={<button type="button" className="-ml-2 flex h-8 items-center gap-2 rounded-md px-2 text-sm text-ink-3 transition-colors hover:bg-hover hover:text-ink aria-expanded:bg-active touch:h-11"><Plus size={14} />{t.databases.newProperty}</button>}>
        <NewProperty onPick={(type, name) => { db.addProp(type, name); setAdding(false) }} />
      </Popover>
    </div>
  )
}

const field = '-ml-2 flex min-h-8 w-full min-w-0 items-center rounded-md px-2 text-left transition-colors hover:bg-hover aria-expanded:bg-active touch:min-h-11'

function Property({ db, prop, value, title, onChange }: { db: Actions; prop: Prop; value: Raw; title: string; onChange: (v: Raw) => void }) {
  const t = useT()
  const comma = useLocale() === 'ru'
  const touch = useMediaQuery('(hover: none)')
  const [open, setOpen] = useState(false)
  if (prop.type === 'checkbox') {
    return <button type="button" role="checkbox" aria-checked={value === true} aria-label={prop.name} onClick={() => onChange(value !== true)} className={cx(field, 'w-fit!')}><Box on={value === true} /></button>
  }
  const link = prop.type === 'url' && !isEmpty(value) && <a href={String(value)} target="_blank" rel="noreferrer noopener" aria-label={t.databases.openLink} title={t.databases.openLink} className="grid size-8 shrink-0 place-items-center rounded-md text-ink-3 hover:bg-hover hover:text-ink touch:size-11"><ArrowUpRight size={15} /></a>
  if (touch) {
    return (
      <div className="flex min-w-0">
        <button type="button" onClick={() => setOpen(true)} className={cx(field, isEmpty(value) && 'text-ink-4')}>{isEmpty(value) ? t.databases.empty : prop.type === 'text' ? <span className="py-2.5 [overflow-wrap:anywhere]">{String(value)}</span> : <Value prop={prop} value={value} link={false} />}</button>
        {link}
        {open && <CellSheet db={db} prop={prop} value={value} title={title} comma={comma} onChange={onChange} onClose={() => setOpen(false)} />}
      </div>
    )
  }
  if (prop.type === 'text' || prop.type === 'number' || prop.type === 'url') return <div className="flex min-w-0"><Written prop={prop} value={value} comma={comma} onChange={onChange} />{link}</div>
  const many = Array.isArray(value) && prop.options.filter((o) => value.includes(o.id))
  return (
    <Popover open={open} onOpenChange={setOpen} className={prop.type === 'date' ? 'p-2.5' : 'overflow-hidden p-0'} trigger={(
      <button type="button" className={cx(field, isEmpty(value) && 'text-ink-4')}>
        {isEmpty(value) ? t.databases.empty : many ? <span className="flex min-w-0 flex-wrap gap-1 py-1.5">{value.map((v) => <Value key={v} prop={{ ...prop, type: 'select' }} value={v} />)}</span> : <Value prop={prop} value={value} />}
      </button>
    )}>
      <ValuePanel db={db} prop={prop} value={value} onChange={onChange} onDone={() => setOpen(false)} />
    </Popover>
  )
}

function Written({ prop, value, comma, onChange }: { prop: Prop; value: Raw; comma: boolean; onChange: (v: Raw) => void }) {
  const t = useT()
  const shown = value === null || value === undefined ? '' : prop.type === 'number' && comma ? String(value).replace('.', ',') : String(value)
  const [text, setText] = useState(shown)
  const typing = useRef(false)
  useEffect(() => { if (!typing.current) setText(shown) }, [shown])
  const save = () => {
    typing.current = false
    if (text.trim() === shown) return
    const v = fromText(prop.type, text)
    if (v === undefined) setText(shown)
    else onChange(v)
  }
  return (
    <TextArea
      plain value={text} placeholder={t.databases.empty} aria-label={prop.name} inputMode={prop.type === 'number' ? 'decimal' : prop.type === 'url' ? 'url' : undefined}
      onFocus={() => { typing.current = true }} onChange={(e) => setText(prop.type === 'text' ? e.target.value : e.target.value.replace(/\n/g, ''))} onBlur={save}
      onKeyDown={(e) => {
        if (e.key === 'Enter' && !(e.shiftKey && prop.type === 'text')) { e.preventDefault(); e.currentTarget.blur() }
        if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); setText(shown); const el = e.currentTarget; requestAnimationFrame(() => el.blur()) }
      }}
      className="-ml-2 w-full min-w-0 rounded-md px-2 py-1.5 transition-[background-color,box-shadow] [overflow-wrap:anywhere] hover:bg-hover focus:bg-transparent focus:shadow-[inset_0_0_0_1.5px_var(--ink)]"
    />
  )
}
