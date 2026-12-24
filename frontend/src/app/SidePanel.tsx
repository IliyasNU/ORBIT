import { Dialog as D } from 'radix-ui'
import { type ReactNode, useEffect, useRef } from 'react'
import { useMediaQuery } from '@/lib/media'
import { useCompact } from '@/ui'

/** The right-hand slot. Sits beside the content on wide screens, floats over it on medium ones, a sheet on phones. */
export function SidePanel({ title, onClose, children, width = 420 }: { title: string; onClose: () => void; children: ReactNode; width?: number }) {
  const compact = useCompact()
  const wide = useMediaQuery('(min-width: 1240px)')
  const ref = useRef<HTMLElement>(null)

  useEffect(() => {
    if (compact) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape' || e.defaultPrevented) return
      if (document.querySelector('[role=dialog][data-state=open]:not([data-panel]),[role=menu][data-state=open],[role=listbox]')) return
      onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose, compact])

  if (compact) {
    return (
      <D.Root open onOpenChange={(o) => !o && onClose()}>
        <D.Portal>
          <D.Overlay className="overlay fixed inset-0 z-50 bg-black/30" />
          <D.Content
            aria-describedby={undefined} onOpenAutoFocus={(e) => { e.preventDefault(); (e.currentTarget as HTMLElement).focus({ preventScroll: true }) }}
            className="sheet fixed inset-x-0 bottom-0 top-8 z-50 flex flex-col overflow-hidden rounded-t-2xl bg-raised shadow-pop outline-none"
          >
            <D.Title className="sr-only">{title}</D.Title>
            <div className="mx-auto mt-2 h-1 w-9 shrink-0 rounded-full bg-line-strong" />
            {children}
          </D.Content>
        </D.Portal>
      </D.Root>
    )
  }
  return (
    <aside
      ref={ref} aria-label={title} style={{ width }}
      className={wide ? 'panel-in flex shrink-0 flex-col border-l border-line bg-canvas' : 'panel-in absolute inset-y-0 right-0 z-30 flex flex-col bg-raised shadow-pop'}
    >
      {children}
    </aside>
  )
}
