import { useMutation, useQuery } from '@tanstack/react-query'
import { queryClient, refresh } from '@/app/query'
import { t } from '@/i18n'
import { isoDay, startOfWeek, toDate } from '@/lib/format'
import { toast } from '@/ui/Feedback'
import { data, http, type Schemas } from './client'
import { keys } from './keys'
import type { Goal, Habit, User } from './types'

export type GoalPatch = Partial<Schemas['GoalPatch']>
export type GoalLink = Schemas['GoalLink']
export type HabitFields = Partial<Schemas['HabitPatch']>

export const useGoals = () => useQuery({ queryKey: keys.goals, queryFn: () => data(http.GET('/api/goals')) })
export const useHabits = () => useQuery({ queryKey: keys.habits, queryFn: () => data(http.GET('/api/habits')) })

/** Quick changes in a row must not flicker: only the answer to the last one refreshes the list. */
const last = (key: string) => queryClient.isMutating({ mutationKey: [key] }) <= 1
const byPosition = <T extends { position: number }>(rows: T[]) => [...rows].sort((a, b) => a.position - b.position)

// --- goals

export function goalProgress(g: Pick<Goal, 'metric' | 'start_value' | 'current_value' | 'target_value' | 'progress'>): number | null {
  if (g.metric !== 'number') return g.progress ?? null
  const span = (g.target_value ?? 0) - g.start_value
  return span ? Math.min(1, Math.max(0, (g.current_value - g.start_value) / span)) : null
}

function patchGoal(id: string, change: (g: Goal) => Goal | null) {
  void queryClient.cancelQueries({ queryKey: keys.goals })
  const before = queryClient.getQueryData<Goal[]>(keys.goals)
  queryClient.setQueryData<Goal[]>(keys.goals, (rows) => rows && byPosition(rows.map((g) => (g.id === id ? change(g) : g)).filter((g): g is Goal => g !== null)))
  return () => queryClient.setQueryData(keys.goals, before)
}

export const useCreateGoal = () =>
  useMutation({
    mutationFn: (body: Partial<Schemas['GoalIn']> & { title: string }) => data(http.POST('/api/goals', { body: body as never })),
    onSuccess: (goal) => { queryClient.setQueryData<Goal[]>(keys.goals, (rows) => [...(rows ?? []), goal]) },
  })

export const useUpdateGoal = () =>
  useMutation({
    mutationKey: ['goal'],
    mutationFn: ({ id, ...body }: GoalPatch & { id: string }) => data(http.PATCH('/api/goals/{goal_id}', { params: { path: { goal_id: id } }, body: body as never })),
    onMutate: ({ id, ...body }) => patchGoal(id, (g) => { const next = { ...g, ...body } as Goal; return { ...next, progress: goalProgress(next) } }),
    onError: (_e, _v, rollback) => rollback?.(),
    onSettled: () => (last('goal') ? refresh('goals') : undefined),
  })

const restoreGoal = (id: string) => void data(http.POST('/api/goals/{goal_id}/restore', { params: { path: { goal_id: id } } })).then(() => refresh('goals', 'habits'), toast.error)

export const useDeleteGoal = () =>
  useMutation({
    mutationFn: (goal: Goal) => data(http.DELETE('/api/goals/{goal_id}', { params: { path: { goal_id: goal.id } } })),
    onMutate: (goal) => patchGoal(goal.id, () => null),
    onError: (_e, _v, rollback) => rollback?.(),
    onSuccess: (_d, goal) => { toast.undo(t().common.deleted(goal.title), () => restoreGoal(goal.id)) },
  })

type LinkChange = { goal: Goal; link: Pick<GoalLink, 'type' | 'id'> & Partial<GoalLink>; on: boolean }

/** Links or unlinks at once; the measured progress arrives with the answer. */
export const useLinkGoal = () =>
  useMutation({
    mutationKey: ['goal'],
    mutationFn: ({ goal, link, on }: LinkChange) => {
      const request = { params: { path: { goal_id: goal.id } }, body: { type: link.type, id: link.id } }
      return data(on ? http.POST('/api/goals/{goal_id}/links', request) : http.POST('/api/goals/{goal_id}/unlink', request))
    },
    onMutate: ({ goal, link, on }) => patchGoal(goal.id, (g) => {
      const rest = (g.links ?? []).filter((x) => x.id !== link.id)
      return { ...g, links: on ? [...rest, { title: '', detail_done: 0, detail_total: 0, progress: null, ...link }] : rest }
    }),
    onError: (_e, _v, rollback) => rollback?.(),
    onSettled: () => (last('goal') ? refresh('goals', 'habits', 'projects', 'project', 'courses', 'course', 'tasks', 'task') : undefined),
  })

// --- habits

function patchHabit(id: string, change: (h: Habit) => Habit | null) {
  void queryClient.cancelQueries({ queryKey: keys.habits })
  const before = queryClient.getQueryData<Habit[]>(keys.habits)
  queryClient.setQueryData<Habit[]>(keys.habits, (rows) => rows && byPosition(rows.map((h) => (h.id === id ? change(h) : h)).filter((h): h is Habit => h !== null)))
  return () => queryClient.setQueryData(keys.habits, before)
}

const HABIT_VIEWS = ['habits', 'today', 'blocks', 'goals', 'plan-status', 'insights']

export const useCreateHabit = () =>
  useMutation({
    mutationFn: (body: HabitFields & { title: string }) => data(http.POST('/api/habits', { body: body as never })),
    onSuccess: (habit) => {
      queryClient.setQueryData<Habit[]>(keys.habits, (rows) => [...(rows ?? []), habit])
      return refresh(...HABIT_VIEWS)
    },
  })

export const useUpdateHabit = () =>
  useMutation({
    mutationKey: ['habit'],
    mutationFn: ({ id, ...body }: HabitFields & { id: string }) => data(http.PATCH('/api/habits/{habit_id}', { params: { path: { habit_id: id } }, body: body as never })),
    onMutate: ({ id, ...body }) => patchHabit(id, (h) => ({ ...h, ...body }) as Habit),
    onError: (_e, _v, rollback) => rollback?.(),
    onSettled: () => (last('habit') ? refresh(...HABIT_VIEWS) : undefined),
  })

export const useDeleteHabit = () =>
  useMutation({
    mutationFn: (habit: Habit) => data(http.DELETE('/api/habits/{habit_id}', { params: { path: { habit_id: habit.id } } })),
    onMutate: (habit) => patchHabit(habit.id, () => null),
    onError: (_e, _v, rollback) => rollback?.(),
    onSuccess: (_d, habit) => {
      toast.undo(t().common.deleted(habit.title), () => {
        void data(http.POST('/api/habits/{habit_id}/restore', { params: { path: { habit_id: habit.id } } })).then(() => refresh(...HABIT_VIEWS), toast.error)
      })
      return refresh(...HABIT_VIEWS.slice(1))
    },
  })

/** Marks a day at once, together with the picture of its week. */
export const useMarkHabit = () =>
  useMutation({
    mutationKey: ['habit'],
    mutationFn: ({ id, day, done }: { id: string; day: string; done: boolean }) => data(http.PUT('/api/habits/{habit_id}/log', { params: { path: { habit_id: id } }, body: { day, status: done ? 'done' : null } })),
    onMutate: ({ id, day, done }) => patchHabit(id, (h) => {
      const days = { ...h.days }
      const was = days[day] === 'done'
      if (done) days[day] = 'done'
      else delete days[day]
      const first = queryClient.getQueryData<User>(keys.me)?.preferences.week_start ?? 1
      const week = isoDay(startOfWeek(toDate(day), first))
      return { ...h, days, weeks: h.weeks?.map((w) => (w.week === week ? { ...w, done: w.done + Number(done) - Number(was) } : w)) }
    }),
    onError: (_e, _v, rollback) => rollback?.(),
    onSettled: () => (last('habit') ? refresh(...HABIT_VIEWS) : undefined),
  })
