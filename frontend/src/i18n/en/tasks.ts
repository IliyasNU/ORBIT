import type { Dictionary } from '..'
import { en as n } from '../plural'

export const tasks: Pick<Dictionary, 'tasks'> = {
  tasks: {
    title: 'Tasks', add: 'New task', addHint: 'Submit physics lab Fri 6pm 2h', searchHint: 'Find a task', notes: 'Notes', subtasks: 'Subtasks', addSubtask: 'Add a subtask',
    due: 'Due', when: 'When', onDay: 'on that very day', byDay: 'earlier is fine', window: 'Part of the day', windows: { any: 'any', morning: 'morning', day: 'afternoon', evening: 'evening' },
    at: (time) => `at ${time}`, by: (time) => `by ${time}`, start: 'Not before', estimate: 'Takes', preparation: 'Preparation', estimateAuto: (d) => `usually ${d}`, spent: 'Spent', priority: 'Priority', kind: 'Type', course: 'Course', project: 'Project',
    goal: 'Goal', area: 'Area', tags: 'Tags', repeat: 'Repeat', reminder: 'Reminder', component: 'Grade component', score: 'Result', milestone: 'Stage', status: 'Status', dependsOn: 'After',
    materials: 'Materials', autoPlan: 'Plan automatically', autoPlanHint: 'ORBIT finds time for it in your schedule', where: 'Where', duration: 'Lasts', energy: 'Kind of work', deep: 'Needs concentration',
    light: 'Fits any time', anyEnergy: 'Decide by type', planned: 'Planned', notPlanned: 'Not in the plan yet', planIt: 'Add to plan', next: (when) => `Next block: ${when}`,
    done: 'Done', completed: (title) => `Done: ${title}`, released: (d) => `${d} freed up`, unblocked: (x) => `${n(x, 'task')} now available`,
    nextOccurrence: (d) => `Next time ${d}`, movedToTrash: 'Task moved to trash', movedMany: (x) => `${n(x, 'task')} moved to trash`,
    dropped: (title) => `Let go: ${title}`, skipOnce: 'Skip this time', drop: 'No longer needed', reopen: 'Reopen', delete: 'Delete', duplicate: 'Duplicate', focus: 'Start focus', moveTo: 'Move to', copyLink: 'Copy link',
    groups: { decide: 'Date has passed', today: 'Today', tomorrow: 'Tomorrow', week: 'This week', nextWeek: 'Next week', later: 'Later', none: 'No due date', steps: 'Undated project steps', done: 'Done' },
    groupBy: { label: 'Group by', due: 'Due date', context: 'Course and project', priority: 'Priority', none: 'No grouping' },
    filters: { all: 'All', study: 'Studies', projects: 'Projects', personal: 'Other', done: 'Done', waiting: 'Show waiting', waitingHint: 'Steps blocked by others' },
    noContext: 'No course or project', heldBack: (x) => `${n(x, 'more step')} waiting for others. Show`, waitingFor: (x) => `Waits for ${n(x, 'task')}`,
    empty: 'Tasks will live here', emptyText: 'Just write it down: ORBIT understands dates, times and durations.', emptyFilter: 'Nothing found', emptyDone: 'Finished tasks will appear here',
    selected: (x) => `${x} selected`, clearSelection: 'Clear selection', from: 'of', addMaterial: 'Add a link', logTime: 'Log time', timeLog: 'Time log', noEntries: 'Nothing logged yet',
    repeatOptions: { none: 'Does not repeat', daily: 'Every day', weekdays: 'Weekdays', weekly: 'Every week', biweekly: 'Every two weeks', monthly: 'Every month', custom: 'Custom rule' },
    remind: { none: 'None', atTime: 'At the time', hour: 'An hour before', day: 'A day before', twoDays: 'Two days before', custom: 'Pick a time' }, pickContext: 'Course or project', noOptions: 'Nothing found',
    estimateHint: '1h 30m', scoreOf: 'of', created: (d) => `Created ${d}`, understood: 'Understood', asEvent: 'Event', asTask: 'Task', capture: 'Capture', captured: (title) => `Added: ${title}`,
    notThis: 'These are just words', captureKeep: 'Add another', expand: 'Details',
  },
}
