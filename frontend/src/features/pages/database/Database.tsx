import { UploadSimple } from '@phosphor-icons/react'
import { type RefObject, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router'
import { type PageOut, resolveRow, useRows, type Values } from '@/api/pages'
import { useT } from '@/i18n'
import { isoDay } from '@/lib/format'
import { useHotkeys } from '@/lib/hotkeys'
import { useMediaQuery } from '@/lib/media'
import { useToday } from '@/lib/now'
import { Button, Empty, errorText } from '@/ui'
import { BoardView } from './BoardView'
import { CalendarView } from './CalendarView'
import { ValueForm } from './editors'
import { SelectionBar, useRowMenu, type ViewProps } from './lines'
import { ListView } from './ListView'
import { isReady, presets, visibleRows } from './logic'
import { actionsOf } from './model'
import { fieldsOf, freshFilter } from './panels'
import { Peek } from './Peek'
import { TableView } from './TableView'
import { Conditions, Toolbar } from './Toolbar'

const VIEW = 'orbit.view.'
const VIEWS = { table: TableView, board: BoardView, list: ListView, calendar: CalendarView }

/** The database takes what is left of the window, so its headers stay in sight and only entries scroll. */
function useRoom(ref: RefObject<HTMLElement | null>) {
  const [height, setHeight] = useState<number>()
  const [host, setHost] = useState<Element | null>(null)
  useLayoutEffect(() => {
    const el = ref.current
    const main = el?.closest('main')
    if (!el || !main) return
    setHost(main.parentElement?.parentElement ?? document.body)
    const update = () => setHeight(Math.max(340, Math.floor(main.clientHeight - (el.getBoundingClientRect().top - main.getBoundingClientRect().top + main.scrollTop))))
    update()
    const watch = new ResizeObserver(update)
    watch.observe(main)
    if (el.parentElement) watch.observe(el.parentElement)
    return () => watch.disconnect()
  }, [ref])
  return { height, host }
}

/** The views of a database page, below its title. */
export default function Database({ page }: { page: PageOut }) {
  const t = useT()
  const nav = useNavigate()
  const db = actionsOf(page.id)
  const { data, isPending, error, refetch } = useRows(page.id)
  const today = isoDay(useToday())
  const touch = useMediaQuery('(hover: none)')
  const root = useRef<HTMLDivElement>(null)
  const file = useRef<HTMLInputElement>(null)
  const handle = useRef<{ add: () => void } | null>(null)
  const { height, host } = useRoom(root)
  const [viewId, setViewId] = useState(() => localStorage.getItem(VIEW + page.id))
  const [search, setSearch] = useState<string | null>(null)
  const [selected, setSelected] = useState<ReadonlySet<string>>(new Set())
  const [selecting, setSelecting] = useState(false)
  const [adding, setAdding] = useState(false)

  const schema = page.schema!
  const view = page.views.find((v) => v.id === viewId) ?? page.views[0]!
  const all = useMemo(() => data ?? [], [data])
  const rows = useMemo(() => visibleRows(all, schema, view, today, search ?? ''), [all, schema, view, today, search])
  const basis = JSON.stringify([view.id, view.filters, view.sort, view.group, search ?? '', schema.properties.length])
  const pickView = (id: string) => { setViewId(id); localStorage.setItem(VIEW + page.id, id); setSelected(new Set()); setSelecting(false) }

  // -- the entry beside the table, kept in the address
  const [params, setParams] = useSearchParams()
  const openId = params.get('row')
  // What was just asked for is shown at once; the address follows, and rules when it changes by itself.
  const [wanted, setWanted] = useState<{ key: string | null } | null>(null)
  const [fresh, setFresh] = useState<string | null>(null)
  // biome-ignore lint: whenever the address has changed
  useEffect(() => setWanted(null), [openId])
  const peeked = (wanted ? all.find((r) => r.key === wanted.key) : all.find((r) => r.id === openId)) ?? null
  const shown = useRef(openId)
  shown.current = openId
  const open = useCallback((key: string | null, isNew = false) => {
    const show = (id: string | null) => {
      if (id === shown.current) return
      setParams((p) => {
        const next = new URLSearchParams(p)
        if (id) next.set('row', id)
        else next.delete('row')
        return next
      }, { replace: shown.current !== null })
    }
    setFresh(isNew ? key : null)
    setWanted({ key })
    if (key) void resolveRow(key).then(show, () => setWanted(null))
    else show(null)
  }, [setParams])
  const openPage = (key: string) => void resolveRow(key).then((id) => nav(`/p/${id}`))

  const add = (values: Values = {}, after?: string, title?: string) => db.add({ ...presets(view, schema, today), ...values }, after, title)
  const filterBy = (id: string) => {
    const field = fieldsOf(schema, t).find((f) => f.id === id)
    if (field) void db.patchView(view.id, (v) => ({ filters: [...v.filters, freshFilter(field)] }))
  }
  useHotkeys({ n: () => handle.current?.add() })
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement
      if (e.code !== 'KeyZ' || !(e.metaKey || e.ctrlKey) || e.defaultPrevented || el.isContentEditable || /^(INPUT|TEXTAREA)$/.test(el.tagName)) return
      if (e.shiftKey ? db.redo() : db.undo()) e.preventDefault()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [db])

  const filtered = view.filters.some(isReady)
  const nothing = search?.trim() ? <Empty title={t.databases.notFound}><Button onClick={() => setSearch(null)}>{t.databases.clearSearch}</Button></Empty>
    : filtered && all.length ? <Empty title={t.databases.noMatch}><Button onClick={() => void db.patchView(view.id, { filters: [] })}>{t.databases.clearFilters}</Button></Empty>
      : <Empty title={t.databases.emptyTitle} text={t.databases.emptyText}><Button icon={UploadSimple} onClick={() => file.current?.click()}>{t.databases.importCsv}</Button></Empty>
  const props: ViewProps = {
    db, schema, view, rows, all, pending: isPending, today, basis, selected, select: (keys) => setSelected(new Set(keys)), selecting, opened: peeked?.key ?? null, open, openPage, add, nothing, handle, onFilter: filterBy,
  }
  const rowMenu = useRowMenu({ db, view, open, openPage, selected: new Set(), select: () => undefined })
  const View = VIEWS[view.type]
  const marked = selected.size ? all.filter((r) => selected.has(r.key)).map((r) => r.key) : []

  return (
    <div
      ref={root} style={{ height }} className="relative -mx-4 mt-2 flex flex-col last:-mb-24 md:-mx-10"
      onDragOver={(e) => { if (e.dataTransfer.types.includes('Files')) e.preventDefault() }}
      onDrop={(e) => { const dropped = [...e.dataTransfer.files].find((x) => /\.(csv|tsv|txt)$/i.test(x.name)); if (dropped) { e.preventDefault(); void db.import(dropped) } }}
    >
      <Toolbar
        db={db} page={page} view={view} onView={pickView} search={search} onSearch={setSearch} onAdd={() => handle.current?.add()} adding={adding} setAdding={setAdding} onImport={() => file.current?.click()}
        onSelectMode={touch && (view.type === 'table' || view.type === 'list') ? () => setSelecting(true) : undefined}
      />
      <Conditions db={db} page={page} view={view} found={rows.length} all={all.length} adding={adding} onAdd={() => setAdding(true)} />
      {error && !data ? <Empty title={errorText(error)}><Button onClick={() => void refetch()}>{t.common.retry}</Button></Empty> : <View key={view.id} {...props} />}
      <SelectionBar
        db={db} schema={schema} keys={marked} onClear={() => { setSelected(new Set()); setSelecting(false) }}
        setter={(id, onDone) => { const prop = schema.properties.find((p) => p.id === id); return prop && <ValueForm db={db} prop={prop} onSave={(v) => { void db.edit(marked.map((key) => ({ key, values: { [id]: v ?? null } }))); onDone() }} /> }}
      />
      <input ref={file} type="file" accept=".csv,.tsv,.txt,text/csv" hidden onChange={(e) => { const picked = e.target.files?.[0]; e.target.value = ''; if (picked) void db.import(picked) }} />
      {peeked && host && <Peek db={db} schema={schema} row={peeked} order={rows} fresh={fresh === peeked.key} host={host} open={open} openPage={openPage} menu={rowMenu(peeked.key, { panel: true })} />}
    </div>
  )
}
