"""What one window changes reaches the others."""

from __future__ import annotations

import asyncio
import json
import queue
import re
import uuid
from datetime import datetime
from pathlib import Path

import pytest
from conftest import NOW
from sqlalchemy import text

from orbit.core import changes
from orbit.core.db import Base, SessionLocal, engine
from orbit.core.deps import COOKIE
from orbit.modules.areas.models import Area
from orbit.modules.live import router as live
from orbit.modules.notifications import worker


class Ear:
    def __init__(self) -> None:
        self.heard: queue.Queue[changes.Change] = queue.Queue()
        self.stop = changes.subscribe(self.heard.put)
        assert changes.listening()

    def next(self) -> changes.Change:
        return self.heard.get(timeout=5)

    def everything(self) -> list[changes.Change]:
        """All that was announced so far; the last word is our own."""
        end = uuid.uuid4()
        with engine.begin() as c:
            message = json.dumps({"user": str(end), "tables": [], "client": ""})
            c.execute(text("select pg_notify(:channel, :message)"), {"channel": changes.CHANNEL, "message": message})
        out: list[changes.Change] = []
        while (change := self.next()).user_id != end:
            out.append(change)
        return out


@pytest.fixture
def ear():
    ear = Ear()
    ear.everything()
    yield ear
    ear.stop()


def user_id(api) -> uuid.UUID:
    return uuid.UUID(api.get_("/api/me")["id"])


def test_a_change_names_its_tables_its_owner_and_its_window(api, ear):
    me = user_id(api)
    ear.everything()
    api.post_("/api/tasks", {"title": "Прочитать главу"}, headers={"X-Orbit-Client": "window-1"})
    [change] = ear.everything()
    assert (change.user_id, change.client) == (me, "window-1")
    assert "tasks" in change.tables


def test_changes_without_loaded_rows_are_announced_too(api, ear):
    me = user_id(api)
    api.post_("/api/tasks", {"title": "Прочитать главу"})
    ear.everything()
    api.ok("DELETE", "/api/portability/workspace", json={"confirm": "delete"})
    assert any("tasks" in c.tables and c.user_id == me for c in ear.everything())


def test_reading_and_failing_announce_nothing(api, ear):
    """Windows read again after an announcement. If reading announced something, two of them would never come to rest."""
    api.post_("/api/imports/sample")
    ear.everything()
    paths = [r.path for r in api.app.routes if "GET" in getattr(r, "methods", ()) and r.path.startswith("/api/")]
    for path in paths:
        if "{" not in path and path != "/api/live":
            api.get(path)
    assert api.patch(f"/api/tasks/{uuid.uuid4()}", json={"title": "?"}).status_code == 404
    assert ear.everything() == []


def test_a_change_taken_back_is_not_announced(api, ear):
    me = user_id(api)
    ear.everything()
    with SessionLocal() as db:
        db.add(Area(user_id=me, name="Спорт", color="teal", icon="circle"))
        db.flush()
        db.rollback()
        db.commit()
    assert ear.everything() == []


def test_the_worker_announces_what_it_does(api, ear):
    api.post_("/api/events", {"title": "Врач", "start_at": "2027-01-18T08:05:00+05:00", "end_at": "2027-01-18T09:00:00+05:00"})
    ear.everything()
    worker.tick(SessionLocal, datetime.fromisoformat(NOW))
    assert any("notifications" in c.tables for c in ear.everything())


def follow(api, act, count: int) -> list[tuple[str, dict]]:
    """Opens the stream, calls `act` once it is there and gives the next events."""
    me, token = user_id(api), api.cookies[COOKIE]

    async def run() -> list[tuple[str, dict]]:
        stream, out = live._follow(me, token), []
        try:
            async with asyncio.timeout(10):
                async for part in stream:
                    lines = dict(line.split(": ", 1) for line in part.strip().splitlines() if not line.startswith(":"))
                    if "event" not in lines:
                        continue
                    out.append((lines["event"], json.loads(lines["data"])))
                    if lines["event"] == "hello":
                        await asyncio.to_thread(act)
                    if len(out) == count:
                        break
        finally:
            await stream.aclose()
        return out

    return asyncio.run(run())


def test_a_window_hears_the_changes_of_its_account_only(api, stranger):
    def act() -> None:
        stranger.post_("/api/tasks", {"title": "Чужое"}, headers={"X-Orbit-Client": "stranger"})
        api.post_("/api/tasks", {"title": "Моё"}, headers={"X-Orbit-Client": "phone"})

    hello, (name, news) = follow(api, act, 2)
    assert hello == ("hello", {})
    assert name == "change" and news["client"] == "phone" and "tasks" in news["tables"]


def test_the_stream_ends_with_the_session(api):
    events = follow(api, lambda: api.post_("/api/auth/logout"), 10)
    assert events[0][0] == "hello"
    assert len(events) < 10, "the stream has to end by itself"


def test_only_for_those_who_are_signed_in(api):
    api.cookies.clear()
    assert api.get("/api/live").status_code == 401


def test_missed_announcements_mean_that_anything_may_have_changed(api, ear, monkeypatch):
    monkeypatch.setattr(changes, "RETRY_S", 0.05)
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
        c.execute(text("select pg_terminate_backend(pid) from pg_stat_activity where datname = current_database() and query = :q"), {"q": f"listen {changes.CHANNEL}"})  # fmt: skip
    change = ear.next()
    assert change.tables == {changes.EVERYTHING} and change.concerns(user_id(api))


def test_the_interface_knows_every_table():
    """`SHOWN_IN` in lib/live.ts tells a window what to load again. An unknown table would reload everything each time."""
    source = (Path(__file__).resolve().parents[2] / "frontend/src/lib/live.ts").read_text()
    known = set(re.findall(r"^  ([a-z_]+): ", source[source.index("SHOWN_IN") : source.index("const NEVER")], re.M))
    assert known == set(Base.metadata.tables)
