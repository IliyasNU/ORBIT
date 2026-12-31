import { useQuery } from '@tanstack/react-query'
import { createContext, type ReactNode, useContext, useMemo } from 'react'
import { data, http } from '@/api/client'
import { keys } from '@/api/keys'
import type { Area, Course, OpenOut, Preferences, Project, Term, User } from '@/api/types'
import { useLocaleStore } from '@/i18n'
import { network } from '@/lib/network'
import { toast } from '@/ui/Feedback'
import { queryClient, refresh } from './query'
import { applyTheme } from './theme'

const show = ({ locale, theme }: Pick<Preferences, 'locale' | 'theme'>) => { useLocaleStore.getState().set(locale); applyTheme(theme) }

/** Loads everything the interface needs at start and spreads it into the individual caches. */
export async function openApp(): Promise<OpenOut> {
  const out = await data(http.POST('/api/open'))
  queryClient.setQueryData(keys.me, out.user)
  queryClient.setQueryData(keys.areas, out.areas)
  queryClient.setQueryData(keys.terms, out.terms)
  queryClient.setQueryData(keys.courses, out.courses)
  queryClient.setQueryData(keys.projects, out.projects)
  queryClient.setQueryData(['unread'], out.unread)
  show(out.user.preferences)
  return out
}

/** Ends the session on the server and takes everything of the account off this device. */
export const signOut = () =>
  data(http.POST('/api/auth/logout')).then(() => { network.forget(); queryClient.clear(); location.assign('/login') }, toast.error)

/** The account was changed on another device: its settings, the language and the look are taken over here. */
export async function followMe() {
  try { show((await queryClient.fetchQuery({ ...meQuery, staleTime: 0, retry: false })).preferences) } catch { /* offline, or signed out: the client has already said so */ }
}

export const useOpen = () => useQuery({ queryKey: keys.open, queryFn: openApp, staleTime: Number.POSITIVE_INFINITY, retry: false, refetchOnWindowFocus: false })

// Everyone who reads this key has to bring the same function: the cache may fetch with any of them.
export const meQuery = { queryKey: keys.me, queryFn: () => data(http.GET('/api/me')) as Promise<User>, staleTime: 5 * 60_000 }
export const useMe = (): User => useQuery(meQuery).data as User

const fallback = { locale: 'ru', theme: 'system', week_start: 1, modules: {}, assistant: {} } as Preferences
export const usePrefs = (): Preferences =>
  useQuery(meQuery).data?.preferences ?? fallback

type DeepPartial<T> = T extends object ? { [K in keyof T]?: DeepPartial<T[K]> } : T

function merge<T>(base: T, patch: DeepPartial<T>): T {
  if (Array.isArray(patch) || patch === null || typeof patch !== 'object') return patch as T
  const out = { ...base } as Record<string, unknown>
  for (const [k, v] of Object.entries(patch)) {
    const old = out[k]
    out[k] = v && typeof v === 'object' && !Array.isArray(v) && old && typeof old === 'object' ? merge(old, v) : v
  }
  return out as T
}

/** Applies a preference at once and saves it in the background. */
export async function savePrefs(patch: DeepPartial<Preferences>) {
  const before = queryClient.getQueryData<User>(keys.me)
  if (before) queryClient.setQueryData<User>(keys.me, { ...before, preferences: merge(before.preferences, patch) })
  if (patch.locale) useLocaleStore.getState().set(patch.locale)
  if (patch.theme) applyTheme(patch.theme)
  try {
    const saved = await data(http.PATCH('/api/me/preferences', { body: patch as Record<string, never> }))
    const now = queryClient.getQueryData<User>(keys.me)
    if (now) queryClient.setQueryData<User>(keys.me, { ...now, preferences: saved as Preferences })
    if (patch.planning || patch.week_start || patch.timezone) refresh('today', 'plan-status', 'forecast')
  } catch (error) {
    if (before) queryClient.setQueryData(keys.me, before)
    throw error
  }
}

export const useAreas = (): Area[] => useQuery({ queryKey: keys.areas, queryFn: () => data(http.GET('/api/areas')) }).data ?? []
export const useTerms = (): Term[] => useQuery({ queryKey: keys.terms, queryFn: () => data(http.GET('/api/terms')) }).data ?? []
export const useCourses = (): Course[] => useQuery({ queryKey: keys.courses, queryFn: () => data(http.GET('/api/courses')) }).data ?? []
export const useProjects = (): Project[] => useQuery({ queryKey: keys.projects, queryFn: () => data(http.GET('/api/projects')) }).data ?? []

/** `title` in full, `name` as the student calls it, `short` for the narrowest places. */
export type Context = { id: string; type: 'course' | 'project' | 'roadmap'; title: string; name: string; short: string; hue: string; link: string }

type Owned = { course_id?: string | null; project_id?: string | null }
const Names = createContext<(x: Owned) => Context | undefined>(() => undefined)

/**
 * One place knows what every course and project is called. It changes with a name, a colour or an address, not each time
 * a task is ticked and the courses are counted again; otherwise hundreds of rows would be drawn anew for nothing.
 */
export function WithNames({ children }: { children: ReactNode }) {
  const courses = useCourses()
  const projects = useProjects()
  const known = useMemo(() => JSON.stringify([
    ...courses.map((c): Context => ({ id: c.id, type: 'course', title: c.title, name: c.short_name || c.title, short: c.short_name || c.code || c.title, hue: c.color, link: `/courses/${c.id}` })),
    ...projects.map((p): Context => ({ id: p.id, type: p.kind, title: p.title, name: p.title, short: p.title, hue: p.color, link: `/${p.kind === 'roadmap' ? 'roadmaps' : 'projects'}/${p.id}` })),
  ]), [courses, projects])
  const look = useMemo(() => {
    const map = new Map((JSON.parse(known) as Context[]).map((c) => [c.id, c]))
    return (x: Owned) => map.get(x.course_id ?? '') ?? map.get(x.project_id ?? '')
  }, [known])
  return <Names.Provider value={look}>{children}</Names.Provider>
}

/** Looks up what a task, block or event belongs to: its title, colour and page. */
export const useContextOf = () => useContext(Names)
