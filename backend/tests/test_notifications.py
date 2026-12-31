from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from orbit.core.db import SessionLocal
from orbit.modules.notifications.language import Lang
from orbit.modules.notifications.worker import Schedule, tick

MON = "2027-01-18"


def run(moment: str, schedule: Schedule | None = None) -> None:
    tick(SessionLocal, datetime.fromisoformat(f"{moment}:00+05:00"), schedule)


def inbox(api, moment: str | None = None, kind: str | None = None) -> list[dict]:
    if moment:
        api.at(f"{moment}:00+05:00")
    rows = api.get_("/api/notifications")["items"]
    return [r for r in rows if kind is None or r["kind"] == kind]


def titles(rows: list[dict]) -> list[str]:
    return [r["title"] for r in rows]


def plain(text: str) -> str:
    return text.replace("\u00a0", " ")


def event(api, title: str, start: str, end: str, **kw) -> dict:
    return api.post_("/api/events", {"title": title, "start_at": f"{start}:00+05:00", "end_at": f"{end}:00+05:00", **kw})


def prefer(api, **kw) -> None:
    api.patch_("/api/me/preferences", {"notifications": kw})


# --- wording ---------------------------------------------------------------------------------------


def test_russian_plurals_and_dates():
    ru, en = Lang("ru"), Lang("en")
    assert [ru.count(n, "task") for n in (1, 2, 5, 11, 12, 21, 22, 25, 111)] == [
        "1 задача", "2 задачи", "5 задач", "11 задач", "12 задач", "21 задача", "22 задачи", "25 задач", "111 задач",
    ]  # fmt: skip
    assert [en.count(n, "class") for n in (1, 2)] == ["1 class", "2 classes"]
    assert [plain(ru.duration(m)) for m in (0, 45, 60, 150)] == ["0 мин", "45 мин", "1 ч", "2 ч 30 мин"]
    assert ru.join(["а", "б", "в"]) == "а, б и в" and en.join(["a", "b"]) == "a and b"
    monday = datetime(2027, 1, 18).date()
    assert ru.full_date(monday, monday) == "понедельник, 18 января"
    assert ru.day(monday + timedelta(days=4), monday) == "пт, 22 января"
    assert ru.date(monday.replace(year=2028), monday) == "18 января 2028"
    assert ru.rule("FREQ=WEEKLY;BYDAY=MO,WE") == "каждую неделю: пн, ср"
    assert ru.rule("FREQ=WEEKLY;INTERVAL=2;BYDAY=FR") == "раз в 2 недели: пт"
    assert ru.rule("FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR;UNTIL=20270430T185959Z") == "по будням до 30.04.2027"
    assert en.rule("FREQ=DAILY;COUNT=3") == "every day, 3 times"


# --- morning digest --------------------------------------------------------------------------------


def busy_monday(api) -> None:
    event(api, "Матан", f"{MON}T10:00", f"{MON}T11:15", kind="class")
    event(api, "Физика", f"{MON}T12:00", f"{MON}T13:15", kind="class")
    event(api, "Созвон", f"{MON}T18:00", f"{MON}T18:30", kind="meeting")
    task = api.post_("/api/tasks", {"title": "ДЗ 1", "due_date": MON})
    api.post_("/api/tasks", {"title": "Эссе", "due_date": "2027-01-19"})
    api.post_("/api/tasks", {"title": "Нескоро", "due_date": "2027-02-19"})
    api.post_("/api/blocks", {"task_id": task["id"], "start_at": f"{MON}T14:00:00+05:00", "end_at": f"{MON}T16:30:00+05:00"})


def test_digest_says_what_the_day_holds(api):
    busy_monday(api)
    run(f"{MON}T08:29")
    assert inbox(api, f"{MON}T08:29") == []
    run(f"{MON}T08:30")
    [n] = inbox(api, f"{MON}T08:30")
    assert (n["kind"], n["title"], n["link"]) == ("digest", "Понедельник, 18 января", "/")
    assert plain(n["body"]) == (
        "2 занятия и 1 событие, начало в 10:00. По плану 2 ч 30 мин работы. Сроки: ДЗ 1 (сегодня), Эссе (завтра)."
    )
    run(f"{MON}T08:31")
    run(f"{MON}T09:10")
    assert len(inbox(api, f"{MON}T09:10")) == 1


def test_digest_in_english(api):
    api.patch_("/api/me/preferences", {"locale": "en"})
    busy_monday(api)
    run(f"{MON}T08:30")
    [n] = inbox(api, f"{MON}T08:30")
    assert n["title"] == "Monday, 18 January"
    assert plain(n["body"]) == (
        "2 classes and 1 event, starting at 10:00. 2 h 30 min of planned work. Due: ДЗ 1 (today), Эссе (tomorrow)."
    )


def test_digest_needs_something_to_say_and_is_considered_once(api):
    schedule = Schedule()
    run(f"{MON}T08:29", schedule)
    run(f"{MON}T08:30", schedule)
    assert inbox(api, f"{MON}T08:30") == []
    busy_monday(api)
    run(f"{MON}T09:15", schedule)
    assert inbox(api, f"{MON}T09:15") == [], "a task added after breakfast does not trigger a morning message"


def test_downtime_brings_a_late_digest_but_no_flood(api):
    busy_monday(api)
    run(f"{MON}T11:20")
    [n] = inbox(api, f"{MON}T11:20")
    assert n["kind"] == "digest" and "1 занятие и 1 событие, начало в 12:00" in n["body"], "only what is still ahead"
    api.patch_("/api/me/preferences", {"notifications": {"digest_time": "08:15"}})
    run("2027-01-19T11:16")
    assert len(inbox(api, "2027-01-19T11:16")) == 1, "three hours is the limit"


# --- events and blocks -----------------------------------------------------------------------------


def test_event_is_announced_shortly_before(api):
    e = event(api, "Матан", f"{MON}T10:00", f"{MON}T11:15", kind="class", location="C1.101", rrule="FREQ=WEEKLY;BYDAY=MO,WE")
    run(f"{MON}T09:49")
    assert inbox(api, f"{MON}T09:49", "event") == []
    run(f"{MON}T09:50")
    run(f"{MON}T09:55")
    [n] = inbox(api, f"{MON}T09:55", "event")
    assert (n["title"], n["body"], n["link"]) == ("Матан", "10:00–11:15 · C1.101", f"/plan?date={MON}")
    run(f"{MON}T10:20")
    assert len(inbox(api, f"{MON}T10:20", "event")) == 1, "nothing about something that has begun"
    api.delete_(f"/api/events/{e['id']}?scope=this&occurrence=2027-01-20T05:00:00Z")
    run("2027-01-20T09:50")
    assert len(inbox(api, "2027-01-20T09:50", "event")) == 1, "a cancelled class stays silent"


def test_moved_event_is_announced_again(api):
    e = event(api, "Встреча", f"{MON}T10:00", f"{MON}T11:00")
    run(f"{MON}T09:50")
    api.patch_(f"/api/events/{e['id']}", {"start_at": f"{MON}T15:00:00+05:00"})
    run(f"{MON}T14:50")
    assert [n["body"] for n in inbox(api, f"{MON}T14:50", "event")] == ["15:00–16:00", "10:00–11:00"]


def test_exam_that_is_done_is_not_announced(api):
    data = {"kind": "exam", "due_date": MON, "duration_min": 60}
    ahead = api.post_("/api/tasks", {"title": "Коллоквиум", "due_time": "12:00", **data})
    done = api.post_("/api/tasks", {"title": "Мидтерм", "due_time": "12:00", **data})
    api.post_(f"/api/tasks/{done['id']}/complete")
    run(f"{MON}T11:50")
    [n] = inbox(api, f"{MON}T11:50", "event")
    assert n["title"] == "Коллоквиум" and n["link"] == f"/tasks?task={ahead['id']}"


def test_quiet_hours_let_only_real_commitments_through(api):
    event(api, "Поезд", "2027-01-19T05:40", "2027-01-19T06:40")
    event(api, "Пробежка", "2027-01-19T08:05", "2027-01-19T08:40")
    event(api, "Сбор", "2027-01-20T08:00", "2027-01-20T09:00")
    run("2027-01-19T05:30")
    assert titles(inbox(api, "2027-01-19T05:30")) == ["Поезд"], "it starts during quiet hours, so the user has to be up"
    run("2027-01-19T07:55")
    assert len(inbox(api, "2027-01-19T07:55")) == 1
    run("2027-01-19T08:00")
    assert titles(inbox(api, "2027-01-19T08:00")) == ["Пробежка", "Поезд"], "postponed to the end of quiet hours"
    run("2027-01-20T07:50")
    assert "Сбор" in titles(inbox(api, "2027-01-20T07:50")), "waiting would have made it too late"


def test_blocks_are_announced_only_on_request(api):
    task = api.post_("/api/tasks", {"title": "ДЗ 1"})
    api.post_("/api/blocks", {"task_id": task["id"], "start_at": f"{MON}T14:00:00+05:00", "end_at": f"{MON}T15:00:00+05:00"})
    run(f"{MON}T14:00")
    assert inbox(api, f"{MON}T14:00") == []
    prefer(api, blocks=True)
    run(f"{MON}T14:01")
    [n] = inbox(api, f"{MON}T14:01")
    assert (n["kind"], n["title"], n["body"]) == ("block", "ДЗ 1", "По плану: 14:00–15:00")
    late = {"task_id": task["id"], "start_at": f"{MON}T23:00:00+05:00", "end_at": f"{MON}T23:30:00+05:00"}
    api.post_("/api/blocks", late)
    run(f"{MON}T23:00")
    run("2027-01-19T08:00")
    assert len(inbox(api, "2027-01-19T08:00")) == 1, "a block during quiet hours is not worth waking anyone"


def test_time_for_an_exam_is_announced_as_preparation(api):
    prefer(api, blocks=True)
    quiz = api.post_("/api/tasks", {"title": "Quiz 1", "kind": "quiz", "due_date": "2027-01-21", "due_time": "09:00"})
    api.post_("/api/blocks", {"task_id": quiz["id"], "start_at": f"{MON}T14:00:00+05:00", "end_at": f"{MON}T15:00:00+05:00"})
    run(f"{MON}T14:01")
    assert [n["title"] for n in inbox(api, f"{MON}T14:01") if n["kind"] == "block"] == ["Подготовка: Quiz 1"]


# --- deadlines and review --------------------------------------------------------------------------


def test_deadline_is_mentioned_once_and_only_while_open(api):
    prefer(api, digest=False)
    a = api.post_("/api/tasks", {"title": "ДЗ 3", "due_date": "2027-01-21", "estimate_min": 120})
    b = api.post_("/api/tasks", {"title": "Отчёт", "due_date": "2027-01-21"})
    api.post_(f"/api/tasks/{b['id']}/complete")
    c = api.post_("/api/tasks", {"title": "Старое", "due_date": "2027-01-21"})
    api.delete_(f"/api/tasks/{c['id']}")
    schedule = Schedule()
    for minute in ("09:59", "10:00", "10:01", "10:20"):
        run(f"2027-01-19T{minute}", schedule)
    [n] = inbox(api, "2027-01-19T10:20")
    assert (n["kind"], n["title"], n["link"]) == ("deadline", "ДЗ 3", f"/tasks?task={a['id']}")
    assert plain(n["body"]) == "Через 2 дня, 21 января · осталось около 2 ч · пока не в плане"
    api.patch_(f"/api/tasks/{a['id']}", {"due_date": "2027-01-25"})
    run("2027-01-23T10:00", schedule)
    assert len(inbox(api, "2027-01-23T10:00")) == 2, "a new date is a new deadline"


def test_quiet_hours_shift_deadlines_to_their_end(api):
    prefer(api, digest=False, quiet_start="23:00", quiet_end="11:00")
    api.post_("/api/tasks", {"title": "ДЗ 3", "due_date": "2027-01-21"})
    run("2027-01-19T10:05")
    assert inbox(api, "2027-01-19T10:05") == []
    run("2027-01-19T11:00")
    assert titles(inbox(api, "2027-01-19T11:00")) == ["ДЗ 3"]


def test_daily_cap_spares_events_and_reminders(api):
    prefer(api, daily_cap=2)
    for i in range(4):
        api.post_("/api/tasks", {"title": f"ДЗ {i}", "due_date": "2027-01-21"})
    event(api, "Матан", "2027-01-19T10:10", "2027-01-19T11:00")
    api.post_("/api/reminders", {"title": "Позвонить", "remind_at": "2027-01-19T10:00:00+05:00"})
    run("2027-01-19T08:30")
    run("2027-01-19T10:00")
    kinds = [n["kind"] for n in inbox(api, "2027-01-19T10:00")]
    assert sorted(kinds) == ["deadline", "digest", "event", "reminder"]


@pytest.mark.parametrize(("first", "evening"), [(1, "2027-01-24"), (7, "2027-01-23")])
def test_weekly_review_on_the_last_evening(api, first, evening):
    api.patch_("/api/me/preferences", {"week_start": first, "notifications": {"digest": False, "deadlines": False}})
    done = api.post_("/api/tasks", {"title": "ДЗ 1"})["id"]
    api.post_("/api/tasks", {"title": "ДЗ 2", "due_date": "2027-01-27"})
    api.at("2027-01-19T12:00:00+05:00").post_(f"/api/tasks/{done}/complete")
    api.post_("/api/open")
    day = datetime.fromisoformat(evening)
    for back in (1, 0):
        run(f"{(day - timedelta(days=back)):%Y-%m-%d}T18:00")
    [n] = inbox(api, f"{evening}T18:01")
    assert (n["kind"], n["title"], n["link"]) == ("review", "Неделя заканчивается", "/review")
    assert n["body"] == "Сделано: 1 задача · на следующей неделе 1 срок"


def test_an_empty_week_needs_no_review(api):
    run("2027-01-24T18:00")
    assert inbox(api, "2027-01-24T18:00") == []


# --- people who are away, switches -----------------------------------------------------------------


def test_only_exams_and_own_reminders_reach_someone_on_a_break(api):
    api.post_("/api/tasks", {"title": "Эссе", "due_date": "2027-02-03"})
    api.post_("/api/tasks", {"title": "Финал", "kind": "exam", "due_date": "2027-02-03", "due_time": "12:00", "duration_min": 90})
    event(api, "Лекция", "2027-02-01T10:10", "2027-02-01T11:00")
    api.post_("/api/reminders", {"title": "Продлить визу", "remind_at": "2027-02-01T10:00:00+05:00"})
    run("2027-02-01T08:30")
    run("2027-02-01T10:00")
    run("2027-02-03T11:50")
    assert titles(inbox(api, "2027-02-03T11:50")) == ["Финал", "Финал", "Продлить визу"]


def test_an_app_that_stays_open_does_not_count_as_absence(api):
    api.at("2027-01-31T20:00:00+05:00").get_("/api/today")
    api.post_("/api/tasks", {"title": "Эссе", "due_date": "2027-02-01"})
    run("2027-02-01T08:30")
    assert [n["kind"] for n in inbox(api, "2027-02-01T08:30")] == ["digest"]


def test_switched_off_means_silence_except_for_own_reminders(api):
    prefer(api, enabled=False)
    busy_monday(api)
    api.post_("/api/reminders", {"title": "Позвонить", "remind_at": f"{MON}T09:50:00+05:00"})
    run(f"{MON}T08:30")
    run(f"{MON}T09:50")
    assert [n["kind"] for n in inbox(api, f"{MON}T09:50")] == ["reminder"]


# --- the list --------------------------------------------------------------------------------------


def test_reading_and_deleting(api, stranger):
    for hour in (9, 10, 11):
        api.post_("/api/reminders", {"title": f"в {hour}", "remind_at": f"{MON}T{hour:02}:00:00+05:00"})
        run(f"{MON}T{hour:02}:00")
    api.at(f"{MON}T11:00:00+05:00")
    out = api.get_("/api/notifications")
    assert out["unread"] == 3 and titles(out["items"]) == ["в 11", "в 10", "в 9"]
    older = api.get_("/api/notifications", params={"before": out["items"][0]["deliver_at"], "limit": 1})
    assert titles(older["items"]) == ["в 10"]
    first = out["items"][0]["id"]
    assert stranger.at(f"{MON}T11:00:00+05:00").get_("/api/notifications") == {"items": [], "unread": 0}
    assert stranger.post_("/api/notifications/read", {"ids": [first]}) == {"unread": 0}
    assert stranger.delete(f"/api/notifications/{first}").status_code == 404
    assert api.post_("/api/notifications/read", {"ids": [first]}) == {"unread": 2}
    assert api.post_("/api/open")["unread"] == 2
    assert api.post_("/api/notifications/read", {"all": True}) == {"unread": 0}
    api.delete_(f"/api/notifications/{first}")
    assert titles(api.get_("/api/notifications")["items"]) == ["в 10", "в 9"]


# --- reminders -------------------------------------------------------------------------------------


def test_reminder_crud(api, stranger):
    task = api.post_("/api/tasks", {"title": "Эссе", "due_date": "2027-01-22", "due_time": "18:00"})
    r = api.post_("/api/reminders", {"task_id": task["id"], "remind_at": "2027-01-21T12:00:00+05:00"})
    assert (r["subject"], r["before_min"], r["fired_at"]) == ("Эссе", None, None)
    other = api.post_("/api/reminders", {"title": "Купить билеты", "remind_at": "2027-01-20T12:00:00+05:00"})
    assert [x["id"] for x in api.get_("/api/reminders")] == [other["id"], r["id"]]
    assert [x["id"] for x in api.get_("/api/reminders", params={"task_id": task["id"]})] == [r["id"]]
    r = api.patch_(f"/api/reminders/{r['id']}", {"before_min": 60})
    assert datetime.fromisoformat(r["remind_at"]) == datetime.fromisoformat("2027-01-22T17:00:00+05:00")
    for method in ("PATCH", "DELETE"):
        assert stranger.request(method, f"/api/reminders/{r['id']}", json={"title": "x"}).status_code == 404
    assert stranger.post("/api/reminders", json={"task_id": task["id"], "before_min": 5}).status_code == 404
    assert stranger.get("/api/reminders", params={"task_id": task["id"]}).status_code == 404
    api.delete_(f"/api/reminders/{r['id']}")
    assert [x["id"] for x in api.get_("/api/reminders")] == [other["id"]]


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"remind_at": "2027-01-20T12:00:00+05:00"}, "reminder_needs_subject"),
        ({"title": "x", "remind_at": "2027-01-17T12:00:00+05:00"}, "reminder_in_past"),
        ({"title": "x", "before_min": 10}, "reminder_needs_time"),
        ({"title": "x"}, "validation"),
        ({"title": "x", "remind_at": "2027-01-20T12:00:00"}, "validation"),
    ],
)
def test_reminder_validation(api, body, code):
    r = api.post("/api/reminders", json=body)
    assert r.status_code == 422 and r.json()["error"]["code"] == code


def test_relative_reminder_follows_the_deadline(api):
    task = api.post_("/api/tasks", {"title": "Эссе", "due_date": "2027-01-22"})
    undated = api.post_("/api/tasks", {"title": "Когда-нибудь"})
    r = api.post("/api/reminders", json={"task_id": undated["id"], "before_min": 60})
    assert r.json()["error"]["code"] == "reminder_needs_deadline"
    api.post_("/api/reminders", {"task_id": task["id"], "before_min": 1440})
    prefer(api, digest=False, deadlines=False)
    api.patch_(f"/api/tasks/{task['id']}", {"due_date": "2027-01-26", "due_time": "15:00"})
    run("2027-01-21T09:00")
    assert inbox(api, "2027-01-21T09:00") == [], "the deadline has moved, and the reminder with it"
    run("2027-01-25T15:00")
    [n] = inbox(api, "2027-01-25T15:00")
    assert (n["title"], n["body"]) == ("Эссе", "Срок: завтра, 15:00")
    assert api.get_("/api/reminders") == []


def test_reminder_before_every_occurrence_of_a_series(api):
    prefer(api, events=False, digest=False)
    e = event(api, "Матан", "2027-01-20T10:00", "2027-01-20T11:15", rrule="FREQ=WEEKLY;BYDAY=WE", location="C1")
    r = api.post_("/api/reminders", {"event_id": e["id"], "before_min": 60})
    run("2027-01-20T09:00")
    run("2027-01-20T09:01")
    [n] = inbox(api, "2027-01-20T09:01")
    assert (n["title"], n["body"]) == ("Матан", "10:00–11:15 · C1")
    [later] = api.get_("/api/reminders")
    assert later["id"] == r["id"] and later["remind_at"].startswith("2027-01-27T04:00")
    api.at("2027-01-21T12:00:00+05:00")
    api.patch_(f"/api/events/{e['id']}?scope=all&occurrence=2027-01-27T05:00:00Z", {"start_at": "2027-01-26T18:00:00+05:00"})
    run("2027-01-26T17:00")
    assert len(inbox(api, "2027-01-26T17:00")) == 2, "the series moved to Tuesday evening"


def test_reminders_ignore_quiet_hours_and_finished_things(api):
    task = api.post_("/api/tasks", {"title": "Сдать", "due_date": "2027-01-20"})
    api.post_("/api/reminders", {"task_id": task["id"], "remind_at": f"{MON}T23:30:00+05:00"})
    api.post_("/api/reminders", {"title": "Выключить плиту", "remind_at": f"{MON}T23:30:00+05:00"})
    api.post_(f"/api/tasks/{task['id']}/complete")
    run(f"{MON}T23:30")
    assert titles(inbox(api, f"{MON}T23:30")) == ["Выключить плиту"]
    assert api.get_("/api/reminders") == []


def test_opening_the_app_catches_up_on_reminders(api):
    task = api.post_("/api/tasks", {"title": "Сдать анкету", "due_date": "2027-01-18", "due_time": "16:00"})
    api.post_("/api/reminders", {"task_id": task["id"], "before_min": 60})
    api.at("2027-01-18T14:59:00+05:00")
    assert api.post_("/api/open")["unread"] == 0
    api.at("2027-01-18T15:00:30+05:00")
    assert api.post_("/api/open")["unread"] == 1 and api.post_("/api/open")["unread"] == 1
    (row,) = api.get_("/api/notifications")["items"]
    assert "Сдать анкету" in row["title"] + row["body"]
