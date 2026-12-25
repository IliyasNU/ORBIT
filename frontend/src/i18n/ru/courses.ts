import { ru as n } from '../plural'

export const courses = {
  courses: {
    shortName: 'Коротко', useShort: 'Принять', notesTitle: (course: string) => `Конспект: ${course}`, passed: (x: number) => `${n(x, 'срок прошёл', 'срока прошло', 'сроков прошло')}`,
    title: 'Учёба', newCourse: 'Новый курс', newHint: 'Название курса', importSyllabus: 'Импортировать силлабус', empty: 'Здесь будут курсы', emptyText: 'Загрузите силлабусы: курсы, сроки, оценки и расписание появятся сами.', byHand: 'Добавить вручную',
    noTerm: 'Без семестра', archive: 'В архив', unarchive: 'Вернуть из архива', archived: 'Архив', delete: 'Удалить курс', nextDue: 'Ближайший срок', nothingDue: 'Сроков нет', progress: (a: number, b: number) => `${a} из ${b}`,
    term: 'Семестр', newTerm: 'Новый семестр', editTerm: 'Изменить семестр', termName: 'Название', termStart: 'Начало', termEnd: 'Конец', breaks: 'Каникулы', addBreak: 'Добавить каникулы', breakName: 'Например, Наурыз', week: (x: number) => `${x}-я неделя`, weekOf: (a: number, b: number) => `${a}-я неделя из ${b}`,
    about: 'О курсе', code: 'Код', instructor: 'Преподаватель', email: 'Почта', office: 'Часы приёма', room: 'Аудитория', credits: 'Кредиты', creditsCount: (x: number) => n(x, 'кредит', 'кредита', 'кредитов'),
    classes: 'Занятия', noClasses: 'Расписание не добавлено', addClass: 'Добавить занятие', classFrom: (d: string) => `с ${d}`, work: 'Работы', upcoming: 'Впереди', finished: 'Готово', addWork: 'Добавить работу', noWork: 'Пока нет ни одной работы',
    outline: 'Темы', outlineDone: (a: number, b: number) => `${a} из ${b}`, addTopic: 'Добавить тему', materials: 'Материалы', addMaterial: 'Добавить материал', materialHint: 'Название или ссылка', required: 'обязательно', upload: 'Загрузить файл', noMaterials: 'Учебники, ссылки, файлы', notes: 'Конспекты', openNotes: 'Открыть конспекты', createNotes: 'Завести конспект',
    grade: {
      title: 'Оценка', current: 'Сейчас', none: 'Оценок пока нет', target: 'Цель', setTarget: 'Поставить цель', needed: (p: string) => `Нужно в среднем ${p} за оставшееся`, reached: 'Цель уже достигнута', impossible: (max: string) => `Теперь максимум ${max}`, secured: 'набрано', ceiling: 'возможно', lost: 'потеряно',
      edit: 'Изменить схему', scheme: 'Из чего складывается оценка', component: 'Часть оценки', weight: 'Вес, %', drop: 'Не считать худших', manual: 'Результат вручную, %', add: 'Добавить часть', total: (x: string) => `Сумма весов: ${x}`, notHundred: 'Обычно сумма равна 100 %', graded: (a: number, b: number) => `${a} из ${b}`, noScheme: 'Добавьте части оценки, и станет видно, сколько нужно набрать',
    },
  },
}
