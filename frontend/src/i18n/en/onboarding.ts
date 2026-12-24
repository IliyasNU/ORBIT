import type { Dictionary } from '..'

export const onboarding: Pick<Dictionary, 'onboarding'> = {
  onboarding: {
    title: 'Getting started', hello: (name) => (name ? `Hello, ${name}` : 'Hello'), helloText: 'Three short steps and you will have a plan. Any of them can be skipped for now.', life: 'What is in your life right now?', lifeHint: 'These become areas: colour and order for everything else.',
    areas: { university: 'University', school: 'School', bootcamp: 'Courses & bootcamp', projects: 'Own projects', career: 'Career', health: 'Health & sport', personal: 'Personal', creative: 'Creative work' }, own: 'Other',
    docs: 'Show your documents', docsText: 'Syllabi, timetable, course plan, project description: all at once, in any form. Due dates, classes and steps appear by themselves.', addAndNext: 'Add and continue',
    rhythm: 'Your rhythm', rhythmText: 'So that the plan looks like your life. All of it is easy to change later.', finish: 'Build the plan', finishEmpty: 'Done', building: 'Building the plan', sample: 'Look at an example first', skipAll: 'Skip setup', step: (a, b) => `Step ${a} of ${b}`,
  },
}
