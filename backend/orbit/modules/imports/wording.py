"""Dictionary forms: prose says "двух контрольных работ", a task list needs "Контрольная работа"."""

from __future__ import annotations

import re

from orbit.nlp.text import squash


def _i(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE)


# (pattern, singular, plural)
_FORMS: tuple[tuple[re.Pattern[str], str, str], ...] = tuple(
    (_i(rf"(?<!\w)(?:{pattern})(?!\w)"), singular, plural)
    for pattern, singular, plural in (
        (r"индивидуальн\w+\s+домашн\w+\s+задани\w+", "Индивидуальное домашнее задание", "Индивидуальные домашние задания"),
        (r"домашн\w+\s+задани\w+", "Домашнее задание", "Домашние задания"),
        (r"домашн\w+\s+работ\w*", "Домашняя работа", "Домашние работы"),
        (r"индивидуальн\w+\s+задани\w+", "Индивидуальное задание", "Индивидуальные задания"),
        (r"практическ\w+\s+задани\w+", "Практическое задание", "Практические задания"),
        (r"практическ\w+\s+работ\w*", "Практическая работа", "Практические работы"),
        (r"письменн\w+\s+работ\w*", "Письменная работа", "Письменные работы"),
        (r"лабораторн\w+\s+работ\w*|лаб\.\s*раб\w*\.?", "Лабораторная работа", "Лабораторные работы"),
        (r"контрольн\w+\s+работ\w*", "Контрольная работа", "Контрольные работы"),
        (r"самостоятельн\w+\s+работ\w*(?:\s+(?:студент|обучающ)\w+)?", "Самостоятельная работа", "Самостоятельные работы"),
        (r"расч[её]тно-графическ\w+\s+работ\w*", "Расчётно-графическая работа", "Расчётно-графические работы"),
        (r"курсов\w+\s+работ\w*", "Курсовая работа", "Курсовые работы"),
        (r"курсов\w+\s+проект\w*", "Курсовой проект", "Курсовые проекты"),
        (r"группов\w+\s+проект\w*", "Групповой проект", "Групповые проекты"),
        (r"итогов\w+\s+проект\w*", "Итоговый проект", "Итоговые проекты"),
        (r"промежуточн\w+\s+экзамен\w*", "Промежуточный экзамен", "Промежуточные экзамены"),
        (r"промежуточн\w+\s+аттестаци\w+", "Промежуточная аттестация", "Промежуточные аттестации"),
        (r"промежуточн\w+\s+контрол\w+", "Промежуточный контроль", "Промежуточный контроль"),
        (r"итогов\w+\s+экзамен\w*", "Итоговый экзамен", "Итоговые экзамены"),
        (r"итогов\w+\s+аттестаци\w+", "Итоговая аттестация", "Итоговая аттестация"),
        (r"финальн\w+\s+экзамен\w*", "Финальный экзамен", "Финальные экзамены"),
        (r"финальн\w+\s+проект\w*", "Финальный проект", "Финальные проекты"),
        (r"рубежн\w+\s+контрол\w+", "Рубежный контроль", "Рубежный контроль"),
        (r"рубежн\w+\s+аттестаци\w+", "Рубежная аттестация", "Рубежные аттестации"),
        (r"защит\w+\s+проект\w*", "Защита проекта", "Защита проектов"),
        (r"защит\w+\s+лабораторн\w+(?:\s+работ\w*)?", "Защита лабораторной работы", "Защита лабораторных работ"),
        (r"защит\w+\s+реферат\w*", "Защита реферата", "Защита рефератов"),
        (r"защит\w+\s+отч[её]т\w*", "Защита отчёта", "Защита отчётов"),
        (r"защит\w+\s+курсов\w+(?:\s+(?:работ|проект)\w*)?", "Защита курсовой работы", "Защита курсовых работ"),
        (r"работ\w+\s+на\s+семинар\w+", "Работа на семинарах", "Работа на семинарах"),
        (r"работ\w+\s+на\s+заняти\w+", "Работа на занятиях", "Работа на занятиях"),
        (r"участи\w+\s+в\s+семинар\w+", "Участие в семинарах", "Участие в семинарах"),
        (r"посещаемост\w+", "Посещаемость", "Посещаемость"),
        (r"посещени\w+", "Посещение", "Посещение"),
        (r"активност\w+", "Активность", "Активность"),
        (r"коллоквиум\w*", "Коллоквиум", "Коллоквиумы"),
        (r"экзамен\w*", "Экзамен", "Экзамены"),
        (r"зач[её]т(?:а|у|ом|е|ы|ов)?", "Зачёт", "Зачёты"),
        (r"тестировани\w+", "Тестирование", "Тестирование"),
        (r"тест(?:а|у|ом|е|ы|ов|ам|ах)?", "Тест", "Тесты"),
        (r"квиз(?:а|у|ом|е|ы|ов|ам|ах)?", "Квиз", "Квизы"),
        (r"реферат\w*", "Реферат", "Рефераты"),
        (r"презентаци\w+", "Презентация", "Презентации"),
        (r"доклад\w*", "Доклад", "Доклады"),
        (r"проект(?:а|у|ом|е|ы|ов|ам|ах)?", "Проект", "Проекты"),
        (r"отч[её]т(?:а|у|ом|е|ы|ов|ам|ах)?", "Отчёт", "Отчёты"),
        (r"задани(?:е|я|й|ю|ям|ях|ем)", "Задание", "Задания"),
        (r"home\s?works?|hws?", "Homework", "Homework"),
        (r"дз", "ДЗ", "Домашние задания"),
        (r"лр", "ЛР", "Лабораторные работы"),
        (r"кр", "КР", "Контрольные работы"),
        (r"problem\s+sets?", "Problem set", "Problem sets"),
        (r"reading\s+responses?", "Reading response", "Reading responses"),
        (r"response\s+papers?", "Response paper", "Response papers"),
        (r"reflection\s+papers?", "Reflection paper", "Reflection papers"),
        (r"lab(?:oratory)?\s+reports?", "Lab report", "Lab reports"),
        (r"quizz?(?:es)?", "Quiz", "Quizzes"),
        (r"assignments?", "Assignment", "Assignments"),
        (r"essays?", "Essay", "Essays"),
        (r"labs?", "Lab", "Labs"),
        (r"tests?", "Test", "Tests"),
        (r"mid-?terms?\s+exams?", "Midterm exam", "Midterm exams"),
        (r"mid-?terms?", "Midterm", "Midterms"),
        (r"exams?", "Exam", "Exams"),
        (r"presentations?", "Presentation", "Presentations"),
        (r"projects?", "Project", "Projects"),
        (r"papers?", "Paper", "Papers"),
    )
)  # fmt: skip

_PLURAL = _i(
    r"(?:ых|их|ые|ие|ами|ями|ах|ях|ов|ев|zes|[^s]s)(?:\s|$)|(?<!\w)(?:два|две|двух|три|тр[её]х|четыре|четыр[её]х|пять|пяти|шесть|шести|семь|семи|все|всех|several|two|three|four|five|six)\s"
)


# "Выполнение лабораторных заданий", "Solving of problem sets": the phrase already has its own subject.
_OWN_SUBJECT = _i(r"^[^\W\d_]+(?:ние|тие|ка|та)\s")


def base_form(text: str, *, plural: bool | None = None) -> str:
    """Nominative form of a coursework phrase; anything unknown is returned with a capital letter.

    `plural=None` keeps the number the phrase is written in.
    """
    text = squash(text).strip(" ,;:.—–-")
    for pattern, singular, many in _FORMS:
        m = pattern.search(text)
        if not m:
            continue
        if plural is None and (text[: m.start()].endswith("(") or _OWN_SUBJECT.match(text[: m.start()])):
            return _capital(text)
        written = re.sub(r"\s+(?:студент|обучающ)\w+$", "", m.group(), flags=re.IGNORECASE)  # "работа студентов" is one work
        wanted = bool(_PLURAL.search(written)) if plural is None else plural
        form = many if wanted else singular
        head = re.sub(
            r"(?:^|\s)(?:двух|тр[её]х|четыр[её]х|пяти|шести|семи|восьми|два|две|три|четыре|пять|шесть|семь|восемь|\d{1,2}|все|всех|the|two|three|four|five|six)$",
            "", text[: m.start()].strip(), flags=re.IGNORECASE,
        )  # fmt: skip
        if head and re.search(r"(?:ых|их|ого|его|ому|ему|ой|ей|ым|им)$", head):
            head = ""  # an adjective in another case would not agree any more
        return _capital(squash(f"{head} {form if not head else form[:1].lower() + form[1:]} {text[m.end() :].strip()}"))
    return _capital(text)


def _capital(text: str) -> str:
    return text[:1].upper() + text[1:]
