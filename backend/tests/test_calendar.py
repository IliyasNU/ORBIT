from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

MON = "2027-01-18"


def lecture(api, **kw):
    return api.post_("/api/events", {
        "title": "Лекция", "kind": "class", "start_at": f"{MON}T10:00:00+05:00", "end_at": f"{MON}T11:15:00+05:00",
        "rrule": "FREQ=WEEKLY;BYDAY=MO,WE;UNTIL=20270430T185959Z", **kw,
    })  # fmt: skip


def span(api, start, end):
    return api.get_("/api/events", params={"start": f"{start}T00:00:00+05:00", "end": f"{end}T00:00:00+05:00"})


def starts(rows):
    return [r["start_at"][:16] for r in rows]


def test_weekly_series_expands(api):
    lecture(api)
    rows = span(api, "2027-01-18", "2027-02-01")
    assert starts(rows) == ["2027-01-18T05:00", "2027-01-20T05:00", "2027-01-25T05:00", "2027-01-27T05:00"]
    assert span(api, "2027-05-03", "2027-05-10") == []


def test_edit_one_occurrence_then_the_rest(api):
    e = lecture(api)
    occ = "2027-01-20T05:00:00Z"
    api.patch_(f"/api/events/{e['id']}?scope=this&occurrence={occ}", {"start_at": "2027-01-20T15:00:00+05:00", "location": "Онлайн"})
    rows = span(api, "2027-01-18", "2027-01-25")
    assert starts(rows) == ["2027-01-18T05:00", "2027-01-20T10:00"]
    assert rows[1]["changed"] and rows[1]["location"] == "Онлайн" and rows[1]["occurrence"].startswith("2027-01-20T05:00")
    api.delete_(f"/api/events/{e['id']}?scope=this&occurrence=2027-01-25T05:00:00Z")
    assert starts(span(api, "2027-01-25", "2027-02-01")) == ["2027-01-27T05:00"]
    api.post_(f"/api/events/{e['id']}/restore?occurrence=2027-01-25T05:00:00Z")
    assert len(span(api, "2027-01-25", "2027-02-01")) == 2


def test_one_day_has_its_own_notes_and_otherwise_follows_the_series(api):
    e = lecture(api, notes="Лектор: Ахметов")
    url = f"/api/events/{e['id']}?scope=this&occurrence=2027-01-20T05:00:00Z"
    api.patch_(url, {"title": "Лекция", "start_at": "2027-01-20T10:00:00+05:00", "end_at": "2027-01-20T11:15:00+05:00", "notes": "Взять калькулятор"})
    assert [r["notes"] for r in span(api, "2027-01-18", "2027-01-22")] == ["Лектор: Ахметов", "Взять калькулятор"]
    # The day was given a note and nothing else, so it moves and is renamed together with the rest.
    api.patch_(f"/api/events/{e['id']}?scope=all&occurrence=2027-01-18T05:00:00Z", {"title": "Лекция 2", "start_at": "2027-01-18T12:00:00+05:00"})
    rows = span(api, "2027-01-18", "2027-01-22")
    assert starts(rows) == ["2027-01-18T07:00", "2027-01-20T07:00"] and {r["title"] for r in rows} == {"Лекция 2"} and rows[1]["notes"] == "Взять калькулятор"
    r = api.patch(url.replace("T05", "T07"), json={"kind": "meeting"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "series_only"


def test_change_following_splits_the_series(api):
    e = lecture(api)
    api.patch_(f"/api/events/{e['id']}?scope=following&occurrence=2027-02-01T05:00:00Z", {"title": "Семинар", "start_at": "2027-02-01T12:00:00+05:00"})
    before, after = span(api, "2027-01-25", "2027-02-01"), span(api, "2027-02-01", "2027-02-08")
    assert {r["title"] for r in before} == {"Лекция"} and starts(before)[0].endswith("T05:00")
    assert {r["title"] for r in after} == {"Семинар"} and starts(after) == ["2027-02-01T07:00", "2027-02-03T07:00"]
    assert starts(span(api, "2027-04-26", "2027-05-10")) == ["2027-04-26T07:00", "2027-04-28T07:00"], "keeps its end date"


def test_moving_a_series_to_another_day(api):
    e = lecture(api, rrule="FREQ=WEEKLY;BYDAY=MO")
    api.patch_(f"/api/events/{e['id']}?scope=all&occurrence=2027-01-25T05:00:00Z", {"start_at": "2027-01-26T09:00:00+05:00"})
    assert starts(span(api, "2027-01-18", "2027-02-01")) == ["2027-01-19T04:00", "2027-01-26T04:00"]


def words(rows, *fields):
    return [tuple(r[f] for f in fields) for r in rows]


def test_a_change_for_all_made_on_a_day_with_its_own_words(api):
    e = lecture(api, rrule="FREQ=WEEKLY;BYDAY=MO", location="101", notes="Учебник")
    url = f"/api/events/{e['id']}"
    day = {"occurrence": "2027-01-25T05:00:00Z"}
    api.patch_(url, {"notes": "Сегодня тест", "title": "Гость"}, params={**day, "scope": "this"})
    api.patch_(url, {"notes": "Свой конспект"}, params={"occurrence": "2027-02-01T05:00:00Z", "scope": "this"})
    api.patch_(url, {"location": "205"}, params={**day, "scope": "all"})
    rows = span(api, "2027-01-18", "2027-02-09")
    assert words(rows, "location", "title", "notes") == [
        ("205", "Лекция", "Учебник"), ("205", "Гость", "Сегодня тест"), ("205", "Лекция", "Свой конспект"), ("205", "Лекция", "Учебник"),
    ]  # fmt: skip
    # What is given to all is given to this day too, while another day keeps the notes that are its own.
    api.patch_(url, {"title": "Семинар", "notes": "Новое"}, params={**day, "scope": "all"})
    rows = span(api, "2027-01-18", "2027-02-09")
    assert words(rows, "title", "notes") == [("Семинар", "Новое"), ("Семинар", "Новое"), ("Семинар", "Свой конспект"), ("Семинар", "Новое")]
    assert [r["changed"] for r in rows] == [False, False, True, False]


def test_what_is_entered_for_one_day_becomes_that_of_all(api):
    e = lecture(api, rrule="FREQ=WEEKLY;BYDAY=MO")
    url, day = f"/api/events/{e['id']}", {"occurrence": "2027-01-25T05:00:00Z"}
    api.patch_(url, {"start_at": "2027-01-27T14:00:00+05:00", "end_at": "2027-01-27T14:45:00+05:00"}, params={**day, "scope": "this"})
    api.patch_(url, {"location": "205"}, params={**day, "scope": "all"})
    assert starts(span(api, "2027-01-18", "2027-02-02")) == ["2027-01-18T05:00", "2027-01-27T09:00", "2027-02-01T05:00"], "a place moves nobody"
    # Put back to its usual time it is a day like the others, and nobody has to move for that.
    api.patch_(url, {"start_at": "2027-01-25T10:00:00+05:00", "end_at": "2027-01-25T11:15:00+05:00"}, params={**day, "scope": "all"})
    rows = span(api, "2027-01-18", "2027-02-02")
    assert starts(rows) == ["2027-01-18T05:00", "2027-01-25T05:00", "2027-02-01T05:00"] and not any(r["changed"] for r in rows)
    # "On Wednesday at three, all of them."
    api.patch_(url, {"start_at": "2027-01-27T14:00:00+05:00"}, params={**day, "scope": "this"})
    out = api.patch_(url, {"start_at": "2027-01-27T15:00:00+05:00", "end_at": "2027-01-27T16:00:00+05:00"}, params={**day, "scope": "all"})
    assert out["start_at"] == out["occurrence"] == "2027-01-27T10:00:00Z" and not out["changed"]
    rows = span(api, "2027-01-18", "2027-02-05")
    assert [(r["start_at"][:16], r["end_at"][11:16]) for r in rows] == [("2027-01-20T10:00", "11:00"), ("2027-01-27T10:00", "11:00"), ("2027-02-03T10:00", "11:00")]


def test_one_weekday_leaves_for_another_hour(api):
    """Lectures on Monday and Wednesday at ten. Monday's goes to Wednesday afternoon, and nothing else happens."""
    e = lecture(api, location="101", rrule="FREQ=WEEKLY;BYDAY=MO,WE;UNTIL=20270215T185959Z")
    url = f"/api/events/{e['id']}"
    api.post_("/api/reminders", {"event_id": e["id"], "before_min": 15})
    api.delete_(url, params={"scope": "this", "occurrence": "2027-01-27T05:00:00Z"})
    api.patch_(url, {"notes": "Тест"}, params={"scope": "this", "occurrence": "2027-02-01T05:00:00Z"})
    out = api.patch_(url, {"start_at": "2027-01-20T14:00:00+05:00", "location": "205"}, params={"scope": "all", "occurrence": "2027-01-18T05:00:00Z"})
    rows = span(api, "2027-01-18", "2027-03-01")
    assert starts(rows) == ["2027-01-20T05:00", "2027-01-20T09:00", "2027-01-27T09:00", "2027-02-03T05:00", "2027-02-03T09:00", "2027-02-10T05:00",
                            "2027-02-10T09:00", "2027-02-17T09:00"]  # fmt: skip
    assert {r["location"] for r in rows} == {"205"} and [r["start_at"][:10] for r in rows if r["notes"]] == ["2027-02-03"]
    assert out["id"] != e["id"] and len(api.get_("/api/reminders")) == 2
    # Without another hour it stays one series, on other days.
    api.patch_(url, {"start_at": "2027-01-22T10:00:00+05:00"}, params={"scope": "all", "occurrence": "2027-01-20T05:00:00Z"})
    assert {r["id"] for r in span(api, "2027-01-18", "2027-03-01")} == {e["id"], out["id"]}


def test_a_whole_week_later_each_day_takes_the_place_of_the_next(api):
    e = lecture(api, rrule="FREQ=WEEKLY;BYDAY=MO")
    url = f"/api/events/{e['id']}"
    for n, day in enumerate(("18", "25")):
        api.patch_(url, {"notes": f"{n}"}, params={"scope": "this", "occurrence": f"2027-01-{day}T05:00:00Z"})
    api.patch_(url, {"start_at": "2027-01-25T10:00:00+05:00"}, params={"scope": "all", "occurrence": "2027-01-18T05:00:00Z"})
    assert [(r["start_at"][:10], r["notes"]) for r in span(api, "2027-01-18", "2027-02-09")] == [("2027-01-25", "0"), ("2027-02-01", "1"), ("2027-02-08", "")]


def test_whole_days_stay_whole_when_the_clocks_change(api):
    api.patch_("/api/me/preferences", {"timezone": "Europe/Berlin"})
    e = api.post_("/api/events", {"title": "Воскресенье", "all_day": True, "start_at": "2027-03-14T00:00:00+01:00", "end_at": "2027-03-15T00:00:00+01:00", "rrule": "FREQ=WEEKLY;BYDAY=SU"})
    ends = lambda: [(r["start_at"], r["end_at"]) for r in api.get_("/api/events", params={"start": "2027-03-28T00:00:00+01:00", "end": "2027-04-05T00:00:00+02:00"})]  # noqa: E731
    usual = [("2027-03-27T23:00:00Z", "2027-03-28T22:00:00Z"), ("2027-04-03T22:00:00Z", "2027-04-04T22:00:00Z")]
    assert ends() == usual, "the Sunday of the change has 23 hours, and Monday is not touched"
    monday = api.get_("/api/events", params={"start": "2027-10-31T00:00:00+02:00", "end": "2027-11-02T00:00:00+01:00"})
    assert [(r["start_at"], r["end_at"]) for r in monday] == [("2027-10-30T22:00:00Z", "2027-10-31T23:00:00Z")]
    # Even when a client sends the 25 hours of that Sunday, a day stays a day.
    api.patch_(f"/api/events/{e['id']}", {"title": "Отдых", "start_at": "2027-10-31T00:00:00+02:00", "end_at": "2027-11-01T00:00:00+01:00"},
               params={"scope": "all", "occurrence": "2027-10-30T22:00:00Z"})  # fmt: skip
    assert ends() == usual


def test_the_hour_that_a_clock_change_leaves_out(api):
    api.patch_("/api/me/preferences", {"timezone": "Europe/Berlin"})
    e = api.post_("/api/events", {"title": "Ночная копия", "start_at": "2027-03-21T02:30:00+01:00", "end_at": "2027-03-21T03:00:00+01:00", "rrule": "FREQ=WEEKLY;BYDAY=SU"})
    [row] = api.get_("/api/events", params={"start": "2027-03-28T00:00:00+01:00", "end": "2027-03-29T00:00:00+02:00"})
    api.delete_(f"/api/events/{e['id']}", params={"scope": "this", "occurrence": row["occurrence"]})
    assert api.get_("/api/events", params={"start": "2027-03-28T00:00:00+01:00", "end": "2027-03-29T00:00:00+02:00"}) == []


def test_of_two_days_a_week_only_one_is_moved(api):
    e = lecture(api)
    url = f"/api/events/{e['id']}"
    api.delete_(url, params={"scope": "this", "occurrence": "2027-01-25T05:00:00Z"})
    api.delete_(url, params={"scope": "this", "occurrence": "2027-02-03T05:00:00Z"})
    api.patch_(url, {"start_at": "2027-01-21T10:00:00+05:00"}, params={"scope": "all", "occurrence": "2027-01-20T05:00:00Z"})
    assert starts(span(api, "2027-01-18", "2027-02-09")) == ["2027-01-18T05:00", "2027-01-21T05:00", "2027-01-28T05:00", "2027-02-01T05:00", "2027-02-08T05:00"]


def test_a_date_of_the_month_can_be_changed(api):
    e = api.post_("/api/events", {"title": "Отчёт", "start_at": "2027-01-25T18:00:00+05:00", "end_at": "2027-01-25T19:00:00+05:00", "rrule": "FREQ=MONTHLY;BYMONTHDAY=25"})
    api.patch_(f"/api/events/{e['id']}", {"start_at": "2027-01-26T18:00:00+05:00"}, params={"scope": "all", "occurrence": e["occurrence"]})
    assert starts(span(api, "2027-01-01", "2027-04-01")) == ["2027-01-26T13:00", "2027-02-26T13:00", "2027-03-26T13:00"]


def test_another_end_of_the_series_keeps_its_changed_days(api):
    e = lecture(api, rrule="FREQ=WEEKLY;BYDAY=MO;UNTIL=20270430T185959Z")
    url = f"/api/events/{e['id']}"
    api.delete_(url, params={"scope": "this", "occurrence": "2027-01-25T05:00:00Z"})
    api.patch_(url, {"start_at": "2027-02-02T12:00:00+05:00", "notes": "Перенос"}, params={"scope": "this", "occurrence": "2027-02-01T05:00:00Z"})
    api.patch_(url, {"rrule": "FREQ=WEEKLY;BYDAY=MO;UNTIL=20270520T185959Z"}, params={"scope": "all", "occurrence": "2027-01-18T05:00:00Z"})
    rows = span(api, "2027-01-18", "2027-02-09")
    assert starts(rows) == ["2027-01-18T05:00", "2027-02-02T07:00", "2027-02-08T05:00"] and rows[1]["notes"] == "Перенос"
    assert len(span(api, "2027-05-01", "2027-06-01")) == 3
    # A second day a week does not bring the cancelled one back either; a day that is no longer there takes its changes with it.
    api.patch_(url, {"rrule": "FREQ=WEEKLY;BYDAY=MO,WE;UNTIL=20270520T185959Z"}, params={"scope": "all", "occurrence": "2027-01-18T05:00:00Z"})
    assert starts(span(api, "2027-01-18", "2027-02-04")) == ["2027-01-18T05:00", "2027-01-20T05:00", "2027-01-27T05:00", "2027-02-02T07:00", "2027-02-03T05:00"]
    api.patch_(url, {"rrule": "FREQ=WEEKLY;BYDAY=WE"}, params={"scope": "all", "occurrence": "2027-01-20T05:00:00Z"})
    assert starts(span(api, "2027-01-18", "2027-02-04")) == ["2027-01-20T05:00", "2027-01-27T05:00", "2027-02-03T05:00"]


def test_every_second_week_includes_the_day_it_was_said_on(api):
    e = lecture(api, rrule="FREQ=WEEKLY;BYDAY=MO")
    api.patch_(f"/api/events/{e['id']}", {"rrule": "FREQ=WEEKLY;INTERVAL=2;BYDAY=MO"}, params={"scope": "all", "occurrence": "2027-01-25T05:00:00Z"})
    assert starts(span(api, "2027-01-18", "2027-02-23")) == ["2027-01-25T05:00", "2027-02-08T05:00", "2027-02-22T05:00"]


def test_a_series_that_stops_repeating_leaves_the_day_that_was_open(api):
    e = lecture(api, rrule="FREQ=WEEKLY;BYDAY=MO", location="101")
    url, day = f"/api/events/{e['id']}", {"occurrence": "2027-02-01T05:00:00Z"}
    api.patch_(url, {"location": "Онлайн"}, params={**day, "scope": "this"})
    api.patch_(url, {"rrule": None}, params={**day, "scope": "all"})
    [row] = span(api, "2027-01-01", "2027-05-01")
    assert row["start_at"].startswith("2027-02-01T05:00") and row["location"] == "Онлайн" and not row["recurring"]


def test_a_class_moved_out_of_its_series_is_still_there(api):
    e = lecture(api, rrule="FREQ=WEEKLY;BYDAY=MO;UNTIL=20270201T185959Z")
    url = f"/api/events/{e['id']}"
    api.patch_(url, {"start_at": "2027-02-11T10:00:00+05:00"}, params={"scope": "this", "occurrence": "2027-02-01T05:00:00Z"})
    api.patch_(url, {"start_at": "2027-01-06T10:00:00+05:00"}, params={"scope": "this", "occurrence": "2027-01-18T05:00:00Z"})
    assert starts(span(api, "2027-02-08", "2027-02-15")) == ["2027-02-11T05:00"]
    assert starts(span(api, "2027-01-04", "2027-01-11")) == ["2027-01-06T05:00"]
    assert api.get_(url, params={"occurrence": "2027-02-01T05:00:00Z"})["start_at"].startswith("2027-02-11T05:00")
    # It belongs to the series, so it goes when the rest of the series does.
    api.delete_(url, params={"scope": "following", "occurrence": "2027-01-25T05:00:00Z"})
    assert starts(span(api, "2027-01-01", "2027-03-01")) == ["2027-01-06T05:00"]


def test_a_series_that_is_divided_is_announced_in_both_halves(api):
    e = lecture(api, rrule="FREQ=WEEKLY;BYDAY=MO")
    url = f"/api/events/{e['id']}"
    api.post_("/api/reminders", {"event_id": e["id"], "before_min": 15})
    out = api.patch_(url, {"start_at": "2027-02-01T12:00:00+05:00"}, params={"scope": "following", "occurrence": "2027-02-01T05:00:00Z"})
    times = {r["event_id"]: r["remind_at"][:16] for r in api.get_("/api/reminders")}
    assert times == {e["id"]: "2027-01-18T04:45", out["id"]: "2027-02-01T06:45"}
    api.patch_(url, {"start_at": "2027-01-18T09:00:00+05:00"}, params={"scope": "all", "occurrence": "2027-01-18T05:00:00Z"})
    assert {r["event_id"]: r["remind_at"][:16] for r in api.get_("/api/reminders")}[e["id"]] == "2027-01-18T03:45", "and it moves at once"


def test_a_day_that_is_not_there_any_more(api):
    """Another window has moved the series by two hours. A change meant for the old time is refused instead of vanishing."""
    e = lecture(api, rrule="FREQ=WEEKLY;BYDAY=MO")
    url, stale = f"/api/events/{e['id']}", {"scope": "this", "occurrence": "2027-01-25T05:00:00Z"}
    api.patch_(url, {"start_at": "2027-01-18T12:00:00+05:00"})
    assert api.patch(url, json={"notes": "Тест"}, params=stale).status_code == 404
    assert api.delete(url, params=stale).status_code == 404
    api.delete_(url, params={**stale, "occurrence": "2027-01-25T07:00:00Z"})
    api.delete_(url, params={**stale, "occurrence": "2027-01-25T07:00:00Z"})
    assert starts(span(api, "2027-01-18", "2027-02-02")) == ["2027-01-18T07:00", "2027-02-01T07:00"]


def test_undo_brings_a_changed_day_back_as_it_was(api):
    e = lecture(api, rrule="FREQ=WEEKLY;BYDAY=MO")
    url, day = f"/api/events/{e['id']}", {"occurrence": "2027-01-25T05:00:00Z"}
    api.patch_(url, {"start_at": "2027-01-28T15:00:00+05:00", "location": "Zoom", "notes": "Ссылка"}, params={**day, "scope": "this"})
    before = span(api, "2027-01-18", "2027-02-02")
    api.delete_(url, params={**day, "scope": "this"})
    assert len(span(api, "2027-01-18", "2027-02-02")) == 2
    back = api.post_(f"{url}/restore", params=day)
    assert back["location"] == "Zoom" and back["start_at"].startswith("2027-01-28T10:00")
    assert span(api, "2027-01-18", "2027-02-02") == before
    # Put back by hand, it is a day like the others.
    api.patch_(url, {"start_at": "2027-01-25T10:00:00+05:00", "location": "", "notes": ""}, params={**day, "scope": "this"})
    assert not any(r["changed"] for r in span(api, "2027-01-18", "2027-02-02"))


def test_following_from_the_first_day_means_all(api):
    """The series is entered on a Monday and meets on Wednesdays, so its first day is later than its start."""
    course = api.post_("/api/courses", {"title": "Физика"})
    e = lecture(api, rrule="FREQ=WEEKLY;BYDAY=WE", course_id=course["id"])
    url, first = f"/api/events/{e['id']}", {"scope": "following", "occurrence": "2027-01-20T05:00:00Z"}
    assert api.patch_(url, {"location": "205"}, params=first)["id"] == e["id"]
    assert len(api.get_(f"/api/courses/{course['id']}")["classes"]) == 1, "no empty half is left behind"
    api.delete_(url, params=first)
    assert span(api, "2027-01-18", "2027-03-01") == [] and api.get(url).status_code == 404


def test_delete_following(api):
    e = lecture(api)
    api.delete_(f"/api/events/{e['id']}?scope=following&occurrence=2027-01-27T05:00:00Z")
    assert len(span(api, "2027-01-18", "2027-03-01")) == 3


def test_classes_pause_during_breaks(api):
    term = api.post_("/api/terms", {"name": "Весна", "start_date": MON, "end_date": "2027-05-14",
                                    "breaks": [{"name": "Наурыз", "start": "2027-03-22", "end": "2027-03-26"}]})  # fmt: skip
    c = api.post_("/api/courses", {"title": "Физика", "term_id": term["id"]})
    lecture(api, course_id=c["id"])
    assert span(api, "2027-03-22", "2027-03-27") == []
    assert len(span(api, "2027-03-29", "2027-04-03")) == 2


def test_exam_is_an_event_without_a_second_record(api):
    api.post_("/api/tasks", {"title": "Коллоквиум", "kind": "exam", "due_date": "2027-02-10", "due_time": "14:00", "duration_min": 90, "location": "C1.101"})
    [e] = span(api, "2027-02-10", "2027-02-11")
    assert (e["kind"], e["start_at"][:16], e["end_at"][:16], e["location"]) == ("exam", "2027-02-10T09:00", "2027-02-10T10:30", "C1.101")


def test_invalid_input(api):
    base = {"title": "x", "start_at": f"{MON}T10:00:00+05:00", "end_at": f"{MON}T09:00:00+05:00"}
    assert api.post("/api/events", json=base).status_code == 422
    ok = {**base, "end_at": f"{MON}T11:00:00+05:00"}
    assert api.post("/api/events", json={**ok, "rrule": "FREQ=SECONDLY"}).status_code == 422
    assert api.post("/api/events", json={**ok, "rrule": "garbage"}).status_code == 422
    assert api.post("/api/events", json={**ok, "start_at": f"{MON}T10:00:00"}).status_code == 422


def test_isolation(api, stranger):
    e = lecture(api)
    assert stranger.get(f"/api/events/{e['id']}").status_code == 404
    assert stranger.delete(f"/api/events/{e['id']}").status_code == 404
    assert span(stranger, "2027-01-18", "2027-01-25") == []


def test_private_feed(api):
    lecture(api)
    api.post_("/api/tasks", {"title": "Эссе", "due_date": "2027-01-22"})
    api.post_("/api/tasks", {"title": "Экзамен", "kind": "exam", "due_date": "2027-01-29"})
    api.post_("/api/tasks", {"title": "Контрольная", "kind": "quiz", "due_date": "2027-01-28", "due_time": "10:00", "duration_min": 45})
    url = api.post_("/api/me/calendar-token")["url"].split("/api/", 1)[1]
    body = api.get(f"/api/{url}").text
    assert "BEGIN:VCALENDAR" in body and "SUMMARY:Лекция" in body and "SUMMARY:Срок: Эссе" in body
    assert "SUMMARY:Срок: Экзамен" in body, "an exam without a time is not on the calendar, but it is in the feed"
    assert "SUMMARY:Контрольная" in body and "Срок: Контрольная" not in body
    api.delete_("/api/me/calendar-token")
    assert api.get(f"/api/{url}").status_code == 404
    assert api.get("/api/feed/None.ics").status_code == 404


ICS = """BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//Test//EN
BEGIN:VEVENT
UID:a@x
DTSTAMP:20270101T000000Z
DTSTART;TZID=Asia/Almaty:20270118T180000
DTEND;TZID=Asia/Almaty:20270118T190000
RRULE:FREQ=WEEKLY;COUNT=4
EXDATE;TZID=Asia/Almaty:20270125T180000
SUMMARY:Волейбол
END:VEVENT
BEGIN:VEVENT
UID:a@x
DTSTAMP:20270101T000000Z
RECURRENCE-ID;TZID=Asia/Almaty:20270201T180000
DTSTART;TZID=Asia/Almaty:20270201T200000
DTEND;TZID=Asia/Almaty:20270201T210000
SUMMARY:Волейбол (позже)
LOCATION:Малый зал
END:VEVENT
BEGIN:VEVENT
UID:b@x
DTSTAMP:20270101T000000Z
DTSTART;VALUE=DATE:20270119
SUMMARY:Дедлайн подачи
END:VEVENT
END:VCALENDAR
"""


@pytest.fixture
def ics_server():
    state = {"body": ICS, "status": 200}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(state["status"])
            self.send_header("Content-Type", "text/calendar")
            self.end_headers()
            self.wfile.write(state["body"].encode())

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    state["url"] = f"http://127.0.0.1:{server.server_port}/cal.ics"
    yield state
    server.shutdown()


def test_external_calendar_subscription(api, ics_server):
    s = api.post_("/api/calendar-sources", {"name": "Секция", "url": ics_server["url"], "color": "teal"})
    rows = span(api, "2027-01-18", "2027-02-15")
    timed = [r for r in rows if not r["all_day"]]
    assert starts(timed) == ["2027-01-18T13:00", "2027-02-01T15:00", "2027-02-08T13:00"]
    assert timed[1]["title"] == "Волейбол (позже)" and timed[1]["location"] == "Малый зал" and timed[0]["readonly"] is True
    assert api.patch(f"/api/events/{timed[0]['id']}", json={"title": "x"}).status_code == 409
    ics_server["status"] = 500
    assert api.post_(f"/api/calendar-sources/{s['id']}/sync")["error"] == "calendar_unreachable"
    assert len(span(api, "2027-01-18", "2027-02-15")) == len(rows), "a failed refresh keeps the last good copy"
    api.patch_(f"/api/calendar-sources/{s['id']}", {"enabled": False})
    assert span(api, "2027-01-18", "2027-02-15") == []
    api.delete_(f"/api/calendar-sources/{s['id']}")
    assert api.get_("/api/calendar-sources") == []


@pytest.mark.parametrize("url", ["file:///etc/passwd", "http://169.254.169.254/latest", "http://10.0.0.5/a.ics", "http://[::1]/a.ics", "ftp://x/y"])
def test_internal_addresses_are_refused(api, url):
    r = api.post("/api/calendar-sources", json={"name": "x", "url": url})
    assert r.status_code == 422
    assert api.get_("/api/calendar-sources") == []
