import {
  CalendarDots, CaretRight, ChartLineUp, CheckCircle, GearSix, GraduationCap, Heart, type Icon, Kanban, MagnifyingGlass, MapTrifold, Moon, Plus, SidebarSimple,
  SignOut, Sparkle, SunHorizon, Target, UploadSimple,
} from '@phosphor-icons/react'
import { type ReactNode, useState } from 'react'
import { NavLink, useLocation, useNavigate } from 'react-router'
import { data, http } from '@/api/client'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { isDesktop } from '@/lib/desktop'
import { network } from '@/lib/network'
import { Glyph, IconButton, Kbd, Logo, Menu, type MenuEntry, OrbitRing } from '@/ui'
import { PageTree } from '@/features/pages/PageTree'
import { NotificationBell } from '@/features/notifications/Bell'
import { queryClient } from './query'
import { savePrefs, useCourses, useMe, usePrefs, useProjects } from './session'
import { ui, useUi } from './ui-state'

const itemStyle =
  'group/item flex h-8 min-w-0 items-center gap-2.5 rounded-md px-2 text-base text-ink-2 transition-colors hover:bg-hover hover:text-ink touch:h-11'

export function NavItem({ to, icon: I, label, end, trailing, onClick }: { to: string; icon: Icon; label: string; end?: boolean; trailing?: ReactNode; onClick?: () => void }) {
  return (
    <NavLink to={to} end={end} onClick={onClick} prefetch="intent" className={({ isActive }) => cx(itemStyle, isActive && 'bg-active font-medium text-ink')}>
      {({ isActive }) => (
        <>
          <I size={17} weight={isActive ? 'fill' : 'regular'} className={cx('shrink-0', !isActive && 'text-ink-3')} />
          <span className="min-w-0 flex-1 truncate">{label}</span>
          {trailing}
        </>
      )}
    </NavLink>
  )
}

/** A group whose heading is itself a page; the caret only folds the list below it. */
export function NavGroup({ id, to, icon, label, add, children, empty }: { id: string; to?: string; icon: Icon; label: string; add?: { label: string; onClick: () => void }; children: ReactNode; empty?: boolean }) {
  const key = `orbit.nav.${id}`
  const [open, setOpen] = useState(() => localStorage.getItem(key) !== 'closed')
  const active = useLocation().pathname === to
  const toggle = () => { localStorage.setItem(key, open ? 'closed' : 'open'); setOpen(!open) }
  const I = icon
  return (
    <div>
      <div className={cx(itemStyle, 'relative pr-1', active && 'bg-active font-medium text-ink')}>
        {to ? (
          <NavLink to={to} className="flex min-w-0 flex-1 items-center gap-2.5 self-stretch outline-offset-4">
            <I size={17} weight={active ? 'fill' : 'regular'} className={cx('shrink-0', !active && 'text-ink-3')} />
            <span className="truncate">{label}</span>
          </NavLink>
        ) : (
          <button type="button" onClick={toggle} className="flex min-w-0 flex-1 items-center gap-2.5 self-stretch text-left">
            <I size={17} className="shrink-0 text-ink-3" />
            <span className="truncate">{label}</span>
          </button>
        )}
        {add && (
          <IconButton icon={Plus} size="sm" label={add.label} onClick={add.onClick} className="opacity-0 focus-visible:opacity-100 group-hover/item:opacity-100 touch:opacity-100" />
        )}
        {!empty && (
          <button type="button" aria-expanded={open} aria-label={label} onClick={toggle} className="grid size-6 place-items-center rounded-md text-ink-4 hover:text-ink touch:size-9">
            <CaretRight size={11} weight="bold" className={cx('transition-transform', open && 'rotate-90')} />
          </button>
        )}
      </div>
      {open && !empty && <div className="mb-1 ml-4 border-l border-line pl-2">{children}</div>}
    </div>
  )
}

const child = ({ isActive }: { isActive: boolean }) =>
  cx('flex h-7.5 min-w-0 items-center gap-2 rounded-md px-2 text-sm text-ink-2 transition-colors hover:bg-hover hover:text-ink touch:h-10', isActive && 'bg-active font-medium text-ink')

export function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const t = useT()
  const nav = useNavigate()
  const prefs = usePrefs()
  const courses = useCourses().filter((c) => !c.archived)
  const projects = useProjects().filter((p) => p.status === 'active')
  const unfinished = projects.filter((p) => p.kind === 'project')
  const roadmaps = projects.filter((p) => p.kind === 'roadmap')
  const m = prefs.modules
  const go = (to: string) => { onNavigate?.(); nav(to) }

  return (
    <div className="flex h-full flex-col" onClick={(e) => { if ((e.target as HTMLElement).closest('a[href]')) onNavigate?.() }}>
      <div className="flex h-13 shrink-0 items-center gap-1 pl-3 pr-2">
        <AccountMenu />
        <span className="flex-1" />
        <NotificationBell />
        {!onNavigate && <IconButton icon={SidebarSimple} label={t.nav.collapse} shortcut="[" onClick={() => ui().set({ sidebar: false })} />}
      </div>
      <div className="flex gap-1.5 px-2.5 pb-3">
        <button
          type="button" onClick={() => { onNavigate?.(); ui().set({ palette: true }) }}
          className="flex h-8 min-w-0 flex-1 items-center gap-2 rounded-md px-2 text-ink-3 shadow-[inset_0_0_0_1px_var(--line)] transition-colors hover:bg-hover touch:h-10"
        >
          <MagnifyingGlass size={15} />
          <span className="flex-1 text-left">{t.common.search}</span>
          <Kbd keys="mod+k" className="max-md:hidden" />
        </button>
        <IconButton icon={Plus} weight="bold" label={t.nav.add} shortcut="Q" onClick={() => { onNavigate?.(); ui().set({ capture: {} }) }} className="bg-ink text-inverse hover:bg-ink hover:text-inverse hover:opacity-85" />
      </div>
      <div className="scroll-area min-h-0 flex-1 px-2.5 pb-4">
        <NavItem to="/" end icon={SunHorizon} label={t.nav.today} />
        <NavItem to="/plan" icon={CalendarDots} label={t.nav.plan} />
        <NavItem to="/tasks" icon={CheckCircle} label={t.nav.tasks} />
        <div className="h-4" />
        {m?.study !== false && (
          <NavGroup id="study" to="/courses" icon={GraduationCap} label={t.nav.courses} empty={!courses.length} add={{ label: t.nav.newCourse, onClick: () => go('/courses?new=1') }}>
            {courses.map((c) => (
              <NavLink key={c.id} to={`/courses/${c.id}`} className={child} title={c.title}>
                <span data-hue={c.color} className="mx-1 size-2 shrink-0 rounded-full bg-hue" />
                <span className="truncate">{c.short_name || c.title}</span>
              </NavLink>
            ))}
          </NavGroup>
        )}
        {m?.projects !== false && (
          <NavGroup id="projects" to="/projects" icon={Kanban} label={t.nav.projects} empty={!unfinished.length} add={{ label: t.nav.newProject, onClick: () => go('/projects?new=1') }}>
            {unfinished.map((p) => (
              <NavLink key={p.id} to={`/projects/${p.id}`} className={child} title={p.title}>
                <span data-hue={p.color} className="contents"><Glyph name={p.icon} fallback={Kanban} size={16} className="text-hue" /></span>
                <span className="truncate">{p.title}</span>
              </NavLink>
            ))}
          </NavGroup>
        )}
        {m?.roadmaps !== false && (
          <NavGroup id="roadmaps" to="/roadmaps" icon={MapTrifold} label={t.nav.roadmaps} empty={!roadmaps.length} add={{ label: t.nav.newRoadmap, onClick: () => go('/roadmaps?new=1') }}>
            {roadmaps.map((p) => (
              <NavLink key={p.id} to={`/roadmaps/${p.id}`} className={child} title={p.title}>
                <span data-hue={p.color} className="contents"><OrbitRing size={16} value={p.minutes_total ? p.minutes_done / p.minutes_total : 0} /></span>
                <span className="truncate">{p.title}</span>
              </NavLink>
            ))}
          </NavGroup>
        )}
        {m?.rhythm !== false && <NavItem to="/goals" icon={Target} label={t.nav.goals} />}
        {m?.insights !== false && <NavItem to="/insights" icon={ChartLineUp} label={t.nav.insights} />}
        {m?.wishlist && <NavItem to="/wishlist" icon={Heart} label={t.nav.wishlist} />}
        <div className="h-4" />
        <PageTree />
      </div>
      <div className="flex shrink-0 flex-col gap-px border-t border-line p-2.5">
        {prefs.assistant?.enabled !== false && (
          <button type="button" className={itemStyle} onClick={() => { onNavigate?.(); ui().set({ assistant: !ui().assistant }) }}>
            <Sparkle size={17} className="shrink-0 text-ink-3" />
            <span className="flex-1 text-left">{t.nav.assistant}</span>
            <Kbd keys="mod+j" className="max-md:hidden" />
          </button>
        )}
        <NavItem to="/import" icon={UploadSimple} label={t.nav.import} />
        <NavItem to="/settings" icon={GearSix} label={t.nav.settings} />
      </div>
    </div>
  )
}

function AccountMenu() {
  const t = useT()
  const me = useMe()
  const prefs = usePrefs()
  const nav = useNavigate()
  const theme = prefs.theme
  const items: MenuEntry[] = [
    !isDesktop && { type: 'label', label: me?.email },
    { type: 'sub', icon: Moon, label: t.nav.theme, hint: t.nav[theme], items: (['system', 'light', 'dark'] as const).map((v) => ({ type: 'check', label: t.nav[v], checked: theme === v, onSelect: () => void savePrefs({ theme: v }) })) },
    { icon: GearSix, label: t.nav.settings, onSelect: () => nav('/settings') },
    { label: t.nav.help, icon: Target, shortcut: '?', onSelect: () => ui().set({ shortcuts: true }) },
    !isDesktop && { type: 'separator' },
    !isDesktop && { icon: SignOut, label: t.nav.signOut, onSelect: () => void data(http.POST('/api/auth/logout')).then(() => { network.forget(); queryClient.clear(); location.assign('/login') }) },
  ]
  return (
    <Menu items={items} align="start">
      <button type="button" className="flex h-8 min-w-0 items-center gap-2 rounded-md px-1.5 hover:bg-hover aria-expanded:bg-active">
        <Logo size={20} />
        <span className="truncate text-section">{me?.name?.split(' ')[0] || 'ORBIT'}</span>
      </button>
    </Menu>
  )
}

export const useSidebarShown = () => useUi((s) => s.sidebar)
