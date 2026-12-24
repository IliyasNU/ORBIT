from __future__ import annotations

import base64
import json
import logging
import os
import stat
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import http_ece
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from py_vapid import Vapid
from sqlalchemy import select, text

from orbit.core.config import settings
from orbit.core.db import SessionLocal, engine
from orbit.modules.accounts.models import LoginSession, User
from orbit.modules.calendar import sources
from orbit.modules.notifications import service, worker
from orbit.modules.notifications.models import Notification, PushSubscription
from orbit.modules.notifications.worker import Schedule, Worker, refresh_calendars, tick
from orbit.modules.planner.models import Proposal

MON = "2027-01-18"


def b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def run(moment: str, schedule: Schedule | None = None) -> None:
    tick(SessionLocal, datetime.fromisoformat(f"{moment}:00+05:00"), schedule)


class Device:
    """A browser together with its push service: keeps the private key and collects what arrives."""

    def __init__(self) -> None:
        self.private = ec.generate_private_key(ec.SECP256R1())
        self.auth = os.urandom(16)
        self.status = 201
        self.headers: list[dict[str, str]] = []
        self.bodies: list[bytes] = []
        device = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                device.headers.append({k.lower(): v for k, v in self.headers.items()})
                device.bodies.append(self.rfile.read(int(self.headers["Content-Length"])))
                self.send_response(device.status)
                if device.status in (301, 302, 307):
                    self.send_header("Location", "/elsewhere")
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *_):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.endpoint = f"http://127.0.0.1:{self.server.server_port}/push/{b64(os.urandom(8))}"

    def subscription(self) -> dict:
        public = self.private.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
        return {"endpoint": self.endpoint, "expirationTime": None, "keys": {"p256dh": b64(public), "auth": b64(self.auth)}}

    def messages(self) -> list[dict]:
        return [
            json.loads(http_ece.decrypt(body, private_key=self.private, auth_secret=self.auth, version="aes128gcm"))
            for body in self.bodies
        ]


@pytest.fixture
def device():
    d = Device()
    yield d
    d.server.shutdown()


@pytest.fixture
def subscribed(api, device):
    api.patch_("/api/me/preferences", {"notifications": {"push": True}})
    api.post_("/api/push/subscribe", device.subscription())
    return api


def remind(api, title: str, moment: str) -> None:
    api.post_("/api/reminders", {"title": title, "remind_at": f"{moment}:00+05:00"})


# --- web push --------------------------------------------------------------------------------------


def test_server_key_is_generated_once_and_kept_private(api):
    key = api.get_("/api/push/key")["key"]
    assert len(base64.urlsafe_b64decode(key + "=")) == 65 and api.get_("/api/push/key")["key"] == key
    assert stat.S_IMODE((settings().data_dir / "vapid.pem").stat().st_mode) == 0o600


def test_message_reaches_the_device_encrypted_and_signed(subscribed, device):
    remind(subscribed, "Позвонить в деканат", f"{MON}T10:00")
    run(f"{MON}T10:00")
    run(f"{MON}T10:01")
    [message] = device.messages()
    assert message["title"] == "Позвонить в деканат" and message["kind"] == "reminder" and message["link"] == "/"
    assert set(message) == {"title", "body", "link", "tag", "kind"} and message["tag"].startswith("reminder:")
    headers = device.headers[0]
    assert headers["content-encoding"] == "aes128gcm" and int(headers["ttl"]) > 0
    assert "деканат".encode() not in device.bodies[0]
    assert Vapid.verify(headers["authorization"]), "signed with the server's key"
    key = headers["authorization"].split("k=")[1]
    assert key == subscribed.get_("/api/push/key")["key"]


def test_push_test_endpoint(api, device):
    assert api.post("/api/push/test").json()["error"]["code"] == "push_not_subscribed"
    api.post_("/api/push/subscribe", device.subscription())
    assert api.post_("/api/push/test") == {"sent": 1, "failed": 0, "removed": 0}
    assert device.messages()[0]["body"] == "Уведомления на этом устройстве работают"
    api.post_("/api/push/unsubscribe", {"endpoint": device.endpoint})
    assert api.post("/api/push/test").status_code == 409


@pytest.mark.parametrize("status", [404, 410])
def test_dead_subscriptions_are_removed(subscribed, device, db, status):
    device.status = status
    assert subscribed.post_("/api/push/test") == {"sent": 0, "failed": 0, "removed": 1}
    assert db.scalar(select(PushSubscription)) is None


def test_temporary_failure_is_retried_while_fresh(subscribed, device):
    remind(subscribed, "Созвон", f"{MON}T10:00")
    device.status = 503
    run(f"{MON}T10:00")
    device.status = 201
    run(f"{MON}T10:01")
    run(f"{MON}T10:02")
    assert len(device.bodies) == 2
    remind(subscribed, "Поздно", f"{MON}T11:00")
    device.status = 503
    run(f"{MON}T11:00")
    device.status = 201
    run(f"{MON}T11:31")
    assert len(device.bodies) == 3, "half an hour later it is no longer worth interrupting"


def test_push_respects_preferences_reading_and_downtime(subscribed, device):
    remind(subscribed, "Пропущенное", f"{MON}T09:00")
    run(f"{MON}T12:00")
    subscribed.at(f"{MON}T12:00:00+05:00")
    assert len(subscribed.get_("/api/notifications")["items"]) == 1 and device.bodies == [], "listed, but not pushed"
    subscribed.patch_("/api/me/preferences", {"notifications": {"push": False}})
    remind(subscribed, "Тихо", f"{MON}T13:00")
    run(f"{MON}T13:00")
    assert device.bodies == []


def test_redirects_are_not_followed(subscribed, device):
    device.status = 307
    assert subscribed.post_("/api/push/test") == {"sent": 0, "failed": 1, "removed": 0}
    assert len(device.bodies) == 1


@pytest.mark.parametrize(
    ("endpoint", "code"),
    [
        ("http://93.184.215.14/push", "invalid_push_endpoint"),
        ("https://10.0.0.7/push", "invalid_push_endpoint"),
        ("https://169.254.169.254/latest", "invalid_push_endpoint"),
        ("https://[::1]/push", "invalid_push_endpoint"),
        ("https://user:pw@93.184.215.14/push", "invalid_push_endpoint"),
        ("file:///etc/passwd", "invalid_push_endpoint"),
        ("https://93.184.215.14:port/push", "invalid_push_endpoint"),
    ],
)
def test_only_public_https_endpoints_are_accepted(api, device, endpoint, code):
    r = api.post("/api/push/subscribe", json={**device.subscription(), "endpoint": endpoint})
    assert r.status_code == 422 and r.json()["error"]["code"] == code


def test_broken_keys_are_refused(api, device):
    sub = device.subscription()
    for keys in ({**sub["keys"], "p256dh": "A" * 87}, {**sub["keys"], "auth": "A" * 30}):
        r = api.post("/api/push/subscribe", json={**sub, "keys": keys})
        assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_push_keys"


def test_a_shared_browser_belongs_to_whoever_used_it_last(api, stranger, device, db):
    api.post_("/api/push/subscribe", device.subscription())
    stranger.post_("/api/push/subscribe", device.subscription())
    [row] = db.scalars(select(PushSubscription)).all()
    assert db.get(User, row.user_id).email == "other@example.com"
    api.post_("/api/push/unsubscribe", {"endpoint": device.endpoint})
    assert len(db.scalars(select(PushSubscription)).all()) == 1, "nobody can unsubscribe someone else"


# --- worker ----------------------------------------------------------------------------------------


def test_one_failing_user_does_not_stop_the_others(api, stranger, monkeypatch, caplog):
    for client in (api, stranger):
        remind(client, "Личное напоминание", f"{MON}T10:00")
    with SessionLocal() as db:
        broken = db.scalar(select(User.id).where(User.email == "aidana@example.com"))
    original = service.generate

    def generate(db, user, *args):
        if user.id == broken:
            db.execute(text("select cast(:secret as integer)"), {"secret": "Личное напоминание"})
        return original(db, user, *args)

    monkeypatch.setattr(service, "generate", generate)
    with caplog.at_level(logging.ERROR, logger="orbit.worker"):
        run(f"{MON}T10:00")
    assert [n["title"] for n in stranger.at(f"{MON}T10:00:00+05:00").get_("/api/notifications")["items"]] == ["Личное напоминание"]
    assert api.at(f"{MON}T10:00:00+05:00").get_("/api/notifications")["items"] == []
    [record] = caplog.records
    assert str(broken) in record.getMessage() and "DataError" in record.getMessage()
    assert "Личное" not in caplog.text and "aidana" not in caplog.text
    monkeypatch.undo()
    run(f"{MON}T10:01")
    assert len(api.get_("/api/notifications")["items"]) == 1, "caught up on the next round"


def planned_week(api) -> str:
    task = api.post_("/api/tasks", {"title": "Курсовая", "due_date": "2027-01-25", "estimate_min": 240})
    api.post_(f"/api/plan/proposals/{api.post_('/api/plan/propose', {})['id']}/apply")
    return task["id"]


def test_autopilot_repairs_the_plan_and_says_so(api):
    api.patch_("/api/me/preferences", {"planning": {"autopilot": "auto"}, "notifications": {"digest": False, "deadlines": False}})
    planned_week(api)
    blocks = api.get_("/api/blocks", params={"start": f"{MON}T00:00:00+05:00", "end": "2027-02-01T00:00:00+05:00"})
    hit = blocks[1]
    api.post_("/api/events", {"title": "Врач", "start_at": hit["start_at"], "end_at": hit["end_at"]})
    schedule = Schedule()
    run(f"{MON}T03:00", schedule)
    assert api.get_("/api/notifications")["items"] == [], "nobody looks at the plan at night"
    run(f"{MON}T08:20", schedule)
    [n] = [n for n in api.at(f"{MON}T08:21:00+05:00").get_("/api/notifications")["items"] if n["kind"] == "plan"]
    assert n["title"] == "План подправлен" and n["body"].startswith(("Перенесено", "Добавлено"))
    proposal = n["meta"]["proposal_id"]
    assert n["link"] == f"/plan?proposal={proposal}"
    assert api.get_("/api/plan/status")["suggestion"] == "none"
    run(f"{MON}T08:40", schedule)
    with SessionLocal() as db:
        assert len(db.scalars(select(Proposal)).all()) == 2, "a plan that is in order is left alone"
    assert api.post_(f"/api/plan/proposals/{proposal}/undo")["status"] == "undone"


def test_plan_is_not_touched_without_autopilot_or_during_a_break(api):
    planned_week(api)
    run("2027-01-20T09:00")
    api.patch_("/api/me/preferences", {"planning": {"autopilot": "auto"}})
    with SessionLocal() as db:
        db.execute(text("update login_sessions set last_used_at = now() - interval '1 year'"))
        db.commit()
    run("2027-01-30T09:00")
    with SessionLocal() as db:
        assert len(db.scalars(select(Proposal)).all()) == 1


def test_calendars_are_refreshed_every_hour(api, monkeypatch):
    calls: list[str] = []

    def fetch(url, etag=""):
        calls.append(url)
        if "broken" in url and len(calls) > 2:
            raise RuntimeError("unexpected")
        return b"BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:x\r\nEND:VCALENDAR\r\n", ""

    monkeypatch.setattr(sources, "fetch", fetch)
    for name in ("good", "broken"):
        api.post_("/api/calendar-sources", {"name": name, "url": f"https://example.com/{name}.ics"})
    calls.clear()
    calls += ["", ""]

    def refresh(moment):
        refresh_calendars(SessionLocal, datetime.fromisoformat(f"{MON}T{moment}:00+05:00"))

    refresh("08:30")
    assert len(calls) == 2, "fresh enough"
    refresh("09:00")
    refresh("09:01")
    assert sorted(calls[2:]) == ["https://example.com/broken.ics", "https://example.com/good.ics"]
    states = {s["name"]: s["error"] for s in api.get_("/api/calendar-sources")}
    assert states == {"good": "", "broken": "not_a_calendar"}


def test_a_slow_calendar_does_not_hold_up_reminders(api, monkeypatch):
    waiting, let_go = threading.Event(), threading.Event()
    with SessionLocal() as db:
        db.add(sources.CalendarSource(user_id=db.scalar(select(User.id)), name="x", url="https://example.com/a.ics"))
        db.commit()

    def fetch(url, etag=""):
        waiting.set()
        let_go.wait(20)
        return None, ""

    rounds: list[float] = []
    monkeypatch.setattr(sources, "fetch", fetch)
    monkeypatch.setattr(worker, "tick", lambda *_: rounds.append(time.monotonic()))
    w = Worker(interval=0.05)
    w.start()
    try:
        assert waiting.wait(10)
        before = len(rounds)
        time.sleep(0.5)
        assert len(rounds) - before >= 3, "the rounds go on while the download hangs"
    finally:
        let_go.set()
        w.stop()


def test_housekeeping_runs_daily(api):
    task = api.post_("/api/tasks", {"title": "Старое"})
    api.delete_(f"/api/tasks/{task['id']}")
    schedule = Schedule()
    run(f"{MON}T09:00", schedule)
    assert len(api.get_("/api/trash")) == 1
    run("2027-02-20T09:00", schedule)
    with SessionLocal() as db:
        assert db.scalar(text("select count(*) from tasks")) == 0


def test_only_one_worker_works_at_a_time(api, monkeypatch):
    rounds: list[str] = []
    monkeypatch.setattr(worker, "tick", lambda *_: rounds.append(threading.current_thread().name))
    first, second = Worker(interval=0.05), Worker(interval=0.05)
    first.start()
    first.start()
    while not rounds:
        time.sleep(0.01)
    leader = rounds[0]
    second.start()
    time.sleep(0.3)
    second.stop()
    assert len(rounds) > 2 and set(rounds) == {leader}
    first.stop()
    count = len(rounds)
    second.start()
    while len(rounds) == count:
        time.sleep(0.01)
    second.stop()
    with engine.connect() as conn:
        held = "select count(*) from pg_locks l join pg_database d on d.oid = l.database where locktype = 'advisory' and d.datname = current_database()"
        assert conn.scalar(text(held)) == 0


def test_worker_survives_a_failing_round(monkeypatch):
    rounds: list[int] = []

    def broken(*_):
        rounds.append(1)
        raise RuntimeError("boom")

    monkeypatch.setattr(worker, "tick", broken)
    w = Worker(interval=0.01)
    w.start()
    deadline = time.monotonic() + 5
    while len(rounds) < 3 and time.monotonic() < deadline:
        time.sleep(0.01)
    w.stop()
    assert len(rounds) >= 3


def test_notification_rows_are_unique_per_occasion(api, db):
    remind(api, "Раз", f"{MON}T10:00")
    threads = [threading.Thread(target=run, args=(f"{MON}T10:00",)) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(db.scalars(select(Notification)).all()) == 1
    assert db.scalar(select(LoginSession)) is not None
