import { ArrowCounterClockwise, CaretDown, DotsThree, FileText, PencilSimple, Plus, Table, Trash } from '@phosphor-icons/react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { type PageNode, placeName, prefetchPage, restorePage, type Template, usePageTree, useDeleteForever, useTemplates, useTrash, useTrashPage } from '@/api/pages'
import { Page, PageTitle, Section } from '@/app/Page'
import { useCourses, useProjects } from '@/app/session'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { useFormat } from '@/lib/format'
import { useToday } from '@/lib/now'
import { Button, Confirm, ContextMenu, Dialog, Empty, Glyph, IconButton, ListSkeleton, match, Menu, type MenuEntry, Segmented, Skeleton, toast, useCompact } from '@/ui'
import { PageGlyph, pageIcon, usePageActions } from './actions'

const VIEWS = ['recent', 'templates', 'trash'] as const
type View = (typeof VIEWS)[number]
const SHOWN = 20

export default function Pages() {
  const t = useT()
  const [params, setParams] = useSearchParams()
  const actions = usePageActions()
  const view = VIEWS.find((v) => v === params.get('view')) ?? 'recent'

  // "/pages?new=1" comes from the command palette and creates exactly one page, also when effects run twice.
  const asked = params.get('new')
  const made = useRef(false)
  // biome-ignore lint: only the address matters
  useEffect(() => {
    if (!asked || made.current) return
    made.current = true
    setParams({}, { replace: true })
    void actions.create({ kind: asked === 'database' ? 'database' : 'page' })
  }, [asked])

  const compact = useCompact()
  const create: MenuEntry[] = [{ icon: FileText, label: t.nav.newPage, onSelect: () => void actions.create() }, { icon: Table, label: t.pages.newDatabase, onSelect: () => void actions.create({ kind: 'database' }) }]
  return (
    <Page
      name={t.pages.title}
      actions={compact ? <Menu items={create}><IconButton icon={Plus} label={t.nav.newPage} /></Menu> : (
        <div className="flex">
          <Button variant="primary" icon={Plus} onClick={() => void actions.create()} className="rounded-r-none">{t.nav.newPage}</Button>
          <Menu items={create}>
            <Button variant="primary" aria-label={t.common.more} className="rounded-l-none border-l border-inverse/20 px-2 touch:px-3"><CaretDown size={11} weight="bold" /></Button>
          </Menu>
        </div>
      )}
    >
      <PageTitle>{t.pages.title}</PageTitle>
      <Segmented<View> label={t.pages.views} value={view} onChange={(v) => setParams(v === 'recent' ? {} : { view: v }, { replace: true })} options={VIEWS.map((v) => ({ value: v, label: t.pages[v] }))} className="mt-4" />
      {view === 'recent' ? <Recent /> : view === 'templates' ? <Templates /> : <TrashList />}
    </Page>
  )
}

const row = '-mx-2 flex min-h-10 items-center gap-3 rounded-lg px-2 transition-colors hover:bg-hover touch:min-h-12'

function Recent() {
  const t = useT()
  const f = useFormat()
  const today = useToday()
  const actions = usePageActions()
  const courses = useCourses()
  const projects = useProjects()
  const { data: nodes, isPending } = usePageTree()
  const [text, setText] = useState('')
  const [count, setCount] = useState(SHOWN)
  const all = useMemo(() => {
    const list = (nodes ?? []).filter((n) => !n.is_template).sort((a, b) => b.updated_at.localeCompare(a.updated_at)).map((n) => ({ node: n, path: placeName(nodes!, n.parent_id) }))
    return text.trim() ? list.filter((x) => match(text, [x.node.title, x.path]) > 0) : list
  }, [nodes, text])
  if (isPending) return <div className="mt-6"><ListSkeleton rows={8} /></div>
  if (!nodes?.some((n) => !n.is_template)) return <Empty icon={FileText} title={t.pages.emptyTitle} text={t.pages.emptyText}><Button variant="primary" onClick={() => void actions.create()}>{t.nav.newPage}</Button></Empty>
  const menu = (n: PageNode): MenuEntry[] => [
    { icon: PencilSimple, label: t.common.open, onSelect: () => document.querySelector<HTMLAnchorElement>(`[data-page="${n.id}"]`)?.click() },
    { label: n.favorite ? t.pages.unfavorite : t.pages.favorite, onSelect: () => actions.favorite(n) }, { label: t.common.duplicate, onSelect: () => void actions.duplicate(n) }, { label: t.pages.copyLink, onSelect: () => actions.copyLink(n) },
    { type: 'separator' }, { icon: Trash, label: t.common.delete, danger: true, onSelect: () => void actions.remove(n) },
  ]
  return (
    <div className="mt-4">
      <input value={text} onChange={(e) => { setText(e.target.value); setCount(SHOWN) }} placeholder={t.pages.filter} aria-label={t.pages.filter} className="mb-1 h-10 w-full border-b border-line bg-transparent" />
      {all.slice(0, count).map(({ node, path }) => {
        const linked = projects.find((p) => p.id === node.project_id) ?? courses.find((c) => c.id === node.course_id)
        return (
          <ContextMenu key={node.id} items={menu(node)}>
            <Link to={`/p/${node.id}`} data-page={node.id} onPointerEnter={() => prefetchPage(node.id)} className={row}>
              <PageGlyph page={node} size={18} className="text-ink-3" />
              <span className="min-w-0 flex-1">
                <span className="flex min-w-0 items-baseline gap-2"><span className={cx('truncate', !node.title && 'text-ink-3')}>{node.title || t.common.untitled}</span>{path && <span className="truncate text-sm text-ink-3 max-md:hidden">{path}</span>}</span>
              </span>
              {linked && <span data-hue={linked.color} className="flex max-w-40 items-center gap-1.5 text-sm text-ink-3 max-md:hidden"><span className="size-1.5 shrink-0 rounded-full bg-hue" /><span className="truncate">{'code' in linked && linked.code ? linked.code : linked.title}</span></span>}
              <time className="w-20 shrink-0 text-right text-sm text-ink-3 tabular-nums">{f.relativeDay(new Date(node.updated_at), today)}</time>
            </Link>
          </ContextMenu>
        )
      })}
      {!all.length && <div className="py-10 text-center text-ink-3">{t.pages.nothingFound}</div>}
      {all.length > count && <Button variant="ghost" size="sm" className="mt-2 -ml-2.5" onClick={() => setCount(count + 40)}>{t.pages.showMorePages(Math.min(40, all.length - count))}</Button>}
    </div>
  )
}

function Templates() {
  const t = useT()
  const nav = useNavigate()
  const actions = usePageActions()
  const { data, isPending } = useTemplates()
  const trash = useTrashPage()
  const [picked, setPicked] = useState<Template | null>(null)
  const [busy, setBusy] = useState(false)
  const use = async (x: Template) => { setBusy(true); await actions.create({ template: x.ref }); setBusy(false) }
  if (isPending) return <div className="mt-8 grid gap-x-8 md:grid-cols-2">{Array.from({ length: 8 }, (_, i) => <div key={String(i)} className="flex h-19 gap-3 py-3"><Skeleton className="size-6" /><div className="flex-1"><Skeleton className="mb-2 h-3.5 w-1/2" /><Skeleton className="h-3 w-5/6" /></div></div>)}</div>
  const own = data?.filter((x) => x.source === 'own') ?? []
  const line = (x: Template) => (
    <div key={x.ref} className="group/line relative">
      <button type="button" onClick={() => setPicked(x)} className={cx('-mx-3 flex w-[calc(100%+24px)] items-start gap-3 rounded-lg px-3 py-3 text-left transition-colors hover:bg-hover', x.source === 'own' && 'pr-10')}>
        <Glyph name={x.icon} fallback={pageIcon(x.kind)} size={20} className="shrink-0 text-ink-3" />
        <span className="min-w-0"><span className="block truncate font-medium">{x.title || t.common.untitled}</span><span className="mt-0.5 line-clamp-2 text-sm text-ink-2">{x.description || x.preview.split('\n').slice(0, 3).join(' · ')}</span></span>
      </button>
      {x.source === 'own' && (
        <Menu items={[{ icon: PencilSimple, label: t.pages.editTemplate, onSelect: () => nav(`/p/${x.ref}`) }, { type: 'separator' }, { icon: Trash, label: t.pages.removeTemplate, danger: true, onSelect: () => trash.mutate({ id: x.ref, title: x.title }) }]}>
          <IconButton icon={DotsThree} weight="bold" label={t.common.more} className="absolute! -right-1 top-2.5 opacity-0 focus-visible:opacity-100 aria-expanded:opacity-100 group-hover/line:opacity-100 touch:opacity-100" />
        </Menu>
      )}
    </div>
  )
  const grid = 'grid gap-x-8 @[560px]:grid-cols-2'
  return (
    <div className="@container">
      {own.length > 0 && <Section title={t.pages.ownTemplates} className="mt-6"><div className={grid}>{own.map(line)}</div></Section>}
      <Section title={t.pages.builtInTemplates} className={own.length ? undefined : 'mt-6'}><div className={grid}>{data?.filter((x) => x.source === 'builtin').map(line)}</div></Section>
      {!own.length && <p className="mt-6 text-sm text-ink-3">{t.pages.templatesHint}</p>}
      {picked && (
        <Dialog
          open onOpenChange={(o) => !o && setPicked(null)} title={picked.title || t.common.untitled} description={picked.description} size="md"
          footer={<>{picked.source === 'own' && <Button variant="ghost" onClick={() => nav(`/p/${picked.ref}`)}>{t.pages.editTemplate}</Button>}<Button variant="primary" busy={busy} onClick={() => void use(picked)}>{t.pages.useTemplate}</Button></>}
        >
          <Preview template={picked} />
        </Dialog>
      )}
    </div>
  )
}

/** The first lines of a template as plain text: enough to recognise what it is for. */
function Preview({ template }: { template: Template }) {
  const lines = template.preview.split('\n').filter((l) => l.replace(/[|\s]/g, ''))
  if (template.kind === 'database') return <div className="flex flex-wrap gap-x-4 gap-y-1.5 text-ink-2">{lines.map((l) => <span key={l}>{l}</span>)}</div>
  return (
    <div className="max-h-[42vh] overflow-hidden [mask-image:linear-gradient(#000_70%,transparent)]">
      {lines.map((l, i) => <p key={`${i}${l}`} className={cx('py-0.5 text-[15px] leading-6', /[:.!?…]$|\|/.test(l) || l.length > 60 ? 'text-ink-2' : 'text-ink')}>{l.split('|').map((c) => c.trim()).filter(Boolean).join('  ·  ')}</p>)}
    </div>
  )
}

function TrashList() {
  const t = useT()
  const f = useFormat()
  const today = useToday()
  const { data, isPending } = useTrash()
  const forever = useDeleteForever()
  const [asking, setAsking] = useState<{ id: string | null; title: string } | null>(null)
  if (isPending) return <div className="mt-6"><ListSkeleton rows={4} /></div>
  if (!data?.length) return <Empty icon={Trash} title={t.pages.trashEmpty} text={t.pages.trashHint} />
  return (
    <div className="mt-4">
      <div className="mb-1 flex min-h-10 items-center justify-between gap-4"><p className="text-sm text-ink-3">{t.pages.trashHint}</p><Button size="sm" variant="ghost" onClick={() => setAsking({ id: null, title: '' })}>{t.pages.emptyTrash}</Button></div>
      {data.map((x) => (
        <div key={x.id} className="group/line -mx-2 flex min-h-12 items-center gap-3 rounded-lg px-2 hover:bg-hover">
          <PageGlyph page={x} size={18} className="text-ink-4" />
          <div className="min-w-0 flex-1 py-1.5">
            <div className="truncate">{x.title || t.common.untitled}{x.pages > 1 && <span className="text-ink-3"> {t.pages.withInner(x.pages - 1)}</span>}</div>
            <div className="truncate text-sm text-ink-3">{[t.pages.deletedAt(f.relativeDay(new Date(x.deleted_at), today).toLowerCase()), x.parent && t.pages.wasIn(x.parent.title || t.common.untitled)].filter(Boolean).join(' · ')}</div>
          </div>
          <IconButton icon={Trash} label={t.pages.deleteForever} onClick={() => setAsking({ id: x.id, title: x.title || t.common.untitled })} className="opacity-0 focus-visible:opacity-100 group-hover/line:opacity-100 touch:opacity-100" />
          <Button size="sm" icon={ArrowCounterClockwise} onClick={() => void restorePage(x.id).catch(toast.error)}>{t.common.restore}</Button>
        </div>
      ))}
      {asking && (
        <Confirm
          open onOpenChange={(o) => !o && setAsking(null)} title={asking.id ? t.pages.deleteForeverTitle(asking.title) : t.pages.emptyTrashTitle} text={t.pages.deleteForeverText}
          action={t.pages.deleteForever} onConfirm={() => forever.mutate(asking.id)}
        />
      )}
    </div>
  )
}
