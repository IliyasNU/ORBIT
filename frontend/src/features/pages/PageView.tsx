import {
  ArrowsOutLineHorizontal, ArrowUpRight, CaretDown, ClockCounterClockwise, Copy, CopySimple, DotsThree, DownloadSimple, FolderSimple, LinkSimple, Printer, Star, Stamp, Trash, X,
} from '@phosphor-icons/react'
import { type KeyboardEvent, lazy, Suspense, useEffect, useRef, useState } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router'
import { ApiError } from '@/api/client'
import { createPage, discardPage, type PageNode, type PageOut, prefetchPage, restorePage, saveAsTemplate, showPage, useBacklinks, usePage, usePageTree, useTemplates, useTrashedPage, useUpdatePage } from '@/api/pages'
import { Page, Section } from '@/app/Page'
import { useCourses, useProjects } from '@/app/session'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { Button, Combo, type ComboItem, Empty, errorText, Glyph, IconButton, Menu, type MenuEntry, Popover, PopoverClose, Skeleton, toast, Tooltip } from '@/ui'
import { IconChoice, MoveDialog, PageGlyph, pageIcon, usePageActions } from './actions'
import { enterText, openTitle, useBegan, typeAhead } from './bus'
import type { Saver } from './saver'
import { flushPage, forgetPage, saverOf, useSaveState } from './savers'

const Editor = lazy(() => import('./editor/Editor'))
const Database = lazy(() => import('./database/Database'))
const RowProperties = lazy(() => import('./database/RowProperties'))
const History = lazy(() => import('./History'))

/** Any page: a text, a table with views, or a row of a table. */
export default function PageView() {
  const { id = '' } = useParams()
  return <Load key={id} id={id} />
}

function Load({ id }: { id: string }) {
  const t = useT()
  const { data: page, error, refetch, isFetching } = usePage(id)
  const { data: nodes } = usePageTree()
  if (page) return <Opened page={page} />
  if (error instanceof ApiError && error.status === 404) return <Missing id={id} />
  if (error) return <Page name=""><Empty title={errorText(error)}><Button busy={isFetching} onClick={() => void refetch()}>{t.common.retry}</Button></Empty></Page>
  return <Waiting node={nodes?.find((n) => n.id === id)} />
}

/** What is known from the tree is shown at once, so only the text itself appears later. */
function Waiting({ node }: { node?: PageNode }) {
  return (
    <Page name={node?.title ?? ''} width={node?.kind === 'database' ? 'full' : 'read'}>
      <div className="flex h-8 items-center">{node && <PageGlyph page={node} size={24} className="text-ink-3" />}</div>
      {node ? <div className={titleClass}>{node.title}</div> : <Skeleton className="mt-1 h-8 w-1/2" />}
      <TextSkeleton />
    </Page>
  )
}
const TextSkeleton = () => <div aria-busy="true" className="mt-5 space-y-3.5">{[92, 78, 85, 40].map((w) => <div key={w} className="skeleton h-3.5" style={{ width: `${w}%` }} />)}</div>

function Missing({ id }: { id: string }) {
  const t = useT()
  const nav = useNavigate()
  const { data: trashed, isPending } = useTrashedPage(id, true)
  if (isPending) return <Page name=""><TextSkeleton /></Page>
  return (
    <Page name={t.pages.title}>
      {trashed ? (
        <Empty icon={Trash} title={t.pages.inTrash} text={t.pages.inTrashText(trashed.title || t.common.untitled)}><Button variant="primary" onClick={() => void restorePage(id).catch(toast.error)}>{t.common.restore}</Button></Empty>
      ) : (
        <Empty title={t.pages.gone} text={t.pages.goneText}><Button onClick={() => { forgetPage(id); nav('/pages') }}>{t.pages.allPages}</Button></Empty>
      )}
    </Page>
  )
}

const WIDE = 'orbit.pages.wide'
const readWide = () => { try { return JSON.parse(localStorage.getItem(WIDE) ?? '[]') as string[] } catch { return [] } }
function useWide(id: string) {
  const [wide, setWide] = useState(() => readWide().includes(id))
  const toggle = () => { localStorage.setItem(WIDE, JSON.stringify(wide ? readWide().filter((x) => x !== id) : [...readWide(), id])); setWide(!wide) }
  return [wide, toggle] as const
}

function Opened({ page }: { page: PageOut }) {
  const t = useT()
  const nav = useNavigate()
  const actions = usePageActions()
  const saver = saverOf(page)
  const [past, setPast] = useState(false)
  const [wide, toggleWide] = useWide(page.id)
  const [sheet, setSheet] = useState<'history' | 'move' | null>(null)
  const table = page.kind === 'database'
  const name = page.title || t.common.untitled

  // The title moves into the header once its line has scrolled away.
  const head = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!head.current) return
    const watch = new IntersectionObserver(([e]) => setPast(!e!.isIntersecting && e!.boundingClientRect.top < 100), { root: head.current.closest('main') })
    watch.observe(head.current)
    return () => watch.disconnect()
  }, [])

  const download = async () => {
    await flushPage(page.id)
    const a = document.createElement('a')
    a.href = `/api/pages/${page.id}/export`
    a.click()
  }
  const template = async () => {
    try { await flushPage(page.id); await saveAsTemplate(page); toast.action(t.pages.savedAsTemplate, t.pages.openTemplates, () => nav('/pages?view=templates')) } catch (error) { toast.error(error) }
  }
  const menu: MenuEntry[] = [
    !table && { type: 'check', icon: ArrowsOutLineHorizontal, label: t.pages.fullWidth, checked: wide, onSelect: toggleWide },
    { icon: ClockCounterClockwise, label: t.pages.history, onSelect: () => setSheet('history') },
    { type: 'separator' },
    { icon: Copy, label: t.pages.copyLink, onSelect: () => actions.copyLink(page) },
    { icon: CopySimple, label: t.common.duplicate, onSelect: () => void actions.duplicate(page) },
    page.kind !== 'row' && { icon: FolderSimple, label: t.pages.move, onSelect: () => setTimeout(() => setSheet('move')) },
    !page.is_template && page.kind !== 'row' && { icon: Stamp, label: t.pages.saveAsTemplate, onSelect: () => void template() },
    { icon: DownloadSimple, label: table ? t.pages.exportTable : t.pages.export, onSelect: () => void download() },
    !table && { icon: Printer, label: t.pages.print, onSelect: () => setTimeout(() => window.print(), 200) },
    { type: 'separator' },
    { icon: Trash, label: t.common.delete, danger: true, onSelect: () => void actions.remove(page) },
  ]

  return (
    <>
      <Page
        name={name} width={table || wide ? 'full' : 'read'} title={<Trail page={page} past={past} />}
        actions={(
          <>
            <SaveNote saver={saver} />
            {page.kind !== 'row' && !page.is_template && <IconButton icon={Star} weight={page.favorite ? 'fill' : 'regular'} label={page.favorite ? t.pages.unfavorite : t.pages.favorite} className={cx(page.favorite && 'text-ink')} onClick={() => actions.favorite(page)} />}
            <Menu items={menu} className="min-w-56"><IconButton icon={DotsThree} weight="bold" label={t.common.more} /></Menu>
          </>
        )}
      >
        {page.is_template && <TemplateNote page={page} />}
        <div ref={head} className="group/head">
          <div className="-ml-1 flex h-8 items-center gap-1.5 touch:h-10">
            <PageIcon page={page} />
            <Context page={page} />
          </div>
          <Title page={page} saver={saver} />
        </div>
        {page.kind === 'row' && <Suspense fallback={null}><RowProperties page={page} /></Suspense>}
        {table ? <Suspense fallback={<TextSkeleton />}><Database page={page} /></Suspense> : (
          <div className="mt-2">
            <Suspense fallback={<TextSkeleton />}><Editor page={page} /></Suspense>
            <Start page={page} />
          </div>
        )}
        <Backlinks id={page.id} />
      </Page>
      {sheet === 'history' && <Suspense><History page={page} saver={saver} onClose={() => setSheet(null)} /></Suspense>}
      {sheet === 'move' && <MoveDialog page={page} onClose={() => setSheet(null)} />}
    </>
  )
}

/** The way to the page; the last word appears only when the title itself is out of sight. */
function Trail({ page, past }: { page: PageOut; past: boolean }) {
  const t = useT()
  const nav = useNavigate()
  const crumbs = page.breadcrumbs
  const hidden = crumbs.length > 2 ? crumbs.slice(0, -1) : []
  const shown = hidden.length ? crumbs.slice(-1) : crumbs
  const link = 'max-w-48 truncate rounded-md px-1.5 py-1 text-ink-3 transition-colors hover:bg-hover hover:text-ink max-md:max-w-32'
  const slash = <span className="text-ink-4">/</span>
  return (
    <nav aria-label={t.pages.title} className="-ml-1.5 flex min-w-0 items-center gap-0.5 text-sm">
      <Link to="/pages" className={cx(link, 'shrink-0', crumbs.length > 0 && 'max-md:hidden')}>{t.pages.title}</Link>
      {hidden.length > 0 && <span className="flex items-center gap-0.5 max-md:hidden">{slash}<Menu align="start" items={hidden.map((b) => ({ icon: pageIcon(b.kind), label: b.title || t.common.untitled, onSelect: () => nav(`/p/${b.id}`) }))}><button type="button" aria-label={t.common.more} className={link}>…</button></Menu></span>}
      {shown.map((b) => <span key={b.id} className="flex min-w-0 items-center gap-0.5"><span className="max-md:hidden">{slash}</span><Link to={`/p/${b.id}`} onPointerEnter={() => prefetchPage(b.id)} className={link}>{b.title || t.common.untitled}</Link></span>)}
      <span aria-hidden={!past} className={cx('flex min-w-0 items-center gap-0.5 transition-opacity duration-150', past ? 'opacity-100' : 'pointer-events-none opacity-0 max-md:hidden')}>{slash}<span className="truncate px-1.5 font-medium">{page.title || t.common.untitled}</span></span>
    </nav>
  )
}

/** Says that writing is safe, and says it quietly: the word fades away once there is nothing to add. */
function SaveNote({ saver }: { saver: Saver }) {
  const t = useT()
  const state = useSaveState(saver)
  const [recent, setRecent] = useState(false)
  useEffect(() => {
    if (state !== 'saved') { setRecent(true); return }
    const timer = setTimeout(() => setRecent(false), 2200)
    return () => clearTimeout(timer)
  }, [state])
  if (state === 'conflict') return null
  if (state === 'failed') return <span className="flex items-center gap-1 text-sm text-ink-2">{t.pages.notSaved}<Button size="sm" variant="ghost" onClick={() => void saver.flush()}>{t.pages.retry}</Button></span>
  return <span role="status" className={cx('mr-1 text-sm text-ink-3 transition-opacity duration-300', !recent && 'opacity-0', state !== 'offline' && 'max-md:hidden')}>{state === 'offline' ? t.pages.offline : state === 'saved' ? t.pages.saved : t.pages.saving}</span>
}

function PageIcon({ page }: { page: PageOut }) {
  const t = useT()
  const update = useUpdatePage()
  const [open, setOpen] = useState(false)
  return (
    <Popover
      open={open} onOpenChange={setOpen} className="w-71 p-3"
      trigger={<button type="button" aria-label={t.pages.changeIcon} className="grid size-8 place-items-center rounded-md transition-colors hover:bg-hover aria-expanded:bg-active touch:size-10"><PageGlyph page={page} size={24} className={page.icon ? 'text-ink-2' : 'text-ink-4'} /></button>}
    >
      <IconChoice value={page.icon} onPick={(icon) => { setOpen(false); update.mutate({ id: page.id, icon }) }} />
    </Popover>
  )
}

/** The course or project a page belongs to. */
function Context({ page }: { page: PageOut }) {
  const t = useT()
  const courses = useCourses()
  const projects = useProjects()
  const update = useUpdatePage()
  const course = courses.find((c) => c.id === page.course_id)
  const project = projects.find((p) => p.id === page.project_id)
  const linked = project ?? course
  const items: ComboItem[] = [
    ...courses.filter((c) => !c.archived || c.id === page.course_id).map((c) => ({ id: c.id, label: c.title, hue: c.color, group: t.nav.courses, keywords: [c.code] })),
    ...projects.filter((p) => p.status === 'active' || p.id === page.project_id).map((p) => ({ id: p.id, label: p.title, hue: p.color, group: p.kind === 'roadmap' ? t.nav.roadmaps : t.nav.projects })),
  ]
  if (!items.length || page.kind === 'row') return null
  const pick = (id: string) => update.mutate({ id: page.id, ...(courses.some((c) => c.id === id) ? { course_id: id, project_id: null } : { project_id: id, course_id: null }) })
  const href = project ? `/${project.kind === 'roadmap' ? 'roadmaps' : 'projects'}/${project.id}` : `/courses/${course?.id}`
  return (
    <div className="flex min-w-0 items-center">
      <Combo
        items={items} value={linked?.id} onPick={pick}
        footer={linked && <PopoverClose asChild><button type="button" onClick={() => update.mutate({ id: page.id, course_id: null, project_id: null })} className="flex h-8 w-full items-center gap-2 rounded-md px-2 text-left text-ink-2 hover:bg-hover touch:h-11"><X size={15} />{t.pages.unlink}</button></PopoverClose>}
        trigger={(
          <button type="button" className={cx('flex h-7 min-w-0 items-center gap-2 rounded-md px-2 text-sm transition hover:bg-hover hover:text-ink aria-expanded:bg-active touch:h-10', linked ? 'text-ink-2' : 'text-ink-3 opacity-0 focus-visible:opacity-100 aria-expanded:opacity-100 group-hover/head:opacity-100 touch:opacity-100')}>
            {linked ? <span data-hue={linked.color} className="size-2 shrink-0 rounded-full bg-hue" /> : <LinkSimple size={14} />}
            <span className="truncate">{linked?.title ?? t.pages.link}</span>
            {linked && <CaretDown size={10} weight="bold" className="shrink-0 text-ink-4" />}
          </button>
        )}
      />
      {linked && <Tooltip label={t.pages.openLinked(linked.title)}><Link to={href} aria-label={t.pages.openLinked(linked.title)} className="grid size-7 shrink-0 place-items-center rounded-md text-ink-3 opacity-0 transition-opacity hover:bg-hover hover:text-ink focus-visible:opacity-100 group-hover/head:opacity-100 touch:size-10 touch:opacity-100"><ArrowUpRight size={14} /></Link></Tooltip>}
    </div>
  )
}

const titleClass = 'mt-1 text-[28px] font-semibold leading-9 tracking-[-0.022em] max-md:text-[25px] max-md:leading-8'
const LONGEST = 300

/** The title is a line of the document: Enter and the arrows lead into the text below it. */
function Title({ page, saver }: { page: PageOut; saver: Saver }) {
  const t = useT()
  const fresh = !!(useLocation().state as { fresh?: boolean } | null)?.fresh
  const ref = useRef<HTMLSpanElement>(null)
  const typing = useRef(false)
  const title = saver.newTitle ?? page.title
  const intoText = page.kind !== 'database'

  useEffect(() => { if (!typing.current && ref.current && ref.current.textContent !== title) ref.current.textContent = title }, [title])
  useEffect(() => {
    const el = ref.current!
    const focus = () => { el.focus(); const s = getSelection(); s?.selectAllChildren(el); s?.collapseToEnd() }
    if (fresh) focus()
    // Text comes from keyboards on the screen as well, which send no keys.
    const early = (e: InputEvent) => { if (e.inputType === 'insertText' && typeAhead(page.id, { text: e.data })) e.preventDefault() }
    el.addEventListener('beforeinput', early)
    const close = openTitle(page.id, focus)
    return () => { el.removeEventListener('beforeinput', early); close() }
  }, [page.id, fresh])

  const next = () => {
    const el = ref.current!
    if (!intoText) { el.blur(); return }
    // Enter in the middle of a title takes the rest of it into the text.
    const s = getSelection()
    const at = s?.rangeCount ? s.getRangeAt(0) : null
    let rest = ''
    if (at && el.contains(at.endContainer)) {
      const tail = document.createRange()
      tail.selectNodeContents(el)
      tail.setStart(at.endContainer, at.endOffset)
      rest = tail.toString()
      if (rest) { tail.deleteContents(); save() }
    }
    enterText(page.id, rest.trim() || undefined)
  }
  const save = () => {
    const el = ref.current!
    // An emptied line keeps an invisible break that would hide the placeholder.
    if (!el.textContent) el.replaceChildren()
    const value = (el.textContent ?? '').replace(/\s+/g, ' ').trim().slice(0, LONGEST)
    saver.title(value)
    showPage(page.id, { title: value })
  }
  const keys = (e: KeyboardEvent<HTMLSpanElement>) => {
    if ((e.key === 'Enter' || e.key === 'Backspace') && typeAhead(page.id, { text: '\n', back: e.key === 'Backspace' })) { e.preventDefault(); return }
    if (e.key === 'Enter' && !e.nativeEvent.isComposing) { e.preventDefault(); next() }
    if (e.key === 'ArrowDown' && intoText) {
      const box = ref.current!.getBoundingClientRect()
      const s = getSelection()
      const caret = s?.rangeCount ? s.getRangeAt(0).getClientRects()[0] : undefined
      if (!caret || caret.bottom > box.bottom - 24) { e.preventDefault(); enterText(page.id) }
    }
    if (e.key === 'Escape') e.currentTarget.blur()
  }
  return (
    <h1 className={titleClass}><span
      ref={ref} contentEditable="plaintext-only" suppressContentEditableWarning role="textbox" aria-label={t.common.title} data-placeholder={t.pages.untitledPlaceholder} spellCheck={false} enterKeyHint="next"
      className="block cursor-text outline-none [overflow-wrap:anywhere] empty:before:text-ink-4 empty:before:content-[attr(data-placeholder)]"
      onFocus={() => { typing.current = true }} onBlur={() => { typing.current = false; void saver.flush() }} onInput={save} onKeyDown={keys}
      onPaste={(e) => { e.preventDefault(); document.execCommand('insertText', false, e.clipboardData.getData('text/plain').replace(/\s+/g, ' ')) }}
    /></h1>
  )
}

/** An empty page offers templates below the cursor and goes away with the first word. */
function Start({ page }: { page: PageOut }) {
  const t = useT()
  const nav = useNavigate()
  const began = useBegan(page.id)
  const fresh = !!(useLocation().state as { fresh?: boolean } | null)?.fresh
  const { data: templates } = useTemplates()
  const [busy, setBusy] = useState(false)
  if (!fresh || page.kind !== 'page' || page.is_template || page.content.length || began || !templates?.length) return null
  const use = async (ref: string) => {
    setBusy(true)
    try {
      await flushPage(page.id)
      const made = await createPage({ template: ref, title: page.title || undefined, parent_id: page.parent_id, course_id: page.course_id, project_id: page.project_id })
      await discardPage(page.id)
      forgetPage(page.id)
      nav(`/p/${made.id}`, { replace: true })
    } catch (error) { toast.error(error); setBusy(false) }
  }
  return (
    <div className="-mt-15 animate-fade text-sm print:hidden">
      <div className="mb-1 text-ink-3">{t.pages.startFrom} {t.pages.blank}</div>
      <div className="-mx-2 flex flex-col items-start">
        {templates.filter((x) => x.kind === 'page').slice(0, 6).map((x) => (
          <button key={x.ref} type="button" disabled={busy} onClick={() => void use(x.ref)} className="flex h-8 max-w-full items-center gap-2.5 rounded-md px-2 text-ink-2 transition-colors hover:bg-hover hover:text-ink touch:h-11"><Glyph name={x.icon} size={16} className="text-ink-3" /><span className="truncate">{x.title}</span></button>
        ))}
      </div>
    </div>
  )
}

function TemplateNote({ page }: { page: PageOut }) {
  const t = useT()
  const actions = usePageActions()
  return (
    <div className="mb-4 flex flex-wrap items-center gap-x-3 gap-y-1.5 rounded-lg bg-hover py-1.5 pl-3 pr-1.5 text-sm text-ink-2">
      <span className="min-w-50 flex-1">{t.pages.isTemplate}</span>
      <Button size="sm" variant="ghost" onClick={async () => { await flushPage(page.id); void actions.create({ template: page.id }) }}>{t.pages.useTemplate}</Button>
    </div>
  )
}

function Backlinks({ id }: { id: string }) {
  const t = useT()
  const { data } = useBacklinks(id)
  if (!data?.length) return null
  return (
    <Section title={t.pages.backlinks} count={data.length} className="mt-4 border-t border-line pt-4 print:hidden">
      {data.map((p) => (
        <Link key={p.id} to={`/p/${p.id}`} onPointerEnter={() => prefetchPage(p.id)} className="-mx-2 flex min-h-9 items-center gap-2.5 rounded-lg px-2 py-1.5 transition-colors hover:bg-hover touch:min-h-11">
          <PageGlyph page={p} className="text-ink-3" />
          <span className="max-w-1/2 shrink-0 truncate">{p.title || t.common.untitled}</span>
          <span className="min-w-0 truncate text-sm text-ink-3">{p.context}</span>
        </Link>
      ))}
    </Section>
  )
}
