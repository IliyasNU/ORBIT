from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import date, datetime, time, timedelta

from sqlalchemy import ColumnElement, and_, or_, select
from sqlalchemy.orm import Session

from orbit.core import clock
from orbit.core.db import live
from orbit.core.rrules import occurrences, rule_until, split
from orbit.modules.accounts.models import User
from orbit.modules.accounts.service import prefs as user_prefs
from orbit.modules.study.models import Course, Term
from orbit.modules.work.models import Task

from .models import CalendarSource, Event, EventException
from .schemas import EventOut

FIXED_KINDS = ("exam", "quiz")  # tasks that happen at a certain time and place


def on_day_at_a_time() -> ColumnElement[bool]:
    """Errands for a certain time: "blood test on Thursday at 9". The counterpart of `work.is_on_day` in SQL."""
    return and_(
        Task.kind == "task", Task.course_id.is_(None), Task.project_id.is_(None), Task.parent_id.is_(None),
        Task.due_time.is_not(None), Task.start_date == Task.due_date,
    )  # fmt: skip


def _instance(e: Event, start: datetime, end: datetime, occurrence: datetime, exc: EventException | None, readonly: bool) -> EventOut:
    return EventOut(
        id=e.id,
        occurrence=occurrence,
        title=(exc.title if exc and exc.title else e.title),
        kind=e.kind,  # type: ignore[arg-type]
        start_at=start,
        end_at=end,
        all_day=e.all_day,
        recurring=e.rrule is not None,
        rrule=e.rrule,
        changed=exc is not None,
        location=(exc.location if exc and exc.location is not None else e.location),
        notes=(exc.notes if exc and exc.notes is not None else e.notes),
        busy=e.busy,
        color=e.color,  # type: ignore[arg-type]
        course_id=e.course_id,
        project_id=e.project_id,
        area_id=e.area_id,
        source_id=e.source_id,
        readonly=readonly,
    )


def expand(db: Session, user: User, lo: datetime, hi: datetime) -> list[EventOut]:
    """All event occurrences that touch [lo, hi), with exceptions and term breaks applied."""
    disabled = select(CalendarSource.id).where(CalendarSource.user_id == user.id, CalendarSource.enabled.is_(False))
    events = db.scalars(
        live(Event, user.id).where(
            Event.start_at < hi,
            or_(
                and_(Event.rrule.is_(None), Event.end_at > lo),
                and_(Event.rrule.is_not(None), or_(Event.until.is_(None), Event.until > lo - timedelta(days=2))),
            ),
            or_(Event.source_id.is_(None), Event.source_id.not_in(disabled)),
        )
    ).all()
    recurring = [e.id for e in events if e.rrule]
    exceptions: dict[uuid.UUID, dict[datetime, EventException]] = defaultdict(dict)
    if recurring:
        for x in db.scalars(select(EventException).where(EventException.event_id.in_(recurring))):
            exceptions[x.event_id][x.original_start] = x
    breaks = _course_breaks(db, user)

    out: list[EventOut] = []
    for e in events:
        readonly = e.source_id is not None
        if not e.rrule:
            out.append(_instance(e, e.start_at, e.end_at, e.start_at, None, readonly))
            continue
        length = e.end_at - e.start_at
        mine = exceptions.get(e.id, {})
        seen: set[datetime] = set()
        for start in occurrences(e.rrule, e.start_at, e.timezone, lo - length, hi):
            start = start.astimezone(clock.zone("UTC"))
            x = mine.get(start)
            seen.add(start)
            if x and x.cancelled:
                continue
            s, f = (x.start_at or start, x.end_at or start + length) if x else (start, start + length)
            if f <= lo or s >= hi:
                continue
            if e.kind == "class" and e.course_id and not (x and x.start_at):
                day = s.astimezone(clock.zone(e.timezone)).date()
                if any(a <= day <= b for a, b in breaks.get(e.course_id, ())):
                    continue
            out.append(_instance(e, s, f, start, x, readonly))
        # Occurrences moved into the range from outside of it.
        for original, x in mine.items():
            if original not in seen and not x.cancelled and x.start_at and x.end_at and x.start_at < hi and x.end_at > lo:
                out.append(_instance(e, x.start_at, x.end_at, original, x, readonly))
    out.sort(key=lambda i: (i.start_at, i.end_at))
    return out


def _course_breaks(db: Session, user: User) -> dict[uuid.UUID, list[tuple[date, date]]]:
    rows = db.execute(
        select(Course.id, Term.breaks).join(Term, Term.id == Course.term_id).where(Course.user_id == user.id)
    )
    return {
        cid: [(date.fromisoformat(b["start"]), date.fromisoformat(b["end"])) for b in breaks or []]
        for cid, breaks in rows
    }


def timed_tasks(db: Session, user: User, lo: datetime, hi: datetime) -> list[EventOut]:
    """Exams, quizzes and errands with a time are commitments; they appear on the calendar without a second record."""
    tz = clock.zone(user_prefs(user).timezone)
    rows = db.scalars(
        live(Task, user.id).where(
            or_(and_(Task.kind.in_(FIXED_KINDS), Task.duration_min.is_not(None)), on_day_at_a_time()),
            Task.due_date >= (lo - timedelta(days=1)).astimezone(tz).date(),
            Task.due_date <= hi.astimezone(tz).date(),
            Task.due_time.is_not(None),
            Task.status != "dropped",
        )
    )
    out = []
    for t in rows:
        start = clock.at(t.due_date, t.due_time or time(9), tz).astimezone(clock.zone("UTC"))  # type: ignore[arg-type]
        end = start + timedelta(minutes=t.duration_min or t.estimate_min or 30)
        if start < hi and end > lo:
            out.append(
                EventOut(
                    id=t.id, occurrence=start, title=t.title, kind="exam" if t.kind in FIXED_KINDS else "task", start_at=start, end_at=end,
                    location=t.location, course_id=t.course_id, project_id=t.project_id, area_id=t.area_id, task_id=t.id, done=t.status == "done",
                )
            )  # fmt: skip
    return out


def calendar_events(db: Session, user: User, lo: datetime, hi: datetime) -> list[EventOut]:
    return sorted([*expand(db, user, lo, hi), *timed_tasks(db, user, lo, hi)], key=lambda e: (e.start_at, e.end_at))


def save_rule(event: Event) -> None:
    event.until = None
    if event.rrule:
        last = rule_until(event.rrule, event.start_at, event.timezone)
        event.until = last + (event.end_at - event.start_at) if last else None


def shift_exceptions(db: Session, event: Event, by: timedelta) -> None:
    """Changed and cancelled dates belong to an occurrence by its original time, so they move together with the series."""
    tz = clock.zone(event.timezone)
    rows = db.scalars(select(EventException).where(EventException.event_id == event.id)).all()
    # Moved by a week, one date takes the place of the next: all have to leave before any can arrive.
    for x in rows:
        db.delete(x)
    db.flush()
    for x in rows:
        original = (x.original_start.astimezone(tz).replace(tzinfo=None) + by).replace(tzinfo=tz)
        db.add(EventException(
            user_id=x.user_id, event_id=event.id, original_start=original, cancelled=x.cancelled,
            start_at=x.start_at, end_at=x.end_at, title=x.title, location=x.location, notes=x.notes,
        ))  # fmt: skip


def split_series(db: Session, user: User, event: Event, occurrence: datetime) -> Event:
    """End the series before `occurrence` and return a copy that continues from it."""
    copy = Event(
        user_id=user.id,
        **{
            c.key: getattr(event, c.key)
            for c in Event.__table__.columns
            if c.key not in ("id", "user_id", "created_at", "updated_at", "external_uid", "start_at", "end_at")
        },
    )
    copy.start_at = occurrence
    copy.end_at = occurrence + (event.end_at - event.start_at)
    db.add(copy)
    db.flush()
    event.rrule, copy.rrule = split(event.rrule or "", event.start_at, event.timezone, occurrence)
    save_rule(event)
    save_rule(copy)
    for x in db.scalars(
        select(EventException).where(EventException.event_id == event.id, EventException.original_start >= occurrence)
    ):
        x.event_id = copy.id
    db.flush()
    return copy
