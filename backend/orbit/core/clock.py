"""Single source of "now". Tests and end-to-end checks can move it."""

from __future__ import annotations

from contextvars import ContextVar
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo, available_timezones

_override: ContextVar[datetime | None] = ContextVar("orbit_now", default=None)


def now() -> datetime:
    return _override.get() or datetime.now(UTC)


def set_now(value: datetime | None):
    return _override.set(value)


def reset_now(token) -> None:
    _override.reset(token)


def zone(name: str | None) -> ZoneInfo:
    try:
        return ZoneInfo(name or "UTC")
    except Exception:
        return ZoneInfo("UTC")


def is_timezone(name: str) -> bool:
    return name in available_timezones()


def local_now(tz: str) -> datetime:
    return now().astimezone(zone(tz))


def today(tz: str) -> date:
    return local_now(tz).date()


def at(day: date, t: time, tz: ZoneInfo) -> datetime:
    return datetime.combine(day, t, tzinfo=tz)


def day_bounds(day: date, tz: ZoneInfo) -> tuple[datetime, datetime]:
    return at(day, time.min, tz), at(day + timedelta(days=1), time.min, tz)


def week_start(day: date, first: int = 1) -> date:
    """First day of the week containing `day`; `first` is ISO weekday (1 = Monday, 7 = Sunday)."""
    return day - timedelta(days=(day.isoweekday() - first) % 7)
