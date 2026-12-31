import { type ComponentType, lazy, Suspense } from 'react'
import { createBrowserRouter, Navigate, Outlet, useLocation, useParams, useRouteError } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import { ApiError } from '@/api/client'
import type { User } from '@/api/types'
import Auth from '@/features/auth/Auth'
import Today from '@/features/today/Today'
import { useT } from '@/i18n'
import { useNews } from '@/lib/live'
import { Button, Empty, errorText, Logo } from '@/ui'
import { meQuery, useOpen, WithNames } from './session'
import { Shell } from './Shell'

type Loader = () => Promise<{ default: ComponentType }>
const screens: Loader[] = []
const page = (load: Loader) => {
  screens.push(load)
  const Lazy = lazy(load)
  return <Suspense fallback={<div className="flex-1" />}><Lazy /></Suspense>
}

/** Fetches the other screens one by one while nothing else happens, so that every one of them opens at once, also offline. */
export function preloadScreens() {
  const rest = [...screens]
  const next = () => { const load = rest.shift(); if (load) void load().catch(() => undefined).then(() => setTimeout(next, 120)) }
  setTimeout(next, 2500)
}

/** Waits for the session, then shows the app; everything inside can rely on loaded user data. */
function Gate() {
  const t = useT()
  const { pathname, search } = useLocation()
  const { data, error, refetch, isFetching } = useOpen()
  const live = useQuery({ ...meQuery, enabled: false }).data
  if (error instanceof ApiError && error.status === 401) return <Navigate to="/login" replace state={{ from: pathname + search }} />
  if (error) return <div className="grid h-dvh place-items-center"><Empty title={error instanceof ApiError && error.code === 'network' ? t.errors.offline : errorText(error)}><Button busy={isFetching} onClick={() => void refetch()}>{t.common.retry}</Button></Empty></div>
  if (!data) return <Splash />
  if (!(live ?? (data.user as User)).preferences.onboarded && pathname !== '/welcome') return <Navigate to="/welcome" replace />
  return <WithNames><News /><Outlet /></WithNames>
}
function News() { useNews(); return null }

const Splash = () => <div className="grid h-dvh place-items-center text-ink-4 [--logo-gap:var(--canvas)]"><Logo size={36} className="animate-[fade_400ms_300ms_backwards]" /></div>

function Problem() {
  const t = useT()
  const error = useRouteError()
  console.error(error)
  // A new version was deployed and an old chunk is gone: a reload is the right fix.
  const stale = error instanceof Error && /dynamically imported module|Importing a module|module script failed/.test(error.message)
  return (
    <div className="grid h-dvh flex-1 place-items-center">
      <Empty title={navigator.onLine ? t.errors.unknown : t.errors.offline}><Button variant="primary" onClick={() => location.assign(stale ? location.href : '/')}>{stale ? t.common.retry : t.nav.today}</Button></Empty>
    </div>
  )
}

function TaskLink() {
  return <Navigate to={`/tasks?task=${useParams().id}`} replace />
}

export const router = createBrowserRouter([
  { path: '/login', element: <Auth />, errorElement: <Problem /> },
  {
    element: <Gate />,
    errorElement: <Problem />,
    children: [
      { path: '/welcome', element: page(() => import('@/features/onboarding/Onboarding')) },
      {
        element: <Shell />,
        children: [
          {
            errorElement: <Problem />,
            children: [
              { index: true, element: <Today /> },
              { path: 'back', element: page(() => import('@/features/today/WelcomeBack')) },
              { path: 'plan', element: page(() => import('@/features/plan/Plan')) },
              { path: 'tasks', element: page(() => import('@/features/tasks/Tasks')) },
              { path: 'tasks/:id', element: <TaskLink /> },
              { path: 'courses', element: page(() => import('@/features/courses/Courses')) },
              { path: 'courses/:id', element: page(() => import('@/features/courses/Course')) },
              { path: 'projects', element: page(() => import('@/features/projects/Projects')) },
              { path: 'projects/:id', element: page(() => import('@/features/projects/Project')) },
              { path: 'roadmaps', element: page(() => import('@/features/projects/Roadmaps')) },
              { path: 'roadmaps/:id', element: page(() => import('@/features/projects/Project')) },
              { path: 'goals', element: page(() => import('@/features/goals/Goals')) },
              { path: 'insights', element: page(() => import('@/features/insights/Insights')) },
              { path: 'review', element: page(() => import('@/features/insights/Review')) },
              { path: 'wishlist', element: page(() => import('@/features/wishlist/Wishlist')) },
              { path: 'pages', element: page(() => import('@/features/pages/Pages')) },
              { path: 'p/:id', element: page(() => import('@/features/pages/PageView')) },
              { path: 'import', element: page(() => import('@/features/import/Import')) },
              { path: 'settings/:section?', element: page(() => import('@/features/settings/Settings')) },
              { path: '*', element: <Navigate to="/" replace /> },
            ],
          },
        ],
      },
    ],
  },
])
