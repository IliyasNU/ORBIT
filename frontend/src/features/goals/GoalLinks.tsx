import { Plus, X } from '@phosphor-icons/react'
import { type ReactNode, useMemo } from 'react'
import { Link } from 'react-router'
import { type GoalLink, useGoals, useHabits, useLinkGoal } from '@/api/rhythm'
import { useOpenTasks, useToggleTask } from '@/api/tasks'
import type { Goal } from '@/api/types'
import { useCourses, useProjects } from '@/app/session'
import { useT } from '@/i18n'
import { Combo, type ComboItem, IconButton, OrbitRing, TaskCheck } from '@/ui'
import { useOpenTask } from '../tasks/TaskRow'

type LinkType = GoalLink['type']

/** What moves a goal forward: every row leads to the thing itself and can be let go of. */
export function GoalLinks({ goal }: { goal: Goal }) {
  const t = useT()
  const g = t.goals
  const link = useLinkGoal()
  const toggle = useToggleTask()
  const { show } = useOpenTask()
  const links = goal.links ?? []
  const place: Record<LinkType, (id: string) => string> = { course: (id) => `/courses/${id}`, project: (id) => `/projects/${id}`, roadmap: (id) => `/roadmaps/${id}`, habit: (id) => `/goals?habit=${id}`, task: () => '' }
  const detail = (x: GoalLink) => (x.type === 'task' ? null : !x.detail_total ? g.detail.none : (x.type === 'habit' ? g.detail.habit : g.detail.tasks)(x.detail_done, x.detail_total))
  return (
    <section className="mt-4">
      <h3 className="mb-0.5 text-sm font-medium text-ink-2">{goal.metric === 'number' ? g.supports : g.drives}</h3>
      {!links.length && <p className="py-1 text-sm text-ink-3">{g.drivesEmpty}</p>}
      <ul>
        {links.map((x) => {
          const body: ReactNode = <span className="min-w-0 flex-1 truncate">{x.title}</span>
          return (
            <li key={x.id} data-task={x.type === 'task' ? x.id : undefined} data-hue={x.color ?? undefined} className="group/b relative -mx-2 flex min-h-8 items-center gap-2.5 rounded-md px-2 hover:bg-hover touch:min-h-11">
              {x.type === 'task' ? <TaskCheck size={16} done={x.detail_done > 0} label={x.title} onChange={(d) => toggle(x, d)} /> : <OrbitRing size={16} value={x.progress ?? null} />}
              {x.type === 'task'
                ? <button type="button" onClick={() => show(x.id)} className="flex min-w-0 flex-1 self-stretch items-center text-left hover:underline">{body}</button>
                : <Link to={place[x.type](x.id)} className="flex min-w-0 flex-1 self-stretch items-center hover:underline">{body}</Link>}
              <span className="shrink-0 text-sm text-ink-3 tabular-nums max-md:hidden">{detail(x)}</span>
              <IconButton icon={X} size="sm" label={g.unlink} onClick={() => link.mutate({ goal, link: x, on: false })} className="-mr-1 opacity-0 focus-visible:opacity-100 group-hover/b:opacity-100 touch:opacity-100 md:absolute! md:-right-6.5 md:mr-0" />
            </li>
          )
        })}
      </ul>
      <LinkPicker goal={goal} />
    </section>
  )
}

function LinkPicker({ goal }: { goal: Goal }) {
  const t = useT()
  const link = useLinkGoal()
  const courses = useCourses()
  const projects = useProjects()
  const { data: habits = [] } = useHabits()
  const { data: goals = [] } = useGoals()
  const { data: tasks = [] } = useOpenTasks()
  const mine = (goal.links ?? []).map((x) => `${x.type}:${x.id}`)
  const items = useMemo<ComboItem[]>(() => {
    // Everything belongs to one goal at a time, so the list says where a thing would move from.
    const owner = (id: string | null | undefined) => { const other = goals.find((x) => x.id === id && x.id !== goal.id); return other && <span className="block max-w-28 truncate text-xs">{t.goals.inOther(other.title)}</span> }
    const loose = tasks.filter((x) => !x.parent_id).sort((a, b) => Number(!!(a.course_id || a.project_id)) - Number(!!(b.course_id || b.project_id)))
    return [
      ...courses.filter((c) => !c.archived).map((c) => ({ id: `course:${c.id}`, label: c.title, hue: c.color, keywords: [c.code], group: t.nav.courses, hint: owner(c.goal_id) })),
      ...projects.filter((p) => p.status !== 'archived').map((p) => ({ id: `${p.kind}:${p.id}`, label: p.title, hue: p.color, group: p.kind === 'roadmap' ? t.nav.roadmaps : t.nav.projects, hint: owner(p.goal_id) })),
      ...habits.map((h) => ({ id: `habit:${h.id}`, label: h.title, hue: h.color, group: t.goals.habits, hint: owner(h.goal_id) })),
      ...loose.slice(0, 300).map((x) => ({ id: `task:${x.id}`, label: x.title, group: t.nav.tasks, hint: owner(x.goal_id) })),
    ]
  }, [courses, projects, habits, tasks, goals, goal.id, t])
  return (
    <Combo
      multiple items={items} value={mine} placeholder={t.goals.linkHint}
      onPick={(key) => {
        const [type, id] = key.split(':') as [LinkType, string]
        const item = items.find((x) => x.id === key)
        link.mutate({ goal, link: { type, id, title: item?.label, color: item?.hue }, on: !mine.includes(key) })
      }}
      trigger={<button type="button" className="-ml-px flex h-8 items-center gap-2.5 rounded-md pr-2 text-sm text-ink-3 hover:text-ink touch:h-11"><Plus size={16} />{t.goals.link}</button>}
    />
  )
}
