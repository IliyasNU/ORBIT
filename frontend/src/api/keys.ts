/** Query keys. The first element is the resource, so whole groups can be refreshed at once. */
export const keys = {
  open: ['open'] as const,
  me: ['me'] as const,
  areas: ['areas'] as const,
  terms: ['terms'] as const,
  courses: ['courses'] as const,
  course: (id: string) => ['course', id] as const,
  projects: ['projects'] as const,
  project: (id: string) => ['project', id] as const,
  tasks: (status: 'open' | 'done' = 'open') => ['tasks', status] as const,
  task: (id: string) => ['task', id] as const,
  taskBlocks: (id: string) => ['task-blocks', id] as const,
  taskTime: (id: string) => ['task-time', id] as const,
  materials: (scope: Record<string, string>) => ['materials', scope] as const,
  events: (start: string, end: string) => ['events', start, end] as const,
  blocks: (start: string, end: string) => ['blocks', start, end] as const,
  today: ['today'] as const,
  focus: ['focus'] as const,
  draft: ['draft'] as const,
  planStatus: ['plan-status'] as const,
  forecast: ['forecast'] as const,
  habits: ['habits'] as const,
  goals: ['goals'] as const,
  insights: (weeks: number) => ['insights', weeks] as const,
  review: (week: string) => ['review', week] as const,
  wishlist: ['wishlist'] as const,
  back: ['return'] as const,
  reminders: (scope: string) => ['reminders', scope] as const,
  tags: ['tags'] as const,
}

/** Everything that shows tasks or depends on them. */
export const TASK_VIEWS = [
  'tasks', 'task', 'course', 'courses', 'project', 'projects', 'today', 'focus', 'blocks', 'events', 'plan-status', 'forecast', 'goals', 'insights', 'review', 'task-blocks', 'task-time',
]
export const PLAN_VIEWS = ['blocks', 'today', 'focus', 'plan-status', 'tasks', 'task', 'task-blocks', 'events', 'draft']
