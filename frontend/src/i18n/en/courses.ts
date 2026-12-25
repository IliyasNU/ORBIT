import type { Dictionary } from '..'
import { en as n } from '../plural'

export const courses: Pick<Dictionary, 'courses'> = {
  courses: {
    shortName: 'Short name', useShort: 'Use', notesTitle: (course) => `Notes: ${course}`, passed: (x) => n(x, 'date passed', 'dates passed'),
    title: 'Courses', newCourse: 'New course', newHint: 'Course title', importSyllabus: 'Import a syllabus', empty: 'Courses will live here', emptyText: 'Upload your syllabi: courses, deadlines, grades and class times appear by themselves.', byHand: 'Add by hand',
    noTerm: 'No term', archive: 'Archive', unarchive: 'Unarchive', archived: 'Archive', delete: 'Delete course', nextDue: 'Next due', nothingDue: 'Nothing due', progress: (a, b) => `${a} of ${b}`,
    term: 'Term', newTerm: 'New term', editTerm: 'Edit term', termName: 'Name', termStart: 'Starts', termEnd: 'Ends', breaks: 'Breaks', addBreak: 'Add a break', breakName: 'For example, spring break', week: (x) => `Week ${x}`, weekOf: (a, b) => `Week ${a} of ${b}`,
    about: 'About', code: 'Code', instructor: 'Instructor', email: 'Email', office: 'Office hours', room: 'Room', credits: 'Credits', creditsCount: (x) => n(x, 'credit'),
    classes: 'Classes', noClasses: 'No class times yet', addClass: 'Add a class', classFrom: (d) => `from ${d}`, work: 'Work', upcoming: 'Upcoming', finished: 'Done', addWork: 'Add work', noWork: 'No work yet',
    outline: 'Topics', outlineDone: (a, b) => `${a} of ${b}`, addTopic: 'Add a topic', materials: 'Materials', addMaterial: 'Add material', materialHint: 'Title or link', required: 'required', upload: 'Upload a file', noMaterials: 'Textbooks, links, files', notes: 'Notes', openNotes: 'Open notes', createNotes: 'Start notes',
    grade: {
      title: 'Grade', current: 'Now', none: 'No grades yet', target: 'Target', setTarget: 'Set a target', needed: (p) => `${p} on average needed from here`, reached: 'The target is already reached', impossible: (max) => `${max} is now the most possible`, secured: 'earned', ceiling: 'possible', lost: 'lost',
      edit: 'Edit scheme', scheme: 'How the grade is made up', component: 'Component', weight: 'Weight, %', drop: 'Drop lowest', manual: 'Manual result, %', add: 'Add a component', total: (x) => `Weights add up to ${x}`, notHundred: 'Usually they add up to 100%', graded: (a, b) => `${a} of ${b}`, noScheme: 'Add grade components to see what you need',
    },
  },
}
