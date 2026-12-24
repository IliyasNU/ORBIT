import { ru as n } from '../plural'

const times = (x: number) => n(x, 'раз', 'раза', 'раз')

export const goals = {
  goals: {
    title: 'Цели и привычки', goals: 'Цели', habits: 'Привычки', newGoal: 'Новая цель', newHabit: 'Новая привычка',
    goalsEmpty: 'То, ради чего всё остальное. Свяжите цель с курсами и проектами, и прогресс посчитается сам.', habitsEmpty: 'Небольшие дела, которые держат ритм. Без серий и штрафов: тихая неделя — просто тихая неделя.',
    whyHint: 'Почему это важно', area: 'Сфера', noArea: 'Без сферы', until: (d: string) => `к ${d}`, untilPast: (d: string) => `срок был ${d}`, noDate: 'Без срока', measure: 'Как считать прогресс', byLinks: 'По связанным делам', byNumber: 'Числом',
    now: 'Сейчас', target: 'Цель', from: 'Начало', unit: 'единица', unitHint: 'книг, км, ₸', value: (a: string, b: string, unit: string) => `${a} из ${b}${unit ? ` ${unit}` : ''}`, more: 'Больше', less: 'Меньше', notMeasured: 'пока не с чем сравнить',
    countAs: (target: string, unit: string) => `Считать числом: ${target}${unit ? ` ${unit}` : ''}`,
    drives: 'Что продвигает', drivesEmpty: 'Пока ничего. Свяжите курс, проект, роадмап, привычку или задачу.', supports: 'Что поддерживает', link: 'Связать', unlink: 'Отвязать', linkHint: 'Курс, проект, привычка, задача', inOther: (goal: string) => `в «${goal}»`,
    detail: { tasks: (a: number, b: number) => `${a} из ${n(b, 'задачи', 'задач', 'задач')}`, habit: (a: number, b: number) => `${a} из ${b} за 4 недели`, none: 'задач пока нет' },
    finish: 'Достигнута', pause: 'На паузу', resume: 'Вернуть', letGo: 'Отпустить', up: 'Выше', down: 'Ниже', expand: 'Подробнее', collapse: 'Свернуть',
    status: { active: 'в работе', paused: 'на паузе', done: 'достигнута', dropped: 'отпущена' }, changed: { active: 'Цель снова в работе', paused: 'Цель на паузе', done: 'Цель достигнута', dropped: 'Цель отпущена' },
    earlier: 'Отложенные и завершённые', paused: 'На паузе',
    week: (a: number, b: number) => `${a} из ${b} на этой неделе`, weekOf: (span: string, a: number, b: number) => `${span}: ${a} из ${b}`, quiet: (span: string) => `${span}: тихая неделя`, eightWeeks: '8 недель', thisWeek: 'Эта неделя',
    day: (habit: string, day: string) => `${habit}, ${day}`,
    editor: {
      edit: 'Привычка', create: 'Новая привычка', title: 'Название', often: 'Как часто', perWeek: 'Раз в неделю', byDays: 'По дням', times: (x: number) => (x === 7 ? 'каждый день' : `${times(x)} в неделю, в любые дни`), duration: 'Длительность',
      when: 'Когда удобнее', any: 'Любое', morning: 'Утро', day: 'День', evening: 'Вечер', exact: 'Точно', time: 'Время',
      inPlan: 'Беречь время в плане', inPlanHint: 'При сборке плана ORBIT найдёт для привычки место и не займёт его задачами', goal: 'Цель', noGoal: 'Без цели', pause: 'Пауза', pauseHint: 'Не показывать в «Сегодня». История останется', saved: 'Сохранено',
    },
  },
}
