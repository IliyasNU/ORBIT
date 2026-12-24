"""Built-in page templates in Russian and English.

Bodies are Markdown, see `blocks.py`. `{day}`, `{date}` and `{week}` are filled in when a page is created. A task
list whose scope is `course` or `project` gets the course or project of the new page, or is left out without one.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, Literal

from orbit.core.clock import week_start

from .blocks import Block, blocks_to_text, markdown_to_blocks
from .databases import DatabaseSchema, DatabaseView, PropertyDef, SelectOption, ViewFilter, ViewSort

Locale = Literal["ru", "en"]


@dataclass(frozen=True)
class Text:
    name: str
    description: str
    title: str  # of a new page
    body: str = ""
    schema: DatabaseSchema | None = None
    views: list[DatabaseView] = field(default_factory=list)


@dataclass(frozen=True)
class Template:
    key: str
    icon: str
    ru: Text
    en: Text

    @property
    def kind(self) -> Literal["page", "database"]:
        return "database" if self.ru.schema else "page"

    def text(self, locale: Locale) -> Text:
        return self.ru if locale == "ru" else self.en


def get(key: str) -> Template | None:
    return next((t for t in TEMPLATES if t.key == key), None)


def fill(text: str, today: date, locale: Locale, first_weekday: int = 1) -> str:
    """Put current dates into a title or a body."""
    monday = week_start(today, first_weekday)
    values = {
        "{day}": _day(today, locale),
        "{date}": _day(today, locale) + (f" {today.year}" if locale == "ru" else f", {today.year}"),
        "{week}": _range(monday, monday + timedelta(days=6), locale),
    }
    for mark, value in values.items():
        text = text.replace(mark, value)
    return text


_MONTHS = {
    "ru": ("января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября",
           "ноября", "декабря"),
    "en": ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
           "November", "December"),
}  # fmt: skip


def _day(day: date, locale: Locale) -> str:
    month = _MONTHS[locale][day.month - 1]
    return f"{day.day} {month}" if locale == "ru" else f"{month} {day.day}"


def _range(first: date, last: date, locale: Locale) -> str:
    if first.month != last.month:
        return f"{_day(first, locale)} – {_day(last, locale)}"
    return f"{first.day}–{_day(last, locale)}" if locale == "ru" else f"{_day(first, locale)}–{last.day}"


def build_blocks(body: str, links: dict[str, Any]) -> list[Block]:
    """Blocks of a template with its task lists pointed at the linked course or project."""

    def keep(block: Block) -> bool:
        if block["type"] != "taskView" or block["props"]["scope"] not in ("course", "project"):
            return True
        target = links.get(f"{block['props']['scope']}_id")
        block["props"]["scopeId"] = str(target or "")
        return target is not None

    return [block for block in markdown_to_blocks(body) if keep(block)]


def preview(text: Text) -> str:
    """The first lines of a template for the gallery."""
    if text.schema:
        return "\n".join(p.name for p in text.schema.properties)
    return "\n".join(blocks_to_text(markdown_to_blocks(text.body)).split("\n")[:14])


# ---------------------------------------------------------------------------------------------------------
# Databases


def _select(
    id_: str, name: str, options: Iterable[tuple[str, str, str]], *, many: bool = False
) -> PropertyDef:
    return PropertyDef(
        id=id_,
        name=name,
        type="multi_select" if many else "select",
        options=[SelectOption(id=key, name=label, color=color) for key, label, color in options],  # type: ignore[arg-type]
    )


def _reading_schema(locale: Locale) -> DatabaseSchema:
    ru = locale == "ru"
    return DatabaseSchema(
        properties=[
            PropertyDef(id="author", name="Автор" if ru else "Author"),
            _select(
                "status",
                "Статус" if ru else "Status",
                [
                    ("next", "Хочу прочитать" if ru else "To read", "slate"),
                    ("reading", "Читаю" if ru else "Reading", "blue"),
                    ("done", "Прочитано" if ru else "Finished", "green"),
                    ("paused", "Отложено" if ru else "Set aside", "amber"),
                ],
            ),
            _select(
                "format",
                "Формат" if ru else "Format",
                [
                    ("book", "Книга" if ru else "Book", "violet"),
                    ("article", "Статья" if ru else "Article", "teal"),
                    ("chapter", "Глава" if ru else "Chapter", "orange"),
                    ("audio", "Аудио" if ru else "Audio", "pink"),
                ],
            ),
            _select("topics", "Темы" if ru else "Topics", [], many=True),
            PropertyDef(id="finished", name="Дочитано" if ru else "Finished on", type="date"),
            PropertyDef(id="rating", name="Оценка, 1–5" if ru else "Rating, 1–5", type="number"),
            PropertyDef(id="idea", name="Главная мысль" if ru else "Main idea"),
            PropertyDef(id="link", name="Ссылка" if ru else "Link", type="url"),
        ]
    )


def _reading_views(locale: Locale) -> list[DatabaseView]:
    ru = locale == "ru"
    return [
        DatabaseView(id="board", name="По статусу" if ru else "By status", type="board", group="status",
                     hidden=["status", "link"]),
        DatabaseView(id="all", name="Всё" if ru else "Everything", type="table",
                     sort=[ViewSort(prop="updated_at", dir="desc")]),
        DatabaseView(id="done", name="Прочитанное" if ru else "Finished", type="list",
                     filters=[ViewFilter(prop="status", op="is", value="done")],
                     sort=[ViewSort(prop="finished", dir="desc")], hidden=["status"]),
    ]  # fmt: skip


def _applications_schema(locale: Locale) -> DatabaseSchema:
    ru = locale == "ru"
    return DatabaseSchema(
        properties=[
            _select(
                "stage",
                "Этап" if ru else "Stage",
                [
                    ("interested", "Присматриваюсь" if ru else "Considering", "slate"),
                    ("applied", "Отклик отправлен" if ru else "Applied", "blue"),
                    ("test", "Тестовое" if ru else "Assignment", "violet"),
                    ("interview", "Интервью" if ru else "Interview", "amber"),
                    ("offer", "Оффер" if ru else "Offer", "green"),
                    ("closed", "Не сложилось" if ru else "Closed", "slate"),
                ],
            ),
            PropertyDef(id="company", name="Компания" if ru else "Company"),
            PropertyDef(id="deadline", name="Подать до" if ru else "Apply by", type="date"),
            PropertyDef(id="next", name="Следующий шаг" if ru else "Next step"),
            PropertyDef(id="next_on", name="Когда" if ru else "When", type="date"),
            _select(
                "place",
                "Формат" if ru else "Work mode",
                [
                    ("office", "Офис" if ru else "On site", "orange"),
                    ("hybrid", "Гибрид" if ru else "Hybrid", "teal"),
                    ("remote", "Удалённо" if ru else "Remote", "cyan"),
                ],
            ),
            PropertyDef(id="contact", name="Контакт" if ru else "Contact"),
            PropertyDef(id="referral", name="Есть рекомендация" if ru else "Referral", type="checkbox"),
            PropertyDef(id="resume", name="Версия резюме" if ru else "Résumé version"),
            PropertyDef(id="link", name="Вакансия" if ru else "Job post", type="url"),
        ]
    )


def _applications_views(locale: Locale) -> list[DatabaseView]:
    ru = locale == "ru"
    active = [ViewFilter(prop="stage", op="is_not", value="closed")]
    return [
        DatabaseView(id="board", name="По этапам" if ru else "By stage", type="board", group="stage",
                     hidden=["stage", "contact", "resume", "link", "referral"]),
        DatabaseView(id="next", name="Ближайшие шаги" if ru else "Next steps", type="list",
                     filters=[*active, ViewFilter(prop="next_on", op="not_empty")],
                     sort=[ViewSort(prop="next_on")], hidden=["resume", "link", "referral", "place"]),
        DatabaseView(id="deadlines", name="Сроки подачи" if ru else "Deadlines", type="calendar",
                     group="deadline", filters=active),
        DatabaseView(id="all", name="Все отклики" if ru else "All applications", type="table",
                     sort=[ViewSort(prop="updated_at", dir="desc")]),
    ]  # fmt: skip


# ---------------------------------------------------------------------------------------------------------
# Pages

_LECTURE_RU = """
**Дата:** {date}
**Преподаватель:**
**Тема по плану:**

> [!TIP]
> На лекции заполняется только раздел «Записи». Вопросы и итог лучше дописать в тот же день: десять минут сейчас экономят час перед экзаменом.

## Записи

- Главная мысль
  - Определение, формула или пример, на котором она держится
- Следующая мысль

## Вопросы к записям

Закрыть записи и ответить вслух. Если не выходит, вернуться к нужному месту.

- [ ] Что это такое и зачем нужно?
- [ ] Чем отличается от похожего понятия?
- [ ] Как это доказать, вывести или посчитать?
- [ ] Где применяется? Пример свой, не из лекции.

## Итог

Два-три предложения своими словами, как для однокурсника, который пропустил занятие.

## Осталось непонятным

| Вопрос | Где искать ответ |
| --- | --- |
|  | спросить на семинаре |
|  | учебник, глава |

## Дальше

- [ ] Разобрать непонятное до следующей лекции
- [ ] Вернуться к вопросам через неделю
"""

_LECTURE_EN = """
**Date:** {date}
**Lecturer:**
**Topic in the syllabus:**

> [!TIP]
> During the lecture, fill in only “Notes”. Write the questions and the summary the same day: ten minutes now save an hour before the exam.

## Notes

- Main idea
  - The definition, formula or example it rests on
- Next idea

## Questions for these notes

Cover the notes and answer aloud. If an answer does not come, go back to that part.

- [ ] What is it, and why is it needed?
- [ ] How is it different from the closest similar concept?
- [ ] How is it proved, derived or computed?
- [ ] Where is it used? Find an example that was not in the lecture.

## Summary

Two or three sentences in plain words, as if for a classmate who missed the class.

## Still unclear

| Question | Where to look |
| --- | --- |
|  | ask in the seminar |
|  | textbook, chapter |

## Next

- [ ] Clear up the open questions before the next lecture
- [ ] Come back to the questions in a week
"""

_WEEK_RU = """
## Что получилось

Три вещи, даже небольшие. Готовое быстро забывается, а видеть его полезно.

1. Первое
2. Второе
3. Третье

## Что не случилось

| Что планировалось | Что помешало | Что с этим делать |
| --- | --- | --- |
|  |  | перенести |
|  |  | упростить |
|  |  | отказаться |

## Куда ушло время

- Заняло больше, чем ожидалось:
- Почти не осталось времени на:
- Лучше всего работалось:

## Самочувствие

Сон, силы, настроение одной строкой. Через пару месяцев по таким строкам видны закономерности.

## Следующая неделя

**Главное.** Если получится только это, неделя уже удалась.

- [ ] Одна задача, которую важно закончить

**Ещё важное**

- [ ] Второе по важности
- [ ] Третье по важности

**Отложить или отдать:**

### Открытые задачи

<!-- orbit:taskView {"scope": "all", "filter": "open"} -->

## Проверка

- [ ] Входящие и заметки в телефоне разобраны
- [ ] Видны все сроки на две недели вперёд
- [ ] Для больших задач есть время в календаре
- [ ] Хотя бы один вечер остался свободным
"""

_WEEK_EN = """
## What went well

Three things, even small ones. Finished work is quickly forgotten, and it helps to see it.

1. First
2. Second
3. Third

## What did not happen

| What was planned | What got in the way | What to do about it |
| --- | --- | --- |
|  |  | reschedule |
|  |  | simplify |
|  |  | let go |

## Where the time went

- Took longer than expected:
- Hardly any time left for:
- Work went best when:

## How it felt

Sleep, energy and mood in one line. In a couple of months these lines start to show patterns.

## Next week

**The one thing.** If only this gets done, the week was a good one.

- [ ] One task that matters to finish

**Also important**

- [ ] Second in importance
- [ ] Third in importance

**Postpone or hand over:**

### Open tasks

<!-- orbit:taskView {"scope": "all", "filter": "open"} -->

## Checklist

- [ ] Inbox and notes on the phone are sorted
- [ ] All deadlines for the next two weeks are visible
- [ ] Large tasks have time in the calendar
- [ ] At least one evening is left free
"""

_EXAM_RU = """
**Когда и где:**
**Формат:** билеты, тест или задачи
**Можно взять с собой:**

## Об экзамене

- Доля в итоговой оценке:
- Сколько заданий и сколько времени:
- Что оценивают: полноту, ход решения или только ответ:
- Где есть варианты прошлых лет:

## Темы

Оценка темы: 0 — не знаю, 1 — узнаю на слух, 2 — могу объяснить, 3 — решаю без подсказок. Начинать стоит с тем, где оценка низкая, а вес большой.

| Тема | Сейчас | Вес | Чем закрыть пробел |
| --- | :---: | :---: | --- |
|  | 0 | большой | конспект, затем пять задач |
|  | 1 | средний | пересказать вслух без конспекта |
|  | 2 | большой | решить задания прошлых лет |

## План

1. **Разобраться.** Темы с оценками 0 и 1: конспект, учебник, вопрос преподавателю.
2. **Вспоминать.** Отвечать и решать без конспекта, ошибки записывать ниже.
3. **Повторять.** Возвращаться к теме через день, три дня и неделю.
4. **Прогнать целиком.** Хотя бы один вариант на время и без подсказок.

<!-- orbit:taskView {"scope": "course", "filter": "open"} -->

## Одна страница

Формулы, определения и алгоритмы, которые забываются чаще всего. Даже если взять её с собой нельзя, сама работа над ней уже подготовка.

## Журнал ошибок

| Задание | В чём ошибка | Как правильно |
| --- | --- | --- |
|  |  |  |
|  |  |  |

## Накануне

- [ ] Документы, ручки и калькулятор собраны
- [ ] Известны аудитория и дорога до неё
- [ ] Последний час — только одна страница и журнал ошибок
- [ ] Хватает времени выспаться
"""

_EXAM_EN = """
**When and where:**
**Format:** oral, test or problems
**Allowed in the room:**

## About the exam

- Share of the final grade:
- Number of questions and time:
- What is graded: completeness, reasoning or only the answer:
- Where to find past papers:

## Topics

Rate each topic: 0 – do not know it, 1 – recognise it, 2 – can explain it, 3 – solve it without help. Start where the rating is low and the weight is high.

| Topic | Now | Weight | How to close the gap |
| --- | :---: | :---: | --- |
|  | 0 | high | notes, then five problems |
|  | 1 | medium | explain it aloud without notes |
|  | 2 | high | solve past exam questions |

## Plan

1. **Understand.** Topics rated 0 and 1: notes, textbook, a question to the instructor.
2. **Recall.** Answer and solve without notes, write mistakes down below.
3. **Repeat.** Come back to a topic after one day, three days and a week.
4. **Rehearse.** Do at least one full paper on the clock and without help.

<!-- orbit:taskView {"scope": "course", "filter": "open"} -->

## One page

The formulas, definitions and algorithms that slip away most often. Even if it cannot be brought along, writing it is already preparation.

## Mistake log

| Problem | What went wrong | The right way |
| --- | --- | --- |
|  |  |  |
|  |  |  |

## The day before

- [ ] ID, pens and calculator are packed
- [ ] The room and the way there are known
- [ ] The last hour is only for the one page and the mistake log
- [ ] There is enough time to sleep
"""

_LAB_RU = """
**Работа №**
**Дата:** {date}
**Группа:**
**Выполнено вместе с:**

## Цель

Что измеряется или проверяется и с какой точностью. Одно-два предложения.

## Теория

Основные формулы, расшифровка обозначений и условия, при которых формулы верны.

## Оборудование

| Прибор | Диапазон | Погрешность |
| --- | --- | --- |
|  |  |  |
|  |  |  |

Ниже — схема или фотография установки.

## Ход работы

1. Подготовка и калибровка
2. Измерения: что меняется, что остаётся постоянным, сколько повторов
3. Контрольное измерение

## Измерения

| № | x, ед. | y, ед. | Δy, ед. | Примечание |
| ---: | ---: | ---: | ---: | --- |
| 1 |  |  |  |  |
| 2 |  |  |  |  |
| 3 |  |  |  |  |

## Обработка

Подробный расчёт для одной строки таблицы, затем итоговые значения и графики с подписанными осями и погрешностями.

## Обсуждение

- Согласуется ли результат с теорией в пределах погрешности?
- Какая погрешность главная: прибора, метода или отсчёта?
- Что изменить, чтобы измерить точнее?

## Вывод

Ответ на вопрос из раздела «Цель»: значение, погрешность, единицы. Ничего, о чём не было речи выше.

## Перед сдачей

- [ ] Вывод отвечает на поставленную цель
- [ ] У всех величин есть единицы и погрешности
- [ ] Графики понятны и в чёрно-белой печати
- [ ] Источники указаны
- [ ] Оформление соответствует требованиям кафедры
"""

_LAB_EN = """
**Lab no.**
**Date:** {date}
**Group:**
**Done together with:**

## Aim

What is measured or tested, and how precisely. One or two sentences.

## Theory

The main formulas, what the symbols mean, and the conditions under which the formulas hold.

## Equipment

| Instrument | Range | Uncertainty |
| --- | --- | --- |
|  |  |  |
|  |  |  |

A diagram or a photo of the setup goes below.

## Procedure

1. Preparation and calibration
2. Measurements: what varies, what stays constant, how many repeats
3. Control measurement

## Measurements

| No. | x, unit | y, unit | Δy, unit | Note |
| ---: | ---: | ---: | ---: | --- |
| 1 |  |  |  |  |
| 2 |  |  |  |  |
| 3 |  |  |  |  |

## Analysis

A full calculation for one row of the table, then the final values and plots with labelled axes and error bars.

## Discussion

- Does the result agree with theory within the uncertainty?
- Which error dominates: the instrument, the method or the reading?
- What would make the measurement more precise?

## Conclusion

The answer to the question in “Aim”: value, uncertainty, units. Nothing that was not covered above.

## Before submitting

- [ ] The conclusion answers the aim
- [ ] Every quantity has units and an uncertainty
- [ ] Plots are readable in black and white
- [ ] Sources are listed
- [ ] Formatting follows the department’s requirements
"""

_PROJECT_RU = """
## Коротко

Что делаем, для кого и что изменится, когда закончим. Один абзац, понятный человеку со стороны.

## Зачем

- **Проблема:** что не устраивает сейчас
- **Кому она мешает:** конкретные люди, а не «все пользователи»
- **Если ничего не делать:** что будет через полгода

## Готово, когда

Признаки, которые можно проверить, а не ощущения.

- [ ] Человек, который видит проект впервые, выполняет главный сценарий без подсказок
- [ ] Есть работающая версия, которую можно показать
- [ ] Есть описание: как запустить и как устроено

## Границы

| Делаем | Не делаем |
| --- | --- |
|  |  |
|  |  |

## Этапы

| Этап | Что будет на руках | Срок |
| --- | --- | --- |
| Черновой вариант целиком | главный сценарий работает, пусть и некрасиво |  |
| Проверка | отзывы трёх-пяти человек и список правок |  |
| Финал | исправленная версия, описание, презентация |  |

## Кто за что отвечает

| Участник | Зона ответственности | Как связаться |
| --- | --- | --- |
|  |  |  |
|  |  |  |

## Риски

| Что может пойти не так | Как это заметить рано | Что тогда делаем |
| --- | --- | --- |
|  |  |  |
|  |  |  |

## Задачи

<!-- orbit:taskView {"scope": "project", "filter": "open"} -->

## Материалы

- Требования:
- Репозиторий или общая папка:
- Макеты и примеры:
"""

_PROJECT_EN = """
## In short

What is being made, for whom, and what changes once it is done. One paragraph that an outsider understands.

## Why

- **Problem:** what is wrong today
- **Who it affects:** specific people, not “all users”
- **If nothing is done:** what happens in six months

## Done when

Signs that can be checked, not feelings.

- [ ] Someone who sees the project for the first time completes the main scenario without help
- [ ] There is a working version to show
- [ ] There is a description: how to run it and how it is built

## Scope

| In | Out |
| --- | --- |
|  |  |
|  |  |

## Stages

| Stage | What there will be | Due |
| --- | --- | --- |
| Rough version, end to end | the main scenario works, however plain |  |
| Feedback | comments from three to five people and a list of fixes |  |
| Final | corrected version, description, presentation |  |

## Who does what

| Person | Responsible for | Contact |
| --- | --- | --- |
|  |  |  |
|  |  |  |

## Risks

| What could go wrong | How to notice it early | What to do then |
| --- | --- | --- |
|  |  |  |
|  |  |  |

## Tasks

<!-- orbit:taskView {"scope": "project", "filter": "open"} -->

## Materials

- Requirements:
- Repository or shared folder:
- Mock-ups and examples:
"""

_MEETING_RU = """
**Дата:** {date}
**Участники:**
**Ведёт записи:**

## Зачем встречаемся

Вопрос, на который к концу встречи нужен ответ. Если такого вопроса нет, хватит сообщения в чате.

## Повестка

1. Что изменилось с прошлого раза
2. Главный вопрос
3. Кто что делает дальше

## Обсуждение

- Только важное: доводы, цифры, разногласия

## Решения

- Что решили и почему именно так

## Договорённости

| Что сделать | Кто | К какому дню |
| --- | --- | --- |
|  |  |  |
|  |  |  |

## Открытые вопросы

- Что не решили и кто это выяснит

**Следующая встреча:**

> [!TIP]
> Решения и договорённости лучше отправить участникам в тот же день: через неделю каждый помнит своё.
"""

_MEETING_EN = """
**Date:** {date}
**Present:**
**Taking notes:**

## Why we are meeting

The question that needs an answer by the end. If there is none, a message in the chat is enough.

## Agenda

1. What has changed since last time
2. The main question
3. Who does what next

## Discussion

- Only what matters: arguments, numbers, disagreements

## Decisions

- What was decided, and why this way

## Action items

| What | Who | By when |
| --- | --- | --- |
|  |  |  |
|  |  |  |

## Open questions

- What was not settled and who will find out

**Next meeting:**

> [!TIP]
> Send the decisions and action items to everyone the same day: a week later each person remembers their own version.
"""

_DECISION_RU = """
Решение стоит записать до того, как станет известен результат: потом память подстраивается под исход. Новые записи — сверху, раздел ниже можно копировать целиком.

## {date} · Что решаю

**Ситуация.** Что происходит и почему решать нужно сейчас.

**Варианты**

| Вариант | За | Против |
| --- | --- | --- |
|  |  |  |
|  |  |  |
| Ничего не менять |  |  |

**Решение.** Что выбрано и почему, в двух предложениях.

**Ожидания.** Что должно произойти и к какому сроку. Уверенность: … %.

**Что заставит передумать:**

**Вернуться к решению:** через месяц

**Что вышло.** Заполняется потом: что совпало с ожиданиями, что нет и чему это учит.

---

## Выводы за полгода

Когда записей наберётся десяток, видно, где уверенность была завышена, а где решение можно было принять быстрее.
"""

_DECISION_EN = """
Write a decision down before the outcome is known: afterwards memory adjusts itself to the result. New entries go on top, and the section below can be copied as a whole.

## {date} · What is being decided

**Situation.** What is going on and why the decision is needed now.

**Options**

| Option | For | Against |
| --- | --- | --- |
|  |  |  |
|  |  |  |
| Change nothing |  |  |

**Decision.** What was chosen and why, in two sentences.

**Expectations.** What should happen and by when. Confidence: … %.

**What would change my mind:**

**Look at it again:** in a month

**What came of it.** Filled in later: what matched the expectations, what did not, and what that teaches.

---

## Lessons from six months

After about ten entries it becomes clear where confidence was too high and where a decision could have been made faster.
"""

TEMPLATES: tuple[Template, ...] = (
    Template(
        "lecture_notes",
        "📝",
        ru=Text(
            "Конспект лекции",
            "Записи, вопросы для самопроверки и короткий итог — по методу Корнелла",
            "Лекция {day}",
            _LECTURE_RU,
        ),
        en=Text(
            "Lecture notes",
            "Notes, self-check questions and a short summary, after the Cornell method",
            "Lecture, {day}",
            _LECTURE_EN,
        ),
    ),
    Template(
        "exam_prep",
        "🎯",
        ru=Text(
            "Подготовка к экзамену",
            "Карта тем с оценкой готовности, план повторения и журнал ошибок",
            "Подготовка к экзамену",
            _EXAM_RU,
        ),
        en=Text(
            "Exam preparation",
            "A map of topics rated by readiness, a revision plan and a mistake log",
            "Exam preparation",
            _EXAM_EN,
        ),
    ),
    Template(
        "lab_report",
        "🧪",
        ru=Text(
            "Лабораторная работа",
            "Отчёт от цели до вывода: таблица измерений, погрешности, проверка перед сдачей",
            "Лабораторная работа",
            _LAB_RU,
        ),
        en=Text(
            "Lab report",
            "From aim to conclusion, with a table of measurements, uncertainties and a final check",
            "Lab report",
            _LAB_EN,
        ),
    ),
    Template(
        "weekly_review",
        "🗓️",
        ru=Text(
            "Итоги недели",
            "Что получилось, что нет и что главное на следующей неделе. Занимает минут двадцать",
            "Неделя {week}",
            _WEEK_RU,
        ),
        en=Text(
            "Weekly review",
            "What went well, what did not, and the one thing for next week. Takes about twenty minutes",
            "Week of {week}",
            _WEEK_EN,
        ),
    ),
    Template(
        "project_brief",
        "🧭",
        ru=Text(
            "Описание проекта",
            "Зачем проект нужен, когда он готов, что в него не входит и кто за что отвечает",
            "Описание проекта",
            _PROJECT_RU,
        ),
        en=Text(
            "Project brief",
            "Why the project exists, when it is done, what is out of scope and who does what",
            "Project brief",
            _PROJECT_EN,
        ),
    ),
    Template(
        "meeting_notes",
        "💬",
        ru=Text(
            "Встреча",
            "Повестка, решения и договорённости с ответственными и сроками",
            "Встреча {day}",
            _MEETING_RU,
        ),
        en=Text(
            "Meeting notes",
            "Agenda, decisions and action items with owners and dates",
            "Meeting, {day}",
            _MEETING_EN,
        ),
    ),
    Template(
        "applications",
        "💼",
        ru=Text(
            "Отклики на стажировки",
            "Доска по этапам, ближайшие шаги и календарь сроков подачи",
            "Отклики на стажировки",
            schema=_applications_schema("ru"),
            views=_applications_views("ru"),
        ),
        en=Text(
            "Internship applications",
            "A board by stage, next steps and a calendar of deadlines",
            "Internship applications",
            schema=_applications_schema("en"),
            views=_applications_views("en"),
        ),
    ),
    Template(
        "reading_log",
        "📚",
        ru=Text(
            "Журнал чтения",
            "Книги и статьи: что читаю, что прочитано и какая мысль осталась",
            "Журнал чтения",
            schema=_reading_schema("ru"),
            views=_reading_views("ru"),
        ),
        en=Text(
            "Reading log",
            "Books and articles: what is being read, what is finished and which idea stayed",
            "Reading log",
            schema=_reading_schema("en"),
            views=_reading_views("en"),
        ),
    ),
    Template(
        "decision_log",
        "⚖️",
        ru=Text(
            "Журнал решений",
            "Варианты, причины и ожидания, чтобы потом честно сравнить с тем, что вышло",
            "Журнал решений",
            _DECISION_RU,
        ),
        en=Text(
            "Decision log",
            "Options, reasons and expectations, to compare honestly with what actually happened",
            "Decision log",
            _DECISION_EN,
        ),
    ),
)
