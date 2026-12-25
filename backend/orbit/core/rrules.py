"""Recurrence helpers shared by tasks, events and parsers."""

from __future__ import annotations

import datetime as dt
from calendar import monthrange
from collections.abc import Callable
from datetime import datetime, time, timedelta
from functools import lru_cache
from itertools import islice
from types import SimpleNamespace

from dateutil import rrule as library
from dateutil.relativedelta import relativedelta

from .clock import zone

MAX_OCCURRENCES = 1500
_FAR = 5000

# The library looks for the next occurrence until the year 9999. For a rule that never comes true, such as 30 February,
# that takes seconds, and it happens each time a calendar is shown. Its only limit is this constant.
library.datetime = SimpleNamespace(**{**vars(dt), "MAXYEAR": 2100})  # type: ignore[attr-defined]

_FREQUENCIES = ("DAILY", "WEEKLY", "MONTHLY", "YEARLY")
_PARTS = frozenset(("INTERVAL", "COUNT", "UNTIL", "WKST", "BYDAY", "BYMONTHDAY", "BYYEARDAY", "BYWEEKNO", "BYMONTH", "BYSETPOS"))
_TIME = ("BYHOUR", "BYMINUTE", "BYSECOND")
_DAYS = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")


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


def occurs(rule: str, start: datetime, tz_name: str, at: datetime) -> bool:
    return bool(occurrences(rule, start, tz_name, at, at + timedelta(seconds=1)))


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


def _stamp(moment: datetime) -> str:
    return moment.astimezone(zone("UTC")).strftime("%Y%m%dT%H%M%SZ")


def with_until(rule: str, until: datetime) -> str:
    """Limit a rule; `until` is stored in UTC as RFC 5545 requires."""
    parts = [p for p in rule.split(";") if not p.startswith(("UNTIL=", "COUNT="))]
    return ";".join([*parts, f"UNTIL={_stamp(until)}"])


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


# --- a series that is moved ------------------------------------------------------------------------
# All moments below are naive local ones: a series lives in wall-clock time.

Place = Callable[[datetime], datetime]
Parts = dict[str, str]


def _parts(rule: str) -> Parts:
    return dict(p.split("=", 1) for p in rule.split(";") if "=" in p)


def _text(parts: Parts) -> str:
    return ";".join(f"{k}={v}" for k, v in parts.items())


def _endless(parts: Parts) -> Parts:
    return {k: v for k, v in parts.items() if k not in ("UNTIL", "COUNT")}


def same_rhythm(a: str, b: str) -> bool:
    """Whether two rules differ at most in when they end."""
    usual = {"INTERVAL": "1", "WKST": "MO"}
    x, y = ({k: set(v.split(",")) for k, v in _endless(_parts(r)).items() if usual.get(k) != v} for r in (a, b))
    return x == y


def _holds(parts: Parts, start: datetime, at: datetime) -> bool:
    series = _series(_text(_endless(parts)), start)
    return series is not None and series.after(at - timedelta(seconds=1)) == at


def moved(rule: str, start: datetime, old: datetime, new: datetime, tz_name: str) -> tuple[str, datetime, Place]:
    """A series after its occurrence `old` was put at `new`: its rule, its start, and where every other occurrence has gone.

    The rhythm follows the way people mean it. Of a class on Mondays and Wednesdays only the day that was moved changes, "the 25th of
    each month" becomes "the 26th", and "the third Monday" becomes "the third Tuesday".
    """
    parts = _parts(rule)
    if new.date() == old.date() or _stored(rule) is None:
        text, first, place = rule, start + (new - old), _step(new - old)
    elif parts["FREQ"] in ("DAILY", "WEEKLY"):
        text, first, place = _moved_week(parts, start, old, new)
    else:
        text, first, place = _moved_month(parts, start, old, new, tz_name)
    if "UNTIL" in parts and (last := rule_until(rule, start.replace(tzinfo=zone(tz_name)), tz_name)):
        # Later in the day, or a day later, the last one could fall behind the end of the series. Moving is no reason to lose it.
        end = place(last.replace(tzinfo=None))
        if end not in (_series(_local_until(text, tz_name), first) or ()):
            text = with_until(text, datetime.combine(end, time(23, 59, 59), tzinfo=zone(tz_name)))
    return text, first, place


def _step(by: timedelta) -> Place:
    return lambda t: t + by


def _moved_week(parts: Parts, start: datetime, old: datetime, new: datetime) -> tuple[str, datetime, Place]:
    by, days = new - old, (new.date() - old.date()).days
    names = [n[-2:] for n in parts["BYDAY"].split(",")] if "BYDAY" in parts else []  # a number says nothing within a week
    a, b = _DAYS[old.weekday()], _DAYS[new.weekday()]
    if len(names) > 1 and a in names and a != b:
        def place(t: datetime) -> datetime:
            return t + (by if t.weekday() == old.weekday() else by - timedelta(days=days))

        other = {**parts, "BYDAY": ",".join(sorted({b if n == a else n for n in names}, key=_DAYS.index))}
        first = min((place(t) for t in islice(_series(_text(_endless(parts)), start) or (), len(names))), default=start + by)
        if _holds(other, first, new):
            return _text(other), first, place

    def turn(name: str) -> str:
        return _DAYS[(_DAYS.index(name) + days) % 7]

    if names:
        parts = {**parts, "BYDAY": ",".join(turn(n) for n in names)}
    if parts.get("INTERVAL", "1") != "1":
        # "Every second week" also depends on the day a week begins with.
        parts = {**parts, "WKST": turn(parts.get("WKST", "MO"))}
    return _text(parts), start + by, _step(by)


def _moved_month(parts: Parts, start: datetime, old: datetime, new: datetime, tz_name: str) -> tuple[str, datetime, Place]:
    """Months and years. A rule that says its date in a way that cannot follow becomes "each month on the date of `new`"."""
    plain = {k: v for k, v in parts.items() if not k.startswith("BY")}
    ahead = (old.year - start.year) * 12 + old.month - start.month
    options = [(p, _first_in_month(p, new, ahead)) for p in (_with_date(parts, old, new), plain)]
    text, first = next(((_text(p), t) for p, t in options if t and _holds(p, t, new)), (_text(plain), new))
    # A month has its own length, so the others are not all moved by the same number of days: the third one stays the third.
    before, after = (_series(_local_until(r, tz_name), t) or () for r, t in ((_text(parts), start), (text, first)))
    table = dict(zip(islice(before, MAX_OCCURRENCES), islice(after, MAX_OCCURRENCES), strict=False))
    return text, first, lambda t: table.get(t, t + (new - old))


def _with_date(parts: Parts, old: datetime, new: datetime) -> Parts:
    """The same rule with the date of `new` in the place of the date of `old`."""
    def left(d: datetime) -> int:
        return monthrange(d.year, d.month)[1] - d.day + 1  # 1 is the last day of the month

    def week(n: int) -> int:
        return (n + 6) // 7

    a, b = _DAYS[old.weekday()], _DAYS[new.weekday()]
    nth = week(new.day) if week(new.day) < 5 else -1  # not every month has a fifth Monday, but every month has a last one
    swap = {
        "BYMONTHDAY": {str(old.day): str(new.day), f"-{left(old)}": f"-{left(new)}"},
        "BYDAY": {a: b, f"{week(old.day)}{a}": f"{nth}{b}", f"-{week(left(old))}{a}": f"-{week(left(new))}{b}"},
        "BYMONTH": {str(old.month): str(new.month)},
    }
    return {k: ",".join(dict.fromkeys(swap[k].get(n.lstrip("+"), n) for n in v.split(","))) if k in swap else v for k, v in parts.items()}


def _first_in_month(parts: Parts, new: datetime, ahead: int) -> datetime | None:
    """The first occurrence of a rule that comes to `new` after `ahead` months."""
    named = {k: v for k, v in _endless(parts).items() if k != "INTERVAL"}
    if not any(k.startswith("BY") for k in named):
        # Such a rule takes its date from the start.
        named["BYMONTHDAY"] = str(new.day)
        if named["FREQ"] == "YEARLY":
            named["BYMONTH"] = str(new.month)
    year, month = divmod(new.year * 12 + new.month - 1 - ahead, 12)
    begin = new.replace(year=year, month=month + 1, day=1)
    series = _series(_text(named), begin)
    return series.after(begin, inc=True) if series else None


def anchored(rule: str, start: datetime, at: datetime) -> datetime:
    """The start of a series with a new rhythm. "Every second week", said on the class of 25 January, has to include that class."""
    parts = _parts(rule)
    if at < start or _holds(parts, start, at) or not _holds(parts, at, at):
        return start
    every = int(parts.get("INTERVAL", "1"))
    if parts["FREQ"] in ("DAILY", "WEEKLY"):
        step = timedelta(days=every * (7 if parts["FREQ"] == "WEEKLY" else 1))
        return at - step * ((at - start) // step)
    months = every * (12 if parts["FREQ"] == "YEARLY" else 1)
    for back in range(((at.year - start.year) * 12 + at.month - start.month) // months, 0, -1):
        first = at - relativedelta(months=back * months)
        if first >= start and first.day == at.day:
            return first
    return at
