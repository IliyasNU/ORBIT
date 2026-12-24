import { ru as n } from '../plural'

export const common = {
  common: {
    save: 'Сохранить', cancel: 'Отмена', close: 'Закрыть', delete: 'Удалить', undo: 'Отменить', restore: 'Восстановить', edit: 'Изменить', add: 'Добавить',
    create: 'Создать', done: 'Готово', back: 'Назад', next: 'Дальше', skip: 'Пропустить', more: 'Ещё', open: 'Открыть', copy: 'Копировать', copied: 'Скопировано',
    duplicate: 'Дублировать', rename: 'Переименовать', color: 'Цвет', icon: 'Значок', search: 'Поиск', all: 'Все', none: 'Нет', retry: 'Повторить', loading: 'Загрузка',
    prevMonth: 'Предыдущий месяц', nextMonth: 'Следующий месяц', untitled: 'Без названия', saved: 'Сохранено', saving: 'Сохраняется', showMore: 'Показать ещё', showLess: 'Свернуть',
    title: 'Название', description: 'Описание', optional: 'необязательно', yes: 'Да', no: 'Нет', on: 'Включено', off: 'Выключено', today: 'Сегодня', select: 'Выбрать',
    deleted: (what: string) => `«${what}» — в корзине`,
    minutes: (x: number) => n(x, 'минута', 'минуты', 'минут'),
    tasks: (x: number) => n(x, 'задача', 'задачи', 'задач'),
    days: (x: number) => n(x, 'день', 'дня', 'дней'),
    weeks: (x: number) => n(x, 'неделя', 'недели', 'недель'),
    of: (a: number | string, b: number | string) => `${a} из ${b}`,
  },
  dates: {
    today: 'Сегодня', tomorrow: 'Завтра', weekend: 'Выходные', nextWeek: 'С понедельника', typeHint: 'пт, 15.02, через 3 дня', time: 'Время', noTime: 'Без времени',
    clear: 'Убрать дату', noDate: 'Без срока', date: 'Дата',
    inDays: (x: number) => `через ${n(x, 'день', 'дня', 'дней')}`,
    ago: (x: number) => `${n(x, 'день', 'дня', 'дней')} назад`,
  },
  hues: {
    blue: 'Синий', teal: 'Бирюзовый', violet: 'Фиолетовый', orange: 'Оранжевый', green: 'Зелёный', pink: 'Розовый', amber: 'Янтарный', red: 'Красный', cyan: 'Голубой', slate: 'Серый',
  },
  kinds: {
    task: 'Задача', assignment: 'Задание', lab: 'Лабораторная', reading: 'Чтение', quiz: 'Контрольная', exam: 'Экзамен', project: 'Проектная работа', presentation: 'Презентация',
    step: 'Шаг', habit: 'Привычка', class: 'Занятие', event: 'Событие', work: 'Работа', meeting: 'Встреча', personal: 'Личное', workout: 'Тренировка',
  },
  priorities: ['Без приоритета', 'Низкий', 'Средний', 'Высокий'],
  statuses: { todo: 'К работе', doing: 'В работе', done: 'Готово', dropped: 'Отменено' },
  nav: {
    today: 'Сегодня', plan: 'План', tasks: 'Задачи', courses: 'Учёба', projects: 'Проекты', roadmaps: 'Роадмапы', goals: 'Цели и привычки', insights: 'Обзор', wishlist: 'Желания',
    pages: 'Страницы', settings: 'Настройки', assistant: 'Ассистент', import: 'Импорт', notifications: 'Уведомления', trash: 'Корзина', favorites: 'Избранное',
    search: 'Поиск и команды', add: 'Добавить', newPage: 'Новая страница', newCourse: 'Новый курс', newProject: 'Новый проект', newRoadmap: 'Новый роадмап', collapse: 'Скрыть боковую панель',
    expand: 'Показать боковую панель', menu: 'Меню', signOut: 'Выйти', theme: 'Тема', light: 'Светлая', dark: 'Тёмная', system: 'Как в системе', help: 'Сочетания клавиш', skip: 'К содержимому',
    account: 'Профиль',
  },
  errors: {
    unknown: 'Что-то пошло не так. Попробуйте ещё раз', server: 'Сервер не смог ответить. Данные не потеряны, попробуйте ещё раз', network: 'Нет связи с сервером. Изменение не сохранено',
    not_found: 'Не найдено: возможно, уже удалено', validation: 'Проверьте заполнение полей', bad_credentials: 'Неверная почта или пароль', email_taken: 'Эта почта уже используется',
    signup_closed: 'Регистрация на этом сервере закрыта', too_many_attempts: 'Слишком много попыток. Подождите несколько минут', unauthenticated: 'Нужно войти снова',
    dependency_cycle: 'Получился бы замкнутый круг зависимостей', columns_incomplete: 'Нужны хотя бы одна начальная и одна завершающая колонка', duplicate_column: 'Такая колонка уже есть',
    proposal_closed: 'Это предложение уже неактуально. Соберите новое', invalid_range: 'Конец должен быть позже начала', readonly_event: 'Событие из внешнего календаря меняется там, где создано',
    page_conflict: 'Страница изменилась в другом окне', unreadable_file: 'Не удалось прочитать файл', scanned_pdf: 'В этом PDF нет текста, только изображения. Вставьте текст вручную',
    unsupported_file: 'Такой формат пока не поддерживается', file_too_large: 'Файл слишком большой', invalid_calendar_url: 'Это не похоже на адрес календаря', calendar_unreachable: 'Календарь не отвечает по этому адресу',
    calendar_too_large: 'Календарь слишком большой', not_a_calendar: 'По этому адресу не календарь', cross_origin: 'Запрос отклонён из соображений безопасности',
    ai_auth: 'Провайдер не принял ключ', ai_rate_limited: 'Провайдер просит подождать', ai_unavailable: 'Провайдер сейчас недоступен', ai_refused: 'Модель отказалась отвечать',
    ai_key_missing: 'Не указан ключ API', ai_model_missing: 'Не указана модель', ai_address_not_allowed: 'Этот адрес нельзя использовать', invalid_push_endpoint: 'Браузер передал неподходящий адрес', push_unreachable: 'Служба уведомлений недоступна', file_missing: 'Файл не найден в хранилище', bad_upload: 'Файл не загрузился, попробуйте ещё раз', 
    ai_too_long: 'Ответ получился слишком длинным', ai_bad_response: 'Провайдер ответил непонятно', invalid_preferences: 'Такое значение не подходит', focus_needs_task: 'Выберите задачу для фокуса',
    bad_archive: 'Это не архив ORBIT или он повреждён', invalid_archive: 'Это не архив ORBIT или он повреждён. Ничего не изменилось', page_cycle: 'Страницу нельзя вложить в саму себя', invalid_parent: 'Сюда нельзя переместить', page_too_large: 'Страница слишком большая, разделите её на несколько',
    too_many_rows: 'Слишком много строк для одной таблицы', too_many_columns: 'Слишком много столбцов', too_many_pages: 'Слишком много страниц', not_a_csv: 'Это не таблица CSV', empty_csv: 'В файле нет строк', file_empty: 'Файл пустой', file_in_use: 'Файл используется на страницах', invalid_value: 'Такое значение не подходит к этому свойству',
  },
}
