import { useCallback, useMemo, useRef, useState } from 'react'
import {
  createRow, deleteRows, discardRow, duplicateRow, importRows, moveRow, type PageOut, pageKeys, patchRows, type Prop, type PropType, type Row, saveStructure, type Schema, type SelectOption, type Values,
  type View,
} from '@/api/pages'
import { queryClient } from '@/app/query'
import { t } from '@/i18n'
import { toast } from '@/ui'
import { fromTsv, freeName, moved, newId, nextHue, plain, readValue } from './logic'

export type Change = { key: string; title?: string; values?: Values }
export type Spot = { row: string; col: string }

const known = new Map<string, Actions>()
/** Everything that can be done to one database. It reads the current state itself, so it never goes stale. */
export function actionsOf(id: string): Actions {
  let actions = known.get(id)
  if (!actions) known.set(id, (actions = build(id)))
  return actions
}
export type Actions = ReturnType<typeof build>

const isChoice = (type: PropType) => type === 'select' || type === 'multi_select'

function build(id: string) {
  const page = () => queryClient.getQueryData<PageOut>(pageKeys.page(id))
  const props = (): Prop[] => page()?.schema?.properties ?? []
  const prop = (pid: string) => props().find((p) => p.id === pid)
  const views = (): View[] => page()?.views ?? []
  const rows = () => queryClient.getQueryData<Row[]>(pageKeys.rows(id)) ?? []

  const saveProps = (change: (all: Prop[]) => Prop[], undo?: string) => saveStructure(id, (s) => ({ schema: { properties: change(s.schema.properties) } }), undo)
  const saveViews = (change: (all: View[], schema: Schema) => View[]) => saveStructure(id, (s) => ({ views: change(s.views, s.schema) }))
  const patchProp = (pid: string, patch: (p: Prop) => Partial<Prop>, undo?: string) => saveProps((all) => all.map((p) => (p.id === pid ? { ...p, ...patch(p) } : p)), undo)
  const patchView = (vid: string, patch: Partial<View> | ((v: View) => Partial<View>)) => saveViews((all) => all.map((v) => (v.id === vid ? { ...v, ...(typeof patch === 'function' ? patch(v) : patch) } : v)))

  const past: Change[][] = []
  const future: Change[][] = []
  /** What has to be written to get the present values back. */
  const inverse = (changes: Change[]): Change[] => {
    const now = new Map(rows().map((r) => [r.key, r]))
    return changes.flatMap((c) => {
      const r = now.get(c.key)
      return r ? [{ key: c.key, ...(c.title !== undefined && { title: r.title }), ...(c.values && { values: Object.fromEntries(Object.keys(c.values).map((k) => [k, r.properties[k] ?? null])) }) }] : []
    })
  }
  const write = (changes: Change[]) => patchRows(id, changes.map(({ key, title, values }) => ({ key, edit: { ...(title !== undefined && { title }), ...(values && { properties: values }) } })))
  const step = (from: Change[][], to: Change[][]) => {
    const last = from.pop()
    if (!last) return false
    to.push(inverse(last))
    void write(last)
    return true
  }
  const edit = (changes: Change[]) => {
    const now = new Map(rows().map((r) => [r.key, r]))
    const real = changes.filter((c) => {
      const r = now.get(c.key)
      return !r || (c.title !== undefined && c.title !== r.title) || Object.entries(c.values ?? {}).some(([k, v]) => JSON.stringify(v ?? null) !== JSON.stringify(r.properties[k] ?? null))
    })
    if (!real.length) return
    const back = inverse(real)
    if (back.length) past.push(back)
    if (past.length > 100) past.shift()
    future.length = 0
    return write(real)
  }

  return {
    id, page, props, prop, views, rows, saveProps, saveViews, patchProp, patchView, edit,
    undo: () => step(past, future), redo: () => step(future, past),
    set: (key: string, pid: string, value: Values[string]) => edit([pid === 'title' ? { key, title: String(value ?? '') } : { key, values: { [pid]: value ?? null } }]),

    // -- rows
    add: (values: Values = {}, after?: string, title = '') => createRow(id, { title, properties: values }, after),
    discard: (key: string) => discardRow(id, key),
    remove: (keys: string[]) => deleteRows(id, keys),
    duplicate: (key: string) => duplicateRow(id, key),
    move(key: string, place: { before?: string; after?: string }, values?: Values) {
      if (values) { past.push(inverse([{ key, values }])); future.length = 0 }
      return moveRow(id, key, place, values)
    },
    async import(file: File) {
      try {
        const out = await importRows(id, file)
        const words = t().databases
        const notes = [out.added_properties.length > 0 && words.importedProps(out.added_properties.join(', ')), out.unread > 0 && words.unread(out.unread)].filter(Boolean).join(' · ')
        toast.undo(words.imported(out.created), () => void deleteRows(id, out.keys), notes || undefined)
      } catch (error) { toast.error(error) }
    },

    /** Puts copied cells into the table from one cell on. Unknown options are created, missing rows are added. */
    async paste(text: string, order: Row[], cols: { id: string; prop?: Prop }[], at: { row: number; col: number }, till: { row: number; col: number }, today: Date, add: (after: string | undefined) => string) {
      const cells = fromTsv(text)
      const fill = cells.length === 1 && cells[0]!.length === 1
      const height = fill ? till.row - at.row + 1 : cells.length
      const width = fill ? till.col - at.col + 1 : Math.max(...cells.map((r) => r.length))
      const cell = (r: number, c: number) => (fill ? cells[0]![0]! : cells[r]?.[c])
      const targets = cols.slice(at.col, at.col + width)

      const fresh = new Map<string, SelectOption[]>()
      targets.forEach((col, c) => {
        if (!col.prop || !isChoice(col.prop.type)) return
        const names = new Set(col.prop.options.map((o) => o.name.toLowerCase()))
        const made: SelectOption[] = []
        for (let r = 0; r < height; r++) {
          const s = cell(r, c)?.trim() ?? ''
          for (const name of (col.prop.type === 'select' ? [s] : s.split(/[,;\n]/)).map((x) => x.trim())) {
            if (!name || name.length > 60 || names.has(name.toLowerCase()) || made.length >= 30) continue
            names.add(name.toLowerCase())
            made.push({ id: newId(), name, color: nextHue([...col.prop.options, ...made].map((o) => o.color)) })
          }
        }
        if (made.length) fresh.set(col.prop.id, made)
      })
      if (fresh.size) void saveProps((all) => all.map((p) => (fresh.has(p.id) ? { ...p, options: [...p.options, ...fresh.get(p.id)!] } : p)))

      const added: string[] = []
      const changes: Change[] = []
      let count = 0
      for (let r = 0; r < Math.min(height, 500); r++) {
        let key = order[at.row + r]?.key
        if (!key) added.push((key = add(added.at(-1) ?? order.at(-1)?.key)))
        const change: Change = { key, values: {} }
        targets.forEach((col, c) => {
          const s = cell(r, c)
          if (s === undefined) return
          if (!col.prop) { change.title = s.replace(/\s+/g, ' ').trim(); count++; return }
          const value = readValue(prop(col.id) ?? col.prop, s, today)
          if (value !== undefined) { change.values![col.id] = value; count++ }
        })
        changes.push(change)
      }
      void edit(changes)
      return { count, undo: () => { step(past, future); if (added.length) void deleteRows(id, added) } }
    },

    // -- properties
    addProp(type: PropType, name: string, at?: number, options: SelectOption[] = []) {
      const fresh: Prop = { id: newId(), name: freeName(name.trim() || t().databases.types[type], props().map((p) => p.name)), type, options }
      void saveProps((all) => { const next = [...all]; next.splice(at ?? all.length, 0, fresh); return next })
      return fresh.id
    },
    moveProp: (from: number, gap: number) => saveProps((all) => moved(all, from, gap)),
    removeProp: (p: Prop) => saveProps((all) => all.filter((x) => x.id !== p.id), t().databases.propertyDeleted(p.name)),
    retype(p: Prop, type: PropType) {
      let options = isChoice(type) ? p.options : []
      if (isChoice(type) && !isChoice(p.type) && p.type !== 'checkbox') {
        // What was written so far becomes the options, so that nothing is lost on the way.
        const names = new Map<string, string>()
        for (const r of rows()) {
          const s = plain(p, r.properties[p.id])
          for (const name of (type === 'select' ? [s] : s.split(/[,;\n]/)).map((x) => x.trim())) if (name && name.length <= 60 && names.size < 100) names.set(name.toLowerCase(), names.get(name.toLowerCase()) ?? name)
        }
        options = []
        for (const name of names.values()) options.push({ id: newId(), name, color: nextHue(options.map((o) => o.color)) })
      }
      return patchProp(p.id, () => ({ type, options }), t().databases.retyped(p.name, t().databases.types[type]))
    },

    // -- options
    addOption(pid: string, name: string) {
      const option: SelectOption = { id: newId(), name: name.trim(), color: nextHue((prop(pid)?.options ?? []).map((o) => o.color)) }
      void patchProp(pid, (p) => ({ options: [...p.options, option] }))
      return option.id
    },
    patchOption: (pid: string, oid: string, patch: Partial<SelectOption>) => patchProp(pid, (p) => ({ options: p.options.map((o) => (o.id === oid ? { ...o, ...patch } : o)) })),
    removeOption: (pid: string, o: SelectOption) => patchProp(pid, (p) => ({ options: p.options.filter((x) => x.id !== o.id) }), t().databases.optionDeleted(o.name)),
    moveOption: (pid: string, from: number, gap: number) => patchProp(pid, (p) => ({ options: moved(p.options, from, gap) })),

    // -- views
    addView(type: View['type'], name?: string) {
      const fresh: View = { id: newId(), name: freeName(name ?? t().databases.views[type], views().map((v) => v.name)), type, group: null, sort: [], filters: [], hidden: [], widths: {} }
      void saveViews((all, schema) => [...all, { ...fresh, group: groupFor(type, schema) }])
      return fresh.id
    },
    copyView(v: View) {
      const fresh = { ...v, id: newId(), name: freeName(t().databases.copyOf(v.name), views().map((x) => x.name)) }
      void saveViews((all) => { const next = [...all]; next.splice(all.findIndex((x) => x.id === v.id) + 1, 0, fresh); return next })
      return fresh.id
    },
    removeView(v: View) {
      const index = views().findIndex((x) => x.id === v.id)
      void saveViews((all) => all.filter((x) => x.id !== v.id))
      toast.undo(t().databases.viewDeleted(v.name), () => void saveViews((all) => { const next = [...all]; next.splice(index, 0, v); return next }))
      return views()[Math.max(0, index - 1)]?.id
    },
    moveView: (from: number, gap: number) => saveViews((all) => moved(all, from, gap)),
    layout: (v: View, type: View['type']) => saveViews((all, schema) => all.map((x) => (x.id === v.id ? { ...x, type, group: groupable(type, schema).some((p) => p.id === x.group) ? x.group : groupFor(type, schema) } : x))),
  }
}

/** Properties a view of this type can be arranged by. */
export const groupable = (type: View['type'], schema: Schema) => schema.properties.filter((p) => (type === 'calendar' ? p.type === 'date' : p.type === 'select' || p.type === 'checkbox'))
const groupFor = (type: View['type'], schema: Schema) => {
  if (type === 'table' || type === 'list') return null
  const all = groupable(type, schema)
  return (all.find((p) => p.type !== 'checkbox') ?? all[0])?.id ?? null
}

/** Handlers that stay the same object, so that rows are not drawn again because of them. */
// biome-ignore lint: any signature is fine here
export function useStable<T extends Record<string, (...args: any[]) => unknown>>(fns: T): T {
  const latest = useRef(fns)
  latest.current = fns
  return useMemo(() => Object.fromEntries(Object.keys(latest.current).map((k) => [k, (...args: unknown[]) => latest.current[k]!(...args)])) as T, [])
}

const CLOSED = 'orbit.groups.'
/** Folded groups of a view, remembered on this device. */
export function useClosed(view: string): [ReadonlySet<string>, (key: string) => void] {
  const [state, setState] = useState<{ view: string; keys: Set<string> }>(() => ({ view, keys: readClosed(view) }))
  if (state.view !== view) setState({ view, keys: readClosed(view) })
  const toggle = useCallback((key: string) => setState((old) => {
    const keys = new Set(old.keys)
    if (!keys.delete(key)) keys.add(key)
    if (keys.size) localStorage.setItem(CLOSED + old.view, JSON.stringify([...keys]))
    else localStorage.removeItem(CLOSED + old.view)
    return { ...old, keys }
  }), [])
  return [state.keys, toggle]
}
const readClosed = (view: string) => { try { return new Set(JSON.parse(localStorage.getItem(CLOSED + view) ?? '[]') as string[]) } catch { return new Set<string>() } }
