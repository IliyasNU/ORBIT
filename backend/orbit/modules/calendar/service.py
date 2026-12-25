from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from sqlalchemy import ColumnElement, and_, delete, or_, select
from sqlalchemy.orm import Session

from orbit.core import clock
from orbit.core.db import live
from orbit.core.errors import OrbitError
from orbit.core.rrules import Place, anchored, moved, occurrences, occurs, rule_until, same_rhythm, split
from orbit.modules.accounts.models import User
from orbit.modules.accounts.service import prefs as user_prefs
from orbit.modules.study.models import Course, Term
from orbit.modules.work.models import Task

from .models import CalendarSource, Event, EventException
from .schemas import EventOut

FIXED_KINDS = ("exam", "quiz")  # tasks that happen at a certain time and place
_OF_ONE_DAY = ("title", "location", "notes")  # besides the time, what one occurrence can have of its own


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
        changed=exc is not None and exc.own,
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
    # The last class of a term can be moved behind the end of its series, and the first one before its start.
    moved_here = select(EventException.event_id).where(
        EventException.user_id == user.id, EventException.cancelled.is_(False), EventException.start_at < hi, EventException.end_at > lo
    )
    events = db.scalars(
        live(Event, user.id).where(
            or_(
                and_(Event.rrule.is_(None), Event.start_at < hi, Event.end_at > lo),
                and_(Event.rrule.is_not(None), Event.start_at < hi, or_(Event.until.is_(None), Event.until > lo - timedelta(days=2))),
                and_(Event.rrule.is_not(None), Event.id.in_(moved_here)),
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
            if original in seen or x.cancelled or not (x.start_at and x.end_at and x.start_at < hi and x.end_at > lo):
                continue
            if readonly or occurs(e.rrule, e.start_at, e.timezone, original):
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


def _wall(moment: datetime, event: Event) -> datetime:
    return moment.astimezone(clock.zone(event.timezone)).replace(tzinfo=None)


def as_utc(value: datetime) -> datetime:
    return (value if value.tzinfo else value.replace(tzinfo=UTC)).astimezone(UTC)


def _day(db: Session, event: Event, at: datetime) -> EventException | None:
    return db.scalar(select(EventException).where(EventException.event_id == event.id, EventException.original_start == at))


def _span(event: Event, at: datetime, x: EventException | None) -> tuple[datetime, datetime]:
    usual = (at, at + (event.end_at - event.start_at))
    return (x.start_at or usual[0], x.end_at or usual[1]) if x else usual


def occurrence(db: Session, event: Event, at: datetime) -> EventOut | None:
    """One day of a series, wherever it was moved to. None when the series has no such day or it was cancelled."""
    readonly = event.source_id is not None
    if not event.rrule:
        return _instance(event, event.start_at, event.end_at, event.start_at, None, readonly)
    x = _day(db, event, at)
    if (x and x.cancelled) or not ((x and readonly) or occurs(event.rrule, event.start_at, event.timezone, at)):
        return None
    return _instance(event, *_span(event, at, x), at, x, readonly)


def _new_span(old: tuple[datetime, datetime], data: dict[str, Any]) -> tuple[datetime, datetime]:
    """What a request makes of the time that was shown. One end alone moves the other along, or changes the length."""
    start, end = data.pop("start_at", None), data.pop("end_at", None)
    begin = as_utc(start) if start else old[0]
    finish = as_utc(end) if end else begin + (old[1] - old[0])
    if finish <= begin:
        raise OrbitError("invalid_range", status=422)
    return begin, finish


def edit_day(db: Session, event: Event, at: datetime, data: dict[str, Any]) -> EventOut:
    """Give one day of a series its own time or words. Only the differences are kept: in everything else it follows the series."""
    mine = _day(db, event, at)
    begin, finish = _new_span(_span(event, at, mine), data)
    if any(v != getattr(event, k) for k, v in data.items() if k not in _OF_ONE_DAY):
        raise OrbitError("series_only", status=422)
    x = mine or EventException(user_id=event.user_id, event_id=event.id, original_start=at)
    x.start_at, x.end_at = (None, None) if (begin, finish) == _span(event, at, None) else (begin, finish)
    for k in data.keys() & set(_OF_ONE_DAY):
        setattr(x, k, data[k] if data[k] != getattr(event, k) else None)
    x.cancelled = False
    if x.own:
        db.add(x)
    elif mine:
        db.delete(mine)
    return _instance(event, begin, finish, at, x, False)


def edit_series(db: Session, event: Event, at: datetime, data: dict[str, Any]) -> EventOut:
    """Change an event, or a whole series by one of its days.

    `at` is the day somebody had open. The new time is measured against what they saw there, which may be a time of its own, and the
    others move by as much. In the fields that are changed that day follows the series again; other days keep what is their own.
    """
    x = _day(db, event, at) if event.rrule else None
    shown = _span(event, at, x)
    begin, finish = _new_span(shown, data)
    by = _wall(begin, event) - _wall(shown[0], event)
    length = event.end_at - event.start_at + (finish - begin) - (shown[1] - shown[0])
    if length <= timedelta(0):
        raise OrbitError("invalid_range", status=422)
    old, rule = event.rrule, data.pop("rrule", event.rrule)
    if x:
        if old and not rule:  # the day that is open is all that stays, so it stays as it is
            data = {k: getattr(x, k) for k in _OF_ONE_DAY if getattr(x, k) is not None} | data
        for k in data.keys() & set(_OF_ONE_DAY):
            setattr(x, k, None)
    for k, v in data.items():
        setattr(event, k, v)

    if not rule:
        db.execute(delete(EventException).where(EventException.event_id == event.id))
        event.rrule, event.start_at, event.end_at = None, begin, finish
        save_rule(event)
        return _instance(event, begin, finish, begin, None, False)

    first, spot = _wall(event.start_at, event), _wall(at, event)
    if old and same_rhythm(old, rule):
        rule, first, place = moved(rule, first, spot, spot + by, event.timezone)
    else:
        first, place = anchored(rule, first + by, spot + by), lambda t: t + by
    tz = clock.zone(event.timezone)
    event.rrule, event.start_at = rule, first.replace(tzinfo=tz)
    event.end_at = event.start_at + length
    save_rule(event)
    if x and x.start_at:
        x.start_at, x.end_at = begin, finish
    if old:
        _settle(db, event, place)
    db.flush()
    return occurrence(db, event, as_utc(place(spot).replace(tzinfo=tz))) or _instance(event, event.start_at, event.end_at, event.start_at, None, False)


def has_earlier(event: Event, at: datetime) -> bool:
    """Whether a series has days before `at`. "This and the following ones" of the first day are all of them."""
    return event.rrule is not None and bool(occurrences(event.rrule, event.start_at, event.timezone, event.start_at, at))


def cut_series(db: Session, event: Event, at: datetime) -> None:
    """End a series before the day `at`."""
    event.rrule = split(event.rrule or "", event.start_at, event.timezone, at)[0]
    save_rule(event)
    _settle(db, event, lambda t: t)


def _settle(db: Session, event: Event, place: Place) -> None:
    """After a change of the series: its changed and cancelled days belong to occurrences by their usual time, so they go where those have
    gone. A day without an occurrence, or with nothing left of its own, is forgotten."""
    tz = clock.zone(event.timezone)
    rows = db.scalars(select(EventException).where(EventException.event_id == event.id)).all()
    length, stay = event.end_at - event.start_at, {}
    for x in rows:
        original = as_utc(place(_wall(x.original_start, event)).replace(tzinfo=tz))
        if (x.start_at, x.end_at) == (original, original + length):
            x.start_at = x.end_at = None
        if (x.own or x.cancelled) and occurs(event.rrule or "", event.start_at, event.timezone, original):
            stay.setdefault(original, x)
    # Moved by a week, one date takes the place of the next: all have to leave before any can arrive.
    for x in rows:
        db.delete(x)
    db.flush()
    for original, x in stay.items():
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
