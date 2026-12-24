import { useMutation, useQuery } from '@tanstack/react-query'
import { queryClient, refresh } from '@/app/query'
import { t } from '@/i18n'
import { toast } from '@/ui/Feedback'
import type { Hue } from '@/ui/Pickers'
import { ApiError, data, http, type Schemas } from './client'

export type Doc = Record<string, unknown>[]
export type PageNode = Schemas['PageNode']
export type PageRef = Schemas['PageRef']
export type Backlink = Schemas['PageBacklink']
export type Template = Schemas['PageTemplate']
export type TrashItem = Schemas['PageTrashItem']
export type Version = Schemas['PageVersionItem']

export type PropType = Schemas['PropertyDef']['type']
export type SelectOption = { id: string; name: string; color: Hue }
export type Prop = { id: string; name: string; type: PropType; options: SelectOption[] }
export type Schema = { properties: Prop[] }
export type FilterOp = Schemas['ViewFilter']['op']
export type Filter = { prop: string; op: FilterOp; value: string | number | boolean | string[] | null }
export type Sort = { prop: string; dir: 'asc' | 'desc' }
export type View = {
  id: string; name: string; type: 'table' | 'board' | 'list' | 'calendar'; group: string | null
  sort: Sort[]; filters: Filter[]; hidden: string[]; widths: Record<string, number>
}
export type Value = string | number | boolean | string[] | null | undefined
export type Values = Record<string, Value>
export type PageOut = Omit<Schemas['PageOut'], 'schema' | 'views' | 'properties' | 'database'> & {
  schema: Schema | null; views: View[]; properties: Values; database: (PageRef & { schema: Schema }) | null
}
/** `key` stays the same while a new row is on its way to the server, so cells keep their focus. */
export type Row = Omit<Schemas['RowOut'], 'properties'> & { properties: Values; key: string }

export const pageKeys = {
  tree: ['pages'] as const,
  page: (id: string) => ['page', id] as const,
  rows: (id: string) => ['page-rows', id] as const,
  versions: (id: string) => ['page-versions', id] as const,
  links: (id: string) => ['page-links', id] as const,
  templates: ['page-templates'] as const,
  trash: ['page-trash'] as const,
}

const at = (id: string) => ({ params: { path: { page_id: id } } })

// -- reading ---------------------------------------------------------------------------------------------------

export const usePageTree = () => useQuery({ queryKey: pageKeys.tree, queryFn: () => data(http.GET('/api/pages/tree')) })

const pageQuery = (id: string) => ({
  queryKey: pageKeys.page(id), staleTime: 10_000,
  queryFn: () => data(http.GET('/api/pages/{page_id}', at(id))) as unknown as Promise<PageOut>,
})
export const usePage = (id: string) => useQuery({ ...pageQuery(id), enabled: !!id })
export const fetchPage = (id: string) => pageQuery(id).queryFn()
export const prefetchPage = (id: string) => void queryClient.prefetchQuery(pageQuery(id))
/** A page that may be in the trash; asked for only when the ordinary request does not find it. */
export const useTrashedPage = (id: string, enabled: boolean) =>
  useQuery({
    queryKey: ['page-trash', id], enabled, retry: false,
    queryFn: () => data(http.GET('/api/pages/{page_id}', { params: { path: { page_id: id }, query: { deleted: true } } })) as unknown as Promise<PageOut>,
  })

export const useTemplates = () => useQuery({ queryKey: pageKeys.templates, staleTime: 60_000, queryFn: () => data(http.GET('/api/pages/templates')) })
export const useTrash = () => useQuery({ queryKey: pageKeys.trash, queryFn: () => data(http.GET('/api/pages/trash')) })
export const useVersions = (id: string) => useQuery({ queryKey: pageKeys.versions(id), staleTime: 0, queryFn: () => data(http.GET('/api/pages/{page_id}/versions', at(id))) })
export const useVersion = (id: string, version: string | null) =>
  useQuery({
    queryKey: ['page-versions', id, version], enabled: !!version, staleTime: Number.POSITIVE_INFINITY,
    queryFn: () => data(http.GET('/api/pages/{page_id}/versions/{version_id}', { params: { path: { page_id: id, version_id: version! } } })),
  })
export const useBacklinks = (id: string) => useQuery({ queryKey: pageKeys.links(id), queryFn: () => data(http.GET('/api/pages/{page_id}/backlinks', at(id))) })

// -- caches ----------------------------------------------------------------------------------------------------

const setTree = (fn: (nodes: PageNode[]) => PageNode[]) => queryClient.setQueryData<PageNode[]>(pageKeys.tree, (old) => old && fn(old))

type Shown = Partial<Pick<PageNode, 'title' | 'icon' | 'favorite' | 'is_template' | 'course_id' | 'project_id'>>

/** Shows a change of a page everywhere at once: in the tree, in breadcrumbs, in tables and on the page itself. */
export function showPage(id: string, patch: Shown) {
  setTree((nodes) => nodes.map((n) => (n.id === id ? { ...n, ...patch } : n)))
  queryClient.setQueriesData<PageOut>({ queryKey: ['page'] }, (old) => {
    if (!old) return old
    if (old.id === id) return { ...old, ...patch }
    if (!old.breadcrumbs.some((b) => b.id === id)) return old
    const { title, icon } = patch
    return { ...old, breadcrumbs: old.breadcrumbs.map((b) => (b.id === id ? { ...b, title: title ?? b.title, icon: icon ?? b.icon } : b)) }
  })
  const { title, icon } = patch
  if (title !== undefined || icon !== undefined) {
    queryClient.setQueriesData<Row[]>({ queryKey: ['page-rows'] }, (old) =>
      old?.some((r) => r.id === id) ? old.map((r) => (r.id === id ? { ...r, title: title ?? r.title, icon: icon ?? r.icon } : r)) : old)
  }
}

function snapshot(...resources: string[]) {
  const set = new Set(resources)
  const saved = queryClient.getQueriesData({ predicate: (q) => set.has(String(q.queryKey[0])) })
  return () => { for (const [key, value] of saved) queryClient.setQueryData(key, value) }
}

/** Ids of a page and everything below it. */
export function family(nodes: PageNode[], id: string): Set<string> {
  const ids = new Set([id])
  for (let size = 0; size !== ids.size;) {
    size = ids.size
    for (const n of nodes) if (n.parent_id && ids.has(n.parent_id)) ids.add(n.id)
  }
  return ids
}

/** Titles above a page, "Физика / Лекции", to tell pages with the same name apart. */
export function placeName(nodes: PageNode[], parent: string | null | undefined): string {
  const path: string[] = []
  for (let at = nodes.find((n) => n.id === parent); at && path.length < 6; at = nodes.find((n) => n.id === at!.parent_id)) path.unshift(at.title || t().common.untitled)
  return path.join(' / ')
}

// -- pages -----------------------------------------------------------------------------------------------------

export type NewPage = { title?: string; kind?: 'page' | 'database'; icon?: string; parent_id?: string | null; template?: string; course_id?: string | null; project_id?: string | null; content?: Doc; schema?: Schema; views?: Partial<View>[] }

export async function createPage(body: NewPage): Promise<PageOut> {
  const page = (await data(http.POST('/api/pages', { body: body as never }))) as unknown as PageOut
  queryClient.setQueryData(pageKeys.page(page.id), page)
  setTree((nodes) => [...nodes.map((n) => (n.id === page.parent_id ? { ...n, has_children: true } : n)), { ...page, has_children: false }])
  void refresh('pages', 'page-templates')
  return page
}
export const useCreatePage = () => useMutation({ mutationFn: createPage })

export const useUpdatePage = () =>
  useMutation({
    mutationFn: ({ id, ...body }: Shown & { id: string }) => data(http.PATCH('/api/pages/{page_id}', { ...at(id), body })),
    onMutate: ({ id, ...body }) => {
      const undo = snapshot('pages', 'page', 'page-rows')
      showPage(id, body)
      return undo
    },
    onError: (_e, _v, undo) => undo?.(),
    onSuccess: (_d, body) => refresh('pages', ...('is_template' in body ? ['page-templates'] : [])),
  })

export type Place = { parent_id: string | null; before?: string; after?: string }
export const useMovePage = () =>
  useMutation({
    mutationFn: ({ id, place }: { id: string; place: Place; show?: (nodes: PageNode[]) => PageNode[] }) => data(http.POST('/api/pages/{page_id}/move', { ...at(id), body: place })),
    onMutate: ({ show }) => {
      const undo = snapshot('pages')
      if (show) setTree(show)
      return undo
    },
    onError: (_e, _v, undo) => undo?.(),
    onSettled: () => refresh('pages', 'page', 'page-rows'),
  })

export const useDuplicatePage = () =>
  useMutation({
    mutationFn: async (id: string) => (await data(http.POST('/api/pages/{page_id}/duplicate', at(id)))) as unknown as PageOut,
    onSuccess: (page) => {
      queryClient.setQueryData(pageKeys.page(page.id), page)
      return refresh('pages', 'page-rows')
    },
  })

export const restorePage = async (id: string) => {
  await data(http.POST('/api/pages/{page_id}/restore', at(id)))
  await refresh('pages', 'page', 'page-trash', 'page-links', 'page-rows')
}

export const useTrashPage = () =>
  useMutation({
    mutationFn: ({ id }: { id: string; title: string; onUndo?: () => void }) => data(http.DELETE('/api/pages/{page_id}', at(id))),
    onMutate: ({ id }) => {
      const undo = snapshot('pages', 'page-rows')
      setTree((nodes) => { const gone = family(nodes, id); return nodes.filter((n) => !gone.has(n.id)) })
      queryClient.setQueriesData<Row[]>({ queryKey: ['page-rows'] }, (old) => old?.filter((r) => r.id !== id))
      return undo
    },
    onError: (_e, _v, undo) => undo?.(),
    onSuccess: (_d, { id, title, onUndo }) => {
      queryClient.removeQueries({ queryKey: pageKeys.page(id) })
      queryClient.removeQueries({ queryKey: pageKeys.links(id) })
      toast.undo(t().common.deleted(title || t().common.untitled), () => void restorePage(id).then(onUndo, toast.error))
      return refresh('pages', 'page-trash', 'page-links')
    },
  })

export const useDeleteForever = () =>
  useMutation({
    mutationFn: (id: string | null) => id
      ? data(http.DELETE('/api/pages/{page_id}', { params: { path: { page_id: id }, query: { permanent: true } } }))
      : data(http.DELETE('/api/pages/trash')),
    onMutate: (id) => {
      const undo = snapshot('page-trash')
      queryClient.setQueryData<TrashItem[]>(pageKeys.trash, (old) => (id ? old?.filter((x) => x.id !== id) : []))
      return undo
    },
    onError: (_e, _v, undo) => undo?.(),
    onSettled: () => refresh('page-trash'),
  })

/** Removes an empty page without a trace: it only served to choose a template from. */
export async function discardPage(id: string) {
  await data(http.DELETE('/api/pages/{page_id}', at(id)))
  await data(http.DELETE('/api/pages/{page_id}', { params: { path: { page_id: id }, query: { permanent: true } } }))
  await refresh('pages', 'page-trash')
}

/** Keeps the page as it is and puts a copy of it among the templates. */
export async function saveAsTemplate(page: Pick<PageOut, 'id' | 'title'>) {
  const copy = await data(http.POST('/api/pages/{page_id}/duplicate', at(page.id)))
  await data(http.PATCH('/api/pages/{page_id}', { ...at(copy.id), body: { is_template: true, title: page.title, parent_id: null } }))
  await refresh('pages', 'page-templates')
  return copy.id
}

export async function restoreVersion(id: string, version: string): Promise<PageOut> {
  const page = (await data(http.POST('/api/pages/{page_id}/versions/{version_id}/restore', { params: { path: { page_id: id, version_id: version } } }))) as unknown as PageOut
  queryClient.setQueryData(pageKeys.page(id), page)
  void refresh('pages', 'page-versions', 'page-links', 'page-rows')
  return page
}

export async function uploadFile(file: File): Promise<Schemas['FileOut']> {
  const body = new FormData()
  body.append('file', file)
  return data(http.POST('/api/files', { body: body as never, bodySerializer: (b: unknown) => b as FormData }))
}
/** Documents keep the plain address of a file; pictures and previews ask for it to be shown instead of downloaded. */
export const inlineUrl = (url: string) => (/^\/api\/files\/[^/?]+\/download$/.test(url) ? `${url}?inline=true` : url)

// -- structure of a database -----------------------------------------------------------------------------------

type Structure = { schema: Schema; views: View[] }
const queues = new Map<string, Promise<unknown>>()
/** Values may refer to options that are still on their way to the server. */
const structureSaved = (id: string) => queues.get(id) ?? Promise.resolve()

/** An answer that was asked for before a change must not replace the change; the next visit asks again. */
function keepOut(queryKey: readonly unknown[]) {
  if (queryClient.getQueryData(queryKey) === undefined || !queryClient.isFetching({ queryKey, exact: true })) return
  void queryClient.cancelQueries({ queryKey, exact: true }).then(() => queryClient.invalidateQueries({ queryKey, exact: true, refetchType: 'none' }))
}

/**
 * Changes properties or views at once and saves them one after another. When another window was faster, the change
 * is applied again on top of the current state instead of overwriting it.
 */
export function saveStructure(id: string, change: (now: Structure) => Partial<Structure>, undoText?: string) {
  const key = pageKeys.page(id)
  const cached = () => queryClient.getQueryData<PageOut>(key)
  const start = cached()
  if (!start?.schema) return Promise.resolve()
  keepOut(key)
  const wanted = change({ schema: start.schema, views: start.views })
  queryClient.setQueryData<PageOut>(key, { ...start, ...wanted })

  const send = (body: Partial<Structure>, version: number) => data(http.PATCH('/api/pages/{page_id}', { ...at(id), body: { ...body, base_version: version } as never }))
  const run = async () => {
    try {
      let saved
      try {
        saved = await send(wanted, cached()?.version ?? start.version)
      } catch (error) {
        if (!(error instanceof ApiError) || error.code !== 'page_conflict') throw error
        const fresh = await fetchPage(id)
        if (!fresh.schema) throw error
        saved = await send(change({ schema: fresh.schema, views: fresh.views }), fresh.version)
      }
      const last = queues.get(id) === mine
      queryClient.setQueryData<PageOut>(key, (old) => old && (last ? { ...old, version: saved.version, schema: saved.schema as Schema, views: saved.views as View[] } : { ...old, version: saved.version }))
      if (saved.undo_version) {
        const back = saved.undo_version
        if (undoText) toast.undo(undoText, () => void restoreVersion(id, back).catch(toast.error))
        await refresh('page-rows')
      }
    } catch (error) {
      toast.error(error)
      await refresh('page', 'page-rows')
    } finally {
      if (queues.get(id) === mine) queues.delete(id)
    }
  }
  const mine: Promise<unknown> = (queues.get(id) ?? Promise.resolve()).then(run)
  queues.set(id, mine)
  return mine
}

// -- rows ------------------------------------------------------------------------------------------------------

/** Rows created here get their server id a moment later; edits made in between wait for it. */
const realIds = new Map<string, string | Promise<string>>()
const keyOf = new Map<string, string>()
const withKey = (row: Schemas['RowOut']): Row => ({ ...row, properties: row.properties as Values, key: keyOf.get(row.id) ?? row.id })
const rowId = async (key: string) => (await realIds.get(key)) ?? key

export const useRows = (id: string) =>
  useQuery({
    queryKey: pageKeys.rows(id),
    queryFn: async () => {
      const rows: Row[] = []
      for (;;) {
        const part = await data(http.GET('/api/pages/{page_id}/rows', { params: { path: { page_id: id }, query: { limit: 2000, offset: rows.length } } }))
        rows.push(...part.items.map(withKey))
        if (!part.items.length || rows.length >= part.total) return rows
      }
    },
  })

const setRows = (id: string, fn: (rows: Row[]) => Row[]) => { keepOut(pageKeys.rows(id)); queryClient.setQueryData<Row[]>(pageKeys.rows(id), (old) => old && fn(old)) }
/** Changes of one row go out one after another, otherwise an earlier one could arrive last. */
const rowQueues = new Map<string, Promise<unknown>>()

export type RowEdit = { title?: string; icon?: string; properties?: Values }
const withEdit = <T extends { properties: Values }>(row: T, edit: RowEdit): T => ({ ...row, ...edit, properties: { ...row.properties, ...edit.properties } })
const showOnPage = (id: string, edit: RowEdit) => queryClient.setQueryData<PageOut>(pageKeys.page(id), (old) => old && withEdit(old, edit))

/** Shows changes of rows at once and saves them; many rows are sent a few at a time. */
export async function patchRows(database: string, edits: { key: string; edit: RowEdit }[]) {
  // A row opened as a page is known by its id, in the table it may still go by the key it was created with.
  const changes = edits.map((c) => ({ ...c, key: keyOf.get(c.key) ?? c.key }))
  const wanted = new Map(changes.map((c) => [c.key, c.edit]))
  const before = new Map<string, Row>()
  setRows(database, (rows) => rows.map((r) => {
    const edit = wanted.get(r.key)
    if (!edit) return r
    before.set(r.key, r)
    return withEdit(r, edit)
  }))
  for (const { key, edit } of changes) { const id = realIds.get(key) ?? key; if (typeof id === 'string') showOnPage(id, edit) }
  let failure: unknown
  const send = ({ key, edit }: { key: string; edit: RowEdit }) => {
    const mine: Promise<unknown> = (rowQueues.get(key) ?? Promise.resolve()).then(async () => {
      try {
        await structureSaved(database)
        const id = await rowId(key)
        const saved = await data(http.PATCH('/api/pages/{page_id}/rows/{row_id}', { params: { path: { page_id: database, row_id: id } }, body: edit }))
        if (rowQueues.get(key) === mine) {
          setRows(database, (rows) => rows.map((r) => (r.key === key ? withKey(saved) : r)))
          showOnPage(id, { title: saved.title, icon: saved.icon, properties: saved.properties as Values })
        }
      } catch (error) {
        failure = error
        const old = before.get(key)
        const undo: RowEdit | undefined = old && {
          ...(edit.title !== undefined && { title: old.title }), ...(edit.icon !== undefined && { icon: old.icon }),
          properties: Object.fromEntries(Object.keys(edit.properties ?? {}).map((f) => [f, old.properties[f] ?? null])),
        }
        if (undo) {
          setRows(database, (rows) => rows.map((r) => (r.key === key ? withEdit(r, undo) : r)))
          showOnPage(old!.id, undo)
        } else void refresh('page')
      } finally {
        if (rowQueues.get(key) === mine) rowQueues.delete(key)
      }
    })
    rowQueues.set(key, mine)
    return mine
  }
  const queue = [...changes]
  const worker = async () => { for (let c = queue.shift(); c; c = queue.shift()) await send(c) }
  await Promise.all(Array.from({ length: Math.min(6, queue.length) }, worker))
  if (failure) toast.error(failure)
}
export const patchRow = (database: string, key: string, edit: RowEdit) => patchRows(database, [{ key, edit }])

let counter = 0
/** Adds a row at once; gives its key, which works everywhere a row is expected. */
export function createRow(database: string, row: RowEdit = {}, after?: string): string {
  const key = `new-${++counter}`
  const now = new Date().toISOString()
  setRows(database, (rows) => {
    const fresh: Row = { id: key, key, title: row.title ?? '', icon: row.icon ?? '', properties: row.properties ?? {}, position: (rows.at(-1)?.position ?? 0) + 1, has_content: false, created_at: now, updated_at: now }
    const index = after ? rows.findIndex((r) => r.key === after) + 1 : rows.length
    return [...rows.slice(0, index), fresh, ...rows.slice(index)]
  })
  const request = (async () => {
    await structureSaved(database)
    const saved = await data(http.POST('/api/pages/{page_id}/rows', { params: { path: { page_id: database } }, body: { title: row.title ?? '', icon: row.icon ?? '', properties: row.properties ?? {}, after: after ? await rowId(after) : null } }))
    keyOf.set(saved.id, key)
    realIds.set(key, saved.id)
    setRows(database, (rows) => rows.map((r) => (r.key === key ? { ...r, id: saved.id, position: saved.position, created_at: saved.created_at, updated_at: saved.updated_at } : r)))
    return saved.id
  })()
  realIds.set(key, request)
  request.catch((error: unknown) => {
    realIds.delete(key)
    setRows(database, (rows) => rows.filter((r) => r.key !== key))
    toast.error(error)
  })
  return key
}
export const resolveRow = rowId

export async function deleteRows(database: string, keys: string[]) {
  const set = new Set(keys)
  const undo = snapshot('page-rows')
  setRows(database, (rows) => rows.filter((r) => !set.has(r.key)))
  try {
    const ids = await Promise.all(keys.map(rowId))
    await data(http.POST('/api/pages/{page_id}/rows/delete', { ...at(database), body: { ids } }))
    toast.undo(t().databases.rowsDeleted(ids.length), () => void restoreRows(database, ids))
    void refresh('page-trash')
  } catch (error) {
    undo()
    toast.error(error)
  }
}

/** Takes back a row that was added and left empty, as if it had never been there. */
export async function discardRow(database: string, key: string) {
  setRows(database, (rows) => rows.filter((r) => r.key !== key))
  try {
    const path = { page_id: await rowId(key) }
    await data(http.DELETE('/api/pages/{page_id}', { params: { path } }))
    await data(http.DELETE('/api/pages/{page_id}', { params: { path, query: { permanent: true } } }))
  } catch { /* It was never created, which is just as well. */ }
}

async function restoreRows(database: string, ids: string[]) {
  const queue = [...ids]
  const worker = async () => { for (let id = queue.pop(); id; id = queue.pop()) await data(http.POST('/api/pages/{page_id}/restore', at(id))) }
  try { await Promise.all(Array.from({ length: 6 }, worker)) } catch (error) { toast.error(error) }
  await queryClient.invalidateQueries({ queryKey: pageKeys.rows(database) })
  void refresh('page-trash')
}

export async function duplicateRow(database: string, key: string) {
  try {
    await data(http.POST('/api/pages/{page_id}/duplicate', at(await rowId(key))))
    await queryClient.invalidateQueries({ queryKey: pageKeys.rows(database) })
  } catch (error) { toast.error(error) }
}

/** Puts a row next to another one, optionally with new values (a card that changed its column). */
export async function moveRow(database: string, key: string, place: { before?: string; after?: string }, values?: Values) {
  const undo = snapshot('page-rows')
  setRows(database, (rows) => {
    const row = rows.find((r) => r.key === key)
    if (!row) return rows
    const rest = rows.filter((r) => r.key !== key)
    const anchor = rest.findIndex((r) => r.key === (place.before ?? place.after))
    const index = anchor < 0 ? rest.length : place.before ? anchor : anchor + 1
    return [...rest.slice(0, index), { ...row, properties: { ...row.properties, ...values } }, ...rest.slice(index)]
  })
  try {
    await structureSaved(database)
    const id = await rowId(key)
    if (values) {
      showOnPage(id, { properties: values })
      await data(http.PATCH('/api/pages/{page_id}/rows/{row_id}', { params: { path: { page_id: database, row_id: id } }, body: { properties: values } }))
    }
    if (place.before || place.after) {
      const body = place.before ? { before: await rowId(place.before) } : { after: await rowId(place.after!) }
      await data(http.POST('/api/pages/{page_id}/move', { ...at(id), body }))
    }
  } catch (error) {
    undo()
    toast.error(error)
  }
}

/** Adds the rows of a CSV file; `keys` are the new ones, to be able to take them back. */
export async function importRows(database: string, file: File) {
  const known = new Set(queryClient.getQueryData<Row[]>(pageKeys.rows(database))?.map((r) => r.id))
  const body = new FormData()
  body.append('file', file)
  const out = await data(http.POST('/api/pages/{page_id}/rows/import', { ...at(database), body: body as never, bodySerializer: (b: unknown) => b as FormData }))
  await refresh('page', 'page-rows')
  const keys = (queryClient.getQueryData<Row[]>(pageKeys.rows(database)) ?? []).filter((r) => !known.has(r.id)).map((r) => r.key)
  return { ...out, keys }
}
