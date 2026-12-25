import { keepPreviousData, useMutation, useQuery } from '@tanstack/react-query'
import { queryClient, refresh } from '@/app/query'
import { t } from '@/i18n'
import { fmt } from '@/lib/format'
import { toast } from '@/ui/Feedback'
import { data, http, type Schemas } from './client'
import { keys, PLAN_VIEWS } from './keys'
import { takeBack } from './tasks'
import type { Block, EventIn, EventItem, Proposal, Today } from './types'

const refreshPlan = () => refresh(...PLAN_VIEWS)
const path = <K extends string>(key: K, id: string) => ({ params: { path: { [key]: id } as Record<K, string> } })

export const useTodayView = () => useQuery({ queryKey: keys.today, queryFn: () => data(http.GET('/api/today')), staleTime: 15_000, refetchInterval: 5 * 60_000 })
const eventsIn = (start: string, end: string) => ({ queryKey: keys.events(start, end), queryFn: () => data(http.GET('/api/events', { params: { query: { start, end } } })) })
const blocksIn = (start: string, end: string) => ({ queryKey: keys.blocks(start, end), queryFn: () => data(http.GET('/api/blocks', { params: { query: { start, end } } })) })
export const useEvents = (start: string, end: string) => useQuery({ ...eventsIn(start, end), placeholderData: keepPreviousData })
export const useBlocks = (start: string, end: string) => useQuery({ ...blocksIn(start, end), placeholderData: keepPreviousData })
export const prefetchWeek = (start: string, end: string) => { void queryClient.prefetchQuery(eventsIn(start, end)); void queryClient.prefetchQuery(blocksIn(start, end)) }
export const usePlanStatus = () => useQuery({ queryKey: keys.planStatus, queryFn: () => data(http.GET('/api/plan/status')) })
export const useDraft = () => useQuery({ queryKey: keys.draft, queryFn: async () => (await data(http.GET('/api/plan/draft'))) ?? null })
export const useForecast = () => useQuery({ queryKey: keys.forecast, queryFn: () => data(http.GET('/api/plan/forecast')), staleTime: 60_000 })

// --- proposals

export const usePropose = () =>
  useMutation({
    mutationFn: (body: Partial<Schemas['ProposeIn']>) => data(http.POST('/api/plan/propose', { body: body as never })),
    onSuccess: (p) => { queryClient.setQueryData(keys.draft, p) },
  })

export const useEditDraft = () =>
  useMutation({
    mutationFn: ({ id, key, ...body }: { id: string; key: string; start_at?: string; end_at?: string; remove?: boolean }) =>
      data(http.PATCH('/api/plan/proposals/{proposal_id}/blocks/{key}', { params: { path: { proposal_id: id, key } }, body: { remove: false, ...body } })),
    onMutate: ({ key, start_at, end_at, remove }) => {
      const before = queryClient.getQueryData<Proposal | null>(keys.draft)
      if (before) {
        const blocks = remove
          ? before.blocks.filter((b) => b.key !== key)
          : before.blocks.map((b) => (b.key === key ? { ...b, start_at: start_at ?? b.start_at, end_at: end_at ?? b.end_at, pinned: true } : b))
        queryClient.setQueryData(keys.draft, { ...before, blocks })
      }
      return () => queryClient.setQueryData(keys.draft, before)
    },
    onError: (_e, _v, rollback) => rollback?.(),
    onSuccess: (p) => { queryClient.setQueryData(keys.draft, p) },
  })

export const useDecide = () =>
  useMutation({
    mutationFn: ({ id, accept }: { id: string; accept: boolean }) =>
      data(accept ? http.POST('/api/plan/proposals/{proposal_id}/apply', path('proposal_id', id)) : http.POST('/api/plan/proposals/{proposal_id}/discard', path('proposal_id', id))),
    onSuccess: async (p, { accept }) => {
      const d = t().plan.proposal
      queryClient.setQueryData(keys.draft, null)
      if (accept) {
        await refreshPlan()
        toast.undo(d.applied, () => void undoProposal(p.id), p.summary.skipped ? d.skippedSome(p.summary.skipped) : undefined)
      }
    },
  })

export async function undoProposal(id: string) {
  try {
    await data(http.POST('/api/plan/proposals/{proposal_id}/undo', path('proposal_id', id)))
    await refreshPlan()
    toast.show(t().plan.proposal.undone)
  } catch (error) {
    toast.error(error)
  }
}

// --- blocks

function patchBlocks(change: (b: Block) => Block | null) {
  const snapshot = queryClient.getQueriesData<Block[] | Today>({ predicate: (q) => q.queryKey[0] === 'blocks' || q.queryKey[0] === 'today' || q.queryKey[0] === 'task-blocks' })
  const apply = (rows: Block[]) => rows.map(change).filter((b): b is Block => b !== null)
  for (const [key, value] of snapshot) {
    if (!value) continue
    queryClient.setQueryData(key, Array.isArray(value) ? apply(value) : { ...value, blocks: apply(value.blocks), unconfirmed: apply(value.unconfirmed) })
  }
  return () => { for (const [key, value] of snapshot) queryClient.setQueryData(key, value) }
}

export const useCreateBlock = () =>
  useMutation({
    mutationFn: (body: Schemas['BlockIn']) => data(http.POST('/api/blocks', { body })),
    onSuccess: refreshPlan,
  })

export const useMoveBlock = () =>
  useMutation({
    mutationFn: ({ id, ...body }: { id: string; start_at?: string; end_at?: string; pinned?: boolean }) => data(http.PATCH('/api/blocks/{block_id}', { ...path('block_id', id), body })),
    onMutate: ({ id, ...body }) => {
      let was: Block | undefined
      const rollback = patchBlocks((b) => { if (b.id !== id) return b; was ??= b; return { ...b, ...body, pinned: body.pinned ?? true } })
      return { rollback, was }
    },
    onError: (_e, _v, c) => c?.rollback(),
    onSuccess: (b, v, { was }) => {
      if (!was || (!v.start_at && !v.end_at)) return
      toast.undo(t().plan.event.movedTo(fmt().relativeDay(b.start_at), fmt().range(b.start_at, b.end_at)), () => {
        void data(http.PATCH('/api/blocks/{block_id}', { ...path('block_id', b.id), body: { start_at: was.start_at, end_at: was.end_at, pinned: was.pinned } })).then(refreshPlan, toast.error)
      }, undefined, 'moved')
    },
    onSettled: refreshPlan,
  })

export const useDeleteBlock = () =>
  useMutation({
    mutationFn: (b: Block) => data(http.DELETE('/api/blocks/{block_id}', path('block_id', b.id))),
    onMutate: (gone) => patchBlocks((b) => (b.id === gone.id ? null : b)),
    onError: (_e, _v, rollback) => rollback?.(),
    onSuccess: (_d, b) => {
      toast.undo(t().plan.blockRemoved, () => {
        void data(http.POST('/api/blocks', { body: { task_id: b.task_id, habit_id: b.habit_id, title: b.title, start_at: b.start_at, end_at: b.end_at } })).then(refreshPlan, toast.error)
      })
      return refreshPlan()
    },
  })

export const useFinishBlock = () =>
  useMutation({
    mutationFn: ({ id, minutes, complete_task = false }: { id: string; minutes?: number; complete_task?: boolean }) =>
      data(http.POST('/api/blocks/{block_id}/done', { ...path('block_id', id), body: { minutes: minutes ?? null, complete_task } })),
    onMutate: ({ id }) => patchBlocks((b) => (b.id === id ? { ...b, status: 'done' } : b)),
    onError: (_e, _v, rollback) => rollback?.(),
    onSuccess: (b) => {
      const back = () => { void data(http.POST('/api/blocks/{block_id}/reopen', { ...path('block_id', b.id), body: { undo: b.undo } })).then(refreshAll, toast.error) }
      toast.undo(b.minutes ? t().today.logged(fmt().duration(b.minutes)) : t().common.done, back, b.title)
      return refreshAll()
    },
  })

export const useSkipBlock = () =>
  useMutation({
    mutationFn: (id: string) => data(http.POST('/api/blocks/{block_id}/skip', path('block_id', id))),
    onMutate: (id) => patchBlocks((b) => (b.id === id ? { ...b, status: 'skipped' } : b)),
    onError: (_e, _v, rollback) => rollback?.(),
    onSuccess: (b) => {
      toast.undo(t().today.skipped, () => { void data(http.POST('/api/blocks/{block_id}/reopen', path('block_id', b.id))).then(refreshAll, toast.error) }, b.title)
      return refreshAll()
    },
  })

const refreshAll = () => refresh(...PLAN_VIEWS, 'habits', 'course', 'project', 'projects', 'task-time', 'insights')

// --- focus

export const useFocusActions = () => {
  const start = useMutation({
    mutationFn: (body: { task_id?: string; block_id?: string }) => data(http.POST('/api/focus/start', { body })),
    onSuccess: refreshAll,
  })
  const stop = useMutation({
    mutationFn: (body: { minutes?: number; complete_task?: boolean }) => data(http.POST('/api/focus/stop', { body: { minutes: body.minutes ?? null, complete_task: body.complete_task ?? false } })),
    onSuccess: ({ task_id, entry, undo }) => {
      const said = entry ? t().today.logged(fmt().duration(entry.minutes)) : t().common.done
      if (undo && task_id) toast.undo(said, () => { void takeBack({ undo, task: { id: task_id } }).then(refreshAll, toast.error) })
      else if (entry) toast.show(said)
      return refreshAll()
    },
  })
  return { start, stop }
}

// --- events

type Scope = 'this' | 'following' | 'all'

export const useSaveEvent = () =>
  useMutation({
    mutationFn: ({ id, scope = 'all', occurrence, ...body }: Partial<EventIn> & { id?: string; scope?: Scope; occurrence?: string }) =>
      id
        ? data(http.PATCH('/api/events/{event_id}', { params: { path: { event_id: id }, query: { scope, occurrence } }, body: body as never }))
        : data(http.POST('/api/events', { body: body as never })),
    onMutate: ({ id, occurrence, start_at, end_at }) => {
      if (!id || !start_at) return
      const snapshot = queryClient.getQueriesData<EventItem[]>({ queryKey: ['events'] })
      for (const [key, rows] of snapshot) {
        queryClient.setQueryData(key, rows?.map((e) => (e.id === id && (!occurrence || e.occurrence === occurrence) ? { ...e, start_at, end_at: end_at ?? e.end_at } : e)))
      }
      return () => { for (const [key, value] of snapshot) queryClient.setQueryData(key, value) }
    },
    onError: (_e, _v, rollback) => rollback?.(),
    onSettled: () => refresh('events', 'today', 'plan-status', 'course', 'forecast'),
  })

export const useDeleteEvent = () =>
  useMutation({
    mutationFn: ({ event, scope }: { event: EventItem; scope: Scope }) =>
      data(http.DELETE('/api/events/{event_id}', { params: { path: { event_id: event.id }, query: { scope, occurrence: event.occurrence } } })),
    onSuccess: (_d, { event, scope }) => {
      const one = event.recurring && scope === 'this'
      const again = () => refresh('events', 'today', 'plan-status', 'course', 'forecast')
      const undo = () => {
        void data(http.POST('/api/events/{event_id}/restore', { params: { path: { event_id: event.id }, query: { occurrence: one ? event.occurrence : undefined } } })).then(again, toast.error)
      }
      if (scope === 'following' && event.recurring) toast.show(t().plan.event.deleted)
      else toast.undo(one ? t().plan.event.deletedOne : t().plan.event.deleted, undo)
      return again()
    },
  })
