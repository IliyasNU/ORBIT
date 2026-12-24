"""What the independent security review found, as tests: other people's rows, changes made twice, hostile servers and sizes."""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import socket
import threading
import time
import uuid
import zipfile
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from conftest import NOW, Api, signup
from sqlalchemy import func, select

from orbit.core import clock, outbound, rrules
from orbit.core.config import _persistent_secret, settings
from orbit.core.db import SessionLocal
from orbit.core.errors import OrbitError
from orbit.core.security import Slots
from orbit.main import app
from orbit.modules.accounts.models import LoginSession, User
from orbit.modules.assistant.models import Action
from orbit.modules.calendar import sources
from orbit.modules.notifications import cleanup
from orbit.modules.notifications.models import PushSubscription
from orbit.modules.planner.models import PlanBlock, TimeEntry
from orbit.modules.work.models import Task


def count(model) -> int:
    with SessionLocal() as db:
        return db.scalar(select(func.count()).select_from(model)) or 0


def at_once(*calls) -> list[int]:
    """Status codes of requests that start at the same moment."""
    start, out = threading.Barrier(len(calls)), [0] * len(calls)

    def run(i: int) -> None:
        start.wait()
        out[i] = calls[i]().status_code

    threads = [threading.Thread(target=run, args=(i,)) for i in range(len(calls))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return out


def second_tab(api: Api) -> Api:
    tab = Api(app)
    tab.headers.update(api.headers)
    tab.cookies.update(api.cookies)
    return tab


# --- somebody else's rows ----------------------------------------------------------------------------


def restored_action(api: Api, undo: list[dict], **tables) -> uuid.UUID:
    """An archive edited by hand: it contains an applied action with undo data of the attacker's choice."""
    conversation, action = str(uuid.uuid4()), str(uuid.uuid4())
    rows = {
        "conversations": [{"id": conversation, "title": "x"}],
        "assistant_actions": [{"id": action, "conversation_id": conversation, "tool": "x", "status": "applied", "undo": undo, "preview": {"title": "x"}, "result": {}}],
        **tables,
    }
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("orbit.json", json.dumps({"format": "orbit", "version": 1, "files": {}, "profile": {}, "tables": rows}))
    api.post_("/api/portability/restore", files={"file": ("a.zip", out.getvalue(), "application/zip")})
    with SessionLocal() as db:
        return db.scalar(select(Action.id).where(Action.user_id == uuid.UUID(api.get_("/api/me")["id"])))


def test_undo_data_from_an_archive_cannot_open_another_account(api, stranger):
    victim = stranger.get_("/api/me")["id"]
    row = {
        "id": str(uuid.uuid4()), "user_id": victim, "token_hash": hashlib.sha256(b"planted").hexdigest(), "user_agent": "x",
        "last_used_at": NOW, "expires_at": "2030-01-01T00:00:00+00:00",
    }  # fmt: skip
    action = restored_action(api, [{"op": "deleted", "table": "login_sessions", "row": row}, {"op": "deleted", "table": "nothing", "row": {}}])
    api.post_(f"/api/assistant/actions/{action}/undo")
    intruder = Api(app).at(NOW)
    intruder.cookies.set("orbit_session", "planted")
    assert intruder.get("/api/me").status_code == 401


def test_undo_data_from_an_archive_cannot_touch_rows_of_others(api, stranger):
    victim = stranger.get_("/api/me")["id"]
    task = stranger.post_("/api/tasks", {"title": "Чужое"})
    page = stranger.post_("/api/pages", {"title": "Чужая"})
    other = stranger.post_("/api/courses", {"title": "Чужой курс"})
    mine = api.post_("/api/tasks", {"title": "Моё"})
    action = restored_action(api, [
        {"op": "changed", "table": "tasks", "key": [task["id"]], "before": {"title": "взломано"}, "after": {"title": "Чужое"}},
        {"op": "changed", "table": "tasks", "key": [mine["id"]], "before": {"course_id": other["id"], "user_id": victim, "title": "Было"},
         "after": {"course_id": None, "user_id": None, "title": "Моё"}},
        {"op": "created", "table": "tasks", "key": [task["id"]]},
        {"op": "page_created", "id": page["id"]},
        {"op": "page_extended", "id": page["id"], "blocks": []},
        {"op": "deleted", "table": "tasks", "row": {"id": str(uuid.uuid4()), "user_id": victim, "title": "Подброшено", "kind": "task", "status": "todo"}},
    ])  # fmt: skip
    api.post_(f"/api/assistant/actions/{action}/undo")
    assert [t["title"] for t in stranger.get_("/api/tasks")] == ["Чужое"]
    assert stranger.get_(f"/api/pages/{page['id']}")["title"] == "Чужая"
    assert api.get_(f"/api/tasks/{mine['id']}")["title"] == "Было"
    assert api.get_(f"/api/tasks/{mine['id']}")["course_id"] is None
    assert "Подброшено" in [t["title"] for t in api.get_("/api/tasks")], "it lands with the person who undid it"


# --- the same change twice ---------------------------------------------------------------------------


def test_a_plan_is_applied_once(api):
    for n in range(4):
        api.post_("/api/tasks", {"title": f"Задача {n}", "due_date": "2027-01-22", "estimate_min": 90})
    p = api.post_("/api/plan/propose", {})
    tabs = [second_tab(api) for _ in range(4)]
    codes = at_once(*(lambda t=t: t.post(f"/api/plan/proposals/{p['id']}/apply") for t in tabs))
    assert sorted(codes) == [200, 409, 409, 409]
    assert count(PlanBlock) == len(p["blocks"])


def test_work_is_finished_once(api):
    task = api.post_("/api/tasks", {"title": "Раз в неделю", "due_date": "2027-01-18", "estimate_min": 60, "rrule": "FREQ=WEEKLY"})
    block = api.post_("/api/blocks", {"task_id": task["id"], "start_at": "2027-01-18T09:00:00+05:00", "end_at": "2027-01-18T10:00:00+05:00"})
    tabs = [second_tab(api) for _ in range(4)]
    at_once(*(lambda t=t: t.post(f"/api/blocks/{block['id']}/done", json={"complete_task": True}) for t in tabs))
    assert (count(TimeEntry), count(Task)) == (1, 2)


def test_the_clock_runs_once(api):
    task = api.post_("/api/tasks", {"title": "Фокус"})
    tabs = [second_tab(api) for _ in range(4)]
    at_once(*(lambda t=t: t.post("/api/focus/start", json={"task_id": task["id"]}) for t in tabs))
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(TimeEntry).where(TimeEntry.ended_at.is_(None))) == 1


def test_only_one_account_is_the_first(monkeypatch):
    monkeypatch.setattr(settings(), "signup", "first")
    people = [Api(app).at(NOW) for _ in range(4)]
    codes = at_once(*(
        lambda i=i, c=c: c.post("/api/auth/register", json={"email": f"p{i}@example.com", "password": "correct horse battery", "name": "x"})
        for i, c in enumerate(people)
    ))  # fmt: skip
    assert sorted(codes) == [201, 403, 403, 403]
    assert count(User) == 1


# --- trash -------------------------------------------------------------------------------------------


def purge(after_days: int) -> None:
    token = clock.set_now(datetime.fromisoformat(NOW) + timedelta(days=after_days))
    with SessionLocal() as db:
        cleanup.run(db)
    clock.reset_now(token)


@pytest.mark.parametrize("kind", ["courses", "projects"])
def test_what_was_taken_out_of_the_trash_stays(api, kind):
    parent = api.post_(f"/api/{kind}", {"title": "Физика"})
    ref = {"courses": "course_id", "projects": "project_id"}[kind]
    kept, gone = (api.post_("/api/tasks", {"title": t, ref: parent["id"]}) for t in ("Лаба", "Эссе"))
    child = api.post_("/api/tasks", {"title": "Шаг", "parent_id": kept["id"]})
    api.delete_(f"/api/{kind}/{parent['id']}")
    api.post_("/api/tasks/restore", {"ids": [kept["id"], child["id"]]})
    purge(31)
    assert api.get(f"/api/{kind}/{parent['id']}").status_code == 404
    assert api.get_(f"/api/tasks/{kept['id']}")[ref] is None
    assert api.get_(f"/api/tasks/{child['id']}")["parent_id"] == kept["id"]
    assert api.get(f"/api/tasks/{gone['id']}").status_code == 404
    assert count(Task) == 2


# --- repeats -----------------------------------------------------------------------------------------


@pytest.mark.parametrize("rule", ["FREQ=DAILY;INTERVAL=0", "FREQ=DAILY;BYMONTH=2;BYMONTHDAY=30", "FREQ=DAILY;BYHOUR=1,2,3", "FREQ=MINUTELY", "FREQ=WEEKLY;COUNT=0"])
def test_rules_that_never_end_or_never_begin_are_refused(api, rule):
    body = {"title": "x", "start_at": "2027-01-18T10:00:00+05:00", "end_at": "2027-01-18T11:00:00+05:00", "rrule": rule}
    assert api.post("/api/events", json=body).status_code == 422


def test_stored_rules_are_checked_as_well():
    """Restored archives do not pass through the validation of requests."""
    start = datetime(2027, 1, 18, 5, tzinfo=UTC)
    began = time.perf_counter()
    for rule in ("FREQ=DAILY;INTERVAL=0", "FREQ=SECONDLY", "nonsense", "DTSTART:20270101T000000Z\nRRULE:FREQ=SECONDLY"):
        assert rrules.occurrences(rule, start, "Asia/Almaty", start, start + timedelta(days=30)) == [start]
        assert rrules.next_after(rule, start.replace(tzinfo=None), start.replace(tzinfo=None), "Asia/Almaty") is None
    assert rrules.occurrences("FREQ=DAILY;INTERVAL=7;BYDAY=TU", start, "UTC", start, start + timedelta(days=30)) == []
    assert time.perf_counter() - began < 1


def test_a_series_that_is_cut_keeps_its_length(api):
    e = api.post_("/api/events", {"title": "Курс", "start_at": "2027-01-18T10:00:00+05:00", "end_at": "2027-01-18T11:00:00+05:00", "rrule": "FREQ=WEEKLY;COUNT=10"})
    api.patch_(f"/api/events/{e['id']}?scope=following&occurrence=2027-02-15T10:00:00%2B05:00", {"location": "ауд. 5"})
    rows = api.get_("/api/events?start=2027-01-01T00:00:00Z&end=2027-12-31T00:00:00Z")
    assert len(rows) == 10
    assert [r["location"] for r in rows] == [""] * 4 + ["ауд. 5"] * 6


def test_cancelled_dates_move_with_the_series(api):
    e = api.post_("/api/events", {"title": "Курс", "start_at": "2027-01-18T10:00:00+05:00", "end_at": "2027-01-18T11:00:00+05:00", "rrule": "FREQ=WEEKLY"})
    api.delete_(f"/api/events/{e['id']}?scope=this&occurrence=2027-01-25T10:00:00%2B05:00")
    api.patch_(f"/api/events/{e['id']}?scope=all&occurrence=2027-01-18T10:00:00%2B05:00", {"start_at": "2027-01-18T12:00:00+05:00", "end_at": "2027-01-18T13:00:00+05:00"})
    rows = api.get_("/api/events?start=2027-01-18T00:00:00Z&end=2027-02-09T00:00:00Z")
    assert [r["start_at"][:16] for r in rows] == ["2027-01-18T07:00", "2027-02-01T07:00", "2027-02-08T07:00"]


# --- calendars of others -----------------------------------------------------------------------------


def serve(respond) -> str:
    """A server that hands every connection to `respond`. Returns its address."""
    server = socket.create_server(("127.0.0.1", 0))

    def loop() -> None:
        while True:
            conn, _ = server.accept()
            threading.Thread(target=respond, args=(conn,), daemon=True).start()

    threading.Thread(target=loop, daemon=True).start()
    return f"http://127.0.0.1:{server.getsockname()[1]}/a.ics"


def test_a_server_that_trickles_is_given_up(monkeypatch):
    def respond(conn: socket.socket) -> None:
        conn.recv(4096)
        try:
            for byte in b"HTTP/1.1 200 OK\r\nX-Slow: " + b"x" * 500:
                conn.sendall(bytes([byte]))
                time.sleep(0.1)
        except OSError:
            pass

    monkeypatch.setattr(sources, "FETCH_S", 1)
    began = time.perf_counter()
    with pytest.raises(OrbitError, match="calendar_unreachable"):
        sources.fetch(serve(respond))
    assert time.perf_counter() - began < 3


def test_a_packed_calendar_cannot_fill_the_memory():
    body = gzip.compress(b"BEGIN:VCALENDAR\r\n" + b"\0" * 60_000_000)

    def respond(conn: socket.socket) -> None:
        conn.recv(4096)
        conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Encoding: gzip\r\nContent-Length: %d\r\n\r\n" % len(body) + body)

    with pytest.raises(OrbitError, match="calendar_too_large"):
        sources.fetch(serve(respond))


def test_the_checked_address_is_the_one_that_is_contacted(monkeypatch):
    """A name that is public when it is checked and internal a moment later."""
    contacted: list[str] = []
    answers = iter(["93.184.215.14", "127.0.0.1"])
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (next(answers), 80))])

    def connect(self, host, *_):
        contacted.append(host)
        raise httpx.httpcore.ConnectError("no network in tests") if hasattr(httpx, "httpcore") else outbound.httpcore.ConnectError("no network in tests")

    monkeypatch.setattr(outbound.httpcore.SyncBackend, "connect_tcp", connect)
    with pytest.raises(OrbitError, match="calendar_unreachable"):
        sources.fetch("http://rebind.example/a.ics")
    assert contacted == ["93.184.215.14"]


@pytest.mark.parametrize("address", ["10.0.0.1", "169.254.169.254", "100.64.0.1", "::1", "::ffff:10.0.0.1", "64:ff9b::a00:1", "::a00:1", "fec0::1", "fe80::1%eth0", "2002:a00:1::", "fd00::1", "ff02::1", "0.0.0.0"])
def test_internal_addresses(address):
    assert not outbound.is_public(address)


@pytest.mark.parametrize("address", ["8.8.8.8", "::ffff:8.8.8.8", "64:ff9b::808:808", "2606:4700::1111"])
def test_public_addresses(address):
    assert outbound.is_public(address)


def test_one_strange_event_does_not_spoil_a_calendar(api, db):
    def event(uid: str, *lines: str) -> str:
        return "\r\n".join(["BEGIN:VEVENT", f"UID:{uid}", f"SUMMARY:{uid}", *lines, "END:VEVENT"])

    body = "\r\n".join([
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:x",
        event("doubled", "DTSTART:20270118T090000Z", "DTEND:20270118T100000Z", "RRULE:FREQ=DAILY;COUNT=5", "EXDATE:20270119T090000Z,20270119T090000Z"),
        event("ancient", "DTSTART;VALUE=DATE:00010101", "RRULE:FREQ=YEARLY"),
        event("endless", "DTSTART:20270118T120000Z", "DTEND:20270118T130000Z", "RRULE:FREQ=DAILY;INTERVAL=0"),
        "END:VCALENDAR", "",
    ])  # fmt: skip
    url = serve(lambda c: (c.recv(4096), c.sendall(b"HTTP/1.1 200 OK\r\nConnection: close\r\nContent-Length: %d\r\n\r\n" % len(body) + body.encode())))
    api.post_("/api/calendar-sources", {"name": "x", "url": url, "color": "teal"})
    rows = api.get_("/api/events?start=2027-01-18T00:00:00Z&end=2027-01-30T00:00:00Z")
    assert sorted(r["title"] for r in rows) == ["doubled"] * 4 + ["endless"]


# --- limits ------------------------------------------------------------------------------------------


def test_large_bodies_are_refused_before_anyone_reads_them():
    c = Api(app).at(NOW)
    big = b'{"email":"a@b","password":"' + b"x" * 9_000_000 + b'"}'
    for kind in ("application/json", "multipart/form-data; boundary=x"):
        r = c.post("/api/auth/login", content=big, headers={"content-type": kind})
        assert (r.status_code, r.json()["error"]["code"]) == (413, "request_too_large")
    r = c.post("/api/auth/login", content=iter([b"x" * 1_000_000] * 12), headers={"content-type": "application/json"})
    assert r.status_code in (400, 413), "without a declared length it is counted on the way"


def test_uploads_are_not_received_from_strangers():
    sent: list[int] = []

    def body():
        for _ in range(20):
            sent.append(1)
            yield b"x" * 500_000

    r = Api(app).at(NOW).post("/api/files", content=body(), headers={"content-type": "multipart/form-data; boundary=x"})
    assert r.status_code == 401


def test_an_archive_of_empty_things_is_refused(api):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
        z.writestr("orbit.json", b'{"format":"orbit","version":1,"files":{},"tables":{"tasks":[' + b"{}," * 3_000_000 + b"{}]}}")
    r = api.post("/api/portability/restore", files={"file": ("a.zip", out.getvalue(), "application/zip")})
    assert (r.status_code, r.json()["error"]["params"]["reason"]) == (422, "too_large")


def test_a_stranger_who_guesses_does_not_lock_out_the_owner(api):
    def client(address: str) -> Api:
        c = Api(app, client=(address, 50000)).at(NOW)
        return c

    guess = {"email": "aidana@example.com", "password": "wrong"}
    codes = [client("203.0.113.9").post("/api/auth/login", json=guess).status_code for _ in range(10)]
    assert codes == [401] * 8 + [429] * 2
    assert client("198.51.100.7").post("/api/auth/login", json={**guess, "password": "correct horse battery"}).status_code == 200


def test_the_password_cannot_be_guessed_through_account_deletion(api):
    codes = [api.post("/api/me/delete", json={"password": f"wrong {i}"}).status_code for i in range(10)]
    assert codes == [400] * 8 + [429] * 2


def test_slots():
    slots = Slots(2)
    with slots.take("a") as one, slots.take("a") as two, slots.take("a") as three, slots.take("b") as other:
        assert (one, two, three, other) == (True, True, False, True)
    with slots.take("a") as again:
        assert again


# --- devices and keys --------------------------------------------------------------------------------


def test_a_device_that_is_signed_out_gets_no_more_messages(api):
    def subscribe(client: Api, n: int) -> None:
        with SessionLocal() as db:
            token = hashlib.sha256(client.cookies["orbit_session"].encode()).hexdigest()
            session = db.scalar(select(LoginSession).where(LoginSession.token_hash == token))
            db.add(PushSubscription(user_id=session.user_id, session_id=session.id, endpoint=f"https://push.example/{n}", p256dh="x", auth="y"))
            db.commit()

    phone = Api(app).at(NOW)
    phone.post_("/api/auth/login", {"email": "aidana@example.com", "password": "correct horse battery"})
    subscribe(api, 1)
    subscribe(phone, 2)
    assert count(PushSubscription) == 2
    api.post_("/api/me/password", {"current": "correct horse battery", "new": "another long password"})
    assert count(PushSubscription) == 1
    api.post_("/api/auth/logout")
    assert count(PushSubscription) == 0


def test_a_page_that_hides_its_origin_cannot_write(api):
    assert api.post("/api/tasks", json={"title": "x"}, headers={"Origin": "null"}).status_code == 403
    assert api.post("/api/tasks", json={"title": "x"}, headers={"Origin": "null", "Sec-Fetch-Site": "cross-site"}).status_code == 403


def test_an_empty_key_is_not_a_key(tmp_path):
    (tmp_path / "secret.key").write_text("")
    with pytest.raises(RuntimeError, match="empty"):
        _persistent_secret(tmp_path / "secret.key")
    (tmp_path / "secret.key").unlink()
    assert len(_persistent_secret(tmp_path / "secret.key")) > 40


def test_whole_days_in_the_feed_survive_a_clock_change():
    api = signup("berlin@example.com")
    api.patch_("/api/me/preferences", {"timezone": "Europe/Berlin"})
    api.post_("/api/events", {"title": "Дежурство", "all_day": True, "start_at": "2027-03-28T00:00:00+01:00", "end_at": "2027-03-29T00:00:00+02:00", "rrule": "FREQ=WEEKLY;COUNT=3"})
    url = api.post_("/api/me/calendar-token")["url"]
    text = api.get(url[url.index("/api/") :]).text
    days = [(e.split("DTSTART;VALUE=DATE:")[1][:8], e.split("DTEND;VALUE=DATE:")[1][:8]) for e in text.split("BEGIN:VEVENT")[1:]]
    assert days == [("20270328", "20270329"), ("20270404", "20270405"), ("20270411", "20270412")]
