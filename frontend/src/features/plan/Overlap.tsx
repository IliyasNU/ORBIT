import { Warning } from '@phosphor-icons/react'
import { useQuery } from '@tanstack/react-query'
import { data, http } from '@/api/client'
import { keys } from '@/api/keys'
import { useT } from '@/i18n'
import { isoMoment, useFormat } from '@/lib/format'

/** One quiet line when something else already stands at that time. It never stops anybody: people do skip classes. */
export function Overlap({ start, end, own, className }: { start: Date | null; end: Date | null; own?: string; className?: string }) {
  const t = useT()
  const f = useFormat()
  const [from, to] = start && end && end > start ? [isoMoment(start), isoMoment(end)] : ['', '']
  const { data: events = [] } = useQuery({ queryKey: keys.events(from, to), enabled: !!from, queryFn: () => data(http.GET('/api/events', { params: { query: { start: from, end: to } } })) })
  const others = events.filter((e) => e.busy && !e.all_day && e.id !== own)
  if (!from || !others.length) return null
  const [first] = others
  return (
    <span className={className}>
      <span className="inline-flex items-center gap-1.5 text-ink-2"><Warning size={14} className="shrink-0 text-sun-ink" />{t.plan.overlaps(`${first!.title}, ${f.range(first!.start_at, first!.end_at)}`, others.length - 1)}</span>
    </span>
  )
}
