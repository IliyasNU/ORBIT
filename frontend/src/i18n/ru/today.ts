import { ru as n } from '../plural'

export const today = {
  today: {
    title: 'Сегодня', now: 'Сейчас', next: 'Дальше', schedule: 'Расписание', toDo: 'Сделать сегодня', due: 'Сроки', habits: 'Привычки', done: 'Сделано', nothingLeft: 'На сегодня всё. Остаток дня свободен.',
    freeDay: 'День свободен', freeDayText: 'Ни занятий, ни запланированной работы.', free: (d: string) => `свободно ${d}`, focus: (d: string) => `фокус ${d}`,
    classes: (x: number) => n(x, 'занятие', 'занятия', 'занятий'), events: (x: number) => n(x, 'событие', 'события', 'событий'), blocks: (x: number) => n(x, 'блок', 'блока', 'блоков'),
    decide: (x: number) => `${n(x, 'срок', 'срока', 'сроков')} уже ${x % 10 === 1 && x % 100 !== 11 ? 'прошёл' : 'прошли'}`, decideText: 'Решите одним касанием: готово, перенести или отпустить.',
    unconfirmed: 'Получилось?', yes: 'Да', no: 'Не случилось', partly: 'Другое время', until: (time: string) => `до ${time}`, inMinutes: (d: string) => `через ${d}`,
    startFocus: 'Начать', stopFocus: 'Остановить', stopAndFinish: 'Остановить и отметить готовой', running: (d: string) => `Идёт ${d}`, focusing: 'В фокусе', pause: 'Пауза', andMore: (x: number) => `и ещё ${x}`, openPlan: 'Открыть план', buildPlan: 'Собрать план', noPlan: 'Плана пока нет',
    noPlanText: 'ORBIT разложит задачи по свободному времени. Вы увидите предложение и решите, что принять.',
    repair: 'План немного разошёлся с жизнью', repairText: (missed: number, conflicts: number, uncovered: number) =>
      [missed && `не случилось: ${n(missed, 'блок', 'блока', 'блоков')}`, conflicts && `пересечений: ${conflicts}`, uncovered && `без места в плане: ${n(uncovered, 'задача', 'задачи', 'задач')}`].filter(Boolean).join(' · '),
    repairAction: 'Подправить', notNow: 'Не сейчас', autoRepaired: 'План подправлен', wakeToSleep: 'День от подъёма до сна', reviewDue: 'Неделя заканчивается', reviewText: 'Две минуты, чтобы оглянуться и посмотреть вперёд.',
    reviewAction: 'Открыть обзор', timezone: (tz: string) => `Похоже, вы в другом часовом поясе: ${tz}`, timezoneAction: 'Переключить', habitWeek: (a: number, b: number) => `${a} из ${b} на этой неделе`,
    greeting: { morning: 'Доброе утро', day: 'Добрый день', evening: 'Добрый вечер', night: 'Доброй ночи' }, addToday: 'Добавить на сегодня', moveTomorrow: 'На завтра', letGo: 'Отпустить', reschedule: 'Перенести', markDone: 'Готово',
    pinned: 'Закреплено', skip: 'Пропустить', skipped: 'Возвращено в план', logged: (d: string) => `Записано ${d}`, howLong: 'Сколько времени ушло', earlier: 'Раньше сегодня',
  },
  back: {
    title: 'С возвращением', text: (d: number) => `Прошло ${n(d, 'день', 'дня', 'дней')}. Ничего собирать заново не нужно: ниже то, что стоит решить, с готовыми предложениями.`,
    decide: 'Сроки прошли, пока вас не было', nothing: 'Ни один срок не прошёл. Осталось обновить план.', ahead: 'Впереди две недели', actions: { done: 'Готово', keep: 'Нужно', drop: 'Отпустить' },
    why: {
      event_passed: 'Событие уже состоялось', recurring: 'Повторяется, перенесём на ближайшую дату', old_reading: 'Чтение к прошедшей теме', reading_recent: 'Тема ещё свежая', coursework_closed: 'Приём, скорее всего, закрыт', coursework_recent: 'Возможно, ещё примут',
      still_relevant: 'Без новой даты, но останется в плане', long_ago: 'Давно не трогали',
    } as Record<string, string>,
    gentle: 'Лёгкий старт', gentleText: 'Первые три дня план будет короче обычного', build: 'Обновить план', missed: (x: number) => `${n(x, 'блок', 'блока', 'блоков')} из старого плана просто уйдут в историю`, later: 'Позже',
    newDate: 'Новый срок', noDate: 'без срока',
  },
}
