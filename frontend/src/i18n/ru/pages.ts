import { ru as n } from '../plural'

export const pages = {
  pages: {
    text: 'Текст страницы',
    title: 'Страницы',
    untitledPlaceholder: 'Без названия',

    newInside: 'Новая страница внутри', newDatabaseInside: 'Новая таблица внутри', newDatabase: 'Новая таблица',
    favorite: 'В избранное', unfavorite: 'Убрать из избранного', copyLink: 'Копировать ссылку', expand: 'Развернуть', removeIcon: 'Убрать значок',
    dragHint: 'Переместить страницу можно через её меню.', move: 'Переместить', moveTo: 'Куда переместить', topLevel: 'Верхний уровень', findPage: 'Название страницы', nothingFound: 'Ничего не нашлось',
    movedTo: (to: string) => `Перемещено · ${to}`,
    becameRow: (page: string, table: string) => `«${page}» — теперь строка таблицы «${table}»`,

    // The screen with all pages
    recent: 'Недавние', templates: 'Шаблоны', trash: 'Корзина', views: 'Раздел', filter: 'Найти по названию',
    emptyTitle: 'Место для записей', emptyText: 'Конспекты, планы, заметки к проектам. Страницы вкладываются друг в друга, а задачи и курсы можно вставить прямо в текст.',
    showMorePages: (x: number) => `Показать ещё ${x}`,
    ownTemplates: 'Свои', builtInTemplates: 'Готовые', useTemplate: 'Создать страницу', editTemplate: 'Изменить шаблон', removeTemplate: 'Удалить шаблон',
    templatesHint: 'Свой шаблон можно сделать из любой страницы: меню страницы, «Сохранить как шаблон».',
    trashEmpty: 'В корзине пусто', trashHint: 'Удалённые страницы можно вернуть вместе со всем, что в них было.', emptyTrash: 'Очистить корзину',
    deletedAt: (when: string) => `Удалено ${when}`, withInner: (x: number) => `и ещё ${n(x, 'страница', 'страницы', 'страниц')} внутри`, wasIn: (where: string) => `из «${where}»`,
    deleteForever: 'Удалить навсегда', deleteForeverTitle: (what: string) => `Удалить «${what}» навсегда?`, emptyTrashTitle: 'Удалить всё из корзины навсегда?',
    deleteForeverText: 'Вернуть страницу, её историю и всё, что внутри, будет нельзя.',

    // A page
    gone: 'Такой страницы больше нет', goneText: 'Возможно, она удалена навсегда или ссылка неполная.', inTrash: 'Страница в корзине', inTrashText: (x: string) => `«${x}» можно вернуть на прежнее место.`, allPages: 'Все страницы',
    link: 'Курс или проект', unlink: 'Убрать связь', openLinked: (what: string) => `Открыть «${what}»`, changeIcon: 'Сменить значок',
    fullWidth: 'На всю ширину', history: 'История', saveAsTemplate: 'Сохранить как шаблон', savedAsTemplate: 'Шаблон сохранён', openTemplates: 'К шаблонам',
    export: 'Скачать Markdown', exportTable: 'Скачать таблицу', print: 'Печать',
    isTemplate: 'Это шаблон: правки попадут в новые страницы, но не в уже созданные.',
    backlinks: 'Ссылаются сюда', startFrom: 'Начать с шаблона', blank: 'или просто писать',

    // Saving
    saving: 'Сохраняется', saved: 'Сохранено', offline: 'Нет связи. Текст сохранён на этом устройстве', notSaved: 'Не удалось сохранить', retry: 'Повторить',
    conflict: 'Страница изменилась в другом окне', conflictText: 'Здесь остался текст, которого там нет.', takeTheirs: 'Загрузить новую версию', keepMine: 'Оставить мою',
    tookTheirs: 'Загружена новая версия', keptMine: 'Оставлена ваша версия',

    // History
    words: (x: number) => n(x, 'слово', 'слова', 'слов'), noVersions: 'Пока одна версия', noVersionsText: 'Прежние версии появятся здесь после правок. Их можно посмотреть и вернуть.',
    restoreVersion: 'Вернуть эту версию', restored: (when: string) => `Возвращена версия: ${when}`, emptyVersion: 'Страница была пустой', structure: 'Столбцы и виды таблицы',

    // Editor
    insert: 'Вставить', placeholder: 'Текст или «/» для команд', placeholderHeading: 'Заголовок', placeholderList: 'Пункт', placeholderToggle: 'Сворачиваемый пункт', placeholderQuote: 'Цитата', placeholderCallout: 'Важная мысль',
    toggleEmpty: 'Внутри пусто. Нажмите, чтобы написать', toggle: 'Развернуть или свернуть',
    addBelow: 'Вставить блок', dragBlock: 'Нажмите для меню, потяните для переноса', blocks: (x: number) => n(x, 'блок', 'блока', 'блоков'),
    turnInto: 'Превратить в', makeTask: 'Сделать задачей', makeTasks: 'Сделать задачами', madeTasks: (x: number) => `${n(x, 'строка стала задачей', 'строки стали задачами', 'строк стали задачами')}`, moveUp: 'Выше', moveDown: 'Ниже', textColor: 'Цвет текста', background: 'Фон', usual: 'Обычный', noBackground: 'Без фона',
    bold: 'Полужирный', italic: 'Курсив', underline: 'Подчёркнутый', strike: 'Зачёркнутый', codeStyle: 'Код', addLink: 'Ссылка', removeLink: 'Убрать ссылку', editLink: 'Изменить ссылку', linkField: 'Адрес или название страницы',
    linkTo: (what: string) => `Ссылка на ${what}`, caption: 'Подпись', replace: 'Заменить', fileName: 'Название файла', alignLeft: 'По левому краю', alignCenter: 'По центру', alignRight: 'По правому краю', openFile: 'Открыть файл',
    outdent: 'Уменьшить отступ', indent: 'Увеличить отступ', redo: 'Вернуть', hideKeyboard: 'Убрать клавиатуру', formatting: 'Оформление',
    chooseFile: 'Выбрать файл', addImage: 'Выбрать картинку', linkGone: 'удалена', showAll: (x: number) => `Показать все ${x}`,
    createNamed: (title: string) => `Создать страницу «${title}»`,
    groups: { live: 'Из ORBIT', text: 'Текст', insert: 'Вставить' },
    kinds: {
      paragraph: 'Текст', h1: 'Заголовок', h2: 'Подзаголовок', h3: 'Малый заголовок', check: 'Список с галочками', bullet: 'Маркированный список', number: 'Нумерованный список',
      toggle: 'Сворачиваемый список', quote: 'Цитата', callout: 'Выноска', code: 'Код',
    },
    blocksOf: { formula: 'Формула', subpage: 'Страница внутри', database: 'Таблица с видами', tasks: 'Живой список задач', pageLink: 'Ссылка на страницу', image: 'Картинка', file: 'Файл', table: 'Простая таблица', divider: 'Разделитель', date: 'Сегодняшняя дата' },
    callout: { change: 'Вид выноски', info: 'Заметка', tip: 'Совет', warning: 'Важно' },
    tasksOf: { today: 'Задачи на сегодня', all: 'Все задачи', choose: 'Выбрать курс или проект', withDone: 'Вместе с готовыми', onlyOpen: 'Только открытые' },
  },
}
