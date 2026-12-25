import { ru as n } from '../plural'

export const tasks = {
  tasks: {
    title: 'Задачи', add: 'Новая задача', addHint: 'Сдать лабу по физике в пт 18:00 2ч', searchHint: 'Найти задачу', notes: 'Заметки', subtasks: 'Подзадачи', addSubtask: 'Добавить подзадачу',
    due: 'Срок', when: 'Когда', onDay: 'именно в этот день', byDay: 'можно и раньше', window: 'Время дня', windows: { any: 'любое', morning: 'утром', day: 'днём', evening: 'вечером' },
    at: (time: string) => `в ${time}`, by: (time: string) => `до ${time}`, start: 'Не раньше', estimate: 'Займёт', preparation: 'Подготовка', estimateAuto: (d: string) => `обычно ${d}`, spent: 'Потрачено', priority: 'Приоритет', kind: 'Тип', course: 'Курс', project: 'Проект',
    goal: 'Цель', area: 'Сфера', tags: 'Метки', repeat: 'Повтор', reminder: 'Напоминание', component: 'Часть оценки', score: 'Результат', milestone: 'Этап', status: 'Статус', dependsOn: 'После',
    materials: 'Материалы', autoPlan: 'Планировать автоматически', autoPlanHint: 'ORBIT сам найдёт время в расписании', where: 'Где', duration: 'Длится', energy: 'Характер работы', deep: 'Требует сосредоточенности',
    light: 'Можно в любое время', anyEnergy: 'Определять по типу', planned: 'В плане', notPlanned: 'Пока не в плане', planIt: 'Поставить в план', next: (when: string) => `Ближайший блок: ${when}`,
    done: 'Готово', completed: (title: string) => `Готово: ${title}`, released: (d: string) => `Освободилось ${d}`, unblocked: (x: number) => `Теперь ${x === 1 ? 'доступна' : 'доступны'} ${n(x, 'задача', 'задачи', 'задач')}`,
    nextOccurrence: (d: string) => `Следующий раз ${d}`, movedToTrash: 'Задача в корзине', movedMany: (x: number) => `В корзине: ${n(x, 'задача', 'задачи', 'задач')}`,
    dropped: (title: string) => `Отпущено: ${title}`, skipOnce: 'Пропустить этот раз', drop: 'Больше не нужно', reopen: 'Вернуть в работу', delete: 'Удалить', duplicate: 'Дублировать', focus: 'Начать фокус', moveTo: 'Перенести', copyLink: 'Скопировать ссылку',
    groups: { decide: 'Прошёл срок', today: 'Сегодня', tomorrow: 'Завтра', week: 'На этой неделе', nextWeek: 'На следующей', later: 'Позже', none: 'Без срока', steps: 'Шаги проектов без срока', done: 'Готово' },
    groupBy: { label: 'Группировка', due: 'По сроку', context: 'По курсам и проектам', priority: 'По приоритету', none: 'Без группировки' },
    filters: { all: 'Все', study: 'Учёба', projects: 'Проекты', personal: 'Остальное', done: 'Готовые', waiting: 'Показывать ожидающие', waitingHint: 'Шаги, которым мешают другие' },
    noContext: 'Без курса и проекта', heldBack: (x: number) => `Ещё ${n(x, 'шаг ждёт', 'шага ждут', 'шагов ждут')} своей очереди. Показать`, waitingFor: (x: number) => `Ждёт ${n(x, 'задачу', 'задачи', 'задач')}`,
    empty: 'Здесь будут задачи', emptyText: 'Напишите как есть: дату, время и длительность ORBIT поймёт сам.', emptyFilter: 'Ничего не нашлось', emptyDone: 'Готовые задачи появятся здесь',
    selected: (x: number) => `Выбрано: ${x}`, clearSelection: 'Снять выделение', from: 'из', addMaterial: 'Добавить ссылку', logTime: 'Записать время', timeLog: 'Учёт времени', noEntries: 'Пока ничего не записано',
    repeatOptions: { none: 'Не повторять', daily: 'Каждый день', weekdays: 'По будням', weekly: 'Каждую неделю', biweekly: 'Раз в две недели', monthly: 'Каждый месяц', custom: 'Особое правило' },
    remind: { none: 'Нет', atTime: 'В указанное время', hour: 'За час', day: 'За день', twoDays: 'За два дня', custom: 'Выбрать время' }, pickContext: 'Курс или проект', noOptions: 'Ничего не найдено',
    estimateHint: '1ч 30м', scoreOf: 'из', created: (d: string) => `Создано ${d}`, understood: 'Понято', asEvent: 'Событие', asTask: 'Задача', capture: 'Записать', captured: (title: string) => `Добавлено: ${title}`,
    notThis: 'Это просто слова', captureKeep: 'Добавить ещё', expand: 'Подробнее',
  },
}
