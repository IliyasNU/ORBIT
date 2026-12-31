import { X } from '@phosphor-icons/react'
import { data, http } from '@/api/client'
import { useDecide, usePropose } from '@/api/planner'
import { useDropTask, useUpdateTask } from '@/api/tasks'
import type { Proposal } from '@/api/types'
import { refresh } from '@/app/query'
import { useContextOf } from '@/app/session'
import { SidePanel } from '@/app/SidePanel'
import { useT } from '@/i18n'
import { useFormat } from '@/lib/format'
import { Button, DatePicker, DurationField, IconButton, Popover, Segmented, toast } from '@/ui'
import { useOpenTask } from '../tasks/TaskRow'

type Pace = 'light' | 'normal' | 'intense'

/** The proposal in words: how much, what changes, what does not fit and what can be done about it. */
export function ProposalPanel({ proposal }: { proposal: Proposal }) {
  const t = useT()
  const f = useFormat()
  const p = t.plan.proposal
  const decide = useDecide()
  const propose = usePropose()
  const s = proposal.summary
  const nothing = !s.new && !s.moved && !(s.removed ?? []).length
  const again = (body: object = {}) => propose.mutate({ intensity: s.intensity, trigger: proposal.trigger, rebuild: s.intensity !== 'normal', ...body })
  const discard = () => decide.mutate({ id: proposal.id, accept: false })

  return (
    <SidePanel title={p.title} onClose={discard} width={360}>
      <div className="flex h-13 shrink-0 items-center justify-between pl-5 pr-3">
        <h2 className="text-section">{p.title}</h2>
        <IconButton icon={X} label={p.discard} onClick={discard} />
      </div>
      <div className="scroll-area min-h-0 flex-1 px-5 pb-6">
        <p className="text-ink-2">{p.text}</p>
        <dl className="mt-5">
          <dt className="sr-only">{p.title}</dt>
          <dd className="text-section">{p.span(f.span(proposal.start_date, proposal.end_date))}</dd>
          <dd className="mt-0.5 text-ink-2">{p.total(f.hours(s.focus_min ?? 0), s.tasks ?? 0)}</dd>
          <dd className="mt-0.5 text-ink-2">{nothing ? p.noChanges : p.changes(s.new ?? 0, s.moved ?? 0, (s.removed ?? []).length)}</dd>
          {!nothing && !!s.kept && <dd className="text-sm text-ink-3">{p.kept(s.kept)}</dd>}
        </dl>
        <div className="mt-5">
          <div className="mb-1.5 text-sm text-ink-3">{p.intensity}</div>
          <Segmented<Pace>
            label={p.intensity} value={(s.intensity ?? 'normal') as Pace} className="w-full *:flex-1" onChange={(intensity) => again({ intensity, rebuild: true })}
            options={[{ value: 'light', label: p.light }, { value: 'normal', label: p.normal }, { value: 'intense', label: p.intense }]}
          />
        </div>
        {proposal.unplaced.length > 0 && <Unplaced proposal={proposal} onChanged={() => again()} />}
      </div>
      <div className="flex shrink-0 gap-2 border-t border-line p-4 pb-safe">
        <Button variant="primary" size="lg" className="flex-1" busy={decide.isPending} disabled={propose.isPending} onClick={() => decide.mutate({ id: proposal.id, accept: true })}>{p.apply}</Button>
        <Button size="lg" onClick={discard}>{p.discard}</Button>
      </div>
    </SidePanel>
  )
}

function Unplaced({ proposal, onChanged }: { proposal: Proposal; onChanged: () => void }) {
  const t = useT()
  const f = useFormat()
  const p = t.plan.proposal
  const update = useUpdateTask()
  const drop = useDropTask()
  const contextOf = useContextOf()
  const { show } = useOpenTask()
  const change = (body: Parameters<typeof update.mutate>[0]) => update.mutate(body, { onSuccess: onChanged })
  const setWeekly = (id: string, weekly_min: number) =>
    void data(http.PATCH('/api/projects/{project_id}', { params: { path: { project_id: id } }, body: { weekly_min } as never })).then(() => { void refresh('projects', 'project'); onChanged() }, toast.error)
  return (
    <section className="mt-7">
      <h3 className="text-section">{p.unplaced}</h3>
      <p className="mb-2 mt-0.5 text-sm text-ink-2">{p.unplacedText}</p>
      {proposal.unplaced.map((u) => {
        const taskId = u.task_id
        return (
          <div key={taskId ?? u.project_id} data-task={taskId ?? undefined} data-hue={contextOf(u)?.hue} className="border-b border-line py-2.5 last:border-0">
            <button type="button" disabled={!taskId} onClick={() => taskId && show(taskId)} className="tap flex w-full min-w-0 items-center gap-2 text-left"><span className="size-1.5 shrink-0 rounded-full bg-(--hue,var(--ink-4))" /><span className="truncate">{u.title}</span></button>
            <div className="mt-0.5 pl-3.5 text-sm text-ink-3">{taskId ? p.missing(f.duration(u.minutes)) : u.planned ? p.fitsWeekly(f.duration(u.planned), f.duration(u.planned + u.minutes)) : p.nothingWeekly(f.duration(u.minutes))}{u.due && ` · ${f.dayShort(u.due)}`}</div>
            <div className="mt-1 flex flex-wrap pl-1.5">
              {taskId ? (
                <>
                  <DatePicker value={u.due?.slice(0, 10) ?? null} onChange={(d) => change({ id: taskId, due_date: d })}><Button size="sm" variant="ghost" className="px-2">{p.moveDue}</Button></DatePicker>
                  <Popover trigger={<Button size="sm" variant="ghost" className="px-2">{p.reduce}</Button>}>
                    <DurationField value={null} label={p.reduce} placeholder={t.tasks.estimateHint} onChange={(m) => m && change({ id: taskId, estimate_min: m })} className="w-36" />
                  </Popover>
                  <Button size="sm" variant="ghost" className="px-2" onClick={() => drop.mutate({ id: taskId }, { onSuccess: onChanged })}>{p.letGo}</Button>
                </>
              ) : u.project_id && (
                <Popover trigger={<Button size="sm" variant="ghost" className="px-2">{p.reduceWeekly}</Button>}>
                  <DurationField value={null} label={p.reduceWeekly} placeholder={t.tasks.estimateHint} onChange={(m) => m && setWeekly(u.project_id!, m)} className="w-36" />
                </Popover>
              )}
            </div>
          </div>
        )
      })}
    </section>
  )
}
