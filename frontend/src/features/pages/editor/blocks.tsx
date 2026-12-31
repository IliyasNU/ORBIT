import { BlockNoteSchema, createCodeBlockSpec, createFileBlockConfig, defaultBlockSpecs, fileParse } from '@blocknote/core'
import { createReactBlockSpec, useUploadLoading } from '@blocknote/react'
import { ArrowUpRight, CaretDown, File, FilePdf, FileText, Info, Lightbulb, ListChecks, Plus, SunHorizon, Table, Warning } from '@phosphor-icons/react'
import { useMemo, useState } from 'react'
import { inlineUrl, prefetchPage, usePage, usePageTree } from '@/api/pages'
import { useDoneTasks, useOpenTasks } from '@/api/tasks'
import type { Task } from '@/api/types'
import { useCourses, useProjects } from '@/app/session'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { isoDay } from '@/lib/format'
import { useToday } from '@/lib/now'
import { Combo, type ComboItem, Glyph, IconButton, ICONS, ListSkeleton, Popover, Segmented } from '@/ui'
import { InlineCapture } from '../../tasks/Capture'
import { TaskList } from '../../tasks/TaskList'
import { PageGlyph } from '../actions'
import { fill, pickFiles } from './files'
import { type AnyEditor, useFollow, useScope } from './scope'

// -- callout ---------------------------------------------------------------------------------------------------

export const TONES = { info: { hue: 'blue', icon: Info }, tip: { hue: 'teal', icon: Lightbulb }, warning: { hue: 'orange', icon: Warning } } as const
type Tone = keyof typeof TONES

const Callout = createReactBlockSpec(
  { type: 'callout', propSchema: { tone: { default: 'info', values: ['info', 'tip', 'warning'] }, icon: { default: '' } }, content: 'inline' },
  {
    parse: (el) => (el.tagName === 'ASIDE' ? { tone: (el.dataset.tone ?? 'info') as Tone } : undefined),
    toExternalHTML: ({ block, contentRef }) => <aside data-tone={block.props.tone} ref={contentRef} />,
    render: function CalloutBlock({ block, editor, contentRef }) {
      const t = useT()
      const { readOnly } = useScope()
      const tone = (block.props.tone in TONES ? block.props.tone : 'info') as Tone
      const set = (props: { tone?: Tone; icon?: string }) => editor.updateBlock(block, { props })
      const icon = (
        <button type="button" contentEditable={false} disabled={readOnly} aria-label={t.pages.callout.change} className="mt-0.5 grid size-5 shrink-0 select-none place-items-center rounded-sm outline-offset-2 hover:opacity-70">
          <Glyph name={block.props.icon} fallback={TONES[tone].icon} size={18} className="text-hue" />
        </button>
      )
      return (
        <div data-hue={TONES[tone].hue} data-line className="flex w-full gap-2.5 rounded-lg bg-hue-soft px-3 py-2.5">
          {readOnly ? icon : (
            <Popover trigger={icon} className="w-71 p-3">
              <Segmented label={t.pages.callout.change} size="sm" value={tone} onChange={(v) => set({ tone: v })} className="mb-3 w-full *:flex-1" options={(Object.keys(TONES) as Tone[]).map((k) => ({ value: k, label: t.pages.callout[k] }))} />
              <div className="grid max-h-48 grid-cols-8 gap-0.5 overflow-y-auto">
                <button type="button" aria-label={t.pages.callout[tone]} onClick={() => set({ icon: '' })} className={cx('grid size-8 place-items-center rounded-md text-ink-2 hover:bg-hover', !block.props.icon && 'bg-active text-ink')}><Glyph fallback={TONES[tone].icon} size={18} /></button>
                {Object.entries(ICONS).map(([key, I]) => (
                  <button key={key} type="button" aria-label={key} onClick={() => set({ icon: key })} className={cx('grid size-8 place-items-center rounded-md text-ink-2 hover:bg-hover hover:text-ink', block.props.icon === key && 'bg-active text-ink')}><I size={18} /></button>
                ))}
              </div>
            </Popover>
          )}
          <div ref={contentRef} className="min-w-0 flex-1" />
        </div>
      )
    },
  },
)

// -- live list of tasks ----------------------------------------------------------------------------------------

const SHOWN = 12

const TaskView = createReactBlockSpec(
  {
    type: 'taskView',
    propSchema: { scope: { default: 'all', values: ['course', 'project', 'today', 'all'] }, scopeId: { default: '' }, filter: { default: 'open', values: ['open', 'all'] } },
    content: 'none',
  },
  {
    // The list handles its own clicks and keys; the text around it must not react to them.
    meta: { selectable: false },
    toExternalHTML: () => null,
    render: function TaskViewBlock({ block, editor }) {
      const t = useT()
      const today = isoDay(useToday())
      const page = useScope()
      const courses = useCourses()
      const projects = useProjects()
      const follow = useFollow()
      const { scope, filter } = block.props
      const scopeId = block.props.scopeId || (scope === 'course' ? page.course_id : scope === 'project' ? page.project_id : '') || ''
      const { data: open, isPending } = useOpenTasks()
      const { data: done } = useDoneTasks(filter === 'all')
      const [everything, setEverything] = useState(false)

      const course = scope === 'course' ? courses.find((c) => c.id === scopeId) : undefined
      const project = scope === 'project' ? projects.find((p) => p.id === scopeId) : undefined
      const asks = (scope === 'course' && !course) || (scope === 'project' && !project)
      const rows = useMemo(() => {
        if (asks) return []
        const belongs = (x: Task) => !x.parent_id && x.status !== 'dropped' && (scope === 'course' ? x.course_id === scopeId : scope === 'project' ? x.project_id === scopeId : scope === 'today' ? !!x.due_date && (x.status === 'done' ? x.due_date === today : x.due_date <= today) : true)
        const ahead = (open ?? []).filter(belongs).sort((a, b) => (a.due_date ?? '9').localeCompare(b.due_date ?? '9') || (a.due_time ?? '99').localeCompare(b.due_time ?? '99') || a.position - b.position)
        if (filter !== 'all') return ahead
        const seen = new Set(ahead.map((x) => x.id))
        return [...ahead, ...(done ?? []).filter((x) => belongs(x) && !seen.has(x.id))]
      }, [open, done, scope, scopeId, filter, today, asks])

      const items: ComboItem[] = [
        { id: 'today', label: t.pages.tasksOf.today, icon: SunHorizon }, { id: 'all', label: t.pages.tasksOf.all, icon: ListChecks },
        ...courses.filter((c) => !c.archived).map((c) => ({ id: c.id, label: c.title, hue: c.color, group: t.nav.courses, keywords: [c.code] })),
        ...projects.filter((p) => p.status === 'active').map((p) => ({ id: p.id, label: p.title, hue: p.color, group: p.kind === 'roadmap' ? t.nav.roadmaps : t.nav.projects })),
      ]
      const pick = (id: string) => editor.updateBlock(block, { props: id === 'today' || id === 'all' ? { scope: id, scopeId: '' } : { scope: courses.some((c) => c.id === id) ? 'course' : 'project', scopeId: id } })
      const context = course ?? project
      const link = course ? `/courses/${course.id}` : project ? `/${project.kind === 'roadmap' ? 'roadmaps' : 'projects'}/${project.id}` : scope === 'today' ? '/' : '/tasks'
      const shown = everything ? rows : rows.slice(0, SHOWN)

      return (
        <div contentEditable={false} className={cx('group/view w-full select-none py-1 text-base', page.readOnly && 'pointer-events-none')}>
          <div data-line className="flex h-8 items-center gap-1 text-sm touch:h-10">
            <Combo
              items={items} value={context?.id ?? scope} onPick={pick}
              trigger={(
                <button type="button" className="-ml-2 flex h-7 min-w-0 items-center gap-2 rounded-md px-2 font-medium text-ink-2 hover:bg-hover hover:text-ink aria-expanded:bg-active touch:h-9">
                  {context ? <span data-hue={context.color} className="size-2 shrink-0 rounded-full bg-hue" /> : <Glyph fallback={scope === 'today' ? SunHorizon : ListChecks} size={15} className="text-ink-3" />}
                  <span className="truncate">{context?.title ?? (asks ? t.pages.tasksOf.choose : scope === 'today' ? t.pages.tasksOf.today : t.pages.tasksOf.all)}</span>
                  <CaretDown size={10} weight="bold" className="text-ink-4" />
                </button>
              )}
            />
            <span className="flex-1" />
            <span className="flex items-center opacity-0 transition-opacity focus-within:opacity-100 group-hover/view:opacity-100 touch:opacity-100">
              <button type="button" onClick={() => editor.updateBlock(block, { props: { filter: filter === 'all' ? 'open' : 'all' } })} className="h-7 rounded-md px-2 text-ink-3 hover:bg-hover hover:text-ink touch:h-9">{filter === 'all' ? t.pages.tasksOf.withDone : t.pages.tasksOf.onlyOpen}</button>
              <IconButton icon={ArrowUpRight} size="sm" label={t.common.open} onClick={() => follow(link)} />
            </span>
          </div>
          {asks ? null : isPending ? <ListSkeleton rows={3} /> : (
            <>
              <TaskList tasks={shown} hideContext={!!context} />
              {rows.length > SHOWN && !everything && <button type="button" onClick={() => setEverything(true)} className="flex h-8 items-center text-sm text-ink-3 hover:text-ink">{t.pages.showAll(rows.length)}</button>}
              {!page.readOnly && <InlineCapture placeholder={t.tasks.add} defaults={{ course_id: course?.id, project_id: project?.id, due: scope === 'today' ? today : undefined }} />}
            </>
          )}
        </div>
      )
    },
  },
)

// -- link to a page --------------------------------------------------------------------------------------------

const PageLink = createReactBlockSpec(
  { type: 'pageLink', propSchema: { pageId: { default: '' }, title: { default: '' } }, content: 'none' },
  {
    toExternalHTML: ({ block }) => <p><a href={`${location.origin}/p/${block.props.pageId}`}>{block.props.title || block.props.pageId}</a></p>,
    render: function PageLinkBlock({ block }) {
      const t = useT()
      const follow = useFollow()
      const { pageId, title } = block.props
      const { data: nodes } = usePageTree()
      const known = nodes?.find((n) => n.id === pageId)
      // Rows of tables and pages inside them are not part of the tree.
      const other = usePage(nodes && !known ? pageId : '')
      const page = known ?? other.data
      const gone = other.isError || !pageId
      const label = page?.title || title || t.common.untitled
      return (
        <a
          href={`/p/${pageId}`} data-line contentEditable={false} draggable={false} aria-disabled={gone || undefined}
          onClick={(e) => { e.preventDefault(); e.stopPropagation(); if (pageId) follow(`/p/${pageId}`, e.metaKey || e.ctrlKey) }}
          onPointerEnter={() => { if (page) prefetchPage(pageId) }}
          className="page-link -mx-1.5 flex w-fit max-w-[calc(100%+12px)] select-none items-center gap-2 rounded-md px-1.5 py-0.5 transition-colors hover:bg-hover touch:py-1.5"
        >
          {page ? <PageGlyph page={page} size={17} className="text-ink-3" /> : <FileText size={17} className="shrink-0 text-ink-4" />}
          <span className={cx('truncate', gone ? 'text-ink-3' : 'font-medium shadow-[0_1px_0_var(--line-strong)]')}>{label}</span>
          {gone && <span className="shrink-0 text-sm text-ink-3">{t.pages.linkGone}</span>}
        </a>
      )
    },
  },
)

// -- files -----------------------------------------------------------------------------------------------------

const FileRow = createReactBlockSpec(createFileBlockConfig, {
  meta: { fileBlockAccept: ['*/*'] },
  parse: fileParse(),
  toExternalHTML: ({ block }) => (block.props.url ? <p><a href={block.props.url}>{block.props.name || block.props.url}</a></p> : null),
  render: function FileBlock({ block, editor }) {
    const t = useT()
    const { readOnly } = useScope()
    const loading = useUploadLoading(block.id)
    const { url, name, caption } = block.props
    const ending = /\.([a-z0-9]{1,5})$/i.exec(name)?.[1]?.toLowerCase()
    const I = ending === 'pdf' ? FilePdf : ending && /^(xlsx?|csv|ods)$/.test(ending) ? Table : ending && /^(docx?|txt|md|odt|rtf)$/.test(ending) ? FileText : File
    const row = 'flex w-full min-w-0 items-center gap-2.5 rounded-lg px-3 py-2 text-left shadow-[inset_0_0_0_1px_var(--line)] transition-colors hover:bg-hover'
    if (!url && !loading) {
      return (
        <button type="button" data-line contentEditable={false} disabled={readOnly} onClick={() => pickFiles('file', ([file]) => file && void fill(editor as unknown as AnyEditor, block.id, file))} className={cx(row, 'text-ink-3')}>
          <Plus size={16} />{t.pages.chooseFile}
        </button>
      )
    }
    return (
      <a href={loading ? undefined : inlineUrl(url)} target="_blank" rel="noreferrer noopener" data-line contentEditable={false} draggable={false} className={cx(row, 'page-link', loading && 'animate-pulse')} onClick={(e) => e.stopPropagation()}>
        <I size={18} className="shrink-0 text-ink-3" />
        <span className="min-w-0 flex-1"><span className="block truncate">{name || url}</span>{caption && <span className="block truncate text-sm text-ink-3">{caption}</span>}</span>
        <span className="shrink-0 text-sm text-ink-3">{loading ? t.common.loading : ending?.toUpperCase()}</span>
      </a>
    )
  },
})

// -- schema ----------------------------------------------------------------------------------------------------

const LANGUAGES = {
  text: { name: 'Text' }, c: { name: 'C' }, cpp: { name: 'C++', aliases: ['c++'] }, csharp: { name: 'C#', aliases: ['cs', 'c#'] }, css: { name: 'CSS' }, go: { name: 'Go', aliases: ['golang'] }, html: { name: 'HTML', aliases: ['xml'] },
  java: { name: 'Java' }, javascript: { name: 'JavaScript', aliases: ['js', 'jsx'] }, json: { name: 'JSON' }, kotlin: { name: 'Kotlin', aliases: ['kt'] }, python: { name: 'Python', aliases: ['py'] }, rust: { name: 'Rust', aliases: ['rs'] },
  bash: { name: 'Shell', aliases: ['sh', 'shell', 'zsh', 'console'] }, sql: { name: 'SQL' }, typescript: { name: 'TypeScript', aliases: ['ts', 'tsx'] },
}

export const schema = BlockNoteSchema.create({
  blockSpecs: {
    ...defaultBlockSpecs,
    codeBlock: createCodeBlockSpec({ defaultLanguage: 'text', supportedLanguages: LANGUAGES, indentLineWithTab: true }),
    file: FileRow(), callout: Callout(), taskView: TaskView(), pageLink: PageLink(),
  },
})
