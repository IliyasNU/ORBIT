import { useEffect } from 'react'
import { create } from 'zustand'
import { CLIENT } from '@/api/client'
import { PLAN_VIEWS, TASK_VIEWS } from '@/api/keys'
import { queryClient } from '@/app/query'
import { followMe } from '@/app/session'

/** Whether this window hears what other windows and devices change. */
export const useLive = create<{ live: boolean }>(() => ({ live: false }))

const PAGE_VIEWS = ['pages', 'page', 'page-rows', 'page-versions', 'page-links', 'page-templates', 'page-trash']
const STUDY_VIEWS = ['courses', 'course', 'terms', 'today', 'plan-status', 'forecast', 'insights', 'review']
const RHYTHM_VIEWS = ['goals', 'habits', 'today', 'insights', 'review']
const TALK_VIEWS = ['conversations', 'conversation']

/** Which queries show the rows of a table. `backend/tests/test_live.py` sees to it that no table is forgotten. */
export const SHOWN_IN: Record<string, readonly string[]> = {
  tasks: [...TASK_VIEWS, 'tags', 'reminders'],
  task_dependencies: TASK_VIEWS,
  milestones: TASK_VIEWS,
  time_entries: TASK_VIEWS,
  plan_blocks: [...PLAN_VIEWS, 'forecast', 'insights'],
  proposals: ['draft', 'proposal', 'plan-status', 'today'],
  events: ['events', 'today', 'course', 'plan-status', 'forecast'],
  event_exceptions: ['events', 'today', 'plan-status', 'forecast'],
  calendar_sources: ['calendar-sources', 'events', 'today'],
  terms: STUDY_VIEWS,
  courses: STUDY_VIEWS,
  grade_components: STUDY_VIEWS,
  materials: ['materials', 'course'],
  projects: ['projects', 'project', 'today', 'goals', 'insights'],
  areas: ['areas', 'courses', 'projects', 'goals', 'habits', 'insights'],
  goals: RHYTHM_VIEWS,
  habits: RHYTHM_VIEWS,
  habit_logs: RHYTHM_VIEWS,
  wish_items: ['wishlist'],
  pages: PAGE_VIEWS,
  page_versions: ['page-versions'],
  notifications: ['notifications', 'unread'],
  reminders: ['reminders', 'notifications'],
  conversations: TALK_VIEWS,
  messages: TALK_VIEWS,
  assistant_actions: TALK_VIEWS,
  imports: ['imports', 'sample'],
  files: ['files-usage', 'materials'],
  users: ['me', 'return', 'calendar-feed', 'assistant-status'],
  login_sessions: ['sessions'],
  push_subscriptions: [],
}
/** Opening the app is an action and not a view: it is never repeated because of news. */
const NEVER = new Set(['open', 'setup', 'push-state'])

/** The queries to load again after changes of these tables, or null for all of them. */
export function viewsOf(tables: Iterable<string>): Set<string> | null {
  const views = new Set(['trash', 'search'])
  for (const table of tables) {
    const shown = SHOWN_IN[table]
    if (!shown) return null // "*", or a table that a newer server has
    for (const view of shown) views.add(view)
  }
  return views
}

const SETTLE = 150
const waiting = new Set<string>()
let timer: ReturnType<typeof setTimeout> | undefined

function heard(tables: string[]) {
  for (const table of tables) waiting.add(table)
  timer ??= setTimeout(load, SETTLE)
}

function load() {
  timer = undefined
  // An answer from before an unfinished change of this window would briefly show the old state again.
  if (queryClient.isMutating()) { timer = setTimeout(load, SETTLE); return }
  const views = viewsOf(waiting)
  waiting.clear()
  if (!views || views.delete('me')) void followMe()
  void queryClient.invalidateQueries({ predicate: ({ queryKey: [name] }) => !NEVER.has(String(name)) && name !== 'me' && (!views || views.has(String(name))) })
}

const HIDDEN = 60_000
const AGAIN = 15_000

/**
 * Keeps the connection while the window can be seen. Browsers allow only six connections to a server without HTTP/2, so tabs
 * in the background give theirs back after a minute and catch up when somebody looks at them.
 */
export function useNews() {
  useEffect(() => {
    let source: EventSource | undefined
    let later: ReturnType<typeof setTimeout> | undefined
    let interrupted = false
    const close = () => { source?.close(); source = undefined; interrupted = true; useLive.setState({ live: false }) }
    const open = () => {
      clearTimeout(later)
      if (source) return
      const now = new EventSource('/api/live')
      source = now
      now.addEventListener('hello', () => { useLive.setState({ live: true }); if (interrupted) heard(['*']); interrupted = false })
      now.addEventListener('change', (e) => {
        const { tables, client } = JSON.parse((e as MessageEvent<string>).data) as { tables: string[]; client: string }
        if (client !== CLIENT) heard(tables)
      })
      now.addEventListener('error', () => {
        interrupted = true
        useLive.setState({ live: false })
        if (now.readyState !== EventSource.CLOSED) return // the browser tries again by itself
        close()
        void followMe() // signed out on another device: this answer leads to the sign-in page
        later = setTimeout(open, AGAIN)
      })
    }
    const look = () => {
      clearTimeout(later)
      if (document.visibilityState === 'visible') open()
      else later = setTimeout(close, HIDDEN)
    }
    look()
    document.addEventListener('visibilitychange', look)
    window.addEventListener('online', look)
    return () => { document.removeEventListener('visibilitychange', look); window.removeEventListener('online', look); clearTimeout(later); close() }
  }, [])
}
