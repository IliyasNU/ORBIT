import { FileText, FolderSimple, type Icon, Table } from '@phosphor-icons/react'
import { Command } from 'cmdk'
import { useMemo, useState } from 'react'
import { useLocation, useNavigate } from 'react-router'
import { createPage, family, type NewPage, type PageNode, placeName, useDuplicatePage, useMovePage, usePageTree, useTrashPage, useUpdatePage } from '@/api/pages'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { Dialog, Glyph, ICONS, match, toast } from '@/ui'
import { flushPage } from './savers'
import { placed } from './tree'

export type PageLike = Pick<PageNode, 'id' | 'title' | 'parent_id' | 'favorite' | 'kind' | 'icon'>
export const pageIcon = (kind: string): Icon => (kind === 'database' ? Table : FileText)
export const PageGlyph = ({ page, size = 16, className }: { page: { icon: string; kind: string }; size?: number; className?: string }) => (
  <Glyph name={page.icon} fallback={pageIcon(page.kind)} size={size} className={className} />
)
export const openPageId = (pathname: string) => /^\/p\/([\w-]+)/.exec(pathname)?.[1] ?? null

/** All icons of the interface, with a way back to none. */
export function IconChoice({ value, onPick }: { value: string; onPick: (icon: string) => void }) {
  const t = useT()
  return (
    <>
      <div className="grid max-h-56 grid-cols-8 gap-0.5 overflow-y-auto">
        {Object.entries(ICONS).map(([key, I]) => (
          <button key={key} type="button" aria-label={key} onClick={() => onPick(key)} className={cx('grid size-8 place-items-center rounded-md text-ink-2 hover:bg-hover hover:text-ink', value === key && 'bg-active text-ink')}><I size={18} /></button>
        ))}
      </div>
      {value && <button type="button" onClick={() => onPick('')} className="mt-2 h-8 w-full rounded-md text-sm text-ink-3 hover:bg-hover hover:text-ink touch:h-10">{t.pages.removeIcon}</button>}
    </>
  )
}

/** What can be done with a page from anywhere: the tree, its own menu, lists. */
export function usePageActions() {
  const t = useT()
  const nav = useNavigate()
  const current = openPageId(useLocation().pathname)
  const { data: nodes = [] } = usePageTree()
  const update = useUpdatePage()
  const trash = useTrashPage()
  const copy = useDuplicatePage()
  return {
    async create(body: NewPage = {}) {
      try {
        const page = await createPage(body)
        nav(`/p/${page.id}`, { state: { fresh: true } })
        return page
      } catch (error) { toast.error(error) }
    },
    favorite: (p: Pick<PageLike, 'id' | 'favorite'>) => update.mutate({ id: p.id, favorite: !p.favorite }),
    async duplicate(p: Pick<PageLike, 'id'>) {
      await flushPage(p.id)
      copy.mutate(p.id, { onSuccess: (page) => nav(`/p/${page.id}`) })
    },
    copyLink: (p: Pick<PageLike, 'id'>) => void navigator.clipboard.writeText(`${location.origin}/p/${p.id}`).then(() => toast.show(t.common.copied)),
    async remove(p: PageLike) {
      await flushPage(p.id)
      const away = current !== null && (current === p.id || family(nodes, p.id).has(current))
      if (away) nav(p.parent_id ? `/p/${p.parent_id}` : '/pages', { replace: true })
      trash.mutate({ id: p.id, title: p.title, onUndo: away ? () => nav(`/p/${current}`) : undefined })
    },
  }
}

/** Choosing a new place from a list: the way to move a page without dragging. */
export function MoveDialog({ page, onClose }: { page: PageLike; onClose: () => void }) {
  const t = useT()
  const { data: nodes = [] } = usePageTree()
  const move = useMovePage()
  const [text, setText] = useState('')
  const targets = useMemo(() => {
    const own = family(nodes, page.id)
    return nodes.filter((n) => !own.has(n.id) && !n.is_template && n.kind === 'page' && n.id !== page.parent_id).map((n) => ({ node: n, path: placeName(nodes, n.parent_id) }))
      .filter((x) => !text.trim() || match(text, [x.node.title, x.path]) > 0).slice(0, 60)
  }, [nodes, page, text])
  const pick = (parent_id: string | null) => {
    onClose()
    const back = page.parent_id
    // The dialog is gone by the time the answer comes, so the callback belongs to the promise.
    void move.mutateAsync({ id: page.id, place: { parent_id }, show: (all) => placed(all, page.id, { parent_id }) }).then(() => {
      const name = parent_id ? nodes.find((n) => n.id === parent_id)?.title || t.common.untitled : t.pages.topLevel
      toast.undo(t.pages.movedTo(name), () => move.mutate({ id: page.id, place: { parent_id: back } }))
    }, () => {})
  }
  const item = 'flex min-h-9 items-center gap-2.5 rounded-md px-2 data-[selected=true]:bg-hover touch:min-h-11'
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title={t.pages.moveTo} size="sm">
      <Command loop shouldFilter={false} className="-mx-2">
        <Command.Input autoFocus value={text} onValueChange={setText} placeholder={t.pages.findPage} className="mb-1 h-9 w-full border-b border-line bg-transparent px-2 outline-none" />
        <Command.List className="scroll-area max-h-[46vh]">
          {page.parent_id && !text.trim() && <Command.Item value="top" onSelect={() => pick(null)} className={item}><FolderSimple size={16} className="text-ink-3" />{t.pages.topLevel}</Command.Item>}
          {targets.map(({ node, path }) => (
            <Command.Item key={node.id} value={node.id} onSelect={() => pick(node.id)} className={item}>
              <PageGlyph page={node} className="text-ink-3" />
              <span className="min-w-0 flex-1 truncate">{node.title || t.common.untitled}</span>
              {path && <span className="max-w-40 truncate text-sm text-ink-3">{path}</span>}
            </Command.Item>
          ))}
          {!targets.length && <div className="px-2 py-6 text-center text-ink-3">{t.pages.nothingFound}</div>}
        </Command.List>
      </Command>
    </Dialog>
  )
}
