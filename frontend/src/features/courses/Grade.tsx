import { CaretRight, PencilSimple, Plus, X } from '@phosphor-icons/react'
import { useState } from 'react'
import { useSaveComponents, useUpdateCourse } from '@/api/study'
import { useUpdateTask } from '@/api/tasks'
import type { Course, Task } from '@/api/types'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { useFormat } from '@/lib/format'
import { Button, Dialog, IconButton, Input, Popover, Tooltip } from '@/ui'
import { Score } from '../tasks/TaskPanel'
import { useOpenTask } from '../tasks/TaskRow'

const number = (v: string) => { const n = Number(v.replace(',', '.')); return v.trim() && Number.isFinite(n) && n >= 0 ? n : null }

/** Where the grade stands: earned, still possible and out of reach on one line, with the target marked. */
export function Grade({ course: c, tasks }: { course: Course; tasks: Task[] }) {
  const t = useT()
  const f = useFormat()
  const g = t.courses.grade
  const update = useUpdateCourse(c.id)
  const [editing, setEditing] = useState(false)
  const [opened, setOpened] = useState<string | null>(null)
  const { grade } = c
  const total = grade.total_weight || 100
  const share = (v: number) => `${Math.min(100, Math.max(0, (100 * v) / total))}%`
  const lost = Math.max(0, total - grade.ceiling)
  const verdict = grade.target === null || !c.components.length ? null
    : grade.needed === null ? (grade.current !== null && grade.current >= grade.target ? g.reached : null)
    : grade.needed <= 0 ? g.reached : grade.needed > 100 ? g.impossible(f.percent((100 * grade.ceiling) / total)) : g.needed(f.percent(grade.needed))

  return (
    <section>
      <div className="mb-1.5 flex min-h-8 items-center justify-between">
        <h2 className="text-section">{g.title}</h2>
        <IconButton icon={PencilSimple} size="sm" label={g.edit} onClick={() => setEditing(true)} />
      </div>
      {!c.components.length ? (
        <button type="button" onClick={() => setEditing(true)} className="text-left text-ink-3 hover:text-ink">{g.noScheme}</button>
      ) : (
        <>
          <div className="flex items-baseline justify-between gap-3">
            <span className="text-title tabular-nums">{grade.current !== null ? f.percent(grade.current) : <span className="text-section font-normal text-ink-3">{g.none}</span>}</span>
            <Popover align="end" trigger={<button type="button" className="tap -mr-1.5 rounded-md px-1.5 py-0.5 text-sm text-ink-2 hover:bg-hover">{grade.target !== null ? `${g.target} ${f.percent(grade.target)}` : g.setTarget}</button>}>
              <TargetInput value={c.target_percent} onSave={(v) => update.mutate({ target_percent: v })} label={g.target} />
            </Popover>
          </div>
          <div className="relative mt-3 pb-1">
            <div className="flex h-1.5 gap-0.5 overflow-hidden rounded-full">
              {grade.secured > 0 && <Tooltip label={`${g.secured} ${f.number(grade.secured, 1)}`} side="top"><span className="h-full bg-hue" style={{ width: share(grade.secured) }} /></Tooltip>}
              <Tooltip label={`${g.ceiling} ${f.number(grade.ceiling, 1)}`} side="top"><span className="h-full flex-1 bg-hue-soft" /></Tooltip>
              {lost > 0.05 && <Tooltip label={`${g.lost} ${f.number(lost, 1)}`} side="top"><span className="h-full bg-line-strong" style={{ width: share(lost) }} /></Tooltip>}
            </div>
            {grade.target !== null && <span className="absolute -top-1 h-3.5 w-0.5 -translate-x-1/2 rounded-full bg-ink ring-2 ring-canvas" style={{ left: share((grade.target * total) / 100) }} />}
          </div>
          {verdict && <p className="mt-1.5 text-sm text-ink-2">{verdict}</p>}
          <div className="mt-3">
            {c.components.map((x) => {
              const works = tasks.filter((w) => w.component_id === x.id && w.status !== 'dropped')
              const open = opened === x.id
              return (
                <div key={x.id} className="border-t border-line text-sm first:border-0">
                  <button type="button" disabled={!works.length} aria-expanded={open} onClick={() => setOpened(open ? null : x.id)} className="group/c -mx-2 flex min-h-8 w-[calc(100%+16px)] items-center gap-3 rounded-md px-2 text-left enabled:hover:bg-hover touch:min-h-11">
                    <span className="flex min-w-0 flex-1 items-center gap-1.5" title={x.name}><span className="truncate">{x.name}</span>{works.length > 0 && <CaretRight size={10} weight="bold" className={cx('shrink-0 text-ink-4 transition-transform', open && 'rotate-90')} />}</span>
                    {x.total! > 0 && <span className="text-ink-3 tabular-nums">{g.graded(x.graded ?? 0, x.total ?? 0)}</span>}
                    <span className="w-10 text-right text-ink-3 tabular-nums">{f.percent(x.weight)}</span>
                    <span className={cx('w-10 text-right font-medium tabular-nums', x.percent === null && 'font-normal text-ink-4')}>{x.percent !== null ? f.percent(x.percent!) : '—'}</span>
                  </button>
                  {open && <ul className="pb-2">{works.map((w) => <Work key={w.id} task={w} />)}</ul>}
                </div>
              )
            })}
          </div>
        </>
      )}
      {editing && <SchemeDialog course={c} onClose={() => setEditing(false)} />}
    </section>
  )
}

/** One graded piece of work: its result can be typed right here, whether or not it is ticked off yet. */
function Work({ task }: { task: Task }) {
  const { show } = useOpenTask()
  const update = useUpdateTask()
  return (
    <li data-task={task.id} className="flex min-h-8 items-center gap-2 pl-3 text-ink-2">
      <button type="button" onClick={() => show(task.id)} className="min-w-0 flex-1 truncate text-left hover:text-ink" title={task.title}>{task.title}</button>
      <Score task={task} onSave={(p) => update.mutate({ id: task.id, ...p })} />
    </li>
  )
}

function TargetInput({ value, onSave, label }: { value: number | null; onSave: (v: number | null) => void; label: string }) {
  const [draft, setDraft] = useState(value === null ? '' : String(value))
  return <Input autoFocus suffix="%" inputMode="decimal" value={draft} aria-label={label} className="w-26" onChange={(e) => setDraft(e.target.value)} onBlur={() => { const n = number(draft); if (n !== value) onSave(n === null ? null : Math.min(100, n)) }} onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()} />
}

type Row = { id?: string; name: string; weight: string; drop: string; manual: string }

function SchemeDialog({ course, onClose }: { course: Course; onClose: () => void }) {
  const t = useT()
  const f = useFormat()
  const g = t.courses.grade
  const save = useSaveComponents(course.id)
  const [rows, setRows] = useState<Row[]>(() => course.components.length
    ? course.components.map((c) => ({ id: c.id, name: c.name, weight: String(c.weight), drop: c.drop_lowest ? String(c.drop_lowest) : '', manual: c.score_percent === null ? '' : String(c.score_percent) }))
    : [{ name: '', weight: '', drop: '', manual: '' }])
  const patch = (i: number, p: Partial<Row>) => setRows(rows.map((r, k) => (k === i ? { ...r, ...p } : r)))
  const sum = rows.reduce((s, r) => s + (number(r.weight) ?? 0), 0)
  const submit = () => save.mutate(
    rows.filter((r) => r.name.trim()).map((r) => ({ id: r.id ?? null, name: r.name.trim(), weight: number(r.weight) ?? 0, drop_lowest: Math.round(number(r.drop) ?? 0), score_percent: number(r.manual) })),
    { onSuccess: onClose },
  )
  return (
    <Dialog
      open size="lg" title={g.scheme} onOpenChange={(o) => !o && onClose()}
      footer={<><span className={cx('mr-auto text-sm', Math.abs(sum - 100) < 0.01 ? 'text-ink-3' : 'text-ink-2')}>{g.total(f.percent(sum))}{Math.abs(sum - 100) >= 0.01 && ` · ${g.notHundred}`}</span><Button variant="ghost" onClick={onClose}>{t.common.cancel}</Button><Button variant="primary" busy={save.isPending} onClick={submit}>{t.common.save}</Button></>}
    >
      <div className="grid grid-cols-[minmax(0,1fr)_72px_88px_88px_28px] items-end gap-2 max-sm:grid-cols-[minmax(0,1fr)_64px_28px]">
        {[g.component, g.weight, g.drop, g.manual].map((h, i) => <span key={h} className={cx('text-xs text-ink-3', i > 1 && 'max-sm:hidden')}>{h}</span>)}<span />
        {rows.map((r, i) => (
          // biome-ignore lint: rows may be new and have no id yet
          <div key={r.id ?? i} className="contents">
            <Input value={r.name} autoFocus={i === rows.length - 1 && !r.name} aria-label={g.component} onChange={(e) => patch(i, { name: e.target.value })} />
            <Input value={r.weight} inputMode="decimal" aria-label={g.weight} className="text-right tabular-nums" onChange={(e) => patch(i, { weight: e.target.value })} />
            <Input value={r.drop} inputMode="numeric" placeholder="0" aria-label={g.drop} className="text-right tabular-nums max-sm:hidden" onChange={(e) => patch(i, { drop: e.target.value })} />
            <Input value={r.manual} inputMode="decimal" placeholder="—" aria-label={g.manual} className="text-right tabular-nums max-sm:hidden" onChange={(e) => patch(i, { manual: e.target.value })} />
            <IconButton icon={X} size="sm" label={t.common.delete} className="mb-1" onClick={() => setRows(rows.filter((_, k) => k !== i))} />
          </div>
        ))}
      </div>
      <Button size="sm" variant="ghost" icon={Plus} className="mt-3" onClick={() => setRows([...rows, { name: '', weight: '', drop: '', manual: '' }])}>{g.add}</Button>
    </Dialog>
  )
}
