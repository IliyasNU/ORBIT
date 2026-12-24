"""Undo for assistant actions.

While an action runs, every row it creates, changes or deletes is recorded, no matter which service does it. So a tool
cannot forget a side effect, such as the calendar time that is freed when a task is finished. Taking an action back
restores what is still as the action left it; whatever the user has changed since then stays.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any

from sqlalchemy import event, inspect, select
from sqlalchemy.orm import Mapper, ORMExecuteState, Session
from sqlalchemy.orm.attributes import PASSIVE_NO_INITIALIZE, get_history

from orbit.core import clock
from orbit.core.db import Base, SoftDelete
from orbit.modules.accounts.models import User
from orbit.modules.notifications.models import Notification
from orbit.modules.pages import service as pages
from orbit.modules.pages.models import Page, PageVersion
from orbit.modules.planner import service as planner
from orbit.modules.planner.models import PlanBlock, Proposal, TimeEntry
from orbit.modules.work.models import Task
from orbit.modules.work.service import delete_tasks, refresh_spent

from .models import Action, Conversation, Message

Step = dict[str, Any]

# Bookkeeping, and things that have an undo of their own.
_IGNORED = (Action, Conversation, Message, Notification, Page, PageVersion, Proposal, User)
_STAMPS = ("created_at", "updated_at")


class Recorder:
    """Notes all changes made through a session while it is active."""

    def __init__(self, db: Session):
        self._db = db
        self._created: dict[tuple[str, ...], None] = {}
        self._changed: dict[tuple[str, ...], tuple[dict[str, Any], dict[str, Any]]] = {}
        self._deleted: dict[tuple[str, ...], dict[str, Any]] = {}

    def __enter__(self) -> Recorder:
        self._db.flush()
        event.listen(self._db, "after_flush", self._after_flush)
        event.listen(self._db, "do_orm_execute", self._on_execute)
        return self

    def __exit__(self, failed: object, *_: object) -> None:
        try:
            if failed is None:
                self._db.flush()
        finally:
            event.remove(self._db, "after_flush", self._after_flush)
            event.remove(self._db, "do_orm_execute", self._on_execute)

    def _after_flush(self, session: Session, _context: Any) -> None:
        for row in session.new:
            if not isinstance(row, _IGNORED):
                self._created[_key(row)] = None
        for row in session.dirty:
            if not isinstance(row, _IGNORED) and _key(row) not in self._created:
                self._note_change(row)
        for row in session.deleted:
            if not isinstance(row, _IGNORED):
                self._note_deletion(row)

    def _note_change(self, row: Any) -> None:
        before, after = self._changed.setdefault(_key(row), ({}, {}))
        for column in _columns(row):
            history = get_history(row, column, PASSIVE_NO_INITIALIZE)
            if history.has_changes() and column not in _STAMPS:
                before.setdefault(column, _dump(history.deleted[0]) if history.deleted else None)
                after[column] = _dump(history.added[0]) if history.added else None

    def _note_deletion(self, row: Any) -> None:
        key = _key(row)
        if key in self._created:
            del self._created[key]
            return
        before, _ = self._changed.pop(key, ({}, {}))
        self._deleted[key] = {c: _dump(getattr(row, c)) for c in _columns(row) if c not in _STAMPS} | before

    def _on_execute(self, state: ORMExecuteState) -> None:
        """Bulk deletes bypass the unit of work, so the rows are read before they disappear."""
        mapper = state.bind_mapper
        if state.is_delete and mapper and not issubclass(mapper.class_, _IGNORED):
            condition = state.statement.whereclause  # type: ignore[attr-defined]
            for row in self._db.scalars(select(mapper.class_).where(condition)).all():
                self._note_deletion(row)

    def steps(self) -> list[Step]:
        changed = [
            {"op": "changed", "table": key[0], "key": list(key[1:]), "before": before, "after": after}
            for key, (before, after) in self._changed.items()
            if before != after
        ]
        return [
            *({"op": "created", "table": key[0], "key": list(key[1:])} for key in self._created),
            *changed,
            *({"op": "deleted", "table": key[0], "row": row} for key, row in self._deleted.items()),
        ]


# --- taking back -----------------------------------------------------------------------------------


def revert(db: Session, user: User, steps: list[Step]) -> None:
    """Restore the state before an action, leaving alone what has been changed again since."""
    now = clock.now()
    logged: set[uuid.UUID] = set()
    order = {t.name: i for i, t in enumerate(Base.metadata.sorted_tables)}
    for step in sorted((s for s in steps if s["op"] == "deleted"), key=lambda s: order[s["table"]]):
        _insert_again(db, step, now)
    for step in steps:
        match step["op"]:
            case "changed":
                _restore(db, step)
            case "plan":
                planner.undo(db, user, db.get_one(Proposal, uuid.UUID(step["id"])))
            case "page_created":
                page = db.get(Page, uuid.UUID(step["id"]))
                if page and page.deleted_at is None:
                    pages.trash(db, [page.id])
            case "page_extended":
                _remove_blocks(db, step)
    db.flush()
    _remove_created(db, user, [s for s in steps if s["op"] == "created"], now, order, logged)
    db.flush()
    logged |= {uuid.UUID(s["row"]["task_id"]) for s in steps if s["op"] == "deleted" and s["table"] == TimeEntry.__tablename__ and s["row"]["task_id"]}
    for task_id in logged:
        refresh_spent(db, task_id)
    db.flush()


def _insert_again(db: Session, step: Step, now: datetime) -> None:
    mapper = _mapper(step["table"])
    values = {c: _load(mapper, c, v) for c, v in step["row"].items()}
    if mapper.class_ is PlanBlock and values["status"] == "planned" and values["end_at"] <= now:
        return  # planned time that has passed meanwhile
    if db.get(mapper.class_, tuple(values[c.key] for c in mapper.primary_key)) is not None:
        return
    for fk in mapper.local_table.foreign_keys:  # type: ignore[attr-defined]
        column, target = fk.parent.key, _mapper(fk.column.table.name)
        if values.get(column) is not None and db.get(target.class_, values[column]) is None:
            if not fk.parent.nullable:
                return
            values[column] = None
    db.add(mapper.class_(**values))
    db.flush()


def _restore(db: Session, step: Step) -> None:
    mapper = _mapper(step["table"])
    row = _get(db, mapper, step["key"])
    if row is None:
        return
    for column, old in step["before"].items():
        if _dump(getattr(row, column)) == step["after"].get(column):
            setattr(row, column, _load(mapper, column, old))


def _remove_created(
    db: Session, user: User, steps: list[Step], now: datetime, order: dict[str, int], logged: set[uuid.UUID]
) -> None:
    """Things people see go to the trash, where later additions to them are safe; the rest is deleted."""
    rows = [(s["table"], _get(db, _mapper(s["table"]), s["key"])) for s in steps]
    rows = sorted(((t, r) for t, r in rows if r is not None), key=lambda r: -order[r[0]])
    # Parts of something that goes to the trash stay with it, so that it can be restored complete.
    containers = {r.id for _, r in rows if isinstance(r, SoftDelete)}
    tasks = [r for _, r in rows if isinstance(r, Task)]
    # The next occurrence of a repeating task exists only because of the completion that is being undone.
    repeats = [t for t in tasks if t.rrule and not t.spent_min and t.deleted_at is None]
    delete_tasks(db, user, [t for t in tasks if t not in repeats])
    for t in repeats:
        db.delete(t)
    for _, row in rows:
        if isinstance(row, Task):
            if row not in repeats and row.deleted_at is not None:
                row.deleted_at = now
        elif isinstance(row, SoftDelete):
            row.deleted_at = row.deleted_at or now  # type: ignore[attr-defined]
        elif not containers & {getattr(row, k, None) for k in ("project_id", "task_id", "course_id", "event_id", "habit_id")}:
            if isinstance(row, TimeEntry) and row.task_id:
                logged.add(row.task_id)
            db.delete(row)


def _remove_blocks(db: Session, step: Step) -> None:
    page = db.get(Page, uuid.UUID(step["id"]))
    if page is None or page.deleted_at is not None:
        return
    added = set(step["blocks"])
    pages.save_content(db, page, [b for b in page.content if b.get("id") not in added])


# --- rows as JSON ----------------------------------------------------------------------------------


def _key(row: Any) -> tuple[str, ...]:
    mapper = inspect(type(row))
    return (mapper.local_table.name, *(str(v) for v in mapper.primary_key_from_instance(row)))


def _columns(row: Any) -> Iterable[str]:
    return (c.key for c in inspect(type(row)).column_attrs)


def _mapper(table: str) -> Mapper[Any]:
    return next(m for m in Base.registry.mappers if m.local_table.name == table)  # type: ignore[attr-defined]


def _get(db: Session, mapper: Mapper[Any], key: list[str]) -> Any | None:
    return db.get(mapper.class_, tuple(uuid.UUID(k) for k in key))


def _dump(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.astimezone(clock.zone("UTC")).isoformat()
    if isinstance(value, date | time):
        return value.isoformat()
    if isinstance(value, uuid.UUID | Decimal):
        return str(value)
    return [_dump(v) for v in value] if isinstance(value, list) else value


def _load(mapper: Mapper[Any], column: str, value: Any) -> Any:
    if value is None:
        return None
    kind = mapper.columns[column].type.python_type
    if kind in (datetime, date, time):
        return kind.fromisoformat(value)
    return kind(value) if kind in (uuid.UUID, Decimal) else value
