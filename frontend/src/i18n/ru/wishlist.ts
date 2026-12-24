import { ru as n } from '../plural'

export const wishlist = {
  wishlist: {
    title: 'Желания', add: 'Новое желание', addHint: 'Новое желание: лампа 12 990', deleted: (what: string) => `«${what}» удалено`, more: (x: number) => `Ещё ${x}`,
    empty: 'Желаний пока нет', emptyText: 'Запишите то, что хочется купить. Желание немного отдохнёт, и станет видно, осталось ли оно.',
    budget: 'Бюджет на месяц', setBudget: 'Задать бюджет на месяц', noBudget: 'не задан', spent: (month: string, sum: string) => `${month}: потрачено ${sum} из`, spentShort: (month: string, sum: string) => `${month}: ${sum} из`, spentOnly: (month: string, sum: string) => `${month}: потрачено ${sum}.`,
    left: (sum: string) => `осталось ${sum}`, over: (sum: string) => `на ${sum} больше бюджета`, wouldLeave: (sum: string) => `останется ${sum}`, wouldMiss: (sum: string) => `не хватит ${sum}`,
    settings: 'Бюджет и советы', currency: 'Валюта', pause: 'Пауза перед покупкой', pauseHint: 'Новое желание отдыхает, необходимое не ждёт', days: (x: number) => (x ? n(x, 'день', 'дня', 'дней') : 'без паузы'), advice: 'Советы', adviceHint: 'Когда покупать и какие книги нужны курсам',
    groups: { buy: 'Можно брать', consider: 'Решать вам', wait: 'Пусть подождёт', none: '' }, needs: 'Нужно для курсов', have: 'Уже есть', haveToast: 'Отмечено: уже есть',
    reasons: {
      for_course: (title: string) => `для курса «${title}»`, for_other: (title: string) => `для «${title}»`, needed_by: (d: string) => `нужно к ${d}`, needed_now: 'пригодится уже сейчас', fits_budget: (left: string) => `в бюджете, останется ${left}`,
      over_budget: (months: number) => (months === 1 ? 'поместится в бюджет через месяц' : `поместится в бюджет через ${n(months, 'месяц', 'месяца', 'месяцев')}`), no_price: 'цена не указана', cooling_off: (d: string) => `пауза до ${d}`, still_wanted: 'пауза прошла, а желание осталось',
    },
    buy: 'Куплено', letGo: 'Отпустить', reconsider: 'Вернуть в список', howMuch: 'Сколько вышло?', paid: 'Сколько вышло', price: 'Цена', noPrice: 'цена', why: 'Зачем это нужно',
    need: 'Насколько нужно', levels: ['', 'Просто хочется', 'Полезно', 'Необходимо'], neededBy: (d: string) => `Нужно к ${d}`, noDate: 'Без срока', forNothing: 'Связать', forHint: 'Курс, проект или цель', link: 'Ссылка', linkHint: 'Ссылка', openLink: 'Открыть ссылку',
    bought: 'Куплено', dropped: 'Отпущено', boughtFor: (sum: string) => `Куплено за ${sum}`, boughtToast: 'Куплено', droppedToast: 'Желание отпущено', returned: 'Снова в списке',
  },
}
