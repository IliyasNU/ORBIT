import { X } from '@phosphor-icons/react'
import { AlertDialog as A, Dialog as D } from 'radix-ui'
import { type ReactNode, useSyncExternalStore } from 'react'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { Button, IconButton } from './Button'

const query = typeof matchMedia === 'undefined' ? null : matchMedia('(max-width: 819px)')
/** Phones and narrow windows get sheets instead of dialogs and side panels. */
export const useCompact = () =>
  useSyncExternalStore(
    (cb) => {
      query?.addEventListener('change', cb)
      return () => query?.removeEventListener('change', cb)
    },
    () => query?.matches ?? false,
    () => false,
  )

/** A dialog on desktop, a bottom sheet on phones. */
export function Dialog({
  open, onOpenChange, title, description, children, footer, size = 'md', hideTitle, className,
}: {
  open: boolean; onOpenChange: (o: boolean) => void; title: string; description?: ReactNode; children: ReactNode
  footer?: ReactNode; size?: 'sm' | 'md' | 'lg' | 'xl'; hideTitle?: boolean; className?: string
}) {
  const compact = useCompact()
  const t = useT()
  const width = { sm: 'sm:max-w-100', md: 'sm:max-w-130', lg: 'sm:max-w-180', xl: 'sm:max-w-260' }[size]
  return (
    <D.Root open={open} onOpenChange={onOpenChange}>
      <D.Portal>
        <D.Overlay className="overlay fixed inset-0 z-60 bg-black/25 dark:bg-black/55" />
        <D.Content
          aria-describedby={undefined}
          // Without a field that asks for the focus, the dialog itself takes it, not its close button.
          onOpenAutoFocus={(e) => { e.preventDefault(); (e.currentTarget as HTMLElement).focus({ preventScroll: true }) }}
          onKeyDown={(e) => {
            if (e.key !== 'Enter' || !(e.metaKey || e.ctrlKey)) return
            e.preventDefault()
            e.currentTarget.querySelector('form')?.requestSubmit()
          }}
          className={cx(
            'fixed z-70 flex flex-col bg-raised shadow-pop outline-none',
            compact
              ? 'sheet inset-x-0 bottom-0 max-h-[92dvh] rounded-t-2xl'
              : `dialog inset-x-0 top-[12vh] mx-auto max-h-[76vh] w-[calc(100%-48px)] rounded-xl ${width}`,
            className,
          )}
        >
          {compact && <div className="mx-auto mt-2 h-1 w-9 shrink-0 rounded-full bg-line-strong" />}
          <div className={cx('flex shrink-0 items-start gap-3 px-5 pt-4', hideTitle && 'sr-only')}>
            <div className="min-w-0 flex-1">
              <D.Title className="text-section">{title}</D.Title>
              {description && <p className="mt-0.5 text-sm text-ink-2">{description}</p>}
            </div>
            <D.Close asChild><IconButton icon={X} label={t.common.close} className="-mr-2 -mt-1" /></D.Close>
          </div>
          <div className="scroll-area min-h-0 flex-1 px-5 py-4">{children}</div>
          {footer && <div className="flex shrink-0 items-center justify-end gap-2 px-5 pb-5 max-sm:pb-safe">{footer}</div>}
        </D.Content>
      </D.Portal>
    </D.Root>
  )
}

/** Only for actions that cannot be undone. Everything else happens at once and offers an undo. */
export function Confirm({
  open, onOpenChange, title, text, action, onConfirm, danger = true,
}: {
  open: boolean; onOpenChange: (o: boolean) => void; title: string; text: ReactNode; action: string; onConfirm: () => void; danger?: boolean
}) {
  const t = useT()
  return (
    <A.Root open={open} onOpenChange={onOpenChange}>
      <A.Portal>
        <A.Overlay className="overlay fixed inset-0 z-80 bg-black/25 dark:bg-black/55" />
        <A.Content className="dialog fixed inset-x-4 top-[24vh] z-90 mx-auto max-w-100 rounded-xl bg-raised p-5 shadow-pop outline-none">
          <A.Title className="text-section">{title}</A.Title>
          <A.Description asChild><div className="mt-1.5 text-ink-2">{text}</div></A.Description>
          <div className="mt-5 flex justify-end gap-2">
            <A.Cancel asChild><Button variant="ghost">{t.common.cancel}</Button></A.Cancel>
            <A.Action asChild><Button variant={danger ? 'danger' : 'primary'} onClick={onConfirm}>{action}</Button></A.Action>
          </div>
        </A.Content>
      </A.Portal>
    </A.Root>
  )
}
