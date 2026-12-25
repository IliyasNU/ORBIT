"""Subscriptions to external calendars by their ICS address (Google, Outlook, Apple, Moodle, Canvas…)."""

from __future__ import annotations

import logging
import zlib
from datetime import UTC, date, datetime, time, timedelta
from urllib.parse import urljoin, urlsplit

import httpx
from icalendar import Calendar
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from orbit.core import clock, outbound
from orbit.core.errors import OrbitError
from orbit.core.rrules import as_elsewhere, valid_rrule
from orbit.modules.accounts.models import User
from orbit.modules.accounts.service import prefs as user_prefs

from .models import CalendarSource, Event, EventException
from .schemas import YEARS
from .service import save_rule

log = logging.getLogger("orbit.calendar")
MAX_BYTES = 5_000_000
MAX_EVENTS = 5000
MAX_SOURCES = 20
FETCH_S = 20


def normalise_url(url: str) -> str:
    url = url.strip()
    if url.lower().startswith("webcal://"):
        url = "https://" + url[9:]
    if urlsplit(url).scheme not in ("http", "https") or not urlsplit(url).hostname:
        raise OrbitError("invalid_calendar_url", status=422)
    return url


def fetch(url: str, etag: str = "") -> tuple[bytes | None, str]:
    """Download with limits for size and time, checking every redirect hop. Returns None when unchanged."""
    headers = {"Accept": "text/calendar, */*;q=0.5", "Accept-Encoding": "gzip", "User-Agent": "calendar-client/1.0"}
    if etag:
        headers["If-None-Match"] = etag
    with outbound.client(FETCH_S) as client:
        for _ in range(5):
            url = normalise_url(url)
            try:
                with client.stream("GET", url, headers=headers) as r:
                    if r.is_redirect:
                        url = urljoin(url, r.headers.get("location", ""))
                        continue
                    if r.status_code == 304:
                        return None, etag
                    if r.status_code != 200:
                        raise OrbitError("calendar_unreachable", status=422, http=r.status_code)
                    return _body(r), r.headers.get("etag", "")[:300]
            except outbound.NotPublic as exc:
                raise OrbitError("invalid_calendar_url", status=422) from exc
            except (httpx.HTTPError, httpx.InvalidURL) as exc:
                raise OrbitError("calendar_unreachable", status=422) from exc
    raise OrbitError("calendar_unreachable", status=422)


def _body(r: httpx.Response) -> bytes:
    """Unpacked here and not by the client, which would first unpack a small file into gigabytes and then count them."""
    raw = bytearray()
    for chunk in r.iter_raw():
        raw += chunk
        if len(raw) > MAX_BYTES:
            raise OrbitError("calendar_too_large", status=422)
    if r.headers.get("content-encoding", "").lower() not in ("gzip", "x-gzip", "deflate"):
        return bytes(raw)
    try:
        body = zlib.decompressobj(zlib.MAX_WBITS | 32).decompress(raw, MAX_BYTES + 1)
    except zlib.error as exc:
        raise OrbitError("not_a_calendar", status=422) from exc
    if len(body) > MAX_BYTES:
        raise OrbitError("calendar_too_large", status=422)
    return body


def sync(db: Session, user: User, source: CalendarSource, *, strict: bool = False) -> None:
    """Refresh one subscription. Errors are stored on the source; `strict` raises them instead."""
    try:
        body, etag = fetch(source.url, source.etag)
        if body is not None:
            _replace_events(db, user, source, body)
            source.etag = etag
        source.error = ""
    except OrbitError as exc:
        if strict:
            raise
        source.error = exc.code
    source.synced_at = clock.now()


def _moment(value, tz) -> tuple[datetime, bool]:
    if isinstance(value, datetime):
        return (value if value.tzinfo else value.replace(tzinfo=tz)), False
    assert isinstance(value, date)
    return datetime.combine(value, time.min, tz), True


def _replace_events(db: Session, user: User, source: CalendarSource, body: bytes) -> None:
    try:
        cal = Calendar.from_ical(body)
    except Exception as exc:
        raise OrbitError("not_a_calendar", status=422) from exc
    tz_name = user_prefs(user).timezone
    tz = clock.zone(tz_name)
    db.execute(delete(Event).where(Event.source_id == source.id))
    masters: dict[str, Event] = {}
    overrides = []
    floor = clock.now() - timedelta(days=60)
    count = 0
    for item in cal.walk("VEVENT"):
        if count >= MAX_EVENTS:
            break
        try:
            start, all_day = _moment(item.decoded("dtstart"), tz)
            if "dtend" in item:
                end, _ = _moment(item.decoded("dtend"), tz)
            elif "duration" in item:
                end = start + item.decoded("duration")
            else:
                end = start + (timedelta(days=1) if all_day else timedelta(minutes=30))
        except Exception:
            continue
        if not (YEARS[0] <= start.year and end.year <= YEARS[1]):
            continue
        if end <= start:
            end = start + timedelta(minutes=30)
        uid = str(item.get("uid", ""))[:400]
        if "recurrence-id" in item:
            overrides.append((uid, item, start, end))
            continue
        if str(item.get("status", "")).upper() == "CANCELLED":
            continue
        rule = None
        if "rrule" in item:
            try:
                rule = valid_rrule(item["rrule"].to_ical().decode())
                rule = as_elsewhere(rule, start) if rule else None
            except (ValueError, AttributeError):
                rule = None
        if rule is None and end < floor:
            continue
        zone_name = getattr(start.tzinfo, "key", None) or tz_name
        event = Event(
            user_id=user.id, source_id=source.id, external_uid=uid, title=str(item.get("summary", "") or "—")[:300],
            kind="event", start_at=start, end_at=end, all_day=all_day, timezone=zone_name, rrule=rule,
            location=str(item.get("location", "") or "")[:300], notes=str(item.get("description", "") or "")[:5000],
            busy=source.busy and str(item.get("transp", "OPAQUE")).upper() != "TRANSPARENT" and not all_day,
            color=source.color,
        )  # fmt: skip
        save_rule(event)
        db.add(event)
        masters[uid] = event
        count += 1
        if rule and "exdate" in item:
            db.flush()
            ex = item["exdate"]
            groups = ex if isinstance(ex, list) else [ex]
            for moment in {_moment(d.dt, tz)[0].astimezone(UTC) for group in groups for d in group.dts}:
                db.add(EventException(user_id=user.id, event_id=event.id, original_start=moment, cancelled=True))
    db.flush()
    for uid, item, start, end in overrides:
        master = masters.get(uid)
        if master is None or master.rrule is None:
            continue
        original, _ = _moment(item.decoded("recurrence-id"), tz)
        original = original.astimezone(UTC)
        x = db.scalar(
            select(EventException).where(EventException.event_id == master.id, EventException.original_start == original)
        )
        if x is None:
            x = EventException(user_id=user.id, event_id=master.id, original_start=original)
            db.add(x)
        x.cancelled = str(item.get("status", "")).upper() == "CANCELLED"
        x.start_at, x.end_at = start, end
        x.title = str(item.get("summary", "") or "")[:300] or None
        x.location = str(item.get("location", "") or "")[:300]
        x.notes = str(item.get("description", "") or "")[:5000]
        db.flush()
