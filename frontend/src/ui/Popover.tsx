import { Popover as P } from 'radix-ui'
import type { ReactNode } from 'react'
import { cx } from '@/lib/cx'

export function Popover({
  trigger, anchor, children, open, onOpenChange, align = 'start', side = 'bottom', className, modal,
}: {
  trigger?: ReactNode; anchor?: ReactNode; children: ReactNode; open?: boolean; onOpenChange?: (o: boolean) => void
  align?: 'start' | 'center' | 'end'; side?: 'top' | 'bottom' | 'left' | 'right'; className?: string; modal?: boolean
}) {
  return (
    <P.Root open={open} onOpenChange={onOpenChange} modal={modal}>
      {trigger && <P.Trigger asChild>{trigger}</P.Trigger>}
      {anchor && <P.Anchor asChild>{anchor}</P.Anchor>}
      <P.Portal>
        <P.Content
          align={align} side={side} sideOffset={6} collisionPadding={10} onClick={(e) => e.stopPropagation()}
          // The surface itself takes the focus; jumping to its first button would highlight something nobody asked for.
          onOpenAutoFocus={(e) => { e.preventDefault(); (e.currentTarget as HTMLElement).focus({ preventScroll: true }) }}
          className={cx('pop z-80 rounded-xl bg-raised shadow-pop outline-none', className ?? 'p-3')}
        >
          {children}
        </P.Content>
      </P.Portal>
    </P.Root>
  )
}
export const PopoverClose = P.Close
