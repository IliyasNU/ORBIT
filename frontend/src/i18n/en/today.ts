import type { Dictionary } from '..'
import { en as n } from '../plural'

export const today: Pick<Dictionary, 'today' | 'back'> = {
  today: {
    title: 'Today', now: 'Now', next: 'Next', schedule: 'Schedule', toDo: 'To do today', due: 'Due', habits: 'Habits', done: 'Done', nothingLeft: 'That is all for today. The rest of the day is yours.',
    freeDay: 'A free day', freeDayText: 'No classes and no planned work.', free: (d) => `${d} free`, focus: (d) => `${d} of focus`,
    classes: (x) => n(x, 'class', 'classes'), events: (x) => n(x, 'event'), blocks: (x) => n(x, 'block'),
    decide: (x) => `${n(x, 'due date')} ${x === 1 ? 'has' : 'have'} passed`, decideText: 'Decide with one tap: done, move or let go.',
    unconfirmed: 'Did it happen?', yes: 'Yes', no: 'Not this time', partly: 'Different time', until: (time) => `until ${time}`, inMinutes: (d) => `in ${d}`,
    startFocus: 'Start', stopFocus: 'Stop', stopAndFinish: 'Stop and mark done', running: (d) => `${d} so far`, focusing: 'In focus', pause: 'Pause', andMore: (x) => `and ${x} more`, openPlan: 'Open plan', buildPlan: 'Build a plan', noPlan: 'No plan yet',
    noPlanText: 'ORBIT fits your tasks into free time. You will see a proposal and decide what to accept.',
    repair: 'The plan has drifted a little', repairText: (missed, conflicts, uncovered) =>
      [missed && `${n(missed, 'block')} did not happen`, conflicts && `${n(conflicts, 'conflict')}`, uncovered && `${n(uncovered, 'task')} without time`].filter(Boolean).join(' · '),
    repairAction: 'Adjust', notNow: 'Not now', autoRepaired: 'Plan adjusted', wakeToSleep: 'The day from waking to sleep', reviewDue: 'The week is ending', reviewText: 'Two minutes to look back and ahead.',
    reviewAction: 'Open review', timezone: (tz) => `You seem to be in another time zone: ${tz}`, timezoneAction: 'Switch', habitWeek: (a, b) => `${a} of ${b} this week`,
    greeting: { morning: 'Good morning', day: 'Good afternoon', evening: 'Good evening', night: 'Good night' }, addToday: 'Add for today', moveTomorrow: 'Tomorrow', letGo: 'Let go', reschedule: 'Move', markDone: 'Done',
    pinned: 'Pinned', skip: 'Skip', skipped: 'Returned to the plan', logged: (d) => `${d} logged`, howLong: 'How long did it take', earlier: 'Earlier today',
  },
  back: {
    title: 'Welcome back', text: (d) => `It has been ${n(d, 'day')}. Nothing needs to be rebuilt by hand: here is what needs a decision, with suggestions ready.`,
    decide: 'Due dates that passed while you were away', nothing: 'No due dates have passed. Only the plan needs a refresh.', ahead: 'The next two weeks', actions: { done: 'Done', keep: 'Still needed', drop: 'Let go' },
    why: {
      event_passed: 'The event has already taken place', recurring: 'Repeats, moves to the next date', old_reading: 'Reading for a topic that has passed', reading_recent: 'The topic is still fresh', coursework_closed: 'Submission is most likely closed', coursework_recent: 'May still be accepted',
      still_relevant: 'Stays in the plan without a new date', long_ago: 'Untouched for a long time',
    },
    gentle: 'Easy start', gentleText: 'The first three days will be lighter than usual', build: 'Refresh the plan', missed: (x) => `${n(x, 'block')} from the old plan simply become history`, later: 'Later',
    newDate: 'New date', noDate: 'no date',
  },
}
