import type { Dictionary } from '..'
import { en as n } from '../plural'

export const projects: Pick<Dictionary, 'projects'> = {
  projects: {
    title: 'Projects', roadmaps: 'Roadmaps', newProject: 'New project', newRoadmap: 'New roadmap', projectHint: 'Project name', roadmapHint: 'Roadmap name', weeklyHint: 'h per week',
    empty: 'Projects will live here', emptyText: 'A term paper, an app, a move: anything made of several tasks that lead to one result.',
    emptyRoadmaps: 'Roadmaps will live here', emptyRoadmapsText: 'The way to a big goal, step by step: a bootcamp programme, exam preparation, a new language.', import: 'Import', byHand: 'Build by hand',
    progress: (a, b) => `${a} of ${b}`, next: (s) => `Next: ${s}`, nothing: 'No tasks yet', nothingSteps: 'No steps yet', allDone: 'Everything is done',
    weekly: (d) => `${d} a week`, until: (d) => `by ${d}`, hoursLeft: (h) => `${h} left`, spentOf: (a, b) => `${a} of ${b} of work done`, reorderHint: 'Reorder by dragging or with Alt ↑ ↓',
    groups: { active: 'Active', paused: 'Paused', done: 'Finished', archived: 'Archive' },
    status: { label: 'Status', active: 'Active', paused: 'Paused', done: 'Finished', archived: 'Archived' },
    pause: 'Pause', resume: 'Make active', finish: 'Finish', archive: 'Archive', delete: { project: 'Delete project', roadmap: 'Delete roadmap' },
    summaryHint: 'What this is about', details: 'About', facts: 'Details',
    protect: 'Protected time', protectShort: 'Weekly time', protectText: 'The plan keeps this many hours a week for the project. Only work that would otherwise miss its date comes first.', protectNone: 'No protected time', protectPace: (left, weeks) => `${left} left, about ${n(weeks, 'week')}.`,
    goal: 'Goal', noGoal: 'No goal', noGoals: 'No goals yet', openGoals: 'Open goals', notes: 'Notes', createNotes: 'Create a notes page', openNotes: 'Open notes', detachNotes: 'Detach notes',
    materials: 'Materials', materialsCount: (x) => n(x, 'material'), addMaterial: 'Title or link', noMaterials: 'Links, books and files to keep at hand', upload: 'Upload a file', materialRemoved: (s) => `“${s}” removed from materials`,
    views: { label: 'View', board: 'Board', list: 'List', map: 'Map', timeline: 'Timeline', table: 'Table' },
    filter: { label: 'Filter', text: 'Find in this project', hideDone: 'Hide done', milestones: 'Stages', reset: 'Reset filter', nothing: 'Nothing found', nothingText: 'No task matches this filter.' },
    addTask: { project: 'New task', roadmap: 'New step' }, to: 'in stage', count: { project: (x) => n(x, 'task'), roadmap: (x) => n(x, 'step') },
    milestone: 'Stage', noMilestone: 'No stage', addMilestone: 'New stage', milestoneHint: 'Stage name', milestoneDue: 'Stage due date', milestoneRemoved: (s) => `Stage “${s}” deleted`, milestoneTasksStay: 'Its tasks stayed in the project', deleteMilestone: 'Delete stage', moveUp: 'Move up', moveDown: 'Move down', fold: 'Collapse', unfold: 'Expand',
    changed: (x) => `${n(x, 'task')} changed`,
    done: {
      ready: { project: 'All tasks are done', roadmap: 'Every step is complete' }, readyText: 'Finish it or add something else.', title: { project: 'Project finished', roadmap: 'Roadmap complete' },
      spent: (d) => `${d} of work`, took: (x) => n(x, 'week'), tookDays: (x) => n(x, 'day'), on: (d) => `finished ${d}`,
    },
    columns: {
      edit: 'Edit columns', title: 'Board columns', text: 'Every column means something for the tasks inside: a card dropped there takes its status.', add: 'Column', name: 'Column name', means: 'What the column means', delete: 'Delete column', removed: (s) => `Column “${s}” deleted`,
      removedText: 'Its cards moved to a neighbour', last: 'At least one starting and one finishing column is needed', left: 'Move left', right: 'Move right', column: 'Column', empty: 'Empty', more: (x) => `${x} more`,
    },
    board: { empty: 'The board is ready', emptyText: 'Write down the first task and move it across the columns.', keys: 'Alt and arrows move the card' },
    map: {
      empty: 'The map will appear here', emptyText: 'Add the first step. The next ones can be pulled right out of it.', first: 'First step', label: 'Map of steps', fit: 'Show everything', here: 'Go to the current step', zoomIn: 'Zoom in', zoomOut: 'Zoom out', nextStep: 'Next step',
      after: (s) => `After “${s}”`, connect: 'Connect to a step', connectHint: (s) => `Pick the step that opens after “${s}”`, disconnect: 'Remove link', disconnected: 'Link removed', handle: 'Drag to another step, or click to add the next one',
      states: { later: 'in a later stage', done: 'done', doing: 'in progress', ready: 'available now', waiting: 'waits for other steps', dropped: 'dropped' }, open: (x) => `Available now: ${x}`,
    },
    timeline: {
      weeks: 'Weeks', months: 'Months', undated: 'No date', undatedHint: 'Drag onto the axis to set a due date', undatedEmpty: 'Every task has a date', today: 'Today', empty: 'Nothing to place in time yet', emptyText: 'Give tasks or stages a due date and they will settle on the axis.',
      dueSet: (d) => `Due ${d}`, planned: (d) => `Planned: ${d}`, keys: 'Arrows move the date by a day, with Shift by a week', show: 'Show undated',
    },
    table: {
      title: 'Title', status: 'Status', milestone: 'Stage', due: 'Due', priority: 'Priority', estimate: 'Estimate', spent: 'Spent', course: 'Course', goal: 'Goal', start: 'Not before', columns: 'Columns', selectAll: 'Select all', select: 'Select', selected: (x) => `${x} selected`, clear: 'Clear selection',
      empty: 'No tasks yet', total: 'Total', usual: 'No estimate of its own. The usual time for such tasks is taken', sum: 'Sum of the rows',
      sumUsual: (x) => `Sum of the rows. ${n(x, 'task')} without an estimate of its own counts with the usual time. Enter yours to make the total exact`, sort: (s) => `Sort by ${s}`,
    },
  },
}
