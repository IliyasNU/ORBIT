from __future__ import annotations

import pytest


def test_capture_understands_a_natural_line(api):
    c = api.post_("/api/courses", {"title": "Физика II", "code": "PHYS 162"})
    out = api.post_("/api/capture/parse", {"text": "Сдать лабу @физика в пятницу 18:00 2ч !!"})
    assert out["type"] == "task" and out["course_id"] == c["id"] and out["estimate_min"] == 120
    assert (out["due_date"], out["due_time"][:5]) == ("2027-01-22", "18:00") and out["priority"] == 2
    assert out["title"].startswith("Сдать лабу")
    assert {t["field"] for t in out["tokens"]} >= {"due_date", "due_time", "estimate_min", "priority", "course_id"}


def test_capture_recognises_events(api):
    out = api.post_("/api/capture/parse", {"text": "завтра 14:00-15:30 встреча с ментором"})
    assert out["type"] == "event" and out["start"].startswith("2027-01-19T14:00") and out["end"].startswith("2027-01-19T15:30")


def test_plain_text_stays_plain(api):
    out = api.post_("/api/capture/parse", {"text": "Прочитать главу 5"})
    assert out["title"] == "Прочитать главу 5" and out["due_date"] is None


@pytest.mark.parametrize(
    ("text", "course"),
    [
        ("Лабораторная 6 по физике в пятницу до 18:00", "Физика II"), ("дз по матану на завтра", "Математический анализ II"),
        ("подготовиться к экзамену по теории вероятностей", "Теория вероятностей"), ("тервер домашка 3", "Теория вероятностей"),
        ("эссе по истории", "История Казахстана"), ("MATH162 глава 4", "Математический анализ II"), ("Физика: лаба 3", "Физика II"),
        ("Read chapter 3 for physics", "Физика II"), ("контрольная по проге", "Программирование на Python"),
        ("Встреча по проекту", None), ("Написать историю для блога", None), ("Купить билет на концерт", None), ("Книга по работе с людьми", None),
        ("Разобрать физику процесса", None),
    ],
)  # fmt: skip
def test_the_course_is_found_without_a_sign(api, text, course):
    ids = {}
    for title, code in [
        ("Физика II", "PHYS 162"), ("Математический анализ II", "MATH 162"), ("Теория вероятностей", "MATH 321"),
        ("История Казахстана", "HST 100"), ("Программирование на Python", "CSCI 150"),
    ]:  # fmt: skip
        ids[api.post_("/api/courses", {"title": title, "code": code})["id"]] = title
    out = api.post_("/api/capture/parse", {"text": text})
    assert ids.get(out["course_id"]) == course


def test_a_guess_can_be_refused(api):
    api.post_("/api/courses", {"title": "Физика II", "code": "PHYS 162"})
    text = "Подарок учителю по физике в пятницу"
    out = api.post_("/api/capture/parse", {"text": text})
    assert out["course_id"] and out["due_date"] == "2027-01-22" and out["title"] == "Подарок учителю по физике"
    out = api.post_("/api/capture/parse", {"text": text, "ignore": ["физике", "в пятницу"]})
    assert out["course_id"] is None and out["due_date"] is None and out["title"] == text
