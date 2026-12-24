import type { ReactNode } from 'react'
import { cx } from '@/lib/cx'

/** Headings stand in the margin, the matter itself in the column. The layout follows the width that is really there, not the window. */
export function Part({ title, note, rows, children }: { title: string; note?: ReactNode; rows?: boolean; children: ReactNode }) {
  return (
    <section className="grid gap-x-8 gap-y-3 border-t border-line py-7 @2xl:grid-cols-[176px_minmax(0,1fr)]">
      {/* The heading shares a line with the first line of the column, be it a sentence or a list row. */}
      <div className={cx('flex flex-wrap items-baseline justify-between gap-x-4 @2xl:block', rows ? '@2xl:pt-1.75' : '@2xl:pt-1')}><h2 className="text-section">{title}</h2>{note && <div className="text-sm text-ink-3 @2xl:mt-0.5">{note}</div>}</div>
      <div className="min-w-0">{children}</div>
    </section>
  )
}

/** Room for the page that is about to appear, in its own geometry. */
export function PartsLoading({ parts }: { parts: { lines: number; block?: number }[] }) {
  return (
    <div aria-busy="true">
      {parts.map(({ lines, block }, i) => (
        <div key={i} className="grid gap-x-8 gap-y-3 border-t border-line py-7 @2xl:grid-cols-[176px_minmax(0,1fr)]">
          <div className="skeleton mt-2 h-4" style={{ width: 104 + ((i * 23) % 40) }} />
          <div className="space-y-4 pt-2">
            {Array.from({ length: lines }, (_, k) => <div key={k} className="skeleton h-3.5" style={{ width: `${76 - ((k * 19 + i * 7) % 38)}%` }} />)}
            {block && <div className="skeleton" style={{ height: block }} />}
          </div>
        </div>
      ))}
    </div>
  )
}
