import type { Project, Task } from '@/api/types'
import { useUpdateProject } from '@/api/projects'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { useFormat } from '@/lib/format'
import { Button } from '@/ui'
import { useRef } from 'react'

/** The ring of a finished project closes the way a finished task does: one lap of the satellite, then it fills. */
export function Closed({ size = 30, live }: { size?: number; live?: boolean }) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" aria-hidden className="shrink-0 overflow-visible">
      {live && <><circle cx="10" cy="10" r="8.1" strokeWidth="1.4" className="stroke-sun" /><g className="check-orbit"><circle cx="10" cy="1.9" r="2" className="fill-sun" /></g></>}
      <circle cx="10" cy="10" r="8.9" className={cx('fill-sun', live && 'check-fill')} />
      <path d="m6.3 10.3 2.5 2.4 4.9-5.2" stroke="#2b1c00" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" className={cx(live && 'check-mark')} />
    </svg>
  )
}

/** Says that the work is over: first as an offer, then as a quiet fact with what it took. */
export function Finish({ project: p, tasks }: { project: Project; tasks: Task[] }) {
  const t = useT()
  const f = useFormat()
  const update = useUpdateProject()
  const offered = useRef(false)
  const over = tasks.some((x) => x.status === 'done') && tasks.every((x) => x.status === 'done' || x.status === 'dropped')
  const done = p.status === 'done'
  if (p.status === 'active' && over) offered.current = true
  if (!done && !(over && p.status === 'active')) return null

  const finished = tasks.filter((x) => x.status === 'done')
  const last = finished.map((x) => x.completed_at ?? '').sort().at(-1)
  const days = last ? Math.max(1, Math.round((+new Date(last) - +new Date(p.created_at)) / 86_400_000)) : 0
  const spent = tasks.reduce((s, x) => s + x.spent_min, 0)
  const facts = [
    finished.length > 0 && t.projects.count[p.kind](finished.length), spent >= 30 && t.projects.done.spent(f.hours(spent)), days > 0 && (days >= 14 ? t.projects.done.took(Math.round(days / 7)) : t.projects.done.tookDays(days)), last && t.projects.done.on(f.day(last)),
  ].filter(Boolean)
  return (
    <div className="mt-2.5 flex items-center gap-3.5 max-sm:flex-wrap">
      {done && <Closed live={offered.current} />}
      <div className={cx('min-w-0', done ? 'flex-1' : 'flex flex-1 flex-wrap items-baseline gap-x-2')}>
        <div className="font-medium">{done ? t.projects.done.title[p.kind] : t.projects.done.ready[p.kind]}</div>
        <div className="text-sm text-ink-2">{done ? facts.join(' · ') : t.projects.done.readyText}</div>
      </div>
      <div className="flex gap-1.5">
        {done ? (
          <><Button size="sm" variant="ghost" onClick={() => update.mutate({ id: p.id, status: 'active' })}>{t.projects.resume}</Button><Button size="sm" onClick={() => update.mutate({ id: p.id, status: 'archived' })}>{t.projects.archive}</Button></>
        ) : <Button size="sm" variant="primary" onClick={() => update.mutate({ id: p.id, status: 'done' })}>{t.projects.finish}</Button>}
      </div>
    </div>
  )
}
