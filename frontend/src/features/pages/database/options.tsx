import { Check, DotsSixVertical, DotsThree, Plus, Trash, X } from '@phosphor-icons/react'
import { type KeyboardEvent, useEffect, useRef, useState } from 'react'
import type { Prop, SelectOption } from '@/api/pages'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { HueSwatches, match, Popover } from '@/ui'
import { Sortable } from './drag'
import type { Actions } from './model'
import { Chip, DraftInput } from './values'

export const line = 'flex min-h-8 w-full select-none items-center gap-2 rounded-md px-2 text-left outline-offset-[-2px] hover:bg-hover disabled:pointer-events-none disabled:opacity-40 touch:min-h-11'
export const fine = () => typeof matchMedia !== 'undefined' && !matchMedia('(hover: none)').matches

/** Name, colour and removal of one option. */
export function OptionForm({ db, prop, option, onDone }: { db: Actions; prop: Prop; option: SelectOption; onDone: () => void }) {
  const t = useT()
  return (
    <div className="w-51 p-1">
      <div className="space-y-2.5 p-1.5">
        <DraftInput autoFocus={fine()} aria-label={t.databases.optionName} value={option.name} maxLength={100} onFocus={(e) => e.target.select()} onSave={(name) => void db.patchOption(prop.id, option.id, { name })} onEnter={onDone} />
        <HueSwatches value={option.color} onChange={(color) => void db.patchOption(prop.id, option.id, { color })} />
      </div>
      <button type="button" className={cx(line, 'hover:bg-danger-soft hover:text-danger')} onClick={() => { onDone(); void db.removeOption(prop.id, option) }}><Trash size={16} />{t.databases.deleteOption}</button>
    </div>
  )
}

function OptionLine({ db, prop, option, on, active, onPick, grip, dragged, onHover }: {
  db: Actions; prop: Prop; option: SelectOption; on?: boolean; active?: boolean; onPick?: () => void; grip?: { onPointerDown: (e: React.PointerEvent) => void }; dragged?: boolean; onHover?: () => void
}) {
  const t = useT()
  const [open, setOpen] = useState(false)
  return (
    <div
      role="option" aria-selected={!!on} data-active={active || undefined} onPointerMove={onHover}
      className={cx('group/option flex min-h-8 items-center rounded-md pr-1 touch:min-h-11', dragged ? 'bg-raised shadow-pop' : (active || open) && 'bg-hover')}
    >
      <span {...grip} className={cx('grid h-8 w-5 shrink-0 cursor-grab touch-none place-items-center text-ink-4 opacity-0 group-hover/option:opacity-100 touch:w-7 touch:opacity-100', !grip && 'invisible')}><DotsSixVertical size={14} weight="bold" /></span>
      <button type="button" tabIndex={-1} onClick={onPick ?? (() => setOpen(true))} className="flex min-w-0 flex-1 items-center self-stretch text-left"><Chip option={option} /></button>
      {on && <Check size={14} weight="bold" className="mx-1.5 shrink-0" />}
      <Popover
        open={open} onOpenChange={setOpen} side="right" align="start" className="p-0"
        trigger={<button type="button" tabIndex={-1} aria-label={`${t.databases.editOption}: ${option.name}`} className="grid size-6 shrink-0 place-items-center rounded-md text-ink-3 opacity-0 hover:bg-active hover:text-ink aria-expanded:opacity-100 group-hover/option:opacity-100 touch:size-10 touch:opacity-100"><DotsThree size={16} weight="bold" /></button>}
      >
        <OptionForm db={db} prop={prop} option={option} onDone={() => setOpen(false)} />
      </Popover>
    </div>
  )
}

/** The options of a property for editing, without choosing one. */
export function OptionList({ db, prop }: { db: Actions; prop: Prop }) {
  const t = useT()
  const [text, setText] = useState('')
  const taken = prop.options.some((o) => o.name.toLowerCase() === text.trim().toLowerCase())
  return (
    <>
      <div className="scroll-area max-h-52">
        <Sortable items={prop.options} onMove={(from, gap) => void db.moveOption(prop.id, from, gap)}>
          {(o, grip, dragged) => <OptionLine db={db} prop={prop} option={o} grip={grip} dragged={dragged} />}
        </Sortable>
      </div>
      <label className="flex min-h-8 items-center gap-2 rounded-md pl-2 text-ink-3 focus-within:bg-hover touch:min-h-11">
        <Plus size={14} />
        <input
          value={text} onChange={(e) => setText(e.target.value)} placeholder={t.databases.addOption} aria-label={t.databases.addOption} maxLength={100} className="h-8 min-w-0 flex-1 bg-transparent text-ink outline-none"
          onKeyDown={(e) => { if (e.key === 'Enter' && text.trim() && !taken) { e.preventDefault(); db.addOption(prop.id, text); setText('') } }}
        />
      </label>
    </>
  )
}

/** Choosing one or several options by clicking or typing; new names become new options. */
export function OptionPicker({ db, prop, value, onChange, onClose, seed = '', wide }: {
  db: Actions; prop: Prop; value: string[]; onChange: (ids: string[]) => void; onClose: () => void; seed?: string; wide?: boolean
}) {
  const t = useT()
  const many = prop.type === 'multi_select'
  const [text, setText] = useState(seed)
  const found = text.trim() ? prop.options.filter((o) => match(text, [o.name]) > 0) : prop.options
  const fresh = text.trim() && !prop.options.some((o) => o.name.toLowerCase() === text.trim().toLowerCase()) ? text.trim() : null
  const [active, setActive] = useState(() => (seed ? 0 : Math.max(0, prop.options.findIndex((o) => value.includes(o.id)))))
  const at = Math.min(active, found.length - (fresh ? 0 : 1))
  const list = useRef<HTMLDivElement>(null)
  const box = useRef<HTMLInputElement>(null)
  useEffect(() => { list.current?.querySelector('[data-active]')?.scrollIntoView({ block: 'nearest' }) }, [])

  const pick = (id: string, toggle = true) => {
    if (!many) {
      if (!value.includes(id)) onChange([id])
      else if (toggle) onChange([])
      onClose()
      return
    }
    onChange(value.includes(id) ? value.filter((v) => v !== id) : [...value, id])
    setText('')
    box.current?.focus({ preventScroll: true })
  }
  const create = () => fresh && pick(db.addOption(prop.id, fresh))
  const onKey = (e: KeyboardEvent) => {
    const by = { ArrowDown: 1, ArrowUp: -1 }[e.key]
    if (by) {
      e.preventDefault()
      const size = found.length + (fresh ? 1 : 0)
      if (size) setActive((at + by + size) % size)
      requestAnimationFrame(() => list.current?.querySelector('[data-active]')?.scrollIntoView({ block: 'nearest' }))
    } else if (e.key === 'Enter') {
      e.preventDefault()
      e.stopPropagation()
      const o = found[at]
      if (o) pick(o.id, false)
      else if (fresh) create()
      else onClose()
    } else if (e.key === 'Backspace' && !text && value.length) { e.preventDefault(); onChange(value.slice(0, -1)) }
  }
  return (
    <div className={cx('flex max-h-80 flex-col', !wide && 'w-66')}>
      <div className="flex shrink-0 flex-wrap items-center gap-1 border-b border-line p-1.5" onClick={() => box.current?.focus()}>
        {value.map((v) => {
          const o = prop.options.find((x) => x.id === v)
          return o && (
            <span key={v} data-hue={o.color} className="inline-flex h-6 max-w-full items-center rounded-sm bg-hue-soft pl-1.5 text-sm text-hue-ink touch:h-8">
              <span className="truncate">{o.name}</span>
              <button type="button" tabIndex={-1} aria-label={`${t.common.delete}: ${o.name}`} onClick={() => onChange(value.filter((x) => x !== v))} className="grid size-5 shrink-0 place-items-center rounded-sm opacity-60 hover:opacity-100 touch:size-8"><X size={10} weight="bold" /></button>
            </span>
          )
        })}
        <input
          ref={box} autoFocus={fine()} value={text} onChange={(e) => { setText(e.target.value); setActive(0) }} onKeyDown={onKey} maxLength={100}
          placeholder={value.length ? '' : t.databases.findOption} aria-label={t.databases.findOption} className="h-6 min-w-20 flex-1 bg-transparent px-1 outline-none touch:h-9"
        />
      </div>
      <div ref={list} role="listbox" aria-label={prop.name} className="scroll-area min-h-0 p-1">
        <Sortable items={found} disabled={!!text.trim()} onMove={(from, gap) => void db.moveOption(prop.id, from, gap)}>
          {(o, grip, dragged) => (
            <OptionLine db={db} prop={prop} option={o} on={value.includes(o.id)} active={found[at]?.id === o.id} dragged={dragged} grip={text.trim() ? undefined : grip} onPick={() => pick(o.id)} onHover={() => { const i = found.indexOf(o); if (i !== at) setActive(i) }} />
          )}
        </Sortable>
        {fresh && (
          <button type="button" tabIndex={-1} data-active={at === found.length || undefined} onPointerMove={() => setActive(found.length)} onClick={create} className={cx(line, at === found.length && 'bg-hover')}>
            <Plus size={14} className="text-ink-3" /><span className="truncate">{t.databases.createOption(fresh)}</span>
          </button>
        )}
        {!found.length && !fresh && <p className="px-2 py-3 text-sm text-ink-3">{t.databases.noOptions}</p>}
      </div>
    </div>
  )
}
