"""Reminders the user asked for. A relative one ("an hour before") follows its deadline or event when that moves."""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from orbit.core import clock
from orbit.core.db import owned
from orbit.core.errors import OrbitError
from orbit.modules.accounts.models import User
from orbit.modules.accounts.service import prefs as user_prefs
from orbit.modules.calendar.models import Event
from orbit.modules.calendar.schemas import EventOut
from orbit.modules.calendar.service import expand
from orbit.modules.work.models import Task
from orbit.modules.work.service import OPEN

from . import links
from .language import Lang, capital, lang
from .models import Reminder

# "A day before" a deadline without a time means the morning, not one minute to midnight.
MORNING = time(9)
_REACH = (timedelta(days=35), timedelta(days=400))


@dataclass(slots=True)
class Due:
    """A reminder whose moment has come."""

    reminder: Reminder
    title: str
    body: str
    link: str
    at: datetime


def task_moment(task: Task, tz_name: str) -> datetime | None:
    if task.due_date is None:
        return None
    return clock.at(task.due_date, task.due_time or MORNING, clock.zone(tz_name))


def next_occurrence(db: Session, user: User, event: Event, after: datetime) -> EventOut | None:
    """The first occurrence that starts after the given moment."""
    if event.rrule is None:
        return next((e for e in expand(db, user, event.start_at, event.end_at) if e.id == event.id), None)
    for reach in _REACH:
        for e in expand(db, user, after, after + reach):
            if e.id == event.id and e.start_at > after:
                return e
    return None


def moment(db: Session, user: User, reminder: Reminder, now: datetime) -> datetime | None:
    """When a relative reminder is due; None while its deadline or event has no date."""
    before = timedelta(minutes=reminder.before_min or 0)
    if reminder.task_id:
        task = db.get(Task, reminder.task_id)
        base = task_moment(task, user_prefs(user).timezone) if task else None
        return base - before if base else None
    event = db.get(Event, reminder.event_id) if reminder.event_id else None
    if event is None or event.deleted_at is not None:
        return None
    if event.rrule is None:
        return event.start_at - before
    start = reminder.remind_at + before
    if any(e.id == event.id and e.start_at == start for e in expand(db, user, start, start + timedelta(minutes=1))):
        return reminder.remind_at  # still matches an occurrence of the series
    following = next_occurrence(db, user, event, now + before - timedelta(minutes=1))
    return following.start_at - before if following else None


def save(
    db: Session,
    user: User,
    row: Reminder,
    *,
    title: str | None = None,
    remind_at: datetime | None = None,
    before_min: int | None = None,
) -> Reminder:
    """Set the moment of a new or changed reminder. Exactly one of the two ways to name it is used."""
    now = clock.now()
    if title is not None:
        row.title = title.strip()
    if row.task_id is None and row.event_id is None and not row.title:
        raise OrbitError("reminder_needs_subject", status=422)
    if before_min is not None:
        if row.task_id is None and row.event_id is None:
            raise OrbitError("reminder_needs_time", status=422)
        row.before_min = before_min
        row.remind_at = row.remind_at or now
        at = moment(db, user, row, now)
        if at is None:
            raise OrbitError("reminder_needs_deadline", status=422)
        row.remind_at, row.fired_at = at, None
    elif remind_at is not None:
        row.before_min, row.remind_at, row.fired_at = None, remind_at, None
    elif row.remind_at is None:
        raise OrbitError("reminder_needs_time", status=422)
    if row.fired_at is None and row.remind_at < now - timedelta(minutes=1):
        raise OrbitError("reminder_in_past", status=422)
    return row


def create(
    db: Session,
    user: User,
    *,
    task_id: uuid.UUID | None = None,
    event_id: uuid.UUID | None = None,
    title: str = "",
    remind_at: datetime | None = None,
    before_min: int | None = None,
) -> Reminder:
    if task_id and event_id:
        raise OrbitError("validation", status=422)
    if task_id:
        owned(db, Task, task_id, user.id)
    if event_id:
        owned(db, Event, event_id, user.id)
    row = Reminder(user_id=user.id, task_id=task_id, event_id=event_id)
    save(db, user, row, title=title, remind_at=remind_at, before_min=before_min)
    db.add(row)
    db.flush()
    return row


def carry_over(db: Session, user: User, old: Task, new: Task) -> None:
    """The next occurrence of a repeating task is announced in the same way as the one before."""
    zone_name = user_prefs(user).timezone
    tz, now = clock.zone(zone_name), clock.now()
    for r in db.scalars(select(Reminder).where(Reminder.task_id == old.id)).all():
        if r.before_min is not None:
            due = task_moment(new, zone_name)
            at = due - timedelta(minutes=r.before_min) if due else None
        elif old.due_date and new.due_date:
            local = r.remind_at.astimezone(tz)
            at = clock.at(local.date() + (new.due_date - old.due_date), local.time(), tz)
        else:
            at = None
        if at:
            # The time of this one may have passed already, when the task before was ticked late. Kept as given, it is there for the next.
            fired = now if at <= now else None
            db.add(Reminder(user_id=user.id, task_id=new.id, title=r.title, before_min=r.before_min, remind_at=at, fired_at=fired))
    db.flush()


def announce_copy(db: Session, event: Event, copy: Event) -> None:
    """A series that is divided is announced in both of its parts."""
    asked = select(Reminder).where(Reminder.event_id == event.id, Reminder.before_min.is_not(None), Reminder.fired_at.is_(None))
    for r in db.scalars(asked).all():
        db.add(Reminder(user_id=event.user_id, event_id=copy.id, title=r.title, before_min=r.before_min, remind_at=r.remind_at))
    db.flush()


def follow_event(db: Session, user: User, event_id: uuid.UUID) -> None:
    """Relative reminders go with their event at once, not only when the next round of notifications looks at them."""
    now = clock.now()
    for r in pending(db, user, event_id=event_id):
        if r.before_min is not None:
            r.remind_at = moment(db, user, r, now) or r.remind_at
    db.flush()


def pending(db: Session, user: User, *, task_id: uuid.UUID | None = None, event_id: uuid.UUID | None = None) -> list[Reminder]:
    stmt = select(Reminder).where(Reminder.user_id == user.id, Reminder.fired_at.is_(None))
    if task_id:
        stmt = stmt.where(Reminder.task_id == task_id)
    if event_id:
        stmt = stmt.where(Reminder.event_id == event_id)
    return list(db.scalars(stmt.order_by(Reminder.remind_at)))


def subjects(db: Session, rows: Iterable[Reminder]) -> dict[uuid.UUID, str]:
    """What each reminder is about: its own title, or the task or event it belongs to."""
    rows = list(rows)
    names: dict[uuid.UUID, str] = {}
    for model, ids in ((Task, {r.task_id for r in rows}), (Event, {r.event_id for r in rows})):
        if ids := ids - {None}:
            names |= {id_: title for id_, title in db.execute(select(model.id, model.title).where(model.id.in_(ids)))}
    return {r.id: r.title or names.get(r.task_id or r.event_id, "") for r in rows}  # type: ignore[arg-type]


# --- firing ----------------------------------------------------------------------------------------


def due(db: Session, user: User, now: datetime) -> list[Due]:
    """Reminders whose time has come. Those about finished or deleted things are closed silently."""
    out: list[Due] = []
    for r in pending(db, user):
        if r.before_min is not None:
            at = moment(db, user, r, now)
            if at is None:
                continue  # waits until its deadline or event gets a date again
            if at != r.remind_at:
                r.remind_at = at
        if r.remind_at > now:
            continue
        at = r.remind_at
        item = _describe(db, user, r, now)
        _advance(db, user, r, now)
        if item:
            title, body, link = item
            out.append(Due(r, title, body, link, at))
    db.flush()
    return out


def _advance(db: Session, user: User, r: Reminder, now: datetime) -> None:
    """A relative reminder of a repeating event moves on to the next occurrence; any other one is done."""
    if r.before_min is not None and r.event_id:
        event = db.get(Event, r.event_id)
        if event and event.rrule and event.deleted_at is None:
            before = timedelta(minutes=r.before_min)
            following = next_occurrence(db, user, event, max(now, r.remind_at) + before)
            if following:
                r.remind_at = following.start_at - before
                return
    r.fired_at = now


def _describe(db: Session, user: User, r: Reminder, now: datetime) -> tuple[str, str, str] | None:
    prefs = user_prefs(user)
    text = lang(prefs.locale)
    tz = clock.zone(prefs.timezone)
    today = now.astimezone(tz).date()
    if r.task_id:
        task = db.get(Task, r.task_id)
        if task is None or task.deleted_at is not None or task.status not in OPEN:
            return None
        body = ""
        if task.due_date:
            body = text.pick("Срок: ", "Due ") + text.due(task.due_date, task.due_time, today)
        if r.title and r.title != task.title:
            body = f"{task.title}. {body}" if body else task.title
        return r.title or task.title, body, links.task(task.id)
    if r.event_id:
        event = db.get(Event, r.event_id)
        if event is None or event.deleted_at is not None:
            return None
        start, end, location = event.start_at, event.end_at, event.location
        if event.rrule:
            about = r.remind_at + timedelta(minutes=r.before_min or 0)
            occurrence = next_occurrence(db, user, event, about - timedelta(minutes=1))
            if occurrence:
                start, end, location = occurrence.start_at, occurrence.end_at, occurrence.location
        body, link = event_line(text, start.astimezone(tz), end.astimezone(tz), event.all_day, location, today)
        if r.title and r.title != event.title:
            body = f"{event.title}. {body}"
        return r.title or event.title, body, link
    return r.title, "", links.TODAY


def event_line(text: Lang, start: datetime, end: datetime, all_day: bool, location: str, today: date) -> tuple[str, str]:
    """`10:00–11:15 · C1.101` (with the day when it is not today) and the link to that day."""
    day = capital(text.day(start.date(), today))
    hours = text.span(start, end)
    when = day if all_day else hours if start.date() == today else f"{day}, {hours}"
    return " · ".join(filter(None, (when, location))), links.day(start.date())
