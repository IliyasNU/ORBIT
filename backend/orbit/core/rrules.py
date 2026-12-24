"""Recurrence helpers shared by tasks, events and parsers."""

from __future__ import annotations

import datetime as dt
from datetime import datetime, timedelta
from functools import lru_cache
from types import SimpleNamespace

from dateutil import rrule as library

from .clock import zone

MAX_OCCURRENCES = 1500
_FAR = 5000

# The library looks for the next occurrence until the year 9999. For a rule that never comes true, such as 30 February,
# that takes seconds, and it happens each time a calendar is shown. Its only limit is this constant.
library.datetime = SimpleNamespace(**{**vars(dt), "MAXYEAR": 2100})  # type: ignore[attr-defined]

_FREQUENCIES = ("DAILY", "WEEKLY", "MONTHLY", "YEARLY")
_PARTS = frozenset(("INTERVAL", "COUNT", "UNTIL", "WKST", "BYDAY", "BYMONTHDAY", "BYYEARDAY", "BYWEEKNO", "BYMONTH", "BYSETPOS"))
_TIME = ("BYHOUR", "BYMINUTE", "BYSECOND")


def valid_rrule(value: str | None) -> str | None:
    """Normalise a rule, rejecting anything that never comes true or could expand endlessly."""
    if value is None or not value.strip():
        return None
    value = value.strip().removeprefix("RRULE:").upper()
    if "\n" in value or not value.startswith("FREQ="):
        raise ValueError("invalid recurrence rule")
    parts = [p.partition("=") for p in value.split(";") if p]
    if parts[0][2] not in _FREQUENCIES:
        raise ValueError("unsupported recurrence frequency")
    # Some calendars repeat the time of the event in its rule. Several times a day are more than a rule can say here.
    parts = [p for p in parts if not (p[0] in _TIME and p[2].isdigit())]
    names = [p[0] for p in parts[1:]]
    if len(set(names)) != len(names) or not _PARTS.issuperset(names):
        raise ValueError("invalid recurrence rule")
    by = {name: text for name, _, text in parts}
    if not (1 <= int(by.get("INTERVAL", "1")) <= 1000 and 1 <= int(by.get("COUNT", "1")) <= 100_000):
        raise ValueError("invalid recurrence rule")
    value = ";".join("".join(p) for p in parts)
    try:
        library.rrulestr(value, dtstart=datetime(2024, 1, 1), ignoretz=True)
        free = ";".join("".join(p) for p in parts if p[0] not in ("INTERVAL", "COUNT", "UNTIL"))
        possible = library.rrulestr(free, dtstart=datetime(2024, 1, 1), ignoretz=True).after(datetime(2023, 12, 31))
    except Exception as exc:
        raise ValueError("invalid recurrence rule") from exc
    if possible is None:
        raise ValueError("the rule never comes true")
    return value


@lru_cache(maxsize=4096)
def _stored(rule: str) -> str | None:
    """Rules are checked again when they are used: those from a restored archive have never been checked."""
    try:
        return valid_rrule(rule)
    except ValueError:
        return None


def _series(rule: str, start: datetime) -> library.rrule | None:
    known = _stored(rule)
    return library.rrulestr(known, dtstart=start, ignoretz=True) if known else None  # type: ignore[return-value]


def occurrences(rule: str, start: datetime, tz_name: str, lo: datetime, hi: datetime) -> list[datetime]:
    """Occurrences with lo <= t < hi. The wall-clock time stays constant across DST changes."""
    tz = zone(tz_name)
    lo_n = lo.astimezone(tz).replace(tzinfo=None)
    hi_n = hi.astimezone(tz).replace(tzinfo=None)
    rule = _local_until(rule, tz_name)
    parsed = _series(rule, _closer(rule, start.astimezone(tz).replace(tzinfo=None), lo_n))
    if parsed is None:
        return [start] if lo <= start < hi else []
    out: list[datetime] = []
    for t in parsed.xafter(lo_n, inc=True):
        if t >= hi_n or len(out) >= MAX_OCCURRENCES:
            break
        out.append(t.replace(tzinfo=tz))
    return out


def _closer(rule: str, start: datetime, lo: datetime) -> datetime:
    """A later start of the same series. A daily event of many years ago need not be counted up to today each time."""
    by = dict(p.split("=", 1) for p in rule.split(";") if "=" in p)
    days = {"DAILY": 1, "WEEKLY": 7}.get(by.get("FREQ", ""))
    if days is None or "COUNT" in by or not by.get("INTERVAL", "1").isdecimal():
        return start
    step = timedelta(days=days * max(1, int(by.get("INTERVAL", "1"))))
    # One step is left over, because the first week can begin before the first occurrence.
    return start + step * max(0, (lo - start) // step - 1)


def next_after(rule: str, start: datetime, after: datetime, tz_name: str) -> datetime | None:
    """Next naive occurrence strictly after `after`; both arguments are naive local times."""
    series = _series(_local_until(rule, tz_name), start)
    return series.after(after) if series else None


def one_less(rule: str) -> str | None:
    """What is left of a rule after one of its occurrences; None when that was the last one."""
    for part in rule.split(";"):
        if part.startswith("COUNT="):
            left = int(part[6:]) - 1
            return rule.replace(part, f"COUNT={left}") if left > 0 else None
    return rule


def rule_until(rule: str, start: datetime, tz_name: str) -> datetime | None:
    """Moment after which the series has no more occurrences; None when it never ends."""
    if "UNTIL=" not in rule and "COUNT=" not in rule:
        return None
    tz = zone(tz_name)
    first = start.astimezone(tz).replace(tzinfo=None)
    last = None
    for i, t in enumerate(_series(_local_until(rule, tz_name), first) or ()):
        last = t
        if i > _FAR:
            return None
    return (last or first).replace(tzinfo=tz)


def with_until(rule: str, until: datetime) -> str:
    """Limit a rule; `until` is stored in UTC as RFC 5545 requires."""
    parts = [p for p in rule.split(";") if not p.startswith(("UNTIL=", "COUNT="))]
    stamp = until.astimezone(zone("UTC")).strftime("%Y%m%dT%H%M%SZ")
    return ";".join([*parts, f"UNTIL={stamp}"])


def split(rule: str, start: datetime, tz_name: str, at: datetime) -> tuple[str, str]:
    """The rules of both halves of a series that is cut before its occurrence `at`."""
    rest = rule
    for part in rule.split(";"):
        if part.startswith("COUNT="):
            tz = zone(tz_name)
            cut, before = at.astimezone(tz).replace(tzinfo=None), 0
            for t in _series(rule, start.astimezone(tz).replace(tzinfo=None)) or ():
                if t >= cut or before > _FAR:
                    break
                before += 1
            rest = rule.replace(part, f"COUNT={max(1, int(part[6:]) - before)}")
    return with_until(rule, at - timedelta(seconds=1)), rest


def _local_until(rule: str, tz_name: str) -> str:
    """UNTIL is UTC in the rule but we expand in local time, so convert it."""
    parts = []
    for p in rule.split(";"):
        if p.startswith("UNTIL=") and p.endswith("Z"):
            t = datetime.strptime(p[6:], "%Y%m%dT%H%M%SZ").replace(tzinfo=zone("UTC"))
            p = "UNTIL=" + t.astimezone(zone(tz_name)).strftime("%Y%m%dT%H%M%S")
        parts.append(p)
    return ";".join(parts)
