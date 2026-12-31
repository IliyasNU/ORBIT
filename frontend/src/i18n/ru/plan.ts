import { ru as n } from '../plural'

export const plan = {
  plan: {
    prepare: (title: string) => `Подготовка: ${title}`, monthShows: 'Здесь сроки, экзамены и отдельные события. Занятия по расписанию и время на задачи видны в неделе и в дне.',
    title: 'План', views: { week: 'Неделя', day: 'День', month: 'Месяц', term: 'Семестр' }, prev: 'Назад', next: 'Вперёд', build: 'Собрать план', rebuild: 'Собрать заново', repair: 'Подправить план', building: 'Раскладываю задачи',
    unplannedTitle: 'Ждут места', unplannedHint: 'Перетащите задачу в расписание', unplannedEmpty: 'Все ближайшие задачи уже в плане', newEvent: 'Новое событие', newBlock: 'Блок', overlaps: (what: string, more: number) => `Пересекается: ${what}${more > 0 ? ` и ещё ${more}` : ''}`, allDay: 'Весь день', focusLoad: (a: string, b: string) => `${a} из ${b}`,
    pinned: 'Закреплён вручную', pin: 'Закрепить', unpin: 'Разрешить двигать', removeBlock: 'Убрать из плана', blockRemoved: 'Блок убран', openTask: 'Открыть задачу', whyHere: 'Почему здесь',
    proposal: {
      title: 'Предложение', text: 'Пока это только набросок. Блоки можно двигать и убирать.', apply: 'Принять', discard: 'Отклонить', applied: 'План принят', auto: 'План подправлен автоматически', autoText: (added: number, moved: number, removed: number) => [added && `добавлено: ${added}`, moved && `перенесено: ${moved}`, removed && `убрано: ${removed}`].filter(Boolean).join(' · '), discarded: 'Предложение отклонено', undone: 'Прежний план возвращён',
      changes: (a: number, m: number, r: number) => [a && `новых: ${a}`, m && `перенесено: ${m}`, r && `убрано: ${r}`].filter(Boolean).join(' · '), noChanges: 'План в порядке, менять нечего', kept: (x: number) => `без изменений: ${x}`,
      span: (days: string) => `План на ${days}`, total: (d: string, x: number) => `${d} работы, ${n(x, 'задача', 'задачи', 'задач')}`, intensity: 'Темп', light: 'Спокойнее', normal: 'Обычный', intense: 'Плотнее', skippedSome: (x: number) => `Не вошло: ${n(x, 'блок', 'блока', 'блоков')}, время уже занято`,
      unplaced: 'Не помещается', unplacedText: 'Честно: на это не хватает времени. Что можно сделать:', moveDue: 'Сдвинуть срок', reduce: 'Уменьшить время', letGo: 'Отпустить', missing: (d: string) => `не хватает ${d}`, fitsWeekly: (a: string, b: string) => `помещается ${a} из ${b} защищённого времени`, nothingWeekly: (b: string) => `не нашлось места для ${b} защищённого времени`, reduceWeekly: 'Изменить норму в неделю', moveUndone: 'Набросок обновлён',
    },
    reasons: {
      due: (d: string) => `Срок ${d}`, deadline: (d: number) => (d <= 0 ? 'Срок сегодня' : `До срока ${n(d, 'день', 'дня', 'дней')}`), spread: (a: number, b: number) => `Подготовка ${a} из ${b}: понемногу запоминается лучше`, weekly: (name: string) => `Защищённое время: ${name}`,
      backlog: 'Без срока, занимает свободное время', on_day: 'Этот день выбрали вы', overdue: 'Срок прошёл, но ещё можно успеть', habit: 'Привычка', peak: 'Лучшее время для сосредоточенности', tight: 'Впритык к сроку', stretched: 'День чуть плотнее обычного',
      guess: 'Длительность взята по умолчанию', manual: 'Поставлено вручную', kept: 'Осталось на своём месте',
    },
    reasonsUnplaced: { no_time_before_due: 'не хватает времени до срока', no_free_time: 'не нашлось свободного времени', blocked: 'ждёт другую задачу', overdue: 'срок прошёл' } as Record<string, string>,
    event: {
      edit: 'Изменить событие', create: 'Событие', title: 'Название', where: 'Место', notes: 'Заметки', busy: 'Занимает время', busyHint: 'План обходит это время стороной', repeat: 'Повтор', until: 'До', starts: 'Начало', ends: 'Конец', kind: 'Тип', course: 'Курс',
      scopeTitle: 'Повторяющееся событие', scopeEdit: 'Что изменить?', scopeDelete: 'Что удалить?', this: 'Только это', following: 'Это и следующие', all: 'Все', deleted: 'Событие удалено', deletedOne: 'Занятие отменено', external: 'Из внешнего календаря', every: (days: string) => `Каждую неделю: ${days}`,
      weekdays: 'Дни недели', never: 'Не повторять', daily: 'Каждый день', weekly: 'Каждую неделю', biweekly: 'Раз в две недели', monthly: 'Каждый месяц', moved: 'Перенесено', movedTo: (day: string, time: string) => `Перенесено: ${day.toLowerCase()}, ${time}`,
    },
    term: {
      title: 'Нагрузка по неделям', text: 'Сколько работы ожидается и сколько времени на неё есть', capacity: 'помещается', norm: 'норма', normText: 'Нормы проектов светлее: в плотные недели они уступают срокам.', demand: 'ожидается', deadlines: 'Сроки', busy: 'Плотная неделя', week: (x: number) => `${x} неделя`, today: 'сейчас', other: 'Остальное', breakName: 'Каникулы',
      empty: 'Здесь будет виден весь семестр', emptyText: 'Добавьте курсы или импортируйте силлабусы, и станет видно, где соберутся плотные недели.', nothing: 'Нет сроков', crunch: (x: number) => `${n(x, 'плотная неделя', 'плотные недели', 'плотных недель')} впереди`, calm: 'Плотных недель не видно', table: 'Таблица', chart: 'График',
    },
  },
}
