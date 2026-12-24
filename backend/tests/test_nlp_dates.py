from __future__ import annotations

from datetime import date, time

import pytest

from orbit.nlp.dates import (
    Reference,
    find_dates,
    find_durations,
    find_times,
    find_weekdays,
    find_weeks,
    looks_month_first,
)
from orbit.nlp.lexicon import find_work
from orbit.nlp.match import SAME_TITLE, code_key, find_course, title_score

TERM = Reference(start=date(2027, 1, 18), end=date(2027, 4, 30))
FALL = Reference(start=date(2026, 9, 1), end=date(2026, 12, 20))


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("сдать 15 сентября", "2026-09-15"),
        ("15 сен. 2026", "2026-09-15"),
        ("15.09.2026", "2026-09-15"),
        ("до 15.09", "2026-09-15"),
        ("2026-09-15", "2026-09-15"),
        ("Sep 15", "2026-09-15"),
        ("15 Sep 2026", "2026-09-15"),
        ("15-Sep-2026", "2026-09-15"),
        ("September 15th, 2026", "2026-09-15"),
        ("the 15th of September", "2026-09-15"),
        ("9/15/2026", "2026-09-15"),
        ("15/09/2026", "2026-09-15"),
        ("T 9/15", "2026-09-15"),
        ("15-го сентября", "2026-09-15"),
        ("HW 3 September 15", "2026-09-15"),
        ("Задание 3, 15 сентября", "2026-09-15"),
        ("Лаба 3 – 15 сентября", "2026-09-15"),
        ("ДЗ-1 — 15 сентября", "2026-09-15"),
        ("15–17 сентября", "2026-09-15..2026-09-17"),
        ("с 15 по 17 сентября", "2026-09-15..2026-09-17"),
        ("September 15–17", "2026-09-15..2026-09-17"),
        ("28.09–02.10.2026", "2026-09-28..2026-10-02"),
        ("28 сентября – 2 октября", "2026-09-28..2026-10-02"),
        ("Mon, Sep 28 – Fri, Oct 2", "2026-09-28..2026-10-02"),
        ("5, 12 и 19 октября", "2026-10-05 2026-10-12 2026-10-19"),
        ("Oct 5, 12 and 19", "2026-10-05 2026-10-12 2026-10-19"),
        ("Question 5 may be skipped", ""),
        ("2026-2027 учебный год", ""),
        ("31 февраля", ""),
        ("24/7", ""),
        ("10.10-11.25", ""),
        ("9.00-10.15", ""),
        ("1.02.03", ""),
    ],
)
def test_dates(text, expected):
    hits = find_dates(text, FALL)
    assert " ".join(f"{h.date}" + (f"..{h.until}" if h.until else "") for h in hits) == expected


def test_missing_year_comes_from_the_term_or_the_weekday():
    assert find_dates("5 февраля", TERM)[0].date == date(2027, 2, 5)
    assert find_dates("20 December", FALL)[0].date == date(2026, 12, 20)
    known_weekday = find_dates("Monday, January 18", Reference(today=date(2026, 12, 23)))[0]
    assert known_weekday.date == date(2027, 1, 18)
    whole = find_dates("18 января – 30 апреля 2027 г.", Reference(today=date(2025, 1, 1)))[0]
    assert (whole.date, whole.until) == (date(2027, 1, 18), date(2027, 4, 30))


def test_positions_and_doubt():
    text = "Отчёт сдать до 5 марта, задачи № 12.05 и 12.06"
    hits = find_dates(text, TERM)
    assert text[hits[0].start : hits[0].end] == "5 марта"
    assert [h.weak for h in hits] == [False, True, True], "exercise numbers only look like dates"
    assert find_dates("03/04/2027", TERM)[0].ambiguous
    assert find_dates("раздел 2.10", TERM)[0].weak and find_dates("Python 3.12", TERM)[0].weak


def test_day_first_unless_the_document_proves_otherwise():
    american = "HW1 due 9/11\nHW2 due 9/25\nExam: 10/2"
    assert looks_month_first(american) and not looks_month_first("Сдать до 11/9, 25/9")
    assert find_dates("due 10/2/2027", FALL)[0].date == date(2027, 2, 10)
    us = Reference(FALL.start, FALL.end, month_first=True)
    assert find_dates("due 10/2", us)[0].date == date(2026, 10, 2)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("до 23:59", "23:59"), ("11:59 PM", "23:59"), ("в 18:00", "18:00"), ("в 18.00", "18:00"), ("at 6pm", "18:00"),
        ("4pm Thursday", "16:00"), ("в 6 вечера", "18:00"), ("в 14 ч 30 мин", "14:30"), ("by midnight", "23:59"), ("at noon", "12:00"),
        ("09:00–10:15", "09:00-10:15"), ("9.00-10.15", "09:00-10:15"), ("с 9:00 до 10:30", "09:00-10:30"), ("9-11am", "09:00-11:00"),
        ("1:30-2:45 PM", "13:30-14:45"), ("11:30-12:45 PM", "11:30-12:45"), ("9:00 a.m. to 10:15 a.m.", "09:00-10:15"),
        ("в 12:00: 5 февраля", "12:00"), ("12.05-13.05", ""), ("главы 14-16", ""), ("за 2 часа", ""), ("25:00", ""), ("до 15.09", ""),
        ("13.04 до 23:59", "23:59"),
        ("13.04 - 18:00", "18:00"),
        ("9.30-11:00", "09:30-11:00"),
    ],
)  # fmt: skip
def test_times(text, expected):
    assert " ".join(f"{h.time:%H:%M}" + (f"-{h.until:%H:%M}" if h.until else "") for h in find_times(text)) == expected


def test_dotted_ranges_are_times_where_only_times_are_expected():
    hit = find_times("12.05-13.05", dotted=True)[0]
    assert (hit.time, hit.until) == (time(12, 5), time(13, 5))


@pytest.mark.parametrize(
    ("text", "days"),
    [
        ("Пн", (1,)), ("понедельник и среда", (1, 3)), ("вт, чт", (2, 4)), ("Пн–Пт", (1, 2, 3, 4, 5)), ("Mon/Wed", (1, 3)), ("MWF 9:00-9:50", (1, 3, 5)),
        ("TTh 10:30", (2, 4)), ("T/Th 1:30-2:45 PM", (2, 4)), ("Tuesday & Thursday", (2, 4)), ("Monday through Friday", (1, 2, 3, 4, 5)),
        ("в среду", (3,)), ("среда разработки", None), ("окружающая среда", None), ("ср. балл", None), ("сб. задач", None), ("he sat down", None),
        ("MW power", None), ("СРС", None),
    ],
)  # fmt: skip
def test_weekdays(text, days):
    hits = find_weekdays(text)
    assert (hits[0].days if hits else None) == days


@pytest.mark.parametrize(
    ("text", "weeks"),
    [
        ("Week 3", (3,)), ("Неделя 3", (3,)), ("3 неделя", (3,)), ("нед. 3", (3,)), ("на 3-й неделе", (3,)), ("fifth week", (5,)), ("пятая неделя", (5,)),
        ("Weeks 3–4", (3, 4)), ("weeks 2, 3, 5 and 8", (2, 3, 5, 8)), ("Рубежный контроль 1 — 7 неделя", (7,)), ("к концу 5 недели", (5,)),
        ("за 3 недели", None), ("10 часов в неделю", None), ("3 weeks", None),
    ],
)  # fmt: skip
def test_weeks(text, weeks):
    hits = find_weeks(text)
    assert (hits[0].weeks if hits else None) == weeks


@pytest.mark.parametrize(
    ("text", "minutes"),
    [("2ч", 120), ("1.5 часа", 90), ("1,5 ч.", 90), ("1ч 30м", 90), ("90 мин", 90), ("45m", 45), ("2h", 120), ("1h30", 90), ("2-hour exam", 120),
     ("полтора часа", 90), ("2 академических часа", 100), ("100м", None)],
)  # fmt: skip
def test_durations(text, minutes):
    hits = find_durations(text)
    assert (hits[0].minutes if hits else None) == minutes


@pytest.mark.parametrize(
    ("text", "family", "numbers"),
    [
        ("HW3 due Friday", "homework", (3,)), ("Домашнее задание № 2", "homework", (2,)), ("ДЗ-1", "homework", (1,)), ("Homework 1–3", "homework", (1, 2, 3)),
        ("Отчёт по лабораторной работе №3", "lab", (3,)), ("Lab 3 report", "lab", (3,)), ("РК1", "midterm", (1,)), ("второй рубежный контроль", "midterm", (2,)),
        ("Final project presentation", "presentation", ()), ("Final project proposal", "project", ()), ("Quiz 15 марта", "quiz", ()),
        ("Homework 20%", "homework", ()), ("Контрольная работа №2", "quiz", (2,)),
    ],
)  # fmt: skip
def test_coursework_words(text, family, numbers):
    work = find_work(text)[0]
    assert (work.family, work.numbers) == (family, numbers)


def test_words_that_only_look_like_coursework():
    for text in ("Конституция РК", "контрольные вопросы", "зачётных единиц", "the final grade", "latest news", "labour"):
        assert find_work(text) == [], text


@pytest.mark.parametrize(
    ("a", "b", "same"),
    [
        ("Математический анализ II", "Мат. анализ 2", True), ("Математический анализ II", "Математический анализ I", False),
        ("Математический анализ II", "МАТЕМАТИЧЕСКИЙ АНАЛИЗ-2", True), ("Математический анализ II", "Calculus II", True),
        ("Математический анализ II", "Математика", False), ("Data Structures and Algorithms", "Data Structures", True),
        ("Data Structures and Algorithms", "Структуры данных и алгоритмы", True), ("Data Structures and Algorithms", "DSA", True),
        ("Физика II", "Физика", True), ("Физика II", "Физ. культура", False), ("Теория вероятностей", "Теория алгоритмов", False),
        ("Теория вероятностей", "Теория вероятностей и математическая статистика", True), ("История Казахстана", "Istoriya Kazakhstana", True),
        ("Английский язык", "Казахский язык", False), ("Базы данных", "Структуры данных", False), ("Программирование на Python", "Программирование", True),
        ("Academic Writing", "Academic Writing — Histories of Kazakhstan", True),
    ],
)  # fmt: skip
def test_same_course_under_different_names(a, b, same):
    assert (title_score(a, b) >= SAME_TITLE) is same and (title_score(b, a) >= SAME_TITLE) is same


def test_codes_decide_before_titles():
    assert {code_key(c) for c in ("CSCI 151", "csci-151", "СSCI151", "CSCI 151-01")} == {"CSCI151"}
    courses = [(1, "Physics", "PHYS 161"), (2, "Physics", "PHYS 162"), (3, "Химия", "")]
    assert find_course("Physics II", "PHYS162", courses) == 2
    assert find_course("Physics", "PHYS 163", courses) is None, "a different code is a different course"
    assert find_course("Chemistry", "CHEM 101", courses) == 3
    assert find_course("Physics", "", courses) is None, "two equally good candidates are no match"


def test_kazakh_dates_weekdays_and_weeks():
    ref = Reference(date(2027, 1, 18), date(2027, 5, 31), date(2027, 1, 18))
    text = "СӨЖ 1 – 12 ақпан, СӨЖ 2 – 26 наурызға дейін, емтихан 14 мамырда"
    assert [h.date for h in find_dates(text, ref)] == [date(2027, 2, 12), date(2027, 3, 26), date(2027, 5, 14)]
    assert [h.days for h in find_weekdays("дүйсенбі 09:00, сәрсенбіде 10:00, жұма")] == [(1,), (3,), (5,)]
    assert [h.weeks for h in find_weeks("Аралық бақылау 1 – 8 апта")] == [(8,)]
    assert [h.weeks for h in find_weeks("5-ші апта")] == [(5,)]


def test_weeks_that_share_one_noun():
    assert [h.weeks for h in find_weeks("до пятницы 7-й, 11-й и 14-й недели")] == [(7, 11, 14)]
    assert [h.weeks for h in find_weeks("На 5-й неделе контрольная, на 10-й — коллоквиум")] == [(5,), (10,)]
    assert [h.weeks for h in find_weeks("контроль на 8 и 15 неделях")] == [(8, 15)]
