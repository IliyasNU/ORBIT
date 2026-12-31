import {
  ArrowRight, CalendarBlank, CalendarDots, ChartLineUp, CheckCircle, FileText, GearSix, GraduationCap, Heart, type Icon, Kanban, LinkSimple, MapTrifold, Moon, Plus, SignOut, Sparkle, SunHorizon, Target, Translate, UploadSimple,
} from '@phosphor-icons/react'
import { useQuery } from '@tanstack/react-query'
import { Command } from 'cmdk'
import { Dialog as D } from 'radix-ui'
import { type ReactNode, useDeferredValue, useLayoutEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router'
import { data, http, type Schemas } from '@/api/client'
import { usePropose } from '@/api/planner'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { isLocal } from '@/lib/desktop'
import { Glyph, Kbd, match, useCompact } from '@/ui'
import { savePrefs, signOut, useCourses, usePrefs, useProjects } from './session'
import { ui, useUi } from './ui-state'

type Hit = Schemas['SearchHit']
const TYPE_ICON: Record<Hit['type'], Icon> = { page: FileText, task: CheckCircle, course: GraduationCap, project: Kanban, event: CalendarBlank, goal: Target, habit: Target, material: LinkSimple, wish: Heart }

/** The matched parts carry the weight, the rest of the title steps back. */
function Matched({ text, at }: { text: string; at: Hit['title_matches'] }) {
  if (!at.length) return text
  const out: ReactNode[] = []
  let from = 0
  for (const [a, b] of at as [number, number][]) {
    out.push(text.slice(from, a), <mark key={a} className="bg-transparent font-semibold text-ink">{text.slice(a, b)}</mark>)
    from = b
  }
  return <span className="text-ink-2">{out}{text.slice(from)}</span>
}

export function CommandPalette() {
  const open = useUi((s) => s.palette)
  return (
    <D.Root open={open} onOpenChange={(o) => ui().set({ palette: o })}>
      <D.Portal>
        <D.Overlay className="overlay fixed inset-0 z-60 bg-black/20 dark:bg-black/50" />
        {open && <Palette />}
      </D.Portal>
    </D.Root>
  )
}

const item = 'flex min-h-9 items-center gap-3 rounded-lg px-2.5 data-[selected=true]:bg-hover touch:min-h-12'
const group = '**:[[cmdk-group-heading]]:px-2.5 **:[[cmdk-group-heading]]:pb-1 **:[[cmdk-group-heading]]:pt-2.5 **:[[cmdk-group-heading]]:text-xs **:[[cmdk-group-heading]]:text-ink-3'

function Palette() {
  const t = useT()
  const nav = useNavigate()
  const compact = useCompact()
  const prefs = usePrefs()
  const courses = useCourses()
  const projects = useProjects()
  const propose = usePropose()
  const [text, setText] = useState('')
  const [selected, setSelected] = useState('')
  const moved = useRef(false)
  const q = useDeferredValue(text.trim())
  const { data: hits = [] } = useQuery({
    queryKey: ['search', q], enabled: q.length >= 2, staleTime: 20_000, placeholderData: (old) => (q.length >= 2 ? old : undefined),
    queryFn: () => data(http.GET('/api/search', { params: { query: { q, limit: 12 } } })) as Promise<Hit[]>,
  })
  const list = useRef<HTMLDivElement>(null)
  // Results arrive after the static entries. Enter should take the best match, unless the arrow keys already chose something else.
  // biome-ignore lint: runs whenever the list changes
  useLayoutEffect(() => {
    if (!moved.current) setSelected(list.current?.querySelector('[cmdk-item]')?.getAttribute('data-value') ?? '')
  }, [q, hits])
  const run = (fn: () => void) => () => { ui().set({ palette: false }); fn() }
  const go = (to: string) => run(() => nav(to))
  const score = (...texts: string[]) => !text.trim() || match(text, texts) > 0

  const pages: [string, Icon, string, string?][] = [
    ['/', SunHorizon, t.nav.today, 'g t'], ['/plan', CalendarDots, t.nav.plan, 'g p'], ['/plan?view=term', CalendarDots, `${t.nav.plan}: ${t.plan.views.term.toLowerCase()}`], ['/tasks', CheckCircle, t.nav.tasks, 'g a'],
    ['/courses', GraduationCap, t.nav.courses, 'g s'], ['/projects', Kanban, t.nav.projects, 'g b'], ['/roadmaps', MapTrifold, t.nav.roadmaps, 'g r'], ['/goals', Target, t.nav.goals, 'g g'],
    ['/insights', ChartLineUp, t.nav.insights, 'g i'], ['/import', UploadSimple, t.nav.import], ['/settings', GearSix, t.nav.settings, 'g ,'],
  ]
  const actions: [string, Icon, () => void, string?][] = [
    [t.tasks.add, Plus, () => ui().set({ capture: {} }), 'q'],
    [t.nav.newPage, FileText, () => nav('/pages?new=1')], [t.nav.newCourse, GraduationCap, () => nav('/courses?new=1')], [t.nav.newProject, Kanban, () => nav('/projects?new=1')], [t.nav.newRoadmap, MapTrifold, () => nav('/roadmaps?new=1')],
    [t.plan.build, CalendarDots, () => propose.mutate({}, { onSuccess: () => nav('/plan') })],
    ...(prefs.assistant?.enabled !== false ? [[t.nav.assistant, Sparkle, () => ui().set({ assistant: true }), 'mod+j'] as [string, Icon, () => void, string]] : []),
    [`${t.nav.theme}: ${(prefs.theme === 'dark' ? t.nav.light : t.nav.dark).toLowerCase()}`, Moon, () => void savePrefs({ theme: prefs.theme === 'dark' ? 'light' : 'dark' })],
    [prefs.locale === 'ru' ? 'Switch to English' : 'Переключить на русский', Translate, () => void savePrefs({ locale: prefs.locale === 'ru' ? 'en' : 'ru' })],
    ...(isLocal ? [] : [[t.nav.signOut, SignOut, () => void signOut()] as [string, Icon, () => void]]),
  ]
  const shownActions = actions.filter(([l]) => score(l))
  const shownPages = pages.filter(([, , l]) => score(l))
  const near = [...courses.filter((c) => !c.archived).map((c) => ({ id: c.id, title: c.title, hue: c.color, link: `/courses/${c.id}`, extra: c.code })), ...projects.filter((p) => p.status === 'active').map((p) => ({ id: p.id, title: p.title, hue: p.color, link: `/${p.kind === 'roadmap' ? 'roadmaps' : 'projects'}/${p.id}`, extra: '' }))]
    .filter((x) => q.length < 2 && text && score(x.title, x.extra))

  return (
    <D.Content aria-describedby={undefined} className={cx('fixed z-70 overflow-hidden bg-raised shadow-pop outline-none', compact ? 'sheet inset-x-0 bottom-0 top-10 rounded-t-2xl' : 'dialog inset-x-0 top-[14vh] mx-auto w-155 rounded-xl')}>
      <D.Title className="sr-only">{t.nav.search}</D.Title>
      <Command loop shouldFilter={false} value={selected} onValueChange={setSelected} onKeyDown={(e) => { if (e.key === 'ArrowDown' || e.key === 'ArrowUp') moved.current = true }} className="flex h-full max-h-[62vh] flex-col max-md:max-h-none">
        <Command.Input autoFocus value={text} onValueChange={(v) => { moved.current = false; setText(v) }} placeholder={t.nav.search} className="h-13 shrink-0 bg-transparent px-5 text-[16px] outline-none" />
        <Command.List ref={list} className="scroll-area min-h-0 flex-1 border-t border-line p-2">
          {q.length >= 2 && hits.length > 0 && (
            <Command.Group heading={t.common.search} className={group}>
              {hits.map((h) => (
                <Command.Item key={h.type + h.id} value={h.type + h.id} onSelect={go(h.link)} className={item}>
                  <span data-hue={h.color ?? undefined} className="contents">{h.icon ? <Glyph name={h.icon} size={17} className="text-ink-3" /> : <TypeIcon hit={h} />}</span>
                  <span className="min-w-0 flex-1"><span className={cx('block truncate', h.done && 'opacity-60')}>{h.title ? <Matched text={h.title} at={h.title_matches} /> : t.common.untitled}</span>{h.snippet && !h.title_matches.length && <span className="block truncate text-sm text-ink-3">{h.snippet.text}</span>}</span>
                  {h.subtitle && <span className="max-w-50 shrink-0 truncate text-sm text-ink-3">{h.subtitle}</span>}
                </Command.Item>
              ))}
            </Command.Group>
          )}
          {near.length > 0 && (
            <Command.Group className={group}>
              {near.map((x) => <Command.Item key={x.id} value={x.id} onSelect={go(x.link)} className={item}><span data-hue={x.hue} className="mx-1 size-2 rounded-full bg-hue" />{x.title}</Command.Item>)}
            </Command.Group>
          )}
          {shownActions.length > 0 && (
            <Command.Group className={group}>
              {shownActions.map(([label, I, fn, keys]) => <Command.Item key={label} value={`a:${label}`} onSelect={run(fn)} className={item}><I size={17} className="text-ink-3" /><span className="flex-1">{label}</span>{keys && <Kbd keys={keys} />}</Command.Item>)}
            </Command.Group>
          )}
          {shownPages.length > 0 && (
            <Command.Group className={group}>
              {shownPages.map(([to, I, label, keys]) => (
                <Command.Item key={to} value={`p:${to}`} onSelect={go(to)} className={item}>
                  <I size={17} className="text-ink-3" /><span className="flex-1">{label}</span>
                  {keys ? <Keys keys={keys} /> : <ArrowRight size={13} className="text-ink-4" />}
                </Command.Item>
              ))}
            </Command.Group>
          )}
          {text.trim() && (
            <Command.Item value="capture" onSelect={run(() => ui().set({ capture: { text } }))} className={cx(item, 'text-ink-2')}><Plus size={17} className="text-ink-3" /><span className="truncate">{t.tasks.capture}: {text}</span></Command.Item>
          )}
        </Command.List>
      </Command>
    </D.Content>
  )
}

const Keys = ({ keys }: { keys: string }): ReactNode => <span className="flex gap-1.5">{keys.split(' ').map((k) => <Kbd key={k} keys={k} />)}</span>
function TypeIcon({ hit }: { hit: Hit }) {
  const I = hit.kind === 'roadmap' ? MapTrifold : TYPE_ICON[hit.type]
  return <I size={17} className={hit.color ? 'text-hue' : 'text-ink-3'} />
}
