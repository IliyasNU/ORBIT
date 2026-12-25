import { Dialog as D, Popover as P } from 'radix-ui'
import type { ReactNode } from 'react'
import { cx } from '@/lib/cx'
import { useCompact } from './Dialog'

// The surface itself takes the focus; jumping to its first button would highlight something nobody asked for.
const calm = (e: Event) => { e.preventDefault(); (e.currentTarget as HTMLElement).focus({ preventScroll: true }) }

/** `sheet` names a tall popover, such as a calendar. On a phone it has no room above or below its trigger and comes from the bottom edge instead. */
export function Popover({
  trigger, anchor, children, open, onOpenChange, align = 'start', side = 'bottom', className, modal, sheet,
}: {
  trigger?: ReactNode; anchor?: ReactNode; children: ReactNode; open?: boolean; onOpenChange?: (o: boolean) => void
  align?: 'start' | 'center' | 'end'; side?: 'top' | 'bottom' | 'left' | 'right'; className?: string; modal?: boolean; sheet?: string
}) {
  const compact = useCompact()
  if (sheet && compact) {
    return (
      <D.Root open={open} onOpenChange={onOpenChange}>
        {trigger && <D.Trigger asChild>{trigger}</D.Trigger>}
        <D.Portal>
          {/* A tap beside the sheet closes it and must not reach the row that it was opened from. */}
          <D.Overlay onClick={(e) => e.stopPropagation()} className="overlay fixed inset-0 z-80 bg-black/25 dark:bg-black/55" />
          <D.Content aria-describedby={undefined} onClick={(e) => e.stopPropagation()} onOpenAutoFocus={calm} className="sheet fixed inset-x-0 bottom-0 z-80 flex max-h-[92dvh] flex-col rounded-t-2xl bg-raised shadow-pop outline-none">
            <D.Title className="sr-only">{sheet}</D.Title>
            <div className="mx-auto mt-2 h-1 w-9 shrink-0 rounded-full bg-line-strong" />
            <div className="scroll-area min-h-0 flex-1 px-4 pb-safe pt-3">{children}</div>
          </D.Content>
        </D.Portal>
      </D.Root>
    )
  }
  return (
    <P.Root open={open} onOpenChange={onOpenChange} modal={modal}>
      {trigger && <P.Trigger asChild>{trigger}</P.Trigger>}
      {anchor && <P.Anchor asChild>{anchor}</P.Anchor>}
      <P.Portal>
        <P.Content
          align={align} side={side} sideOffset={6} collisionPadding={10} onClick={(e) => e.stopPropagation()} onOpenAutoFocus={calm}
          className={cx('pop scroll-area z-80 max-h-(--radix-popover-content-available-height) rounded-xl bg-raised shadow-pop outline-none', className ?? 'p-3')}
        >
          {children}
        </P.Content>
      </P.Portal>
    </P.Root>
  )
}
export const PopoverClose = P.Close
