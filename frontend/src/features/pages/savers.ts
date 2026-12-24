import { useSyncExternalStore } from 'react'
import { type Doc, fetchPage, pageKeys, type PageNode, type PageOut, type Row, showPage } from '@/api/pages'
import { data, http } from '@/api/client'
import { queryClient, refresh } from '@/app/query'
import { type Draft, Saver } from './saver'

const PREFIX = 'orbit.draft.'
const savers = new Map<string, Saver>()

function store(id: string) {
  const key = PREFIX + id
  return {
    read(): Draft | null {
      try { return JSON.parse(localStorage.getItem(key) ?? 'null') as Draft | null } catch { return null }
    },
    // A full storage must not get in the way of writing: the request to the server still goes out.
    write(draft: Draft) { try { localStorage.setItem(key, JSON.stringify(draft)) } catch { /* no room */ } },
    clear() { localStorage.removeItem(key) },
  }
}

const transport = (id: string) => ({
  async send(body: { title?: string; content?: Doc; base_version?: number }) {
    // Small requests outlive the tab, so closing it right after typing loses nothing.
    const keepalive = !body.content || JSON.stringify(body).length < 50_000
    const saved = await data(http.PATCH('/api/pages/{page_id}', { params: { path: { page_id: id } }, body, keepalive }))
    const { version, updated_at } = saved
    const { title, content } = body
    queryClient.setQueryData<PageOut>(pageKeys.page(id), (old) => old && { ...old, version, updated_at, ...(content && { content }), ...(title !== undefined && { title }) })
    queryClient.setQueryData<PageNode[]>(pageKeys.tree, (old) => old?.map((n) => (n.id === id ? { ...n, updated_at } : n)))
    if (content) {
      queryClient.setQueriesData<Row[]>({ queryKey: ['page-rows'] }, (old) => old?.some((r) => r.id === id) ? old.map((r) => (r.id === id ? { ...r, has_content: content.length > 0, updated_at } : r)) : old)
      void refresh('page-links')
    }
    return { version }
  },
  fetch: () => fetchPage(id),
})

/** One saver per page for as long as the app is open, so leaving a page does not interrupt saving it. */
export function saverOf(page: PageOut): Saver {
  let saver = savers.get(page.id)
  if (!saver) {
    saver = new Saver(page.version, page.content, transport(page.id), store(page.id))
    savers.set(page.id, saver)
    const draft = saver.resume(page)
    if (draft?.title !== undefined) showPage(page.id, { title: draft.title })
  }
  return saver
}
export const useSaveState = (saver: Saver) => useSyncExternalStore(saver.subscribe, saver.snapshot)

export const flushPage = async (id: string) => { await savers.get(id)?.flush() }
export function forgetPage(id: string) {
  savers.delete(id)
  localStorage.removeItem(PREFIX + id)
}

const leaving = () => { for (const s of savers.values()) if (!s.clean) { s.persist(); void s.flush() } }
window.addEventListener('pagehide', leaving)
document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden') leaving() })
window.addEventListener('online', leaving)

let swept = false
/** Sends text left on this device by an earlier session, for pages that nobody has opened since. */
export async function sweepDrafts() {
  if (swept) return
  swept = true
  for (const key of Object.keys(localStorage).filter((k) => k.startsWith(PREFIX))) {
    const id = key.slice(PREFIX.length)
    const draft = store(id).read()
    // A fresh draft belongs to another window that is being typed in right now.
    if (!draft || savers.has(id) || Date.now() - draft.at < 20_000) continue
    try { saverOf(await fetchPage(id)) } catch { /* deleted or offline: the text stays for the next time */ }
  }
}
