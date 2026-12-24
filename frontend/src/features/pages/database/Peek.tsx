import { ArrowsOutSimple, CaretDown, CaretUp, DotsThree, X } from '@phosphor-icons/react'
import { lazy, Suspense } from 'react'
import { createPortal } from 'react-dom'
import { type Row, type Schema, useUpdatePage, usePage } from '@/api/pages'
import { SidePanel } from '@/app/SidePanel'
import { useT } from '@/i18n'
import { IconButton, IconPicker, InlineEdit, Menu, type MenuEntry, Skeleton } from '@/ui'
import type { Actions } from './model'
import { PropertyList } from './RowProperties'

const Editor = lazy(() => import('../editor/Editor'))

/** A row beside its table: title, properties and text. */
export function Peek({ db, schema, row, order, fresh, host, menu, open, openPage }: {
  db: Actions; schema: Schema; row: Row; order: Row[]; fresh: boolean; host: Element; menu: MenuEntry[]; open: (key: string | null) => void; openPage: (key: string) => void
}) {
  const t = useT()
  const update = useUpdatePage()
  const saved = !row.id.startsWith('new-')
  const { data: page } = usePage(saved ? row.id : '')
  const at = order.findIndex((r) => r.key === row.key)
  const [prev, next] = [at > 0 ? order[at - 1] : undefined, at >= 0 ? order[at + 1] : undefined]
  return createPortal(
    <SidePanel title={row.title || t.common.untitled} width={560} onClose={() => open(null)}>
      <div className="flex h-13 shrink-0 items-center gap-0.5 pl-4 pr-3">
        <IconButton icon={CaretUp} label={t.databases.prev} disabled={!prev} onClick={() => prev && open(prev.key)} />
        <IconButton icon={CaretDown} label={t.databases.next} disabled={!next} onClick={() => next && open(next.key)} />
        <span className="flex-1" />
        <IconButton icon={ArrowsOutSimple} label={t.databases.openPage} onClick={() => openPage(row.key)} />
        <Menu items={menu}><IconButton icon={DotsThree} weight="bold" label={t.common.more} /></Menu>
        <IconButton icon={X} label={t.common.close} shortcut="esc" onClick={() => open(null)} />
      </div>
      <div key={row.key} className="scroll-area min-h-0 flex-1 px-6 pb-16 max-md:px-5">
        <div className="flex items-start gap-1 pb-3">
          {(row.icon || row.has_content) && <div className="-ml-1.5 shrink-0"><IconPicker value={row.icon} size={18} onChange={(icon) => saved && update.mutate({ id: row.id, icon })} /></div>}
          <InlineEdit autoFocus={fresh && !row.title} value={row.title} placeholder={t.common.untitled} label={t.databases.name} onSave={(title) => void db.set(row.key, 'title', title)} className="py-0.5 text-[20px]! font-semibold leading-7 tracking-[-0.015em]" />
        </div>
        <PropertyList db={db} row={row.key} title={row.title} schema={schema} values={row.properties} />
        <div className="mt-4 border-t border-line pt-4">
          {page ? <Suspense fallback={<Skeleton className="h-3 w-1/2" />}><Editor key={page.id} page={page} /></Suspense> : <Skeleton className="h-3 w-1/2" />}
        </div>
      </div>
    </SidePanel>, host,
  )
}
