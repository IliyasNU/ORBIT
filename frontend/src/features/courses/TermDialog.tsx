import { Plus, X } from '@phosphor-icons/react'
import { addDays, addWeeks, differenceInCalendarDays } from 'date-fns'
import { useState } from 'react'
import { useSaveTerm } from '@/api/study'
import type { Term } from '@/api/types'
import { useT } from '@/i18n'
import { isoDay, startOfWeek, toDate, useFormat } from '@/lib/format'
import { Button, DatePicker, Dialog, Field, IconButton, Input } from '@/ui'

/** Current teaching week and their total number, or null outside of the term. */
export function termWeek(term: Pick<Term, 'start_date' | 'end_date'>, today: Date): [number, number] | null {
  const start = startOfWeek(toDate(term.start_date))
  const end = toDate(term.end_date)
  if (today < start || today > end) return null
  return [Math.floor(differenceInCalendarDays(today, start) / 7) + 1, Math.ceil((differenceInCalendarDays(end, start) + 1) / 7)]
}

export function TermDialog({ term, onClose }: { term: Term | null; onClose: () => void }) {
  const t = useT()
  const f = useFormat()
  const save = useSaveTerm()
  const [name, setName] = useState(term?.name ?? '')
  const [start, setStart] = useState(term?.start_date ?? isoDay(startOfWeek(new Date())))
  const [end, setEnd] = useState(term?.end_date ?? isoDay(addDays(addWeeks(startOfWeek(new Date()), 16), -3)))
  const [breaks, setBreaks] = useState(term?.breaks ?? [])
  const patch = (i: number, p: object) => setBreaks(breaks.map((b, k) => (k === i ? { ...b, ...p } : b)))
  const valid = name.trim() && end >= start && breaks.every((b) => b.end >= b.start)
  const submit = () => valid && save.mutate({ id: term?.id, name: name.trim(), start_date: start, end_date: end, breaks }, { onSuccess: onClose })
  return (
    <Dialog
      open size="sm" title={term ? t.courses.editTerm : t.courses.newTerm} onOpenChange={(o) => !o && onClose()}
      footer={<><Button variant="ghost" onClick={onClose}>{t.common.cancel}</Button><Button variant="primary" disabled={!valid} busy={save.isPending} onClick={submit}>{t.common.save}</Button></>}
    >
      <div className="flex flex-col gap-4">
        <Field label={t.courses.termName}><Input autoFocus value={name} onChange={(e) => setName(e.target.value)} aria-label={t.courses.termName} /></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label={t.courses.termStart}><DatePicker clearable={false} value={start} onChange={(d) => d && setStart(d)}><Button className="justify-start font-normal">{f.day(start)}</Button></DatePicker></Field>
          <Field label={t.courses.termEnd}><DatePicker clearable={false} value={end} onChange={(d) => d && setEnd(d)}><Button className="justify-start font-normal">{f.day(end)}</Button></DatePicker></Field>
        </div>
        <Field label={t.courses.breaks}>
          {breaks.map((b, i) => (
            // biome-ignore lint: breaks have no identity of their own
            <div key={i} className="flex items-center gap-1.5">
              <Input value={b.name ?? ''} placeholder={t.courses.breakName} aria-label={t.courses.termName} onChange={(e) => patch(i, { name: e.target.value })} />
              <DatePicker clearable={false} value={b.start} onChange={(d) => d && patch(i, { start: d, end: b.end < d ? d : b.end })}><Button size="sm" variant="ghost">{f.dayShort(b.start)}</Button></DatePicker>–
              <DatePicker clearable={false} value={b.end} onChange={(d) => d && patch(i, { end: d })}><Button size="sm" variant="ghost">{f.dayShort(b.end)}</Button></DatePicker>
              <IconButton icon={X} size="sm" label={t.common.delete} onClick={() => setBreaks(breaks.filter((_, k) => k !== i))} />
            </div>
          ))}
          <Button size="sm" variant="ghost" icon={Plus} className="self-start" onClick={() => { const mid = isoDay(addWeeks(toDate(start), 8)); setBreaks([...breaks, { name: '', start: mid, end: isoDay(addDays(toDate(mid), 4)) }]) }}>{t.courses.addBreak}</Button>
        </Field>
      </div>
    </Dialog>
  )
}
