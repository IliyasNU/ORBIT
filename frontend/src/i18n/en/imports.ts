import type { Dictionary } from '..'
import { en as n } from '../plural'

export const imports: Pick<Dictionary, 'imports'> = {
  imports: {
    title: 'Import', lead: 'Syllabi, timetables, roadmaps, project plans and notes. ORBIT reads the documents and shows what it found. Nothing is added without your consent.',
    drop: 'Drop files here', dropTouch: 'Add your files', dropActive: 'Let go', choose: 'Choose files', paste: 'Paste text', pasteHint: 'Paste a syllabus, timetable or plan as text', parse: 'Read it', formats: 'PDF, DOCX, XLSX, CSV, ICS, Markdown, text',
    reading: (x) => `Reading ${n(x, 'document')}`, review: 'Check and add', reviewText: 'Everything can be changed now or later.', add: 'Add', addAll: 'Add everything', into: (course) => `into “${course}”`, refresh: 'updates the course that is there', known: 'All of this is here already, nothing is doubled', updated: (x) => `updated: ${x}`, addSelected: (x) => `Add ${x}`, addMore: 'More documents', remove: 'Remove from the list', readAs: 'Read as',
    kinds: { syllabus: 'Syllabus', timetable: 'Timetable', roadmap: 'Roadmap', project: 'Project', notes: 'Notes' }, method: 'with a model',
    count: {
      items: (x) => n(x, 'due date'), components: (x) => n(x, 'grade component'), classes: (x) => n(x, 'class', 'classes'), entries: (x) => n(x, 'entry', 'entries'),
      stages: (x) => n(x, 'stage'), steps: (x) => n(x, 'step'), outline: (x) => n(x, 'topic'), materials: (x) => n(x, 'material'), courses: (x) => n(x, 'course'),
    },
    check: (x) => `${n(x, 'date')} worth checking`, checkOne: 'Check', byWeek: 'By week number', noComponent: 'not graded', fromLine: 'In the document', undated: 'no date', nothing: 'Nothing was found. Try reading the document as another type, or paste the text.',
    course: 'Course', newCourse: 'New course', mergeInto: 'Add to a course', untitled: 'Untitled', teacher: 'Instructor', code: 'Code', term: 'Term', dates: 'Due dates', grade: 'Grade', classes: 'Classes', topics: 'Topics', materials: 'Materials', weekly: 'Hours per week', weeklyHint: 'Protected time in the plan', target: 'Finish by',
    asEvent: 'Just an event', evenOdd: 'every other week', required: 'required', doneAlready: 'already done', addRow: 'Add', textTab: 'Text', stage: 'Stage',
    warnings: {
      weights_not_100: 'Grade components do not add up to 100%', no_dates: 'The document has no dates, you can add them by hand', no_term_dates: 'Term dates are missing, an approximation is used', ambiguous_dates: 'Day and month may be swapped, please check the dates', no_course_title: 'No course title was found', no_entries: 'No classes were found',
      no_steps: 'No steps were found', term_guessed: 'The term was derived from the dates in the document', week_dates: 'Some work is named by its week only. The day comes from the course timetable; change it if your instructor names another one', truncated: 'The document is very long, only the beginning was read', unknown_dependencies: 'Some links between steps point to steps that are not in the document',
      past_items: 'Past dates are not ticked, but you can bring them back',
    },
    improve: 'Read again with the model', improveHint: 'The text of the document is sent to the model provider', improved: 'The document was read again', readByModel: 'Read with the help of a model',
    done: 'Done', doneText: 'Added to your workspace', undone: 'Import undone', undoneKept: (n) => `What you have already worked on stays: ${n} ${n === 1 ? 'task' : 'tasks'}`, buildPlan: 'Build a plan', openCourses: 'Open courses', recent: 'Recent', applied: 'added', undoneState: 'undone', sample: 'See an example', sampleText: 'A complete term with five courses, a roadmap and a project. Removed with one button.',
    created: { courses: (x) => n(x, 'course'), tasks: (x) => n(x, 'task'), events: (x) => n(x, 'class', 'classes'), projects: (x) => n(x, 'project'), pages: (x) => n(x, 'page'), materials: (x) => n(x, 'material') },
  },
}
