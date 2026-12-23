from __future__ import annotations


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
