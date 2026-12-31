"""Who changed what: the one place that every open client listens to, and that integrations can listen to as well.

Whatever is written through a session is collected and announced together with the commit. The database carries the
announcement (NOTIFY), so there is none for a change that was rolled back, and it reaches all server processes.
It names tables, never content: whoever cares asks the API, which knows who may see what.
"""

from __future__ import annotations

import json
import logging
import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass

import psycopg
from sqlalchemy import event, func, select
from sqlalchemy.orm import ORMExecuteState, Session

from .db import engine

log = logging.getLogger("orbit.changes")

CHANNEL = "orbit_changes"
# Announcements were missed, for instance while the database restarted: anything may have changed.
EVERYTHING = "*"
RETRY_S = 2


@dataclass(frozen=True)
class Change:
    user_id: uuid.UUID | None  # None: concerns everybody
    tables: frozenset[str]
    client: str = ""  # the window that made the change; it knows already

    def concerns(self, user_id: uuid.UUID) -> bool:
        return self.user_id in (None, user_id)


Listener = Callable[[Change], None]


# --- collecting ------------------------------------------------------------------------------------


def made_by(db: Session, user_id: uuid.UUID, client: str = "") -> None:
    """Whose changes this session writes. Needed where rows do not name their owner."""
    db.info["changes_by"] = (user_id, client)


def _note(db: Session, user_id: uuid.UUID | None, table: str) -> None:
    if user_id is not None:
        db.info.setdefault("changes", {}).setdefault(user_id, set()).add(table)


def author(db: Session) -> tuple[uuid.UUID | None, str]:
    return db.info.get("changes_by", (None, ""))


@event.listens_for(Session, "after_flush")
def _rows(db: Session, _context: object) -> None:
    for row in (*db.new, *db.deleted, *(x for x in db.dirty if db.is_modified(x))):
        table = row.__tablename__
        _note(db, row.id if table == "users" else getattr(row, "user_id", None) or author(db)[0], table)


@event.listens_for(Session, "do_orm_execute")
def _statements(state: ORMExecuteState) -> None:
    if state.is_insert or state.is_update or state.is_delete:
        _note(state.session, author(state.session)[0], state.statement.table.name)


@event.listens_for(Session, "before_commit")
def _announce(db: Session) -> None:
    db.flush()
    client = author(db)[1]
    for user_id, tables in db.info.pop("changes", {}).items():
        message = json.dumps({"user": str(user_id), "tables": sorted(tables), "client": client})
        db.execute(select(func.pg_notify(CHANNEL, message)))


@event.listens_for(Session, "after_rollback")
def _forget(db: Session) -> None:
    db.info.pop("changes", None)


# --- listening -------------------------------------------------------------------------------------


class _Ear:
    """One connection and one thread per process, however many windows are open. Begins with the first listener."""

    def __init__(self) -> None:
        self._listeners: set[Listener] = set()
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._hears = threading.Event()

    def add(self, listener: Listener) -> Callable[[], None]:
        with self._lock:
            self._listeners.add(listener)
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, name="orbit-changes", daemon=True)
                self._thread.start()

        def remove() -> None:
            with self._lock:
                self._listeners.discard(listener)

        return remove

    def wait(self, timeout: float) -> bool:
        return self._hears.wait(timeout)

    def _tell(self, change: Change) -> None:
        with self._lock:
            listeners = list(self._listeners)
        for listener in listeners:
            try:
                listener(change)
            except Exception as exc:  # one listener must not silence the others
                log.error("a listener failed: %s", type(exc).__name__)

    def _run(self) -> None:
        address = engine.url.set(drivername="postgresql").render_as_string(hide_password=False)
        pause = threading.Event()
        interrupted = False
        while True:
            try:
                with psycopg.connect(address, autocommit=True, keepalives_idle=30) as conn:
                    conn.execute(f"listen {CHANNEL}")
                    self._hears.set()
                    if interrupted:
                        self._tell(Change(None, frozenset({EVERYTHING})))
                    for note in conn.notifies():
                        self._tell(_read(note.payload))
            except psycopg.Error as exc:
                log.warning("listening for changes was interrupted: %s", type(exc).__name__)
            self._hears.clear()
            interrupted = True
            pause.wait(RETRY_S)


def _read(payload: str) -> Change:
    message = json.loads(payload)
    return Change(uuid.UUID(message["user"]), frozenset(message["tables"]), message["client"])


_ear = _Ear()


def subscribe(listener: Listener) -> Callable[[], None]:
    """Call `listener` after every change in any process, from a thread of its own; it has to return quickly.
    Gives the function that ends it."""
    return _ear.add(listener)


def listening(timeout: float = 5) -> bool:
    """Whether changes made from now on will be heard."""
    return _ear.wait(timeout)
