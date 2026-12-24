import type { Dictionary } from '..'
import { en as n } from '../plural'

const b = (x: string) => `\u2063${x}\u2063`
const times = (r: number) => (r >= 1.9 && r <= 2.1 ? 'twice' : `${r.toLocaleString('en-GB', { maximumFractionDigits: 1 })}\u00a0times`)
const less = (r: number) => `${Math.round((1 - r) * 100)}%`
const and = (names: string[]) => names.map((x) => b(`“${x}”`)).join(', ').replace(/, ([^,]*)$/, ' and $1')

export const insights: Pick<Dictionary, 'insights' | 'review'> = {
  insights: {
    title: 'Insights', period: 'Period', weeks: (x) => n(x, 'week'), now: 'now',
    asTable: 'Show as tables', asCharts: 'Show as charts', short: (x) => `${x} wk`, empty: 'Answers will appear here', emptyText: 'Where time goes, whether the plan holds and what is coming. Start a focus session or confirm a block, and the first week will speak for itself.', emptyAction: 'Go to Today', review: 'Weekly review',
    recs: {
      title: 'Worth noticing', hide: 'Hide', hideOne: 'Only this suggestion', hideKind: 'All suggestions of this kind', hidden: 'Suggestion hidden', hiddenKind: 'Suggestions of this kind will not appear', undone: 'Back as it was',
      crunch_week: (week, demand, capacity, group, deadlines) => ({ title: `The week of ${week} looks busy`, text: `About ${demand} of work, ${capacity} free.${group ? ` Most of it is “${group}”.` : ''} ${deadlines ? 'Starting now leaves more room.' : 'Some of it can be done earlier.'}`, action: 'Open the term', done: '' }),
      estimates_off: (title, ratio, count, tasks) => ({
        title: ratio > 1 ? `Work for “${title}” takes longer than it seems` : `“${title}” goes faster than it seems`,
        text: `The last ${n(count, 'piece', 'pieces')} of work took ${ratio > 1 ? `${times(ratio)} the estimate` : `${less(ratio)} less than estimated`}. ${n(tasks, 'open task')} can be corrected right away.`,
        action: 'Correct estimates', done: `Estimates updated: ${n(tasks, 'task')}`,
      }),
      target_unreachable: (title, target, ceiling, next) => ({ title: `The target for “${title}” no longer adds up`, text: `The target is ${target}, and the best possible result is now ${ceiling}. An honest target helps to spread effort better.`, action: `Set ${next}`, done: `New target: ${next}` }),
      target_tight: (title, needed, current, target) => ({ title: `“${title}” has little room left`, text: `Currently ${current}. Reaching ${target} takes an average of ${needed} on the remaining work.`, action: 'Open course', done: '' }),
      peak_differs: (real, configured) => ({ title: `Work goes best ${real}`, text: `More than half of the time falls there, while the plan puts demanding work ${configured}.`, action: 'Use it in the plan', done: `Demanding work now goes ${real}` }),
      plan_too_big: (share, current, suggested) => ({ title: 'Plans tend to be larger than the day', text: `About ${share} of what is planned happens. A smaller plan will be more accurate: ${suggested} of focus a day instead of ${current}.`, action: `Plan ${suggested} a day`, done: `Up to ${suggested} of focus a day` }),
      project_idle: (title, days) => ({ title: `“${title}” has been still for a while`, text: `The last movement was ${n(days, 'day')} ago. Paused, it takes no room in the plan and simply waits.`, action: 'Pause the project', done: 'Project paused' }),
      habit_target: (title, real, target, suggested) => ({ title: `“${title}” may like a calmer rhythm`, text: `Over the last month it was ${n(real, 'time')} a week, with a target of ${target}. A smaller target is easier to keep and can always be raised.`, action: `Make it ${suggested} a week`, done: `New rhythm: ${n(suggested, 'time')} a week` }),
    },
    parts: { morning: 'in the morning', afternoon: 'in the afternoon', evening: 'in the evening', any: 'at any time', night: 'at night' }, partNames: { night: 'night', morning: 'morning', afternoon: 'afternoon', evening: 'evening' },
    time: {
      question: 'Where did my time go?', answer: (total, daily, top, value) => `${b(total)} of work, ${daily} a day on average. ${b(`“${top}”`)} took the most: ${value}.`, only: (total, top) => `${b(total)} of work, all of it on ${b(`“${top}”`)}.`, total: (total, daily) => `${b(total)} of work, ${daily} a day on average.`,
      what: 'What', spent: 'Time', share: 'Share', other: 'Other', little: 'Not much tracked time yet. Start a focus session or confirm a planned block, and the picture will appear.',
    },
    plan: {
      question: 'Does the plan match reality?', answer: (share, kept, planned) => `${b(share)} of the plan happened: ${kept} of ${planned}.`, away: 'a break, not counted', most: 'The plan and life nearly agree.', planned: 'planned', kept: 'happened', all: 'all work', finished: 'tasks finished', week: 'Week',
      little: 'Comparing the plan with life takes at least one day with a plan behind you.',
    },
    focus: {
      question: 'When do I actually concentrate?', answer: (part, share) => `Mostly ${b(part)}: ${b(share)} of the work happens then.`, even: 'Work is spread evenly over the day, without a clear peak.', best: (day, hours) => `The strongest hour: ${day}, ${hours}.`, day: 'Day', nothing: 'nothing',
      chart: 'Work by weekday and hour', size: 'The larger the dot, the more work in that hour', all: 'total', little: 'Too early to tell: it takes at least a few hours of tracked work.',
    },
    accuracy: {
      question: 'Are my estimates realistic?', close: 'Estimates are close: work takes about as long as expected.', off: (name, ratio) => (ratio > 1 ? `${b(name)} takes ${b(`${times(ratio)} as long`)} as expected.` : `${b(name)} takes ${b(`${less(ratio)} less time`)} than expected.`),
      offCourse: (name, ratio) => (ratio > 1 ? `Work for “${name}” takes ${b(`${times(ratio)} as long`)} as expected.` : `Work for “${name}” takes ${b(`${less(ratio)} less time`)} than expected.`),
      offBoth: (slow, more, fast, fewer) => `Work for “${slow}” takes ${b(`${times(more)} as long`)} as expected, and work for “${fast}” takes ${b(`${less(fewer)} less`)}.`, rest: 'The rest is close to the estimates.',
      longer: (r) => `${times(r)} as long`, shorter: (r) => `${less(r)} faster`, exact: 'as estimated', axis: (x) => (x === 2 ? ['half', 'double'] : [`${x}× faster`, `${x}× longer`]), exactly: 'exact', count: (x) => `from ${n(x, 'task')}`, what: 'Work', real: 'In reality', based: 'Based on', courses: 'By course', kinds: 'By kind of work',
      little: 'It takes at least four finished tasks with an estimate and tracked time in one course or of one kind.',
    },
    ahead: {
      question: 'What is coming?', calm: 'No busy weeks in sight: there is more free time than work everywhere.', crunch: (week, demand, capacity) => `The week of ${b(week)} will be busy: ${demand} of work with ${capacity} free.`, crunches: (x, first) => `${b(n(x, 'busy week'))} ahead, the nearest is ${first}.`,
      now: (demand, capacity) => `It is busy ${b('right now')}: ${demand} of work with ${capacity} free until the week ends.`, nowThen: 'It gets calmer after that.', demand: 'work', capacity: 'free', deadlines: 'due', busy: 'busy week', open: 'Open the term', little: 'No tasks with dates yet, so the road ahead is clear.',
    },
    courses: {
      question: 'How are my courses doing?', all: 'Every graded course can still reach its target.', attention: (names, others) => `${and(names)} ${names.length > 1 ? 'ask' : 'asks'} for attention.${others ? ' The rest are on their way.' : ''}`, current: 'now', target: 'target', needed: 'needed from now',
      secured: 'secured', possible: 'still possible', lost: 'out of reach', need: (p) => `needs ${p}`, enough: 'target secured', beyond: (p) => `at most ${p}`, noTarget: 'no target', noGrades: (names) => `Not graded yet: ${names}.`, course: 'course', graded: 'graded', ceiling: 'maximum',
      little: 'Once the first grades arrive, you will see how much is needed to reach each target.',
    },
  },
  review: {
    name: 'Weekly review', title: (span) => `Week of ${span}`, thisWeek: 'This week', prev: 'Previous week', next: 'Next week',
    summary: (tasks, time) => [tasks > 0 && `${n(tasks, 'task')} done`, time && `${time} of work`].filter(Boolean).join(' · '), soFar: 'The week is still going', quiet: 'A quiet week. Those are needed too.',
    done: 'Done', nothingDone: 'No tasks were finished this week.', other: 'Other', more: (x) => `${x} more`, habits: 'Habits',
    time: 'Where the time went', noTime: 'No tracked time.', total: 'total',
    carried: 'Carried over', carriedText: 'These dates have passed. One tap decides.', nothingCarried: 'Nothing: every date that has passed is settled.', moved: (d) => `New date: ${d}`, dropped: 'Let go', move: 'Move', letGo: 'Let go', markDone: 'Done',
    ahead: 'Ahead', aheadFacts: (deadlines, events) => [deadlines > 0 ? `${deadlines} due` : 'nothing due', events > 0 && n(events, 'class or event', 'classes and events')].filter((x) => typeof x === 'string').map((x) => x.replace(/^(\d+) /, '$1\u00a0')).join(' · '),
    load: (demand, capacity) => `About ${demand} of work, ${capacity} free`, loadOnly: (demand) => `About ${demand} of work`, loadBusy: 'Tight. Something is better started now.', loadFull: 'Close to full, but it fits.', loadCalm: 'There is room to spare.', nothingAhead: 'Nothing is due next week yet.',
    note: 'A thought to keep', noteHint: 'What is worth remembering about this week?', openPage: 'Open page', richNote: 'This note has grown into a page and continues there.',
    close: 'Build a plan for next week', closeThis: 'Build a plan for this week', closeText: 'ORBIT fits tasks into free time. You will see a proposal and decide what to accept.',
  },
}
