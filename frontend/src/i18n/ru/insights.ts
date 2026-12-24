import { ru as n } from '../plural'

/** Marks the part of a sentence that carries the answer; the page sets it in bold. */
const b = (x: string) => `\u2063${x}\u2063`
const times = (r: number) => (r >= 1.9 && r <= 2.1 ? 'вдвое' : `в\u00a0${n(Math.round(r * 10) / 10, 'раз', 'раза', 'раз')}`)
const less = (r: number) => `на\u00a0${Math.round((1 - r) * 100)}\u00a0%`
const and = (names: string[]) => names.map((x) => b(`«${x}»`)).join(', ').replace(/, ([^,]*)$/, ' и $1')

export const insights = {
  insights: {
    title: 'Обзор', period: 'Период', weeks: (x: number) => n(x, 'неделя', 'недели', 'недель'), now: 'сейчас',
    asTable: 'Показать таблицами', asCharts: 'Показать графиками', short: (x: number) => `${x} нед.`, empty: 'Здесь появятся ответы', emptyText: 'Куда уходит время, сбывается ли план и что впереди. Начните фокус или отметьте блок, и первая неделя расскажет о себе сама.', emptyAction: 'К сегодняшнему дню', review: 'Обзор недели',
    recs: {
      title: 'Стоит заметить', hide: 'Не показывать', hideOne: 'Только этот совет', hideKind: 'Все советы такого рода', hidden: 'Совет скрыт', hiddenKind: 'Такие советы больше не появятся', undone: 'Как было',
      crunch_week: (week: string, demand: string, capacity: string, group: string | null, deadlines: number) => ({ title: `Неделя ${week} обещает быть плотной`, text: `Работы примерно на ${demand}, свободно ${capacity}.${group ? ` Больше всего займёт «${group}».` : ''} ${deadlines ? 'Если начать сейчас, всё поместится спокойнее.' : 'Часть можно сделать раньше.'}`, action: 'Открыть семестр', done: '' }),
      estimates_off: (title: string, ratio: number, count: number, tasks: number) => ({
        title: ratio > 1 ? `Работа по курсу «${title}» длится дольше, чем кажется` : `С курсом «${title}» получается быстрее, чем кажется`,
        text: `По ${n(count, 'последней работе', 'последним работам', 'последним работам')} выходит ${ratio > 1 ? `${times(ratio)} дольше` : `${less(ratio)} быстрее`}, чем ожидалось. Сразу можно поправить ${n(tasks, 'открытую задачу', 'открытые задачи', 'открытых задач')}.`,
        action: 'Уточнить время', done: `Время уточнено: ${n(tasks, 'задача', 'задачи', 'задач')}`,
      }),
      target_unreachable: (title: string, target: string, ceiling: string, next: string) => ({ title: `Цель по курсу «${title}» больше не сходится`, text: `Цель ${target}, а лучший возможный результат теперь ${ceiling}. Честная цель поможет вернее распределить силы.`, action: `Поставить ${next}`, done: `Новая цель: ${next}` }),
      target_tight: (title: string, needed: string, current: string, target: string) => ({ title: `По курсу «${title}» запас почти исчерпан`, text: `Сейчас ${current}. Чтобы выйти на ${target}, за оставшееся нужно в среднем ${needed}.`, action: 'Открыть курс', done: '' }),
      peak_differs: (real: string, configured: string) => ({ title: `Лучше всего работается ${real}`, text: `Больше половины времени приходится на эту часть дня, а план ставит сложное ${configured}.`, action: 'Учесть в плане', done: `Сложное теперь ${real}` }),
      plan_too_big: (share: string, current: string, suggested: string) => ({ title: 'План обычно больше, чем помещается в день', text: `Сбывается около ${share} запланированного. План поменьше будет точнее: ${suggested} фокуса в день вместо ${current}.`, action: `Планировать по ${suggested}`, done: `До ${suggested} фокуса в день` }),
      project_idle: (title: string, days: number) => ({ title: `Проект «${title}» давно стоит`, text: `Последнее движение было ${n(days, 'день', 'дня', 'дней')} назад. На паузе он не займёт места в плане и подождёт.`, action: 'Поставить на паузу', done: 'Проект на паузе' }),
      habit_target: (title: string, real: number, target: number, suggested: number) => ({ title: `Привычке «${title}» подойдёт ритм поспокойнее`, text: `В последний месяц получалось ${n(real, 'раз', 'раза', 'раз')} в неделю, а цель ${target}. Меньшая цель держится легче, и её всегда можно поднять.`, action: `Сделать ${suggested} в неделю`, done: `Новый ритм: ${n(suggested, 'раз', 'раза', 'раз')} в неделю` }),
    },
    parts: { morning: 'утром', afternoon: 'днём', evening: 'вечером', any: 'в любое время', night: 'ночью' } as Record<string, string>, partNames: { night: 'ночь', morning: 'утро', afternoon: 'день', evening: 'вечер' } as Record<string, string>,
    time: {
      question: 'Куда ушло время?', answer: (total: string, daily: string, top: string, value: string) => `${b(total)} работы, в среднем ${daily} в день. Больше всего времени забрало ${b(`«${top}»`)}: ${value}.`, only: (total: string, top: string) => `${b(total)} работы, и вся на ${b(`«${top}»`)}.`, total: (total: string, daily: string) => `${b(total)} работы, в среднем ${daily} в день.`,
      what: 'На что', spent: 'Время', share: 'Доля', other: 'Остальное', little: 'Записанного времени пока мало. Начните фокус или отметьте блок в плане, и картина появится.',
    },
    plan: {
      question: 'Сбывается ли план?', answer: (share: string, kept: string, planned: string) => `Сбылось ${b(share)} запланированного: ${kept} из ${planned}.`, away: 'пауза, в расчёт не входит', most: 'План и жизнь почти совпадают.', planned: 'в плане', kept: 'сбылось', all: 'вся работа', finished: 'закрыто задач', week: 'Неделя',
      little: 'Сравнить план с жизнью получится, когда пройдёт хотя бы один день с планом.',
    },
    focus: {
      question: 'Когда работается лучше всего?', answer: (part: string, share: string) => `Чаще всего ${b(part)}: на это время приходится ${b(share)} работы.`, even: 'Работа распределена по дню ровно, без явного пика.', best: (day: string, hours: string) => `Самый сильный час: ${day}, ${hours}.`, day: 'День', nothing: 'ничего',
      chart: 'Работа по дням недели и часам', size: 'Чем крупнее точка, тем больше работы в этот час', all: 'всего', little: 'Судить рано: нужно хотя бы несколько часов работы с записанным временем.',
    },
    accuracy: {
      question: 'Точны ли оценки времени?', close: 'Почти точно: работа занимает столько, сколько ожидается.', off: (name: string, ratio: number) => `${b(name)}: выходит ${b(ratio > 1 ? `${times(ratio)} дольше` : `${less(ratio)} быстрее`)}, чем ожидается.`,
      offCourse: (name: string, ratio: number) => `Работа по курсу «${name}» занимает ${b(ratio > 1 ? `${times(ratio)} больше` : `${less(ratio)} меньше`)} времени, чем ожидается.`,
      offBoth: (slow: string, more: number, fast: string, fewer: number) => `Работа по курсу «${slow}» занимает ${b(`${times(more)} больше`)} времени, чем ожидается, а по курсу «${fast}» ${b(`${less(fewer)} меньше`)}.`, rest: 'Остальное близко к ожиданиям.',
      longer: (r: number) => `${times(r)} дольше`, shorter: (r: number) => `${less(r)} быстрее`, exact: 'как ожидалось', axis: (x: number) => (x === 2 ? ['вдвое быстрее', 'вдвое дольше'] : [`в ${x} раза быстрее`, `в ${x} раза дольше`]) as [string, string], exactly: 'точно', count: (x: number) => `по ${n(x, 'работе', 'работам', 'работам')}`, what: 'Работа', real: 'На деле', based: 'Основано', courses: 'По курсам', kinds: 'По видам работы',
      little: 'Нужны хотя бы четыре законченные задачи с оценкой и записанным временем в одном курсе или одного вида.',
    },
    ahead: {
      question: 'Что впереди?', calm: 'Плотных недель не видно: свободного времени везде больше, чем работы.', crunch: (week: string, demand: string, capacity: string) => `Плотной будет неделя ${b(week)}: ${demand} работы при ${capacity} свободных.`, crunches: (x: number, first: string) => `Впереди ${b(n(x, 'плотная неделя', 'плотные недели', 'плотных недель'))}, ближайшая ${first}.`,
      now: (demand: string, capacity: string) => `Плотно ${b('прямо сейчас')}: до конца недели ${demand} работы при ${capacity} свободных.`, nowThen: 'Дальше спокойнее.', demand: 'работа', capacity: 'свободно', deadlines: 'сроки', busy: 'плотная неделя', open: 'Открыть семестр', little: 'Задач со сроками пока нет, поэтому впереди чисто.',
    },
    courses: {
      question: 'Как дела с целями по курсам?', all: 'По всем курсам с оценками цель достижима.', attention: (names: string[], others: boolean) => `${names.length > 1 ? 'Внимания просят' : 'Внимания просит'} ${and(names)}.${others ? ' Остальные идут к цели.' : ''}`, current: 'сейчас', target: 'цель', needed: 'нужно дальше',
      secured: 'набрано', possible: 'ещё можно', lost: 'уже нельзя', need: (p: string) => `дальше нужно ${p}`, enough: 'цель уже набрана', beyond: (p: string) => `максимум ${p}`, noTarget: 'без цели', noGrades: (names: string) => `Пока без оценок: ${names}.`, course: 'курс', graded: 'оценено', ceiling: 'максимум',
      little: 'Когда появятся первые оценки, здесь будет видно, сколько нужно набрать до цели.',
    },
  },
  review: {
    name: 'Обзор недели', title: (span: string) => `Неделя ${span}`, thisWeek: 'Эта неделя', prev: 'Предыдущая неделя', next: 'Следующая неделя',
    summary: (tasks: number, time: string | null) => [tasks > 0 && `Сделано: ${n(tasks, 'задача', 'задачи', 'задач')}`, time && `${time} работы`].filter(Boolean).join(' · '), soFar: 'Неделя ещё идёт', quiet: 'Тихая неделя. Такие тоже нужны.',
    done: 'Сделано', nothingDone: 'Закрытых задач на этой неделе нет.', other: 'Остальное', more: (x: number) => `Ещё ${x}`, habits: 'Привычки',
    time: 'Куда ушло время', noTime: 'Записанного времени нет.', total: 'всего',
    carried: 'Перешло дальше', carriedText: 'Сроки прошли, решить можно одним касанием.', nothingCarried: 'Ничего: все прошедшие сроки закрыты.', moved: (d: string) => `Новый срок: ${d}`, dropped: 'Отпущено', move: 'Перенести', letGo: 'Отпустить', markDone: 'Готово',
    ahead: 'Впереди', aheadFacts: (deadlines: number, events: number) => [deadlines > 0 ? n(deadlines, 'срок', 'срока', 'сроков') : 'сроков нет', events > 0 && n(events, 'занятие', 'занятия', 'занятий')].filter((x) => typeof x === 'string').map((x) => x.replace(/ /g, '\u00a0')).join(' · '),
    load: (demand: string, capacity: string) => `Работы примерно на ${demand}, свободно ${capacity}`, loadOnly: (demand: string) => `Работы примерно на ${demand}`, loadBusy: 'Плотно. Что-то лучше начать уже сейчас.', loadFull: 'Почти впритык, но помещается.', loadCalm: 'Есть запас.', nothingAhead: 'Сроков на следующей неделе пока нет.',
    note: 'Мысль на память', noteHint: 'Что стоит запомнить об этой неделе?', openPage: 'Открыть страницу', richNote: 'Заметка выросла в страницу, продолжить можно там.',
    close: 'Собрать план на следующую неделю', closeThis: 'Собрать план на эту неделю', closeText: 'ORBIT разложит задачи по свободному времени. Вы увидите предложение и решите, что принять.',
  },
}
