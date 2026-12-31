import { ru as n } from '../plural'

export const projects = {
  projects: {
    title: 'Проекты', roadmaps: 'Роадмапы', newProject: 'Новый проект', newRoadmap: 'Новый роадмап', projectHint: 'Название проекта', roadmapHint: 'Название роадмапа', weeklyHint: 'ч в неделю',
    empty: 'Здесь будут проекты', emptyText: 'Курсовая, приложение, переезд: всё, что складывается из нескольких задач и ведёт к одному результату.',
    emptyRoadmaps: 'Здесь будут роадмапы', emptyRoadmapsText: 'Путь к большой цели по шагам: программа буткемпа, подготовка к экзамену, новый язык.', import: 'Импортировать', byHand: 'Составить вручную',
    progress: (a: number, b: number) => `${a} из ${b}`, next: (s: string) => `Дальше: ${s}`, nothing: 'Пока без задач', nothingSteps: 'Пока без шагов', allDone: 'Всё готово',
    weekly: (d: string) => `${d} в неделю`, until: (d: string) => `до ${d}`, hoursLeft: (h: string) => `осталось ${h}`, spentOf: (a: string, b: string) => `Сделано ${a} работы из ${b}`, reorderHint: 'Порядок меняется перетаскиванием или клавишами Alt ↑ ↓',
    groups: { active: 'В работе', paused: 'На паузе', done: 'Завершённые', archived: 'Архив' },
    status: { label: 'Статус', active: 'В работе', paused: 'На паузе', done: 'Завершён', archived: 'В архиве' },
    pause: 'Поставить на паузу', resume: 'Вернуть в работу', finish: 'Завершить', archive: 'В архив', delete: { project: 'Удалить проект', roadmap: 'Удалить роадмап' },
    summaryHint: 'Коротко о чём это', details: 'О проекте', facts: 'Сведения',
    protect: 'Защищённое время', protectShort: 'Время в неделю', protectText: 'Столько часов в неделю план бережёт для этого проекта. Уступает только работе, которая иначе не успеет к сроку.', protectNone: 'Без защищённого времени', protectPace: (left: string, weeks: number) => `Осталось ${left}, это примерно ${n(weeks, 'неделя', 'недели', 'недель')}.`,
    goal: 'Цель', noGoal: 'Без цели', noGoals: 'Целей пока нет', openGoals: 'Открыть цели', notes: 'Заметки', createNotes: 'Создать страницу заметок', openNotes: 'Открыть заметки', detachNotes: 'Открепить заметки',
    materials: 'Материалы', materialsCount: (x: number) => n(x, 'материал', 'материала', 'материалов'), addMaterial: 'Название или ссылка', noMaterials: 'Ссылки, книги и файлы, которые нужны под рукой', upload: 'Загрузить файл', materialRemoved: (s: string) => `«${s}» убрано из материалов`,
    views: { label: 'Вид', board: 'Доска', list: 'Список', map: 'Карта', timeline: 'Таймлайн', table: 'Таблица' },
    filter: { label: 'Фильтр', text: 'Найти в проекте', hideDone: 'Скрыть готовые', milestones: 'Этапы', reset: 'Сбросить фильтр', nothing: 'Ничего не нашлось', nothingText: 'Под этот фильтр не подходит ни одна задача.' },
    addTask: { project: 'Новая задача', roadmap: 'Новый шаг' }, to: 'в этап', count: { project: (x: number) => n(x, 'задача', 'задачи', 'задач'), roadmap: (x: number) => n(x, 'шаг', 'шага', 'шагов') },
    milestone: 'Этап', noMilestone: 'Без этапа', addMilestone: 'Новый этап', milestoneHint: 'Название этапа', milestoneDue: 'Срок этапа', milestoneRemoved: (s: string) => `Этап «${s}» удалён`, milestoneTasksStay: 'Его задачи остались в проекте', deleteMilestone: 'Удалить этап', moveUp: 'Выше', moveDown: 'Ниже', fold: 'Свернуть', unfold: 'Развернуть',
    changed: (x: number) => `Изменено: ${n(x, 'задача', 'задачи', 'задач')}`,
    done: {
      ready: { project: 'Все задачи готовы', roadmap: 'Все шаги пройдены' }, readyText: 'Можно завершить или добавить что-то ещё.', title: { project: 'Проект завершён', roadmap: 'Роадмап пройден' },
      spent: (d: string) => `${d} работы`, took: (x: number) => n(x, 'неделя', 'недели', 'недель'), tookDays: (x: number) => n(x, 'день', 'дня', 'дней'), on: (d: string) => `завершён ${d}`,
    },
    columns: {
      edit: 'Настроить колонки', title: 'Колонки доски', text: 'Каждая колонка что-то значит для задач внутри: перетащенная карточка получает её статус.', add: 'Колонка', name: 'Название колонки', means: 'Что значит колонка', delete: 'Удалить колонку', removed: (s: string) => `Колонка «${s}» удалена`,
      removedText: 'Карточки перешли в соседнюю', last: 'Нужны хотя бы одна начальная и одна завершающая', left: 'Левее', right: 'Правее', column: 'Колонка', empty: 'Пусто', more: (x: number) => `Ещё ${x}`,
    },
    board: { empty: 'Доска готова', emptyText: 'Запишите первую задачу и двигайте её по колонкам.', keys: 'Alt и стрелки двигают карточку' },
    map: {
      empty: 'Здесь появится карта', emptyText: 'Добавьте первый шаг. Следующие можно вытягивать прямо из него.', first: 'Первый шаг', label: 'Карта шагов', fit: 'Показать всё', here: 'К текущему шагу', zoomIn: 'Приблизить', zoomOut: 'Отдалить', nextStep: 'Следующий шаг',
      after: (s: string) => `После «${s}»`, connect: 'Связать с шагом', connectHint: (s: string) => `Выберите шаг, который откроется после «${s}»`, disconnect: 'Убрать связь', disconnected: 'Связь убрана', handle: 'Потяните к другому шагу или нажмите, чтобы добавить следующий',
      states: { later: 'в следующем этапе', done: 'готово', doing: 'в работе', ready: 'доступно сейчас', waiting: 'ждёт другие шаги', dropped: 'отменено' }, open: (x: number) => `Доступно сейчас: ${x}`,
    },
    timeline: {
      weeks: 'Недели', months: 'Месяцы', undated: 'Без даты', undatedHint: 'Перетащите на шкалу, чтобы назначить срок', undatedEmpty: 'У всех задач есть дата', today: 'Сегодня', empty: 'Пока нечего расположить во времени', emptyText: 'Назначьте сроки задачам или этапам, и они лягут на шкалу.',
      dueSet: (d: string) => `Срок: ${d}`, planned: (d: string) => `В плане: ${d}`, keys: 'Стрелки двигают срок на день, с Shift на неделю', show: 'Показать без даты',
    },
    table: {
      title: 'Название', status: 'Статус', milestone: 'Этап', due: 'Срок', priority: 'Приоритет', estimate: 'Займёт', spent: 'Потрачено', course: 'Курс', goal: 'Цель', start: 'Не раньше', columns: 'Столбцы', selectAll: 'Выбрать всё', select: 'Выбрать', selected: (x: number) => `Выбрано: ${x}`, clear: 'Снять выделение',
      empty: 'Пока без задач', total: 'Всего', usual: 'Своей оценки нет. Взято обычное время для таких задач', sum: 'Сумма по строкам',
      sumUsual: (x: number) => `Сумма по строкам. ${n(x, 'задача', 'задачи', 'задач')} без своей оценки, для них взято обычное время. Введите своё, и итог уточнится`, sort: (s: string) => `Сортировать: ${s}`,
    },
  },
}
