import { ru as n } from '../plural'

export const databases = {
  databases: {
    newEntry: 'Новая запись', entries: (x: number) => n(x, 'запись', 'записи', 'записей'), rowsDeleted: (x: number) => `${n(x, 'запись', 'записи', 'записей')} — в корзине`,
    views: { table: 'Таблица', board: 'Доска', list: 'Список', calendar: 'Календарь' },
    types: { text: 'Текст', number: 'Число', select: 'Выбор', multi_select: 'Несколько вариантов', date: 'Дата', checkbox: 'Флажок', url: 'Ссылка' },
    name: 'Название', created_at: 'Создана', updated_at: 'Изменена',
    addView: 'Новый вид', viewName: 'Название вида', viewDeleted: (name: string) => `Вид «${name}» удалён`, changeLayout: 'Сменить вид', copyOf: (name: string) => `${name} (копия)`,
    moveLeft: 'Сдвинуть влево', moveRight: 'Сдвинуть вправо', moveUp: 'Поднять', moveDown: 'Опустить',
    search: 'Поиск по записям', filter: 'Фильтр', findProperty: 'Свойство', addFilter: 'Добавить условие', removeFilter: 'Убрать условие', clearFilters: 'Сбросить условия',
    noMatch: 'Под условия ничего не подходит', notFound: 'Ничего не нашлось', clearSearch: 'Сбросить поиск', value: 'Значение',
    display: 'Настройки вида', group: 'Группировка', noGroup: 'Без группировки', dateBy: 'По дате', columnsBy: 'Колонки', sort: 'Сортировка', manual: 'Вручную', addSort: 'Ещё уровень', removeSort: 'Убрать сортировку', asc: 'По возрастанию', desc: 'По убыванию',
    properties: 'Свойства', showAll: 'Показать все', hideAll: 'Скрыть все', show: 'Показать', hide: 'Скрыть', newProperty: 'Новое свойство', propertyName: 'Название свойства', type: 'Тип', reorder: 'Изменить порядок',
    deleteProperty: 'Удалить свойство', propertyDeleted: (name: string) => `Свойство «${name}» удалено`, retyped: (name: string, type: string) => `«${name}» — теперь ${type.toLowerCase()}`, filterBy: 'Отфильтровать', groupBy: 'Сгруппировать', insertLeft: 'Добавить слева', insertRight: 'Добавить справа', resize: 'Ширина столбца',
    options: 'Варианты', addOption: 'Новый вариант', createOption: (x: string) => `Создать «${x}»`, findOption: 'Найти или создать', optionName: 'Название варианта', optionDeleted: (name: string) => `Вариант «${name}» удалён`, deleteOption: 'Удалить вариант', noOptions: 'Введите название, чтобы создать вариант', editOption: 'Изменить вариант',
    empty: 'Пусто', openEntry: 'Открыть', openPage: 'Открыть как страницу', openLink: 'Перейти по ссылке', copyLink: 'Скопировать ссылку', insertAbove: 'Добавить выше', insertBelow: 'Добавить ниже', moveTo: 'Перенести в',
    selected: (x: number) => `Выбрано: ${x.toLocaleString('ru-RU')}`, selectRow: 'Выбрать запись', selectAll: 'Выбрать все', selectMode: 'Выбрать записи', clearSelection: 'Снять выделение', setValue: 'Изменить свойство', rowMenu: 'Перетащить или открыть меню',
    sorted: 'Порядок задаёт сортировка', pasted: (x: number) => `Вставлено: ${n(x, 'ячейка', 'ячейки', 'ячеек')}`, cleared: (x: number) => `Очищено: ${n(x, 'ячейка', 'ячейки', 'ячеек')}`,
    importCsv: 'Импорт из CSV', exportCsv: 'Экспорт в CSV', imported: (x: number) => `Добавлено: ${n(x, 'запись', 'записи', 'записей')}`, importedProps: (names: string) => `Новые свойства: ${names}`, unread: (x: number) => `Не распознано: ${n(x, 'ячейка', 'ячейки', 'ячеек')}`,
    noValue: 'Не указано', checked: 'Отмечено', unchecked: 'Не отмечено',
    boardNeeds: 'Доске нужны колонки', boardNeedsText: 'Колонками становятся варианты свойства, например статусы', addStatus: 'Добавить «Статус»', status: 'Статус', statuses: ['К работе', 'В работе', 'Готово'],
    calendarNeeds: 'Календарю нужна дата', calendarNeedsText: 'Записи встанут на дни, указанные в этом свойстве', addDate: 'Добавить дату', undated: 'Без даты', undatedHint: 'Перетащите запись на нужный день', more: (x: number) => `ещё ${x}`, nothingOnDay: 'На этот день записей нет', addOnDay: 'Добавить на этот день',
    emptyTitle: 'Пока нет записей', emptyText: 'Добавьте первую или загрузите готовую таблицу из CSV', prev: 'Предыдущая запись', next: 'Следующая запись', today: 'Сегодня',
    ops: {
      text: { contains: 'содержит', not_contains: 'не содержит', is: 'равно', is_not: 'не равно', empty: 'пусто', not_empty: 'заполнено', gt: '', gte: '', lt: '', lte: '' },
      number: { is: '=', is_not: '≠', gt: '>', gte: '≥', lt: '<', lte: '≤', empty: 'пусто', not_empty: 'заполнено', contains: '', not_contains: '' },
      select: { is: 'любой из', is_not: 'кроме', contains: 'есть любой из', not_contains: 'нет ни одного из', empty: 'не выбрано', not_empty: 'выбрано', gt: '', gte: '', lt: '', lte: '' },
      date: { is: 'в этот день', is_not: '', lt: 'раньше', lte: 'не позже', gt: 'позже', gte: 'не раньше', empty: 'без даты', not_empty: 'с датой', contains: '', not_contains: '' },
    },
  },
}
