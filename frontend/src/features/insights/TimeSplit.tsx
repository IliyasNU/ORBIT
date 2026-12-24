import { useState } from 'react'
import { Link } from 'react-router'
import type { Schemas } from '@/api/client'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { useFormat } from '@/lib/format'
import { HUES } from '@/ui'

export type Slice = Schemas['TimeSlice']

/** Series are always listed in the order of the palette: neighbours stay distinguishable and nothing is repainted. */
export const inHueOrder = <T extends { color: string; title: string }>(rows: T[]) => [...rows].sort((a, b) => HUES.indexOf(a.color as never) - HUES.indexOf(b.color as never) || a.title.localeCompare(b.title))
export const sliceLink = (s: Slice) => (s.type === 'other' ? null : `/${{ course: 'courses', project: 'projects', roadmap: 'roadmaps' }[s.type]}/${s.id}`)

/** One whole and its parts: a thin bar that belongs to the list under it. */
export function TimeSplit({ slices }: { slices: Slice[] }) {
  const t = useT()
  const f = useFormat()
  const [lit, setLit] = useState<string | null>(null)
  const rows = inHueOrder(slices)
  const total = rows.reduce((s, x) => s + x.minutes, 0)
  return (
    <div onPointerLeave={() => setLit(null)}>
      <div className="flex h-2 gap-0.5 overflow-hidden rounded-full" aria-hidden>
        {rows.map((s) => <span key={s.id} data-hue={s.color} onPointerEnter={() => setLit(s.id)} className={cx('min-w-0.75 bg-hue transition-opacity', lit !== null && lit !== s.id && 'opacity-30')} style={{ flexGrow: s.minutes, flexBasis: 0 }} />)}
      </div>
      <ul className="mt-2.5">
        {rows.map((s) => {
          const to = sliceLink(s)
          const body = (
            <>
              <span className="size-2 shrink-0 rounded-xs bg-hue" />
              <span className="min-w-0 flex-1 truncate">{s.title || t.insights.time.other}</span>
              <span className="text-sm text-ink-3 tabular-nums">{f.percent((100 * s.minutes) / total)}</span>
              <span className="w-26 text-right text-sm text-ink-2 tabular-nums">{f.duration(s.minutes)}</span>
            </>
          )
          const style = cx('-mx-2 flex min-h-8 items-center gap-2.5 rounded-md px-2 transition-[opacity,background-color] touch:min-h-10', lit === s.id && 'bg-hover')
          return <li key={s.id} data-hue={s.color} onPointerEnter={() => setLit(s.id)}>{to ? <Link to={to} className={style}>{body}</Link> : <div className={style}>{body}</div>}</li>
        })}
      </ul>
    </div>
  )
}
