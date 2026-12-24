import { CaretRight, DotsThree, Plus, UploadSimple } from '@phosphor-icons/react'
import { useMemo, useRef, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router'
import { useCreateProject, useReorderProject, useUpdateProject } from '@/api/projects'
import type { Project } from '@/api/types'
import { Page, PageTitle } from '@/app/Page'
import { useProjects } from '@/app/session'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { useFormat } from '@/lib/format'
import { Button, ContextMenu, DurationField, Empty, Glyph, IconButton, Menu, OrbitRing } from '@/ui'
import { focusRow } from '../tasks/TaskRow'
import { kindIcon, useProjectMenu } from './menu'
import { link, place, share } from './model'
import { useSortable } from './sortable'

const GROUPS = ['active', 'paused', 'done'] as const

export function ProjectList({ kind }: { kind: Project['kind'] }) {
  const t = useT()
  const nav = useNavigate()
  const roadmap = kind === 'roadmap'
  const everything = useProjects()
  const rows = useMemo(() => everything.filter((p) => p.kind === kind).sort((a, b) => a.position - b.position), [everything, kind])
  const [params, setParams] = useSearchParams()
  const adding = params.has('new')
  const setAdding = (on: boolean) => setParams(on ? { new: '1' } : {}, { replace: true })
  const [archive, setArchive] = useState(false)
  const reorder = useReorderProject()
  const update = useUpdateProject()
  const archived = rows.filter((p) => p.status === 'archived')
  const groups = GROUPS.map((status) => ({ status, rows: rows.filter((p) => p.status === status) })).filter((g) => g.rows.length)

  const put = (id: string, status: string, index: number) => {
    const item = rows.find((p) => p.id === id)
    if (!item) return
    const to = place(id, rows.filter((p) => p.status === status && p.id !== id), index, everything.toSorted((a, b) => a.position - b.position))
    if (to) reorder.mutate({ id, ...to })
    if (item.status !== status) update.mutate({ id, status: status as Project['status'] })
  }
  const sort = useSortable({ version: rows, lock: true, onDrop: (d) => put(d.id, d.list, d.index) })
  const step = (p: Project, delta: number) => {
    const same = rows.filter((x) => x.status === p.status)
    const to = same.indexOf(p) + delta
    if (to < 0 || to >= same.length) return
    sort.follow(p.id)
    put(p.id, p.status, to)
  }

  const title = roadmap ? t.projects.roadmaps : t.projects.title
  return (
    <Page
      name={title}
      actions={
        <>
          {roadmap && <Button size="sm" variant="ghost" icon={UploadSimple} onClick={() => nav('/import')}><span className="max-sm:sr-only">{t.projects.import}</span></Button>}
          <IconButton icon={Plus} label={roadmap ? t.projects.newRoadmap : t.projects.newProject} onClick={() => setAdding(true)} />
        </>
      }
    >
      <PageTitle>{title}</PageTitle>
      {adding && <NewProject kind={kind} onClose={() => setAdding(false)} />}
      {!rows.length && !adding && (
        roadmap ? (
          <Empty icon={kindIcon.roadmap} title={t.projects.emptyRoadmaps} text={t.projects.emptyRoadmapsText}>
            <Button variant="primary" icon={UploadSimple} onClick={() => nav('/import')}>{t.projects.import}</Button><Button variant="ghost" onClick={() => setAdding(true)}>{t.projects.byHand}</Button>
          </Empty>
        ) : <Empty icon={kindIcon.project} title={t.projects.empty} text={t.projects.emptyText}><Button variant="primary" onClick={() => setAdding(true)}>{t.projects.newProject}</Button></Empty>
      )}
      <div ref={sort.root} data-flow="rows" className="relative mt-4">
        {groups.map((g) => (
          <div key={g.status}>
            {(g.status !== 'active') && <h2 data-head data-in={g.status} className="flex h-8 items-center pt-4 text-section box-content">{t.projects.groups[g.status]}</h2>}
            {g.rows.map((p) => (
              <div key={p.id} data-item={p.id} data-in={g.status} onPointerDown={(e) => sort.start(e, p.id)}><Row project={p} onStep={(d) => step(p, d)} /></div>
            ))}
            <div data-end data-in={g.status} className="h-2" />
          </div>
        ))}
      </div>
      {archived.length > 0 && (
        <button type="button" aria-expanded={archive} onClick={() => setArchive(!archive)} className="mt-4 flex h-8 items-center gap-1.5 text-sm text-ink-3 hover:text-ink">
          <CaretRight size={11} weight="bold" className={cx('transition-transform', archive && 'rotate-90')} />{t.projects.groups.archived} · {archived.length}
        </button>
      )}
      {archive && archived.map((p) => <Row key={p.id} project={p} />)}
    </Page>
  )
}

/** The icon of a project inside its own progress. */
export function ProjectMark({ project: p, size = 34 }: { project: Project; size?: number }) {
  return (
    <span data-hue={p.color} className="relative grid shrink-0 place-items-center" style={{ width: size, height: size }}>
      <OrbitRing size={size} stroke={2} value={p.status === 'done' ? 1 : (share(p) ?? 0)} />
      <Glyph name={p.icon} fallback={kindIcon[p.kind]} size={Math.round(size * 0.46)} className="absolute text-hue" />
    </span>
  )
}

function Row({ project: p, onStep }: { project: Project; onStep?: (delta: number) => void }) {
  const t = useT()
  const f = useFormat()
  const nav = useNavigate()
  const update = useUpdateProject()
  const [renaming, setRenaming] = useState(false)
  const menu = useProjectMenu(p, { onRename: () => setTimeout(() => setRenaming(true), 120) })
  const to = link(p)
  const quiet = p.status !== 'active'
  const next = !p.tasks_total ? (p.kind === 'roadmap' ? t.projects.nothingSteps : t.projects.nothing) : p.tasks_done === p.tasks_total ? t.projects.allDone : p.next_task ? t.projects.next(p.next_task) : ''
  return (
    <ContextMenu items={menu}>
      <div
        data-row role="link" tabIndex={0} aria-label={p.title} onClick={() => { if (!renaming) nav(to) }}
        onKeyDown={(e) => {
          if (e.target !== e.currentTarget) return
          const d = e.code === 'ArrowDown' || e.code === 'KeyJ' ? 1 : e.code === 'ArrowUp' || e.code === 'KeyK' ? -1 : 0
          if (d && !e.metaKey && !e.ctrlKey) { e.preventDefault(); if (e.altKey) onStep?.(d); else focusRow(e.currentTarget, d) }
          else if (e.key === 'Enter') nav(to)
          else if (e.key === 'F2') { e.preventDefault(); setRenaming(true) }
        }}
        className="group/row relative -mx-2 flex min-h-15 items-center gap-3.5 rounded-lg px-2 py-2 outline-offset-[-2px] transition-colors hover:bg-hover"
      >
        <span className={cx(quiet && 'opacity-55')}><ProjectMark project={p} /></span>
        <div className="min-w-0 flex-1">
          {renaming ? (
            <Rename value={p.title} onDone={(title) => { setRenaming(false); if (title && title !== p.title) update.mutate({ id: p.id, title }) }} />
          ) : <div className={cx('truncate font-medium', quiet && 'text-ink-2')}>{p.title}</div>}
          <div className="truncate text-sm text-ink-3">{next}</div>
          <div className="mt-0.5 text-sm text-ink-3 tabular-nums sm:hidden">{[p.tasks_total > 0 && t.projects.progress(p.tasks_done, p.tasks_total), p.due_date && t.projects.until(f.dayShort(p.due_date)), !!p.weekly_min && t.projects.weekly(f.duration(p.weekly_min))].filter(Boolean).join(' · ')}</div>
        </div>
        <div className="w-32 shrink-0 text-right max-sm:hidden">
          {p.due_date && <div className="text-ink-2">{t.projects.until(f.day(p.due_date))}</div>}
          {!!p.weekly_min && <div className={cx('tabular-nums', p.due_date ? 'text-sm text-ink-3' : 'text-ink-2')}>{t.projects.weekly(f.duration(p.weekly_min))}</div>}
        </div>
        <div className="w-18 shrink-0 text-right text-ink-2 tabular-nums max-sm:hidden">{p.tasks_total > 0 ? t.projects.progress(p.tasks_done, p.tasks_total) : <span className="text-ink-4">—</span>}</div>
        <Menu items={menu}>
          <IconButton icon={DotsThree} weight="bold" size="sm" label={t.common.more} onClick={(e) => e.stopPropagation()} className="absolute! -right-6.5 opacity-0 focus-visible:opacity-100 aria-expanded:opacity-100 group-hover/row:opacity-100 max-md:hidden" />
        </Menu>
      </div>
    </ContextMenu>
  )
}

function Rename({ value, onDone }: { value: string; onDone: (v: string) => void }) {
  const t = useT()
  const [draft, setDraft] = useState(value)
  const settled = useRef(false)
  const done = (v: string) => { if (!settled.current) { settled.current = true; onDone(v.trim()) } }
  return (
    <input
      autoFocus value={draft} aria-label={t.common.title} onFocus={(e) => e.target.select()} onChange={(e) => setDraft(e.target.value)} onBlur={() => done(draft)} onClick={(e) => e.stopPropagation()}
      onKeyDown={(e) => { e.stopPropagation(); if (e.key === 'Enter') done(draft); if (e.key === 'Escape') done('') }} className="block w-full bg-transparent font-medium"
    />
  )
}

function NewProject({ kind, onClose }: { kind: Project['kind']; onClose: () => void }) {
  const t = useT()
  const nav = useNavigate()
  const create = useCreateProject()
  const box = useRef<HTMLDivElement>(null)
  const [title, setTitle] = useState('')
  const [weekly, setWeekly] = useState<number | null>(null)
  const roadmap = kind === 'roadmap'
  const hint = roadmap ? t.projects.roadmapHint : t.projects.projectHint
  // The weekly field commits on blur, so the click on the button reads its value after that.
  const latest = useRef(weekly)
  latest.current = weekly
  const submit = () => {
    if (!title.trim()) { onClose(); return }
    setTimeout(() => create.mutate({ kind, title: title.trim(), weekly_min: latest.current }, { onSuccess: (p) => nav(link(p), { replace: true }) }), 0)
  }
  return (
    <div
      ref={box} onBlur={(e) => { if (!title.trim() && !weekly && !box.current?.contains(e.relatedTarget)) onClose() }} onKeyDown={(e) => { if (e.key === 'Escape') onClose() }}
      className="-mx-2 mt-4 flex min-h-15 items-center gap-3.5 rounded-lg bg-hover px-2 max-sm:flex-wrap max-sm:py-2.5"
    >
      <span className="grid size-8.5 shrink-0 place-items-center"><span className="size-7.5 rounded-full border-2 border-dashed border-line-strong" /></span>
      <input autoFocus value={title} onChange={(e) => setTitle(e.target.value)} placeholder={hint} aria-label={hint} onKeyDown={(e) => { if (e.key === 'Enter') submit() }} className="min-w-0 flex-1 bg-transparent font-medium" />
      <div className="flex items-center gap-2 max-sm:w-full max-sm:justify-end">
        {roadmap && <div onKeyDown={(e) => { if (e.key === 'Enter') submit() }}><DurationField value={weekly} onChange={setWeekly} label={t.projects.protect} placeholder={t.projects.weeklyHint} className="w-30 text-center" /></div>}
        <Button variant="primary" disabled={!title.trim()} busy={create.isPending} onClick={submit}>{t.common.create}</Button>
      </div>
    </div>
  )
}
