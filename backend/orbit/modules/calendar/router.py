from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Response
from sqlalchemy import delete, func, select

from orbit.core import clock
from orbit.core.db import check_ref, live, owned
from orbit.core.deps import Db, Me
from orbit.core.errors import NotFound, OrbitError
from orbit.modules.accounts.models import User
from orbit.modules.accounts.service import prefs as user_prefs
from orbit.modules.areas.models import Area
from orbit.modules.study.models import Course
from orbit.modules.work.models import Project

from . import feed, service, sources
from .models import CalendarSource, Event, EventException
from .schemas import EventIn, EventOut, EventPatch, Scope, SourceIn, SourceOut, SourcePatch

router = APIRouter(prefix="/api", tags=["calendar"])
_REFS = {"course_id": Course, "project_id": Project, "area_id": Area}


def _check(db: Db, user: User, data: dict) -> None:
    for key, model in _REFS.items():
        if data.get(key):
            check_ref(db, model, data[key], user.id)


def _editable(event: Event) -> Event:
    if event.source_id is not None:
        raise OrbitError("readonly_event", status=409)
    return event


def _utc(value: datetime) -> datetime:
    return (value if value.tzinfo else value.replace(tzinfo=UTC)).astimezone(UTC)


@router.get("/events")
def list_events(start: datetime, end: datetime, user: Me, db: Db) -> list[EventOut]:
    lo, hi = _utc(start), _utc(end)
    if hi <= lo or hi - lo > timedelta(days=400):
        raise OrbitError("invalid_range", status=422)
    return service.calendar_events(db, user, lo, hi)


@router.post("/events", status_code=201)
def create_event(body: EventIn, user: Me, db: Db) -> EventOut:
    data = body.model_dump()
    _check(db, user, data)
    event = Event(user_id=user.id, timezone=user_prefs(user).timezone, **data)
    service.save_rule(event)
    db.add(event)
    db.commit()
    return service._instance(event, event.start_at, event.end_at, event.start_at, None, False)


_OF_ONE_DAY = {"title", "location", "notes"}  # besides the time, what one occurrence can have of its own


@router.patch("/events/{event_id}")
def update_event(
    event_id: uuid.UUID, body: EventPatch, user: Me, db: Db, scope: Scope = "all", occurrence: datetime | None = None
) -> EventOut:
    event = _editable(owned(db, Event, event_id, user.id))
    data = body.model_dump(exclude_unset=True)
    _check(db, user, data)
    if "title" in data and not data["title"]:
        raise OrbitError("validation", status=422)
    start, end = data.pop("start_at", None), data.pop("end_at", None)
    at = _utc(occurrence) if occurrence else event.start_at

    if event.rrule and scope == "this":
        x = db.scalar(
            select(EventException).where(EventException.event_id == event.id, EventException.original_start == at)
        )
        if any(v != getattr(event, k) for k, v in data.items() if k not in _OF_ONE_DAY):
            raise OrbitError("series_only", status=422)
        if x is None:
            x = EventException(user_id=user.id, event_id=event.id, original_start=at)
            db.add(x)
        usual = (at, at + (event.end_at - event.start_at))
        old = (x.start_at or usual[0], x.end_at or usual[1])
        begin = _utc(start) if start else old[0]
        finish = _utc(end) if end else begin + (old[1] - old[0])
        if finish <= begin:
            raise OrbitError("invalid_range", status=422)
        x.start_at, x.end_at = (begin, finish) if (begin, finish) != usual else (None, None)
        for k in _OF_ONE_DAY & data.keys():
            setattr(x, k, data[k] if data[k] != getattr(event, k) else None)
        x.cancelled = False
        db.commit()
        return service._instance(event, begin, finish, at, x, False)

    if event.rrule and scope == "following" and at > event.start_at:
        event = service.split_series(db, user, event, at)

    if start or end:
        length = event.end_at - event.start_at
        if event.rrule and start:
            # The client edits one visible occurrence; shift the whole series by the same wall-clock amount.
            tz = clock.zone(event.timezone)
            old, new = at.astimezone(tz).replace(tzinfo=None), _utc(start).astimezone(tz).replace(tzinfo=None)
            base = event.start_at.astimezone(tz).replace(tzinfo=None) + (new - old)
            if end:
                length = end - start
            if "rrule" not in data:
                event.rrule = _shift_days(event.rrule, (new.date() - old.date()).days)
            event.start_at = base.replace(tzinfo=tz)
            service.shift_exceptions(db, event, new - old)
        elif start:
            length = (end - start) if end else length
            event.start_at = start
        elif end:
            length = end - at
        if length <= timedelta(0):
            raise OrbitError("invalid_range", status=422)
        event.end_at = event.start_at + length
    if "rrule" in data and data["rrule"] != event.rrule:
        # With another rhythm the changed and cancelled dates have no occurrence to belong to.
        db.execute(delete(EventException).where(EventException.event_id == event.id))
    for k, v in data.items():
        setattr(event, k, v)
    service.save_rule(event)
    db.commit()
    return service._instance(event, event.start_at, event.end_at, event.start_at, None, False)


def _shift_days(rule: str, days: int) -> str:
    """Moving a weekly class from Monday to Tuesday also moves the BYDAY part of its rule."""
    if not days or "BYDAY=" not in rule:
        return rule
    names = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]
    parts = []
    for p in rule.split(";"):
        if p.startswith("BYDAY="):
            p = "BYDAY=" + ",".join(names[(names.index(d) + days) % 7] if d in names else d for d in p[6:].split(","))
        parts.append(p)
    return ";".join(parts)


@router.delete("/events/{event_id}", status_code=204)
def delete_event(
    event_id: uuid.UUID, user: Me, db: Db, scope: Scope = "all", occurrence: datetime | None = None
) -> None:
    event = _editable(owned(db, Event, event_id, user.id))
    at = _utc(occurrence) if occurrence else event.start_at
    if event.rrule and scope == "this":
        x = db.scalar(
            select(EventException).where(EventException.event_id == event.id, EventException.original_start == at)
        )
        if x is None:
            x = EventException(user_id=user.id, event_id=event.id, original_start=at)
            db.add(x)
        x.cancelled = True
    elif event.rrule and scope == "following" and at > event.start_at:
        from orbit.core.rrules import with_until

        event.rrule = with_until(event.rrule, at - timedelta(seconds=1))
        service.save_rule(event)
    else:
        event.deleted_at = clock.now()
    db.commit()


@router.post("/events/{event_id}/restore")
def restore_event(event_id: uuid.UUID, user: Me, db: Db, occurrence: datetime | None = None) -> EventOut:
    """Undo a deletion: of the whole event, or of a single cancelled occurrence."""
    event = owned(db, Event, event_id, user.id, deleted=True)
    if occurrence and event.deleted_at is None:
        db.execute(
            delete(EventException).where(
                EventException.event_id == event.id, EventException.original_start == _utc(occurrence)
            )
        )
    event.deleted_at = None
    db.commit()
    return service._instance(event, event.start_at, event.end_at, event.start_at, None, False)


@router.get("/events/{event_id}")
def get_event(event_id: uuid.UUID, user: Me, db: Db, occurrence: datetime | None = None) -> EventOut:
    event = owned(db, Event, event_id, user.id)
    if occurrence:
        at = _utc(occurrence)
        for e in service.expand(db, user, at - timedelta(days=1), at + timedelta(days=1)):
            if e.id == event.id and e.occurrence == at:
                return e
        raise NotFound("events")
    return service._instance(event, event.start_at, event.end_at, event.start_at, None, event.source_id is not None)


# --- external calendars ----------------------------------------------------------------------------


@router.get("/calendar-sources")
def list_calendar_sources(user: Me, db: Db) -> list[SourceOut]:
    rows = db.scalars(select(CalendarSource).where(CalendarSource.user_id == user.id).order_by(CalendarSource.created_at))
    return [SourceOut.model_validate(s) for s in rows]


@router.post("/calendar-sources", status_code=201)
def add_calendar_source(body: SourceIn, user: Me, db: Db) -> SourceOut:
    if db.scalar(select(func.count()).where(CalendarSource.user_id == user.id)) >= sources.MAX_SOURCES:
        raise OrbitError("too_many_calendars", status=422, limit=sources.MAX_SOURCES)
    source = CalendarSource(user_id=user.id, **body.model_dump())
    source.url = sources.normalise_url(source.url)
    db.add(source)
    db.flush()
    sources.sync(db, user, source, strict=True)
    db.commit()
    return SourceOut.model_validate(source)


@router.patch("/calendar-sources/{source_id}")
def update_calendar_source(source_id: uuid.UUID, body: SourcePatch, user: Me, db: Db) -> SourceOut:
    source = owned(db, CalendarSource, source_id, user.id)
    data = body.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(source, k, v)
    for e in db.scalars(live(Event, user.id).where(Event.source_id == source.id)):
        e.busy = source.busy
        e.color = source.color
    db.commit()
    return SourceOut.model_validate(source)


@router.post("/calendar-sources/{source_id}/sync")
def sync_calendar_source(source_id: uuid.UUID, user: Me, db: Db) -> SourceOut:
    source = owned(db, CalendarSource, source_id, user.id)
    sources.sync(db, user, source)
    db.commit()
    return SourceOut.model_validate(source)


@router.delete("/calendar-sources/{source_id}", status_code=204)
def delete_calendar_source(source_id: uuid.UUID, user: Me, db: Db) -> None:
    db.delete(owned(db, CalendarSource, source_id, user.id))
    db.commit()


# --- outgoing feed ---------------------------------------------------------------------------------


@router.get("/feed/{token}.ics", response_class=Response, include_in_schema=False)
def calendar_feed(token: str, db: Db) -> Response:
    """Read-only feed for phone calendars. The address itself is the secret and can be rotated."""
    user = db.scalar(select(User).where(User.calendar_token == token)) if len(token) >= 20 else None
    if user is None:
        raise NotFound("feed")
    return Response(feed.build(db, user), media_type="text/calendar; charset=utf-8")
