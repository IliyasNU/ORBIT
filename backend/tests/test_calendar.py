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
