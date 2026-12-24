import {
  ArrowDown, ArrowLeft, ArrowRight, ArrowUp, CaretDown, CheckSquareOffset, CopySimple, DotsThree, DownloadSimple, Funnel, MagnifyingGlass, PencilSimple, Plus, SlidersHorizontal, Trash, UploadSimple, X,
} from '@phosphor-icons/react'
import { type PointerEvent, useEffect, useRef, useState } from 'react'
import type { Filter, PageOut, View } from '@/api/pages'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { Button, ContextMenu, IconButton, Input, Menu, type MenuEntry, Popover, Tooltip, useCompact } from '@/ui'
import { Sortable } from './drag'
import { isReady } from './logic'
import type { Actions } from './model'
import { fine } from './options'
import { DisplayPanel, type Field, FieldList, fieldsOf, FilterPanel, freshFilter, SortPanel, useFilterText } from './panels'
import { DraftInput, TYPE_ICON, VIEW_ICON } from './values'

export function Toolbar({ db, page, view, onView, search, onSearch, onAdd, adding, setAdding, onImport, onSelectMode }: {
  db: Actions; page: PageOut; view: View; onView: (id: string) => void; search: string | null; onSearch: (s: string | null) => void; onAdd: () => void
  adding: boolean; setAdding: (o: boolean) => void; onImport: () => void; onSelectMode?: () => void
}) {
  const t = useT()
  const compact = useCompact()
  const [naming, setNaming] = useState<string | null>(null)
  const strip = useRef<HTMLDivElement>(null)
  const schema = page.schema!
  const fields = fieldsOf(schema, t)

  // biome-ignore lint: when another view is chosen
  useEffect(() => { strip.current?.querySelector('[aria-selected=true]')?.scrollIntoView({ block: 'nearest', inline: 'nearest' }) }, [view.id])

  const menuOf = (v: View): MenuEntry[] => {
    const index = page.views.indexOf(v)
    return [
      { icon: PencilSimple, label: t.common.rename, onSelect: () => setTimeout(() => setNaming(v.id)) },
      { type: 'sub', icon: VIEW_ICON[v.type], label: t.databases.changeLayout, items: (['table', 'board', 'list', 'calendar'] as const).map((type): MenuEntry => ({ type: 'check', icon: VIEW_ICON[type], label: t.databases.views[type], checked: v.type === type, onSelect: () => void db.layout(v, type) })) },
      { icon: CopySimple, label: t.common.duplicate, onSelect: () => onView(db.copyView(v)) },
      index > 0 && { icon: ArrowLeft, label: compact ? t.databases.moveUp : t.databases.moveLeft, onSelect: () => void db.moveView(index, index - 1) },
      index < page.views.length - 1 && { icon: ArrowRight, label: compact ? t.databases.moveDown : t.databases.moveRight, onSelect: () => void db.moveView(index, index + 2) },
      { type: 'separator' },
      { icon: Trash, label: t.common.delete, danger: true, disabled: page.views.length < 2, onSelect: () => { const next = db.removeView(v); if (v.id === view.id && next) onView(next) } },
    ]
  }
  const newView: MenuEntry[] = (['table', 'board', 'list', 'calendar'] as const).map((type) => ({ icon: VIEW_ICON[type], label: t.databases.views[type], onSelect: () => onView(db.addView(type)) }))
  const Shape = VIEW_ICON[view.type]
  const pick = (f: Field) => {
    setAdding(false)
    void db.patchView(view.id, (v) => ({ filters: [...v.filters, freshFilter(f)] }))
  }
  const active = view.filters.some(isReady)

  return (
    <div className="flex h-11 shrink-0 items-center gap-1 px-4 md:px-10">
      {compact ? (
        <div className="min-w-0 flex-1">
          {naming ? <Rename db={db} view={page.views.find((v) => v.id === naming)!} onDone={() => setNaming(null)} /> : (
            <Menu align="start" className="min-w-60" items={[
              ...page.views.map((v): MenuEntry => ({ type: 'check', icon: VIEW_ICON[v.type], label: v.name, checked: v.id === view.id, onSelect: () => onView(v.id) })),
              { type: 'separator' },
              { type: 'sub', icon: Plus, label: t.databases.addView, items: newView },
              { type: 'sub', icon: DotsThree, label: `«${view.name}»`, items: menuOf(view) },
            ]}>
              <button type="button" className="-ml-2 flex h-10 max-w-full items-center gap-1.5 rounded-md px-2 font-medium aria-expanded:bg-active"><Shape size={17} className="shrink-0 text-ink-3" /><span className="truncate">{view.name}</span><CaretDown size={12} className="shrink-0 text-ink-3" /></button>
            </Menu>
          )}
        </div>
      ) : (
        <div className="-ml-2 flex min-w-0 flex-1 items-center">
          <div ref={strip} role="tablist" aria-label={t.databases.display} className="no-scrollbar min-w-0 overflow-x-auto">
            <Sortable axis="x" items={page.views} className="flex gap-0.5" onMove={(from, gap) => void db.moveView(from, gap)}>
              {(v, grip, dragged) => naming === v.id ? <Rename db={db} view={v} onDone={() => setNaming(null)} /> : (
                <Tab view={v} on={v.id === view.id} menu={menuOf(v)} grip={grip} dragged={dragged} onPick={() => onView(v.id)} onRename={() => setNaming(v.id)} />
              )}
            </Sortable>
          </div>
          <Menu align="start" items={newView}><IconButton icon={Plus} label={t.databases.addView} className="ml-0.5" /></Menu>
        </div>
      )}
      {search !== null ? (
        <div className="relative w-52 max-md:absolute max-md:inset-x-4 max-md:z-10 max-md:w-auto max-md:bg-canvas">
          <MagnifyingGlass size={15} className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-ink-3" />
          <Input
            autoFocus value={search} placeholder={t.databases.search} aria-label={t.databases.search} className="w-full pl-8! pr-8!" onChange={(e) => onSearch(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); onSearch(null) } }} onBlur={() => { if (!search.trim()) onSearch(null) }}
          />
          <IconButton icon={X} size="sm" label={t.databases.clearSearch} onMouseDown={(e) => e.preventDefault()} onClick={() => onSearch(null)} className="absolute right-1 top-1/2 -translate-y-1/2" />
        </div>
      ) : <IconButton icon={MagnifyingGlass} label={t.databases.search} onClick={() => onSearch('')} />}
      <Popover open={adding} onOpenChange={setAdding} align="end" className="p-0" trigger={<IconButton icon={Funnel} weight={active ? 'fill' : 'regular'} label={t.databases.filter} className={cx(active && 'text-ink')} />}>
        <FieldList fields={fields} title={t.databases.findProperty} onPick={pick} />
      </Popover>
      <Display db={db} page={page} view={view} />
      <Menu className="min-w-52" items={[
        onSelectMode && { icon: CheckSquareOffset, label: t.databases.selectMode, onSelect: onSelectMode },
        { icon: UploadSimple, label: t.databases.importCsv, onSelect: onImport },
        { icon: DownloadSimple, label: t.databases.exportCsv, onSelect: () => { const a = document.createElement('a'); a.href = `/api/pages/${page.id}/rows.csv`; a.download = ''; a.click() } },
      ]}>
        <IconButton icon={DotsThree} weight="bold" label={t.common.more} />
      </Menu>
      {compact ? <IconButton icon={Plus} weight="bold" label={t.databases.newEntry} onClick={onAdd} className="-mr-1.5 text-ink!" /> : <Button variant="primary" size="sm" icon={Plus} onClick={onAdd} className="ml-1.5">{t.databases.newEntry}</Button>}
    </div>
  )
}

function Display({ db, page, view }: { db: Actions; page: PageOut; view: View }) {
  const t = useT()
  const [open, setOpen] = useState(false)
  return (
    <Popover open={open} onOpenChange={setOpen} align="end" className="w-76 p-0" trigger={<IconButton icon={SlidersHorizontal} label={t.databases.display} />}>
      <DisplayPanel key={view.id} db={db} view={view} schema={page.schema!} />
    </Popover>
  )
}

function Tab({ view, on, menu, grip, dragged, onPick, onRename }: { view: View; on: boolean; menu: MenuEntry[]; grip: { onPointerDown: (e: PointerEvent) => void }; dragged: boolean; onPick: () => void; onRename: () => void }) {
  const I = VIEW_ICON[view.type]
  const look = cx('flex h-8 max-w-52 select-none items-center gap-1.5 rounded-md px-2 outline-offset-[-2px] transition-colors', on ? 'bg-active text-ink' : 'text-ink-2 hover:bg-hover hover:text-ink', dragged && 'bg-raised! shadow-pop')
  const [open, setOpen] = useState(false)
  const body = <><I size={16} className={cx('shrink-0', !on && 'text-ink-3')} /><span className="truncate">{view.name}</span></>
  // The open view answers a second click with its menu; the others open first.
  return (
    <ContextMenu items={menu}>
      <span className="flex" onDoubleClick={onRename}>
        {on ? (
          <Menu align="start" items={menu} open={open} onOpenChange={(o) => { if (!o) setOpen(false) }}>
            <button type="button" role="tab" aria-selected className={look} onPointerDown={(e) => { grip.onPointerDown(e); e.preventDefault() }} onClick={() => setOpen(true)} onKeyDown={(e) => { if (e.key === 'ArrowDown') setOpen(true) }}>{body}</button>
          </Menu>
        ) : <button type="button" role="tab" aria-selected={false} className={look} {...grip} onClick={onPick}>{body}</button>}
      </span>
    </ContextMenu>
  )
}

function Rename({ db, view, onDone }: { db: Actions; view: View; onDone: () => void }) {
  const t = useT()
  return (
    <DraftInput
      autoFocus value={view.name} maxLength={100} aria-label={t.databases.viewName} className="w-40" onFocus={(e) => e.target.select()}
      onSave={(name) => void db.patchView(view.id, { name })} onEnter={onDone} onBlurCapture={() => setTimeout(onDone)}
    />
  )
}

/** Conditions and order of the view, visible only when there are any. */
export function Conditions({ db, page, view, found, all, adding, onAdd }: { db: Actions; page: PageOut; view: View; found: number; all: number; adding: boolean; onAdd: () => void }) {
  const t = useT()
  const words = useFilterText()
  const fields = fieldsOf(page.schema!, t)
  const [open, setOpen] = useState<number | null>(null)
  const count = useRef(view.filters.length)
  const id = useRef(view.id)
  // A condition that was just added opens at once, to be filled in.
  useEffect(() => {
    if (id.current === view.id && view.filters.length > count.current) { const last = view.filters.length - 1; if (!isReady(view.filters[last]!) || view.filters[last]!.value === true) setTimeout(() => setOpen(last), fine() ? 0 : 60) }
    count.current = view.filters.length
    id.current = view.id
  }, [view.id, view.filters])
  if (!view.filters.length && !view.sort.length) return null

  const patch = (change: (all: Filter[]) => Filter[]) => void db.patchView(view.id, (v) => ({ filters: change(v.filters) }))
  const chip = 'flex h-7 max-w-72 shrink-0 items-center gap-1.5 rounded-md bg-hover px-2 text-sm text-ink-2 transition-colors hover:text-ink aria-expanded:bg-active aria-expanded:text-ink touch:h-9 touch:px-3'
  const first = fields.find((f) => f.id === view.sort[0]?.prop)
  return (
    <div className="no-scrollbar flex h-9 shrink-0 items-center gap-1.5 overflow-x-auto px-4 pb-1.5 md:px-10 touch:h-11">
      {first && view.type !== 'calendar' && (
        <Popover className="w-80 p-0" trigger={<button type="button" className={chip}>{view.sort[0]!.dir === 'asc' ? <ArrowUp size={13} /> : <ArrowDown size={13} />}<span className="truncate">{first.name}{view.sort.length > 1 && ` +${view.sort.length - 1}`}</span></button>}>
          <SortPanel db={db} view={view} fields={fields} />
        </Popover>
      )}
      {view.filters.map((x, i) => {
        const field = fields.find((f) => f.id === x.prop)
        if (!field) return null
        const I = TYPE_ICON[field.kind]
        const text = words(field, x)
        const remove = () => { setOpen(null); patch((list) => list.filter((_, n) => n !== i)) }
        return (
          <Popover
            // biome-ignore lint: conditions have no identity besides their place
            key={i} className="p-0" open={open === i} onOpenChange={(o) => { setOpen(o ? i : null); if (!o && !isReady(x)) remove() }}
            trigger={<button type="button" className={cx(chip, !text && 'text-ink-3')}><I size={13} className="shrink-0" /><span className="truncate">{field.name}{text && <>: <span className="text-ink">{text}</span></>}</span></button>}
          >
            <FilterPanel field={field} filter={x} onRemove={remove} onChange={(next) => patch((list) => list.map((y, n) => (n === i ? next : y)))} />
          </Popover>
        )
      })}
      {view.filters.length > 0 && <Tooltip label={t.databases.addFilter}><button type="button" aria-label={t.databases.addFilter} aria-expanded={adding} onClick={onAdd} className={cx(chip, 'bg-transparent px-1.5')}><Plus size={14} /></button></Tooltip>}
      {view.filters.some(isReady) && <span className="ml-auto shrink-0 pl-3 text-sm text-ink-3 tabular-nums">{t.common.of(found.toLocaleString(), all.toLocaleString())}</span>}
    </div>
  )
}
