import { keepPreviousData, useMutation, useQuery } from '@tanstack/react-query'
import { queryClient, refresh } from '@/app/query'
import { savePrefs } from '@/app/session'
import { data, http, type Schemas } from './client'
import { keys } from './keys'
import type { Habit, Insights, Review, Task, User } from './types'

export type Recommendation = Schemas['Recommendation']
type Change = Schemas['RecommendationAction']
export type Action = Partial<Omit<Change, 'type'>> & { type: Change['type'] | 'open'; link?: string }

// --- insights

export const useInsights = (weeks: number) =>
  useQuery({ queryKey: keys.insights(weeks), queryFn: () => data(http.GET('/api/insights', { params: { query: { weeks } } })), placeholderData: keepPreviousData, staleTime: 60_000 })

function dropRecommendation(match: (r: Recommendation) => boolean) {
  const before = queryClient.getQueriesData<Insights>({ queryKey: ['insights'] })
  for (const [key, value] of before) if (value) queryClient.setQueryData<Insights>(key, { ...value, recommendations: value.recommendations.filter((r) => !match(r)) })
  return () => { for (const [key, value] of before) queryClient.setQueryData(key, value) }
}

const AFFECTED = ['insights', 'courses', 'course', 'tasks', 'task', 'projects', 'project', 'habits', 'goals', 'today', 'plan-status', 'forecast', 'me']

/** What the workspace looked like before, so that applying a recommendation can be taken back exactly. */
async function inverse(action: Action): Promise<(() => Promise<unknown>) | null> {
  const me = queryClient.getQueryData<User>(keys.me)?.preferences
  switch (action.type) {
    case 'scale_estimates': {
      // Rounded estimates cannot be divided back, so every task remembers its own.
      const { course_id } = action
      const tasks = (await data(http.GET('/api/tasks', { params: { query: { status: 'open', course_id } } }))) as Task[]
      const rows = tasks.filter((x) => x.estimate_min !== null && x.spent_min === 0)
      return () => Promise.all(rows.map((x) => data(http.PATCH('/api/tasks/{task_id}', { params: { path: { task_id: x.id } }, body: { estimate_min: x.estimate_min } as never }))))
    }
    case 'set_target': {
      const old = queryClient.getQueryData<{ id: string; target_percent: number | null }[]>(keys.courses)?.find((c) => c.id === action.course_id)
      return old ? () => data(http.PATCH('/api/courses/{course_id}', { params: { path: { course_id: old.id } }, body: { target_percent: old.target_percent } as never })) : null
    }
    case 'set_peak': return me ? () => savePrefs({ planning: { peak: me.planning.peak } }) : null
    case 'set_capacity': return me ? () => savePrefs({ planning: { max_focus_min: me.planning.max_focus_min } }) : null
    case 'pause_project': return () => data(http.PATCH('/api/projects/{project_id}', { params: { path: { project_id: action.project_id! } }, body: { status: 'active' } as never }))
    case 'set_habit_target': {
      const old = ((await data(http.GET('/api/habits'))) as Habit[]).find((h) => h.id === action.habit_id)
      return old ? () => data(http.PATCH('/api/habits/{habit_id}', { params: { path: { habit_id: old.id } }, body: { per_week: old.per_week, weekdays: old.weekdays } as never })) : null
    }
    default: return null
  }
}

const mute = (body: { key: string } | { code: string }) => data(http.POST('/api/insights/mute', { body }))

/** What a recommendation is about: its kind and the course, project or habit it speaks of. */
function subject(r: Recommendation) {
  const { course_id, project_id, habit_id, link = '' } = r.action as Action
  return `${r.code.split('_')[0]}:${course_id ?? project_id ?? habit_id ?? link.split('/').pop()}`
}

export const useApplyRecommendation = () =>
  useMutation({
    mutationFn: async (r: Recommendation) => {
      const back = await inverse(r.action as Action)
      const { changed = 0 } = await data(http.POST('/api/insights/apply', { body: r.action as never }))
      // The past it was drawn from is still the same, so the same advice would come straight back. It rests until the numbers change.
      const { recommendations } = await data(http.GET('/api/insights', { params: { query: { weeks: 4 } } }))
      const again = recommendations.filter((x) => subject(x) === subject(r)).map((x) => x.key)
      for (const key of again) await mute({ key })
      return { changed, undo: back && (async () => { await back(); await unmute(...again) }) }
    },
    onSuccess: async (_out, r) => {
      dropRecommendation((x) => x.key === r.key)
      await refresh(...AFFECTED)
    },
  })

/** Hides one recommendation or a whole kind of them; `back` shows it again. */
export const useMuteRecommendation = () =>
  useMutation({
    mutationFn: ({ r, kind }: { r: Recommendation; kind: boolean }) => mute(kind ? { code: r.code } : { key: r.key }),
    onMutate: ({ r, kind }) => dropRecommendation((x) => (kind ? x.code === r.code : x.key === r.key)),
    onError: (_e, _v, rollback) => rollback?.(),
    onSettled: () => refresh('insights', 'me'),
  })

/** Shows hidden recommendations again; without arguments all of them. */
export async function unmute(...values: string[]) {
  const me = (await data(http.GET('/api/me'))) as User
  await savePrefs({ insights: { muted: values.length ? me.preferences.insights.muted.filter((x) => !values.includes(x)) : [] } })
  await refresh(...AFFECTED)
}

// --- weekly review

const reviewQuery = (week: string) => ({ queryKey: keys.review(week), queryFn: () => data(http.GET('/api/review', { params: { query: { week } } })) })
export const useReview = (week: string) => useQuery({ ...reviewQuery(week), placeholderData: keepPreviousData })
export const prefetchReview = (week: string) => void queryClient.prefetchQuery({ ...reviewQuery(week), staleTime: 60_000 })

type Block = { type: string; content?: { type: string; text?: string; href?: string; styles?: Record<string, unknown>; content?: { text?: string }[] }[]; children?: unknown[]; props?: { level?: number; checked?: boolean } }

/** The note as plain text, or null when the page has grown into something only the page editor can keep intact. */
export function noteText(blocks: Block[]): string | null {
  const lines: string[] = []
  for (const b of blocks) {
    if (b.children?.length || (b.content !== undefined && !Array.isArray(b.content))) return null
    let line = ''
    for (const x of b.content ?? []) {
      if (x.type !== 'text' || Object.keys(x.styles ?? {}).length) return null
      line += x.text ?? ''
    }
    if (b.type === 'bulletListItem') lines.push(`- ${line}`)
    else if (b.type === 'numberedListItem') lines.push(`1. ${line}`)
    else if (b.type === 'paragraph') lines.push(line)
    else return null
  }
  return lines.join('\n').trim()
}

export const useReviewNote = (pageId: string | null | undefined) =>
  useQuery({
    queryKey: ['review-note', pageId], enabled: !!pageId, retry: false, staleTime: Number.POSITIVE_INFINITY, refetchOnWindowFocus: false,
    queryFn: async () => {
      const page = await data(http.GET('/api/pages/{page_id}', { params: { path: { page_id: pageId! } } }))
      return { text: noteText(page.content as Block[]), plain: (page.content as Block[]).map((b) => (Array.isArray(b.content) ? b.content : []).map((x) => x.text ?? x.content?.map((y) => y.text ?? '').join('') ?? '').join('')).join('\n') }
    },
  })

/** Every line becomes its own paragraph. An emptied note takes its page to the trash. */
export async function saveReviewNote(week: string, text: string, pageId: string | null | undefined): Promise<string | null> {
  const patch = (page_id: string | null) => queryClient.setQueryData<Review>(keys.review(week), (old) => old && { ...old, page_id })
  if (!text.trim()) {
    if (pageId) { await data(http.DELETE('/api/pages/{page_id}', { params: { path: { page_id: pageId } } })); patch(null); void refresh('pages') }
    return null
  }
  const body = text.trim().replace(/\n(?!\n|[-*] |\d+\. )/g, '\n\n').replace(/\n{3,}/g, '\n\n')
  const { page_id = '' } = await data(http.POST('/api/review/note', { body: { week, text: body } }))
  patch(page_id)
  void refresh('pages')
  return page_id
}
