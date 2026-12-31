import { useMutation, useQuery } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { Navigate, useNavigate } from 'react-router'
import { data, http } from '@/api/client'
import { keys } from '@/api/keys'
import type { User } from '@/api/types'
import { Page, PageTitle, Section } from '@/app/Page'
import { queryClient, refresh } from '@/app/query'
import { useContextOf } from '@/app/session'
import { TaskList } from '@/features/tasks/TaskList'
import { useOpenTask } from '@/features/tasks/TaskRow'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { useFormat } from '@/lib/format'
import { Button, DatePicker, Field, ListSkeleton, Segmented, Switch } from '@/ui'

type Action = 'done' | 'keep' | 'drop'
type Decision = { action: Action; due: string | null }

/** After a longer absence: a handful of decisions with sensible answers already chosen, then a fresh, lighter plan. */
export default function WelcomeBack() {
  const t = useT()
  const f = useFormat()
  const b = t.back
  const nav = useNavigate()
  const contextOf = useContextOf()
  const { show } = useOpenTask()
  const { data: view, isPending } = useQuery({ queryKey: keys.back, queryFn: () => data(http.GET('/api/return')), staleTime: 0 })
  const [choices, setChoices] = useState<Record<string, Decision>>({})
  const [gentle, setGentle] = useState(true)
  useEffect(() => {
    if (view) setChoices((old) => Object.fromEntries(view.items!.map((i) => [i.task.id, old[i.task.id] ?? { action: i.suggestion, due: i.suggested_due }])))
  }, [view])

  const leave = async () => {
    queryClient.setQueryData<User>(keys.me, (me) => me && { ...me, away_since: null })
    await refresh('return', 'me', 'today', 'plan-status', 'tasks', 'courses', 'projects')
  }
  const resolve = useMutation({
    mutationFn: () => data(http.POST('/api/return/resolve', { body: { gentle, decisions: Object.entries(choices).map(([task_id, c]) => ({ task_id, action: c.action, due_date: c.action === 'keep' ? c.due : null })) } })),
    onSuccess: async (proposal) => { queryClient.setQueryData(keys.draft, proposal); await leave(); nav('/plan') },
  })
  const later = useMutation({ mutationFn: () => data(http.POST('/api/return/dismiss')), onSuccess: async () => { await leave(); nav('/') } })
  if (view && !view.active && !resolve.isPending && !resolve.isSuccess) return <Navigate to="/" replace />

  return (
    <Page name={b.title}>
      <PageTitle>{b.title}</PageTitle>
      {isPending || !view?.active ? <div className="mt-8"><ListSkeleton rows={5} /></div> : (
        <>
          <p className="mt-1 max-w-140 text-ink-2">{b.text(view.days ?? 0)}</p>
          {view.items!.length > 0 ? (
            <Section title={b.decide} count={view.items!.length}>
              {view.items!.map(({ task, why }) => {
                const choice = choices[task.id] ?? { action: 'keep' as Action, due: null }
                const set = (patch: Partial<Decision>) => setChoices({ ...choices, [task.id]: { ...choice, ...patch } })
                return (
                  <div key={task.id} data-task={task.id} data-hue={contextOf(task)?.hue} className="flex min-h-14 items-center gap-3 border-b border-line py-2 last:border-0 max-sm:flex-wrap">
                    <span className="size-2 shrink-0 self-start mt-1.75 rounded-full bg-(--hue,var(--ink-4))" />
                    <div className="min-w-0 flex-1 max-sm:basis-[80%]">
                      <button type="button" onClick={() => show(task.id)} className={cx('line-clamp-2 text-left transition-colors', choice.action !== 'keep' && 'text-ink-3')}>{task.title}</button>
                      <div className="text-sm text-ink-3">{[contextOf(task)?.short, f.day(task.due_date!), b.why[why]].filter(Boolean).join(' · ')}</div>
                    </div>
                    <div className="flex shrink-0 items-center gap-2 max-sm:pl-5">
                      {choice.action === 'keep' && <DatePicker align="end" value={choice.due} onChange={(due) => set({ due })}><Button size="sm" variant="ghost">{choice.due ? f.relativeDay(choice.due) : b.noDate}</Button></DatePicker>}
                      <Segmented<Action> size="sm" label={task.title} value={choice.action} onChange={(action) => set({ action })} options={(['done', 'keep', 'drop'] as Action[]).map((v) => ({ value: v, label: b.actions[v] }))} />
                    </div>
                  </div>
                )
              })}
            </Section>
          ) : <p className="mt-6">{b.nothing}</p>}
          <div className="mt-6"><Field inline label={b.gentle} hint={b.gentleText}><Switch checked={gentle} onChange={setGentle} label={b.gentle} /></Field></div>
          <div className="mt-5 flex flex-wrap items-center gap-2">
            <Button variant="primary" size="lg" busy={resolve.isPending} onClick={() => resolve.mutate()}>{b.build}</Button>
            <Button variant="ghost" size="lg" busy={later.isPending} onClick={() => later.mutate()}>{b.later}</Button>
            {!!view.missed_blocks && <span className="text-sm text-ink-3 sm:ml-2">{b.missed(view.missed_blocks)}</span>}
          </div>
          {view.upcoming!.length > 0 && <Section title={b.ahead} className="mt-10"><TaskList tasks={view.upcoming!} /></Section>}
        </>
      )}
    </Page>
  )
}
