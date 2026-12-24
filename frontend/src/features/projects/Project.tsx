import { CaretDown, DotsThree } from '@phosphor-icons/react'
import { type ReactNode, useEffect, useMemo, useState } from 'react'
import { useNavigate, useParams } from 'react-router'
import { useProject, useUpdateProject } from '@/api/projects'
import type { Milestone, Project as ProjectT, ProjectDetail, Task } from '@/api/types'
import { Page } from '@/app/Page'
import { useProjects } from '@/app/session'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { useHotkeys } from '@/lib/hotkeys'
import { useWidth } from '@/lib/size'
import { Button, Empty, IconButton, IconPicker, Menu, OrbitRing, Segmented, useCompact } from '@/ui'
import { Board, BoardSkeleton } from './Board'
import { ColumnsDialog } from './ColumnsDialog'
import { Details, Facts } from './Facts'
import { FilterButton } from './FilterButton'
import { Finish } from './Finish'
import { ListView, ListViewSkeleton } from './ListView'
import { MapSkeleton, MapView } from './MapView'
import { kindIcon, useProjectMenu } from './menu'
import { type Filter, filtered, passes, share, steps, useFilter, type View, VIEWS } from './model'
import { QuickAdd } from './QuickAdd'
import { TableSkeleton, TableView } from './TableView'
import { Timeline, TimelineSkeleton } from './Timeline'

/** What every view receives: the same tasks, already filtered, and the full set where order or progress matter. */
export type ViewProps = { project: ProjectT; milestones: Milestone[]; all: Task[]; tasks: Task[]; filter: Filter; detail: ProjectDetail }

export default function Project() {
  const { id = '' } = useParams()
  const t = useT()
  const nav = useNavigate()
  const known = useProjects().find((p) => p.id === id)
  const { data: detail, isError } = useProject(id)
  const project = detail?.project ?? known
  if (isError && !detail) return <Page name={t.projects.title}><Empty title={t.errors.not_found}><Button onClick={() => nav('/projects')}>{t.projects.title}</Button></Empty></Page>
  if (!project) return <Page name={t.projects.title} flush><div aria-busy="true" className="flex-1" /></Page>
  return <Loaded key={id} project={project} detail={detail} />
}

const skeletons: Record<View, () => ReactNode> = { board: BoardSkeleton, list: ListViewSkeleton, map: MapSkeleton, timeline: TimelineSkeleton, table: TableSkeleton }

function Loaded({ project: p, detail }: { project: ProjectT; detail?: ProjectDetail }) {
  const t = useT()
  const nav = useNavigate()
  const compact = useCompact()
  const update = useUpdateProject()
  // The view lives here and is only written to the server, so a slow answer never flips it back.
  const [view, setView] = useState<View>(p.view)
  const pick = (v: View) => { if (v === view) return; setView(v); update.mutate({ id: p.id, view: v }) }
  const [adding, setAdding] = useState(false)
  const [filtering, setFiltering] = useState(false)
  const [about, setAbout] = useState(false)
  const [columns, setColumns] = useState(false)
  const [filter, setFilter] = useFilter(p.id)
  const all = useMemo(() => (detail ? steps(detail) : []), [detail])
  const tasks = useMemo(() => all.filter((x) => passes(filter, x)), [all, filter])
  const list = p.kind === 'roadmap' ? '/roadmaps' : '/projects'
  const menu = useProjectMenu(p, { onFilter: compact ? () => setTimeout(() => setFiltering(true), 120) : undefined, onColumns: () => setTimeout(() => setColumns(true), 120), onDeleted: () => nav(list) })
  useHotkeys({ n: () => setAdding(true), f: () => setFiltering(true), ...Object.fromEntries(VIEWS.map((v, i) => [String(i + 1), () => pick(v)])) })

  const props: ViewProps | null = detail ? { project: p, milestones: detail.milestones, all, tasks, filter, detail } : null
  const nothing = !!props && all.length > 0 && !tasks.length && filtered(filter) && view !== 'map'
  const Skeleton = skeletons[view]
  const views = { board: Board, list: ListView, map: MapView, timeline: Timeline, table: TableView }
  const Shown = views[view]

  return (
    <Page
      flush name={p.title}
      title={compact ? (
        <h1 className="flex min-w-0"><button type="button" onClick={() => setAbout(true)} data-hue={p.color} className="-ml-1 flex h-10 min-w-0 items-center gap-2 rounded-md px-1 active:bg-hover">
          <OrbitRing size={20} value={share(p)} /><span className="truncate text-[17px] font-semibold tracking-[-0.01em]">{p.title}</span><CaretDown size={12} className="shrink-0 text-ink-4" />
        </button></h1>
      ) : <Title project={p} onSave={(patch) => update.mutate({ id: p.id, ...patch })} />}
      actions={
        <>
          {!compact && <ViewSwitch value={view} onChange={pick} className="mr-1" />}
          {(!compact || filtering || filtered(filter)) && <FilterButton projectId={p.id} milestones={detail?.milestones ?? []} open={filtering} onOpenChange={setFiltering} />}
          {detail ? <QuickAdd detail={detail} open={adding} onOpenChange={setAdding} /> : <span className="size-8 touch:size-10" />}
          <Menu items={menu}><IconButton icon={DotsThree} weight="bold" label={t.common.more} /></Menu>
        </>
      }
    >
      <div data-hue={p.color} className="shrink-0 px-4 pb-2.5 md:px-5">
        {compact ? <ViewSwitch value={view} onChange={pick} className="w-full *:flex-1 *:px-1!" /> : <><Summary key={p.summary} value={p.summary} onSave={(summary) => update.mutate({ id: p.id, summary })} /><div className="mt-1.5"><Facts project={p} /></div></>}
        {detail && <Finish project={p} tasks={all} />}
      </div>
      <div data-hue={p.color} className="relative flex min-h-0 flex-1 flex-col">
        {!props ? <Skeleton /> : nothing ? (
          <Empty title={t.projects.filter.nothing} text={t.projects.filter.nothingText}><Button onClick={() => setFilter({ text: '', milestones: [], hideDone: false })}>{t.projects.filter.reset}</Button></Empty>
        ) : <Shown key={view} {...props} />}
      </div>
      {compact && about && <Details project={p} open={about} onOpenChange={setAbout} />}
      {columns && detail && <ColumnsDialog project={p} tasks={all} onClose={() => setColumns(false)} />}
    </Page>
  )
}

function ViewSwitch({ value, onChange, className }: { value: View; onChange: (v: View) => void; className?: string }) {
  const t = useT()
  return <Segmented size="sm" label={t.projects.views.label} value={value} onChange={onChange} className={className} options={VIEWS.map((v) => ({ value: v, label: t.projects.views[v] }))} />
}

function Title({ project: p, onSave }: { project: ProjectT; onSave: (patch: Partial<ProjectT>) => void }) {
  const t = useT()
  const [draft, setDraft] = useState(p.title)
  const [box, room] = useWidth()
  useEffect(() => setDraft(p.title), [p.title])
  return (
    <div ref={box} data-hue={p.color} className="-ml-1.5 flex min-w-0 flex-1 items-center gap-1.5">
      <IconPicker value={p.icon} fallback={kindIcon[p.kind]} hue={p.color} onChange={(icon) => onSave({ icon })} onHue={(color) => onSave({ color })} size={22} />
      <h1 className="contents"><input
        value={draft} aria-label={t.common.title} title={draft} style={{ maxWidth: room ? room - 40 : undefined }} onChange={(e) => setDraft(e.target.value)}
        onBlur={(e) => { e.currentTarget.scrollLeft = 0; if (draft.trim() && draft.trim() !== p.title) onSave({ title: draft.trim() }); else setDraft(p.title) }}
        onKeyDown={(e) => { if (e.key === 'Enter') e.currentTarget.blur(); if (e.key === 'Escape') { e.stopPropagation(); setDraft(p.title); const el = e.currentTarget; requestAnimationFrame(() => el.blur()) } }}
        className="-ml-0.5 field-sizing-content h-9 min-w-20 truncate rounded-md bg-transparent px-1 text-title"
      /></h1>
    </div>
  )
}

/** One line at rest; the whole text while it is being edited. */
function Summary({ value, onSave }: { value: string; onSave: (v: string) => void }) {
  const t = useT()
  const [draft, setDraft] = useState(value)
  const [editing, setEditing] = useState(false)
  const done = () => { setEditing(false); if (draft.trim() !== value) onSave(draft.trim()) }
  if (!editing) return <button type="button" title={value || undefined} onClick={() => setEditing(true)} onFocus={(e) => { if (e.currentTarget.matches(':focus-visible')) setEditing(true) }} className={cx('block w-full max-w-240 cursor-text truncate text-left', value ? 'text-ink-2' : 'text-ink-4 hover:text-ink-3')}>{value || t.projects.summaryHint}</button>
  return (
    <textarea
      autoFocus rows={1} value={draft} aria-label={t.projects.summaryHint} placeholder={t.projects.summaryHint} onFocus={(e) => e.target.setSelectionRange(draft.length, draft.length)} onChange={(e) => setDraft(e.target.value)} onBlur={done}
      onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); done() } if (e.key === 'Escape') { e.stopPropagation(); setDraft(value); setEditing(false) } }}
      className="block field-sizing-content max-h-40 w-full max-w-240 resize-none bg-transparent text-ink"
    />
  )
}
