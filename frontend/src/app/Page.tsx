import { SidebarSimple, Sparkle } from '@phosphor-icons/react'
import { type ReactNode, useEffect } from 'react'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { IconButton, useCompact } from '@/ui'
import { usePrefs } from './session'
import { showSidebar, useSidebar, useUi } from './ui-state'

/** Frame shared by every screen: a quiet sticky header and a content column that never jumps. */
export function Page({
  title, name, lead, actions, children, width = 'read', className, flush,
}: {
  title?: ReactNode; name: string; lead?: ReactNode; actions?: ReactNode; children: ReactNode
  width?: 'read' | 'wide' | 'full'; className?: string; flush?: boolean
}) {
  const t = useT()
  const compact = useCompact()
  const { shown, floating } = useSidebar()
  const set = useUi((s) => s.set)
  const assistant = usePrefs().assistant?.enabled !== false
  useEffect(() => { document.title = name ? `${name} · ORBIT` : 'ORBIT' }, [name])

  return (
    <div className="flex h-full min-w-0 flex-1 flex-col">
      <header className="flex h-13 shrink-0 items-center gap-2 px-4 md:px-5">
        {!compact && (floating || !shown) && (
          <IconButton icon={SidebarSimple} label={t.nav.expand} shortcut="[" onClick={() => showSidebar(true)} className="-ml-1.5" />
        )}
        <div className="flex min-w-0 flex-1 items-center gap-2">{title}</div>
        <div className="flex shrink-0 items-center gap-1">
          {actions}
          {compact && assistant && <IconButton icon={Sparkle} label={t.nav.assistant} onClick={() => set({ assistant: true })} className="-mr-1.5" />}
        </div>
      </header>
      <main id="content" tabIndex={-1} className={cx('page-in min-h-0 flex-1 outline-none', flush ? 'flex flex-col overflow-hidden' : 'scroll-area')}>
        {flush ? children : (
          <div className={cx('mx-auto w-full px-4 pb-24 pt-2 md:px-10 md:pt-4', width === 'read' && 'max-w-200', width === 'wide' && 'max-w-280', className)}>
            {lead}
            {children}
          </div>
        )}
      </main>
    </div>
  )
}

/** Titles that sit in the header bar of full-width screens. */
export const BarTitle = ({ children }: { children: ReactNode }) => <h1 className="truncate text-section">{children}</h1>
/** Titles that open a reading column. */
export const PageTitle = ({ children, className }: { children: ReactNode; className?: string }) => <h1 className={cx('text-title', className)}>{children}</h1>

export function Section({ title, action, children, className, count }: { title: ReactNode; action?: ReactNode; children: ReactNode; className?: string; count?: number }) {
  return (
    <section className={cx('mt-8', className)}>
      <div className="mb-1.5 flex min-h-8 items-center justify-between gap-3">
        <h2 className="text-section">
          {title}
          {count !== undefined && <span className="ml-1.5 font-normal text-ink-3 tabular-nums">{count}</span>}
        </h2>
        {action}
      </div>
      {children}
    </section>
  )
}
