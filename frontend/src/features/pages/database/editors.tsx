import { type KeyboardEvent, type ReactNode, useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { Prop, Value as Raw } from '@/api/pages'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { Button, DatePanel, Dialog, Input, Popover, TextArea } from '@/ui'
import { address, readNumber } from './logic'
import type { Actions } from './model'
import { fine, line, OptionPicker } from './options'
import { Box } from './values'

export type Leave = 'stay' | 'away' | 'down' | 'up' | 'left' | 'right'

const asText = (value: Raw) => (value === null || value === undefined ? '' : String(value))
const localNumber = (value: Raw, comma: boolean) => (comma ? asText(value).replace('.', ',') : asText(value))
/** Typed text as a value; `undefined` when it does not fit, so that nothing gets lost by a slip. */
export function fromText(type: Prop['type'], text: string): Raw {
  const s = text.trim()
  if (!s) return null
  return type === 'number' ? (readNumber(s) ?? undefined) : type === 'url' ? (/\s/.test(s) ? undefined : address(s)) : s
}

/** Lies exactly over the cell, so the text does not move when editing begins, and grows with it. */
export function TextEditor({ value, seed, single, inset = 0, className, onSave, onLeave, label }: {
  value: string; seed?: string; single?: boolean; inset?: number; className?: string; onSave: (text: string) => void; onLeave: (how: Leave, text: string) => void; label: string
}) {
  const [text, setText] = useState(seed ?? value)
  const box = useRef<HTMLTextAreaElement>(null)
  const closed = useRef(false)
  const [width, setWidth] = useState<number | undefined>()
  useLayoutEffect(() => {
    const el = box.current!
    setWidth(Math.max(el.parentElement!.offsetWidth - inset, single ? 0 : 280))
    el.focus({ preventScroll: true })
    el.setSelectionRange(el.value.length, el.value.length)
  }, [inset, single])
  // biome-ignore lint: height follows the text
  useLayoutEffect(() => { const el = box.current!; el.style.height = 'auto'; el.style.height = `${Math.min(el.scrollHeight, 240)}px` }, [text, width])
  const finish = (save: boolean, how: Leave) => {
    if (closed.current) return
    closed.current = true
    if (save && text !== value) onSave(text)
    onLeave(how, save ? text : value)
  }
  return (
    <textarea
      ref={box} rows={1} value={text} aria-label={label} style={{ width, left: inset }} onChange={(e) => setText(single ? e.target.value.replace(/\n/g, ' ') : e.target.value)} onBlur={() => finish(true, 'away')}
      onKeyDown={(e) => {
        e.stopPropagation()
        if (e.nativeEvent.isComposing) return
        const go = (save: boolean, how: Leave) => { e.preventDefault(); finish(save, how) }
        if (e.key === 'Escape') go(false, 'stay')
        else if (e.key === 'Enter' && !(e.shiftKey && !single)) go(true, 'down')
        else if (e.key === 'Tab') go(true, e.shiftKey ? 'left' : 'right')
        // After typing over a cell the arrows go on through the table, as in every spreadsheet.
        else if (seed !== undefined && (e.key === 'ArrowDown' || e.key === 'ArrowUp')) go(true, e.key === 'ArrowDown' ? 'down' : 'up')
      }}
      className={cx('absolute top-0 z-30 block min-h-full resize-none overflow-y-auto rounded-md bg-raised px-2 py-2 text-ink shadow-[0_0_0_1.5px_var(--ink),0_8px_24px_-6px_rgb(0_0_0/0.18)] outline-none', className)}
    />
  )
}

/** The editor of one cell on a computer. */
export function CellEditor({ db, prop, value, seed, onChange, onLeave, comma }: { db: Actions; prop: Prop; value: Raw; seed?: string; onChange: (v: Raw) => void; onLeave: (how: Leave) => void; comma: boolean }) {
  const panel = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (seed === undefined || prop.type !== 'date') return
    // The date field keeps its own text, so the first typed character is handed to it.
    const input = panel.current?.querySelector('input')
    if (!input) return
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(input, seed)
    input.dispatchEvent(new Event('input', { bubbles: true }))
  }, [seed, prop.type])
  if (prop.type === 'text' || prop.type === 'number' || prop.type === 'url') {
    return (
      <TextEditor
        label={prop.name} value={prop.type === 'number' ? localNumber(value, comma) : asText(value)} seed={seed} single={prop.type === 'number'} className={cx(prop.type === 'number' && 'text-right tabular-nums')}
        onSave={(s) => { const v = fromText(prop.type, s); if (v !== undefined) onChange(v) }} onLeave={onLeave}
      />
    )
  }
  const tab = (e: KeyboardEvent) => { if (e.key === 'Tab') { e.preventDefault(); onLeave(e.shiftKey ? 'left' : 'right') } }
  return (
    <Popover open onOpenChange={(o) => { if (!o) onLeave('stay') }} anchor={<span className="pointer-events-none absolute inset-0" />} className={prop.type === 'date' ? 'p-2.5' : 'overflow-hidden p-0'}>
      <div ref={panel} onKeyDownCapture={tab}><ValuePanel db={db} prop={prop} value={value} seed={seed} onChange={onChange} onDone={() => onLeave('stay')} /></div>
    </Popover>
  )
}

/** Choosing a value: options, a date or yes and no. */
export function ValuePanel({ db, prop, value, seed, onChange, onDone, wide }: { db: Actions; prop: Prop; value: Raw; seed?: string; onChange: (v: Raw) => void; onDone: () => void; wide?: boolean }) {
  const t = useT()
  if (prop.type === 'checkbox') {
    return (
      <div className={wide ? '' : 'w-48 p-1'}>
        {[true, false].map((v) => <button key={String(v)} type="button" className={line} onClick={() => { onChange(v); onDone() }}><Box on={v} />{v ? t.databases.checked : t.databases.unchecked}</button>)}
      </div>
    )
  }
  if (prop.type === 'date') {
    const s = asText(value)
    return <DatePanel withTime clearable value={s ? s.slice(0, 10) : null} time={s.length > 10 ? s.slice(11, 16) : null} onChange={(day, time, done) => { onChange(day ? day + (time ? `T${time.slice(0, 5)}` : '') : null); if (done) onDone() }} />
  }
  const many = prop.type === 'multi_select'
  return <OptionPicker db={db} prop={prop} wide={wide} seed={seed} value={Array.isArray(value) ? value : value ? [String(value)] : []} onChange={(ids) => onChange(many ? ids : (ids[0] ?? null))} onClose={onDone} />
}

/** One value for many rows at once. */
export function ValueForm({ db, prop, onSave }: { db: Actions; prop: Prop; onSave: (v: Raw) => void }) {
  const t = useT()
  const [value, setValue] = useState<Raw>(null)
  const [text, setText] = useState('')
  if (prop.type === 'multi_select') {
    return (
      <div>
        <ValuePanel db={db} prop={prop} value={value} onChange={setValue} onDone={() => onSave(value)} />
        <div className="flex justify-end border-t border-line p-1.5"><Button size="sm" variant="primary" onClick={() => onSave(value)}>{t.common.done}</Button></div>
      </div>
    )
  }
  if (prop.type === 'text' || prop.type === 'number' || prop.type === 'url') {
    const send = () => { const v = fromText(prop.type, text); if (v !== undefined) onSave(v) }
    return (
      <form className="flex w-72 gap-1.5 p-2" onSubmit={(e) => { e.preventDefault(); send() }}>
        <Input autoFocus={fine()} value={text} inputMode={prop.type === 'number' ? 'decimal' : undefined} onChange={(e) => setText(e.target.value)} placeholder={prop.name} aria-label={prop.name} />
        <Button type="submit" variant="primary">{t.common.done}</Button>
      </form>
    )
  }
  return <div className={cx(prop.type === 'date' && 'p-2.5')}><ValuePanel db={db} prop={prop} value={null} onChange={onSave} onDone={() => undefined} /></div>
}

/** The editor of one cell on a phone: a sheet with room for fingers and the keyboard. */
export function CellSheet({ db, prop, value, title, onChange, onClose, comma }: { db: Actions; prop: Prop; value: Raw; title: string; onChange: (v: Raw) => void; onClose: () => void; comma: boolean }) {
  const t = useT()
  const typed = prop.type === 'text' || prop.type === 'number' || prop.type === 'url'
  const was = prop.type === 'number' ? localNumber(value, comma) : asText(value)
  const [text, setText] = useState(was)
  const close = () => {
    if (typed && text !== was) { const v = fromText(prop.type, text); if (v !== undefined) onChange(v) }
    onClose()
  }
  let body: ReactNode
  if (prop.type === 'text') body = <TextArea autoFocus value={text} rows={3} maxRows={10} aria-label={prop.name} onChange={(e) => setText(e.target.value)} onFocus={(e) => e.target.setSelectionRange(text.length, text.length)} />
  else if (typed) body = <Input autoFocus value={text} inputMode={prop.type === 'number' ? 'decimal' : 'url'} enterKeyHint="done" autoCapitalize="none" aria-label={prop.name} onChange={(e) => setText(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter') close() }} />
  else if (prop.type === 'date') body = <div className="mx-auto w-75"><ValuePanel db={db} prop={prop} value={value} onChange={onChange} onDone={onClose} /></div>
  else body = <div className="-mx-3 -my-2"><ValuePanel db={db} prop={prop} value={value} onChange={onChange} onDone={onClose} wide /></div>
  return (
    <Dialog open onOpenChange={(o) => { if (!o) close() }} title={prop.name} description={title || t.common.untitled} footer={typed || prop.type === 'multi_select' ? <Button variant="primary" className="w-full" onClick={close}>{t.common.done}</Button> : undefined}>
      {body}
    </Dialog>
  )
}
