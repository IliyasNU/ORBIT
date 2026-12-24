import type { Dictionary } from '..'
import { en as n } from '../plural'

export const goals: Pick<Dictionary, 'goals'> = {
  goals: {
    title: 'Goals & habits', goals: 'Goals', habits: 'Habits', newGoal: 'New goal', newHabit: 'New habit',
    goalsEmpty: 'What everything else is for. Link a goal to courses and projects, and progress counts itself.', habitsEmpty: 'Small things that keep the rhythm. No streaks, no penalties: a quiet week is just a quiet week.',
    whyHint: 'Why it matters', area: 'Area', noArea: 'No area', until: (d) => `by ${d}`, untilPast: (d) => `was due ${d}`, noDate: 'No date', measure: 'How to measure progress', byLinks: 'By linked work', byNumber: 'By number',
    now: 'Now', target: 'Target', from: 'Start', unit: 'unit', unitHint: 'books, km, €', value: (a, b, unit) => `${a} of ${b}${unit ? ` ${unit}` : ''}`, more: 'More', less: 'Less', notMeasured: 'nothing to measure yet',
    countAs: (target, unit) => `Count as a number: ${target}${unit ? ` ${unit}` : ''}`,
    drives: 'What moves it forward', drivesEmpty: 'Nothing yet. Link a course, project, roadmap, habit or task.', supports: 'What supports it', link: 'Link', unlink: 'Unlink', linkHint: 'Course, project, habit, task', inOther: (goal) => `in “${goal}”`,
    detail: { tasks: (a, b) => `${a} of ${n(b, 'task')}`, habit: (a, b) => `${a} of ${b} in 4 weeks`, none: 'no tasks yet' },
    finish: 'Reached', pause: 'Pause', resume: 'Bring back', letGo: 'Let go', up: 'Move up', down: 'Move down', expand: 'Details', collapse: 'Collapse',
    status: { active: 'active', paused: 'paused', done: 'reached', dropped: 'let go' }, changed: { active: 'Goal is active again', paused: 'Goal paused', done: 'Goal reached', dropped: 'Goal let go' },
    earlier: 'Paused and finished', paused: 'Paused',
    week: (a, b) => `${a} of ${b} this week`, weekOf: (span, a, b) => `${span}: ${a} of ${b}`, quiet: (span) => `${span}: a quiet week`, eightWeeks: '8 weeks', thisWeek: 'This week',
    day: (habit, day) => `${habit}, ${day}`,
    editor: {
      edit: 'Habit', create: 'New habit', title: 'Title', often: 'How often', perWeek: 'Times a week', byDays: 'By weekday', times: (x) => (x === 7 ? 'every day' : `${x === 1 ? 'once' : x === 2 ? 'twice' : `${x} times`} a week, any days`), duration: 'Duration',
      when: 'Best time', any: 'Any', morning: 'Morning', day: 'Day', evening: 'Evening', exact: 'Exact', time: 'Time',
      inPlan: 'Reserve time in the plan', inPlanHint: 'When a plan is built, ORBIT finds a place for the habit and keeps tasks out of it', goal: 'Goal', noGoal: 'No goal', pause: 'Paused', pauseHint: 'Hidden from Today. The history stays', saved: 'Saved',
    },
  },
}
