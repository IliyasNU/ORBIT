"""Recurrence helpers shared by tasks, events and parsers."""

from __future__ import annotations

from datetime import datetime

from dateutil.rrule import rrulestr

from .clock import zone

MAX_OCCURRENCES = 1500


def valid_rrule(value: str | None) -> str | None:
    """Normalise a rule, rejecting anything that could expand endlessly within a day."""
    if value is None or not value.strip():
        return None
    value = value.strip().removeprefix("RRULE:").upper()
    if "\n" in value or not value.startswith("FREQ="):
        raise ValueError("invalid recurrence rule")
    freq = value.split(";", 1)[0].removeprefix("FREQ=")
    if freq not in ("DAILY", "WEEKLY", "MONTHLY", "YEARLY"):
        raise ValueError("unsupported recurrence frequency")
    try:
        rrulestr(value, dtstart=datetime(2024, 1, 1), ignoretz=True)
    except Exception as exc:
        raise ValueError("invalid recurrence rule") from exc
    return value


def occurrences(rule: str, start: datetime, tz_name: str, lo: datetime, hi: datetime) -> list[datetime]:
    """Occurrences with lo <= t < hi. The wall-clock time stays constant across DST changes."""
    tz = zone(tz_name)
    naive = start.astimezone(tz).replace(tzinfo=None)
    parsed = rrulestr(_local_until(rule, tz_name), dtstart=naive, ignoretz=True)
    lo_n = lo.astimezone(tz).replace(tzinfo=None)
    hi_n = hi.astimezone(tz).replace(tzinfo=None)
    out: list[datetime] = []
    for t in parsed.xafter(lo_n, inc=True):
        if t >= hi_n or len(out) >= MAX_OCCURRENCES:
            break
        out.append(t.replace(tzinfo=tz))
    return out


def next_after(rule: str, start: datetime, after: datetime) -> datetime | None:
    """Next naive occurrence strictly after `after`; both arguments are naive local times."""
    return rrulestr(rule, dtstart=start, ignoretz=True).after(after)


def rule_until(rule: str, start: datetime, tz_name: str) -> datetime | None:
    """Moment after which the series has no more occurrences; None when it never ends."""
    if "UNTIL=" not in rule and "COUNT=" not in rule:
        return None
    tz = zone(tz_name)
    parsed = rrulestr(_local_until(rule, tz_name), dtstart=start.astimezone(tz).replace(tzinfo=None), ignoretz=True)
    last = None
    for i, t in enumerate(parsed):
        last = t
        if i > 5000:
            return None
    return (last or start.astimezone(tz).replace(tzinfo=None)).replace(tzinfo=tz)


def with_until(rule: str, until: datetime) -> str:
    """Limit a rule; `until` is stored in UTC as RFC 5545 requires."""
    parts = [p for p in rule.split(";") if not p.startswith(("UNTIL=", "COUNT="))]
    stamp = until.astimezone(zone("UTC")).strftime("%Y%m%dT%H%M%SZ")
    return ";".join([*parts, f"UNTIL={stamp}"])


def _local_until(rule: str, tz_name: str) -> str:
    """UNTIL is UTC in the rule but we expand in local time, so convert it."""
    parts = []
    for p in rule.split(";"):
        if p.startswith("UNTIL=") and p.endswith("Z"):
            t = datetime.strptime(p[6:], "%Y%m%dT%H%M%SZ").replace(tzinfo=zone("UTC"))
            p = "UNTIL=" + t.astimezone(zone(tz_name)).strftime("%Y%m%dT%H%M%S")
        parts.append(p)
    return ";".join(parts)
