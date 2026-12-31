import { CalendarDots, CheckCircle, List, Plus, SunHorizon, WifiSlash } from '@phosphor-icons/react'
import { addDays, isSameDay } from 'date-fns'
import { AnimatePresence } from 'motion/react'
import * as motion from 'motion/react-m'
import { Dialog as D } from 'radix-ui'
import { lazy, Suspense, useEffect } from 'react'
import { NavLink, Outlet, useLocation, useNavigate, useSearchParams } from 'react-router'
import { prefetchWeek } from '@/api/planner'
import { useNotifications } from '@/features/notifications/Bell'
import { CaptureDialog } from '@/features/tasks/Capture'
import { FocusPill } from '@/features/today/FocusPill'
import { TaskArea } from '@/features/tasks/TaskArea'
import { TaskPanel } from '@/features/tasks/TaskPanel'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { isoMoment, startOfWeek, useFormat } from '@/lib/format'
import { useHotkeys } from '@/lib/hotkeys'
import { useNetwork } from '@/lib/network'
import { useToday } from '@/lib/now'
import { enter, leave } from '@/lib/motion'
import { renewPush } from '@/lib/push'
import { useCompact } from '@/ui'
import { CommandPalette } from './CommandPalette'
import { queryClient } from './query'
import { usePrefs } from './session'
import { Shortcuts } from './Shortcuts'
import { Sidebar } from './Sidebar'
import { toggleSidebar, ui, useSidebar, useUi } from './ui-state'

const AssistantPanel = lazy(() => import('@/features/assistant/Panel'))

export function Shell() {
  const t = useT()
  const compact = useCompact()
  const nav = useNavigate()
  const sidebar = useSidebar()
  const assistant = useUi((s) => s.assistant)
  const [params, setParams] = useSearchParams()
  const today = useToday()
  const { week_start, notifications } = usePrefs()
  const push = notifications.enabled && notifications.push
  useEffect(() => { if (push) void renewPush() }, [push])
  // The current week is loaded in advance: the plan opens at once, and it is there on the bus without a connection.
  useEffect(() => {
    const first = startOfWeek(today, week_start)
    const timer = setTimeout(() => prefetchWeek(isoMoment(first), isoMoment(addDays(first, 7))), 1500)
    return () => clearTimeout(timer)
  }, [today, week_start])
  const taskId = params.get('task')
  // Text shared from another app, or the "add" shortcut of the installed app.
  const shared = params.get('capture')
  useEffect(() => {
    if (shared === null) return
    ui().set({ capture: { text: shared === '1' ? '' : [params.get('title'), shared, params.get('url')].filter(Boolean).join(' ') } })
    setParams((p) => { const n = new URLSearchParams(p); for (const k of ['capture', 'title', 'url']) n.delete(k); return n }, { replace: true })
  }, [shared, params, setParams])

  useHotkeys({
    'mod+k': () => ui().set({ palette: !ui().palette }),
    '/': () => ui().set({ palette: true }),
    'mod+j': () => ui().set({ assistant: !ui().assistant }),
    q: () => ui().set({ capture: {} }),
    'shift+/': () => ui().set({ shortcuts: true }),
    '[': toggleSidebar,
    'g t': () => nav('/'), 'g p': () => nav('/plan'), 'g a': () => nav('/tasks'), 'g s': () => nav('/courses'), 'g b': () => nav('/projects'), 'g r': () => nav('/roadmaps'),
    'g g': () => nav('/goals'), 'g i': () => nav('/insights'), 'g ,': () => nav('/settings'),
  })

  return (
    <div className="flex h-dvh overflow-hidden bg-canvas">
      <a href="#content" className="sr-only z-90 rounded-md bg-ink px-3 py-2 text-inverse focus:not-sr-only focus:fixed focus:left-2 focus:top-2">{t.nav.skip}</a>
      {!compact && !sidebar.floating && (
        <AnimatePresence initial={false}>
          {sidebar.shown && (
            <motion.nav
              key="sidebar" aria-label={t.nav.menu} initial={{ width: 0 }} animate={{ width: 248, transition: enter }} exit={{ width: 0, transition: leave }}
              className="shrink-0 overflow-hidden border-r border-line bg-sunken"
            >
              <div className="h-full w-62"><Sidebar /></div>
            </motion.nav>
          )}
        </AnimatePresence>
      )}
      <div className={cx('relative flex min-w-0 flex-1', compact && 'pb-[calc(56px+env(safe-area-inset-bottom))]')}>
        <TaskArea>
          <Outlet />
          <Offline />
          <FocusPill />
        </TaskArea>
      </div>
      {taskId ? <TaskPanel key={taskId} id={taskId} /> : assistant && <Suspense><AssistantPanel /></Suspense>}
      {compact && <Tabs />}
      {(compact || sidebar.floating) && <Drawer sheet={compact} />}
      <CommandPalette />
      <CaptureDialog />
      <Shortcuts />
    </div>
  )
}

/** Said once and quietly: what is on the screen may be old, and changes cannot be saved right now. */
function Offline() {
  const t = useT()
  const f = useFormat()
  const { offline, saved } = useNetwork()
  // biome-ignore lint: asks again as soon as the device is back online
  useEffect(() => { const back = () => void queryClient.refetchQueries({ type: 'active' }); window.addEventListener('online', back); return () => window.removeEventListener('online', back) }, [])
  if (!offline) return null
  return (
    <div role="status" className="page-in pointer-events-none absolute inset-x-0 bottom-4 z-20 flex justify-end px-4 max-md:bottom-[calc(64px+env(safe-area-inset-bottom))] max-md:justify-center">
      <span className="flex h-8 items-center gap-2 rounded-full bg-raised px-3.5 text-sm text-ink-2 shadow-pop"><WifiSlash size={15} className="text-ink-3" />{saved ? t.nav.offlineSaved(isSameDay(saved, new Date()) ? f.time(saved) : f.dayShort(saved)) : t.nav.offline}</span>
    </div>
  )
}

function Tabs() {
  const t = useT()
  const unread = !!useNotifications().data?.unread
  const tab = 'flex flex-1 flex-col items-center justify-center gap-0.5 text-[11px] leading-none text-ink-3 aria-[current=page]:text-ink'
  return (
    <nav className="fixed inset-x-0 bottom-0 z-40 flex h-[calc(56px+env(safe-area-inset-bottom))] border-t border-line bg-canvas/92 pb-[env(safe-area-inset-bottom)] backdrop-blur-lg" aria-label={t.nav.menu}>
      {([['/', SunHorizon, t.nav.today], ['/plan', CalendarDots, t.nav.plan]] as const).map(([to, I, label]) => (
        <NavLink key={to} to={to} end={to === '/'} className={tab}>
          {({ isActive }) => <><I size={22} weight={isActive ? 'fill' : 'regular'} />{label}</>}
        </NavLink>
      ))}
      <button type="button" aria-label={t.nav.add} onClick={() => ui().set({ capture: {} })} className="flex w-16 items-center justify-center">
        <span className="grid size-11 place-items-center rounded-full bg-ink text-inverse transition-transform active:scale-94"><Plus size={20} weight="bold" /></span>
      </button>
      <NavLink to="/tasks" className={tab}>{({ isActive }) => <><CheckCircle size={22} weight={isActive ? 'fill' : 'regular'} />{t.nav.tasks}</>}</NavLink>
      <button type="button" className={cx(tab, 'relative')} onClick={() => ui().set({ drawer: true })}><List size={22} />{t.nav.menu}{unread && <span className="absolute left-1/2 top-2 ml-2 size-1.75 rounded-full bg-sun ring-2 ring-canvas" />}</button>
    </nav>
  )
}

/** The sidebar where there is no room beside the page: a sheet on phones, a panel on the left of an upright tablet. */
function Drawer({ sheet }: { sheet: boolean }) {
  const t = useT()
  const open = useUi((s) => s.drawer)
  const { pathname } = useLocation()
  const close = () => ui().set({ drawer: false })
  // biome-ignore lint: close the menu whenever the page changes
  useEffect(close, [pathname])
  return (
    <D.Root open={open} onOpenChange={(o) => ui().set({ drawer: o })}>
      <D.Portal>
        <D.Overlay className="overlay fixed inset-0 z-50 bg-black/30" />
        <D.Content aria-describedby={undefined} className={cx('fixed bottom-0 z-60 overflow-hidden bg-sunken shadow-pop outline-none', sheet ? 'sheet inset-x-0 top-10 rounded-t-2xl pb-safe' : 'drawer inset-y-0 left-0 w-72')}>
          <D.Title className="sr-only">{t.nav.menu}</D.Title>
          <Sidebar onNavigate={close} />
        </D.Content>
      </D.Portal>
    </D.Root>
  )
}
