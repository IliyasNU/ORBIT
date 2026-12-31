"""Background work: notifications, quiet plan repairs, calendar refreshes and housekeeping.

`tick` does one round and is a plain function of the database and the time. `Worker` repeats it in a daemon thread;
with several server processes a database lock makes sure that only one of them works.
"""

from __future__ import annotations

import logging
import random
import threading
import time
import traceback
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import Connection, or_, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from orbit.core import changes, clock
from orbit.core.db import SessionLocal, engine, one_at_a_time
from orbit.modules.accounts.models import User
from orbit.modules.accounts.service import AWAY_AFTER
from orbit.modules.accounts.service import prefs as user_prefs
from orbit.modules.calendar import sources
from orbit.modules.calendar.models import CalendarSource
from orbit.modules.planner import service as planner

from . import cleanup, push, service

log = logging.getLogger("orbit.worker")

INTERVAL_S = 30
REPAIR_EVERY = timedelta(minutes=10)
REFRESH_EVERY = timedelta(minutes=60)
CLEAN_EVERY = timedelta(hours=24)
# Slow push services may delay a round by this much; the rest is picked up by the next one.
PUSH_BUDGET_S = 20
# Calendars of people who stopped using the app are left alone.
DORMANT = timedelta(days=30)
LOCK_ID = 0x4F52_4249_5457_4B52

DbFactory = Callable[[], Session]


@dataclass
class Schedule:
    """What the running worker has already done. With a fresh one every job is due."""

    seen: dict[uuid.UUID, datetime] = field(default_factory=dict)  # last successful round per user
    drift: dict[uuid.UUID, str] = field(default_factory=dict)  # plan issues that a repair has already dealt with
    repaired: datetime | None = None
    cleaned: datetime | None = None


def tick(db_factory: DbFactory, now: datetime, schedule: Schedule | None = None) -> None:
    schedule = schedule or Schedule()
    token = clock.set_now(now)
    try:
        with db_factory() as db:
            users = list(db.scalars(select(User.id)))
        # A slow push service must not hold up the same people every time.
        random.shuffle(users)
        stop_pushing = time.monotonic() + PUSH_BUDGET_S
        for user_id in users:
            _for_user(db_factory, user_id, "notifications", lambda db, user: _notify(db, user, now, schedule, stop_pushing))
        if _is_due(schedule.repaired, now, REPAIR_EVERY):
            schedule.repaired = now
            for user_id in users:
                _for_user(db_factory, user_id, "plan repair", lambda db, user: _repair(db, user, now, schedule))
        if _is_due(schedule.cleaned, now, CLEAN_EVERY):
            schedule.cleaned = now
            _guarded("cleanup", lambda: _clean(db_factory))
    finally:
        clock.reset_now(token)


def _is_due(last: datetime | None, now: datetime, every: timedelta) -> bool:
    return last is None or now - last >= every


def _for_user(db_factory: DbFactory, user_id: uuid.UUID, job: str, work: Callable[[Session, User], None]) -> None:
    """One person's problem stays theirs: own session, own transaction, own failure."""

    def run() -> None:
        with db_factory() as db:
            if user := db.get(User, user_id):
                changes.made_by(db, user_id)
                work(db, user)

    _guarded(f"{job} for user {user_id}", run)


def _guarded(job: str, run: Callable[[], None]) -> bool:
    try:
        run()
        return True
    except Exception as exc:
        # Only the type and the place: messages of database errors contain the values, that is, personal content.
        log.error("%s failed: %s", job, _place(exc))
        return False


def _place(exc: BaseException) -> str:
    frames = traceback.extract_tb(exc.__traceback__)[-4:]
    return f"{type(exc).__name__} at " + " > ".join(f"{Path(f.filename).name}:{f.lineno}" for f in frames)


# --- jobs ------------------------------------------------------------------------------------------


def _notify(db: Session, user: User, now: datetime, schedule: Schedule, stop_pushing: float) -> None:
    service.generate(db, user, now, schedule.seen.get(user.id))
    db.commit()
    schedule.seen[user.id] = now
    if time.monotonic() < stop_pushing:
        push.deliver(db, user, now)
        db.commit()


def _repair(db: Session, user: User, now: datetime, schedule: Schedule) -> None:
    prefs = user_prefs(user)
    if prefs.planning.autopilot != "auto" or now - (user.last_active_at or user.created_at) > AWAY_AFTER:
        return
    if service.is_quiet(now.astimezone(clock.zone(prefs.timezone)), prefs.notifications):
        return  # the plan is put in order in the morning, together with the message about it
    status = planner.plan_status(db, user)
    if schedule.drift.get(user.id) == status.signature:
        return
    one_at_a_time(db, user.id)
    proposal = planner.auto_repair(db, user)
    if proposal:
        service.plan_repaired(db, user, proposal, now)
        status = planner.plan_status(db, user)
    db.commit()
    schedule.drift[user.id] = status.signature


def refresh_calendars(db_factory: DbFactory, now: datetime, stopping: threading.Event | None = None) -> None:
    """Download subscribed calendars that are due. The servers of others can be slow, so this runs beside the rounds."""
    token = clock.set_now(now)
    try:
        with db_factory() as db:
            due = db.execute(
                select(CalendarSource.id, CalendarSource.user_id)
                .join(User, User.id == CalendarSource.user_id)
                .where(
                    CalendarSource.enabled,
                    or_(CalendarSource.synced_at.is_(None), CalendarSource.synced_at <= now - REFRESH_EVERY),
                    or_(User.last_active_at.is_(None), User.last_active_at > now - DORMANT),
                )
                .order_by(CalendarSource.synced_at.nulls_first())
            ).all()
        for source_id, user_id in due:
            if stopping and stopping.is_set():
                break
            if not _guarded(f"calendar refresh for user {user_id}", lambda: _refresh(db_factory, source_id)):  # noqa: B023
                _guarded(f"calendar bookkeeping for user {user_id}", lambda: _set_failed(db_factory, source_id, now))  # noqa: B023
    finally:
        clock.reset_now(token)


def _refresh(db_factory: DbFactory, source_id: uuid.UUID) -> None:
    with db_factory() as db:
        source = db.get(CalendarSource, source_id)
        if source and (user := db.get(User, source.user_id)):
            changes.made_by(db, user.id)
            sources.sync(db, user, source)
            db.commit()


def _set_failed(db_factory: DbFactory, source_id: uuid.UUID, now: datetime) -> None:
    """A calendar that cannot be processed is tried again in an hour, not on every tick."""
    with db_factory() as db:
        if source := db.get(CalendarSource, source_id):
            source.synced_at, source.error = now, "not_a_calendar"
            db.commit()


def _clean(db_factory: DbFactory) -> None:
    with db_factory() as db:
        cleanup.run(db)


# --- thread ----------------------------------------------------------------------------------------


class _Leadership:
    """A session-level database lock, held on its own connection for as long as this process works."""

    def __init__(self) -> None:
        self._conn: Connection | None = None

    def hold(self) -> bool:
        try:
            if self._conn is not None:
                self._conn.execute(text("select 1"))  # the lock lives exactly as long as this connection
                return True
            self._conn = engine.connect().execution_options(isolation_level="AUTOCOMMIT")
            if self._conn.scalar(text("select pg_try_advisory_lock(:id)"), {"id": LOCK_ID}):
                return True
            self._conn.close()
            self._conn = None
        except SQLAlchemyError:
            self._drop()
        return False

    def release(self) -> None:
        if self._conn is not None:
            try:
                self._conn.execute(text("select pg_advisory_unlock(:id)"), {"id": LOCK_ID})
            except SQLAlchemyError:
                self._drop()
            else:
                self._conn.close()
                self._conn = None

    def _drop(self) -> None:
        """Forget a broken connection; the server frees its lock."""
        if self._conn is not None:
            self._conn.invalidate()
            self._conn.close()
            self._conn = None


class Worker:
    def __init__(self, interval: float = INTERVAL_S, db_factory: DbFactory = SessionLocal):
        self._interval = interval
        self._db_factory = db_factory
        self._stopping = threading.Event()
        self._thread: threading.Thread | None = None
        self._calendars: threading.Thread | None = None

    def start(self) -> None:
        if self._thread is None:
            self._stopping.clear()
            self._thread = threading.Thread(target=self._run, name="orbit-worker", daemon=True)
            self._thread.start()

    def stop(self, timeout: float = 5) -> None:
        self._stopping.set()
        if self._thread is not None:
            self._thread.join(timeout)
            self._thread = None

    def _run(self) -> None:
        schedule, lead = Schedule(), _Leadership()
        while not self._stopping.is_set():
            started = time.monotonic()
            if lead.hold():
                self._refresh()
                _guarded("tick", lambda: tick(self._db_factory, clock.now(), schedule))  # noqa: B023
            else:
                schedule = Schedule()
            self._stopping.wait(max(0.05, self._interval - (time.monotonic() - started)))
        lead.release()

    def _refresh(self) -> None:
        """At most one download at a time, however long it takes."""
        if self._calendars is None or not self._calendars.is_alive():

            def run() -> None:
                _guarded("calendar refresh", lambda: refresh_calendars(self._db_factory, clock.now(), self._stopping))

            self._calendars = threading.Thread(target=run, name="orbit-calendars", daemon=True)
            self._calendars.start()
