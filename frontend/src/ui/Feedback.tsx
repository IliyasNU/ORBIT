import type { Icon } from '@phosphor-icons/react'
import type { ReactNode } from 'react'
import { Toaster as Sonner, toast as sonner } from 'sonner'
import { t } from '@/i18n'
import { ApiError } from '@/api/client'
import { cx } from '@/lib/cx'

export function Toaster() {
  return (
    <Sonner
      position="bottom-center" gap={8} offset={24} mobileOffset={{ bottom: 76 }} duration={5000}
      style={{ '--width': '408px' } as React.CSSProperties}
      toastOptions={{
        unstyled: true,
        classNames: {
          toast: 'flex w-(--width) items-center gap-3 rounded-xl bg-ink px-4 py-2.5 text-base text-inverse shadow-pop font-sans',
          title: 'font-normal', description: 'text-sm opacity-65', content: 'min-w-0 flex-1',
          actionButton: 'shrink-0 rounded-md px-2 py-1 font-medium text-(--toast-action) hover:bg-white/10 dark:hover:bg-black/8',
        },
      }}
    />
  )
}

export const toast = {
  /** Something happened and can be taken back. */
  undo(title: string, undo: () => void, description?: string, id?: string) {
    return sonner(title, { id, description, action: { label: t().common.undo, onClick: undo }, duration: 7000 })
  },
  show(title: string, description?: string) {
    return sonner(title, { description })
  },
  action(title: string, label: string, onClick: () => void, description?: string) {
    return sonner(title, { description, action: { label, onClick }, duration: 8000 })
  },
  error(error: unknown) {
    return sonner(errorText(error), { duration: 6000, id: `error-${errorText(error)}` })
  },
  dismiss: sonner.dismiss,
}

export function errorText(error: unknown): string {
  const errors = t().errors as Record<string, string>
  const code = error instanceof ApiError ? error.code : 'unknown'
  if (code === 'unknown') console.error(error)
  return errors[code] ?? t().errors.unknown
}

/** Says what will live here and offers the one obvious next step. */
export function Empty({ icon: I, title, text, children, className }: { icon?: Icon; title: string; text?: ReactNode; children?: ReactNode; className?: string }) {
  return (
    <div className={cx('mx-auto flex max-w-90 flex-col items-center px-4 py-16 text-center', className)}>
      {I && <I size={26} className="mb-3 text-ink-4" />}
      <div className="font-medium">{title}</div>
      {text && <p className="mt-1 text-ink-2">{text}</p>}
      {children && <div className="mt-4 flex flex-wrap justify-center gap-2">{children}</div>}
    </div>
  )
}

export const Skeleton = ({ className }: { className?: string }) => <div className={cx('skeleton', className)} aria-hidden />

export function ListSkeleton({ rows = 6 }: { rows?: number }) {
  return (
    <div aria-busy="true">
      {Array.from({ length: rows }, (_, i) => (
        // biome-ignore lint: static placeholder rows
        <div key={i} className="flex h-9 items-center gap-3 px-2">
          <Skeleton className="size-4.5 rounded-full" />
          <Skeleton className="h-3" />
          <div className="skeleton h-3" style={{ width: `${62 - ((i * 17) % 34)}%` }} />
        </div>
      ))}
    </div>
  )
}
