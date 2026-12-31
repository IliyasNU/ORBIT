import type { Dictionary } from '..'
import { en as n } from '../plural'

export const plan: Pick<Dictionary, 'plan'> = {
  plan: {
    prepare: (title) => `Preparation: ${title}`, monthShows: 'Deadlines, exams and one-off events. Weekly classes and time for tasks are in the week and the day.',
    title: 'Plan', views: { week: 'Week', day: 'Day', month: 'Month', term: 'Term' }, prev: 'Back', next: 'Forward', build: 'Build a plan', rebuild: 'Rebuild', repair: 'Adjust plan', building: 'Fitting tasks in',
    unplannedTitle: 'Waiting for a slot', unplannedHint: 'Drag a task onto the schedule', unplannedEmpty: 'Everything coming up is already planned', newEvent: 'New event', newBlock: 'Block', overlaps: (what, more) => `Overlaps: ${what}${more > 0 ? ` and ${more} more` : ''}`, allDay: 'All day', focusLoad: (a, b) => `${a} of ${b}`,
    pinned: 'Pinned by hand', pin: 'Pin', unpin: 'Allow moving', removeBlock: 'Remove from plan', blockRemoved: 'Block removed', openTask: 'Open task', whyHere: 'Why here',
    proposal: {
      title: 'Proposal', text: 'This is only a draft. Move or remove any block.', apply: 'Accept', discard: 'Discard', applied: 'Plan accepted', auto: 'The plan was adjusted automatically', autoText: (added, moved, removed) => [added && `added: ${added}`, moved && `moved: ${moved}`, removed && `removed: ${removed}`].filter(Boolean).join(' · '), discarded: 'Proposal discarded', undone: 'Previous plan restored',
      changes: (a, m, r) => [a && `${a} new`, m && `${m} moved`, r && `${r} removed`].filter(Boolean).join(' · '), noChanges: 'The plan is fine, nothing to change', kept: (x) => `${x} unchanged`,
      span: (days) => `Plan for ${days}`, total: (d, x) => `${d} of work, ${n(x, 'task')}`, intensity: 'Pace', light: 'Lighter', normal: 'Usual', intense: 'Denser', skippedSome: (x) => `${n(x, 'block')} left out, the time is already taken`,
      unplaced: 'Does not fit', unplacedText: 'Honestly, there is not enough time for this. What you can do:', moveDue: 'Move the date', reduce: 'Shorten it', letGo: 'Let go', missing: (d) => `${d} short`, fitsWeekly: (a, b) => `${a} of ${b} protected time fit`, nothingWeekly: (b) => `no room for ${b} of protected time`, reduceWeekly: 'Change weekly amount', moveUndone: 'Draft updated',
    },
    reasons: {
      due: (d) => `Due ${d}`, deadline: (d) => (d <= 0 ? 'Due today' : `Due in ${n(d, 'day')}`), spread: (a, b) => `Preparation ${a} of ${b}: spacing it out helps memory`, weekly: (name) => `Protected time: ${name}`,
      backlog: 'No due date, uses free time', on_day: 'You chose this day', overdue: 'The date has passed, still worth doing', habit: 'Habit', peak: 'Your best time to concentrate', tight: 'Close to the due date', stretched: 'A slightly fuller day than usual',
      guess: 'Duration is a default guess', manual: 'Placed by hand', kept: 'Stayed where it was',
    },
    reasonsUnplaced: { no_time_before_due: 'not enough time before it is due', no_free_time: 'no free time found', blocked: 'waits for another task', overdue: 'the date has passed' },
    event: {
      edit: 'Edit event', create: 'Event', title: 'Title', where: 'Place', notes: 'Notes', busy: 'Takes time', busyHint: 'The plan works around it', repeat: 'Repeat', until: 'Until', starts: 'Starts', ends: 'Ends', kind: 'Type', course: 'Course',
      scopeTitle: 'Repeating event', scopeEdit: 'What should change?', scopeDelete: 'What should be deleted?', this: 'Only this one', following: 'This and following', all: 'All', deleted: 'Event deleted', deletedOne: 'Occurrence cancelled', external: 'From an external calendar', every: (days) => `Weekly: ${days}`,
      weekdays: 'Weekdays', never: 'Does not repeat', daily: 'Every day', weekly: 'Every week', biweekly: 'Every two weeks', monthly: 'Every month', moved: 'Moved', movedTo: (day, time) => `Moved to ${/^(Today|Tomorrow|Yesterday)$/.test(day) ? day.toLowerCase() : day}, ${time}`,
    },
    term: {
      title: 'Load by week', text: 'How much work to expect and how much time there is for it', capacity: 'fits', norm: 'norm', normText: 'Project norms are lighter: in dense weeks they give way to due dates.', demand: 'expected', deadlines: 'Due', busy: 'Busy week', week: (x) => `Week ${x}`, today: 'now', other: 'Other', breakName: 'Break',
      empty: 'The whole term will be visible here', emptyText: 'Add courses or import syllabi to see where busy weeks gather.', nothing: 'Nothing due', crunch: (x) => `${n(x, 'busy week')} ahead`, calm: 'No busy weeks in sight', table: 'Table', chart: 'Chart',
    },
  },
}
