"""Recurrence helpers shared by tasks, events and parsers."""

from __future__ import annotations

import datetime as dt
from calendar import monthrange
from collections.abc import Callable
from datetime import date, datetime, time, timedelta
from functools import lru_cache
from itertools import islice, takewhile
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

Parts = dict[str, str]


def _parts(rule: str) -> Parts:
    return dict(p.split("=", 1) for p in rule.split(";") if "=" in p)


def _text(parts: Parts) -> str:
    return ";".join(f"{k}={v}" for k, v in parts.items())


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
    return library.rrulestr(_in_short_months(known, start.month, start.day), dtstart=start, ignoretz=True) if known else None  # type: ignore[return-value]


_NO_DATE = {"BYDAY", "BYSETPOS", "BYWEEKNO", "BYYEARDAY"}  # rules that say in another way which day they mean


@lru_cache(maxsize=4096)
def _late_date(rule: str, month: int, day: int) -> dict[str, str]:
    """The date of a rule when it is one that not every month has: the 29th, 30th or 31st, or a 29 February of each year."""
    parts = _parts(rule)
    date = parts.get("BYMONTHDAY", str(day))
    if _NO_DATE & parts.keys() or date not in ("29", "30", "31"):
        return {}
    if parts["FREQ"] == "YEARLY":
        return {"BYMONTH": "2", "BYMONTHDAY": "29"} if parts.get("BYMONTH", str(month)) == "2" else {}
    return {"BYMONTHDAY": date} if parts["FREQ"] == "MONTHLY" else {}


def _in_short_months(rule: str, month: int, day: int) -> str:
    """The rent is due on the 31st, also in February: where a month has no such day, its last one is meant."""
    if not (late := _late_date(rule, month, day)):
        return rule
    return _text({**_parts(rule), **late, "BYMONTHDAY": ",".join(str(d) for d in range(28, int(late["BYMONTHDAY"]) + 1)), "BYSETPOS": "-1"})


def as_elsewhere(rule: str, start: datetime) -> str:
    """A rule of another calendar program. Those leave out months without a 31st, and here it has to look the same."""
    late = _late_date(rule, start.month, start.day)
    return _text({**_parts(rule), **late, "BYSETPOS": "1"}) if late else rule


def dated(rule: str, day: date) -> str:
    """A repeating task takes its date from the one before. After a short month that would be another one, so the rule remembers it."""
    late = {} if any(k.startswith("BY") for k in _parts(rule)) else _late_date(rule, day.month, day.day)
    return _text({**_parts(rule), **late}) if late else rule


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
    # Looked up with a margin and compared as moments: an hour that a clock change leaves out is equal to no other time.
    near = occurrences(rule, start, tz_name, at - timedelta(hours=2), at + timedelta(hours=2))
    return at.timestamp() in {t.timestamp() for t in near}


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
    each month" becomes "the 26th", and "the third Monday" becomes "the third Tuesday". No occurrence is lost on the way.
    """
    by = new - old
    if _stored(rule) is None:
        return rule, start + by, _step(by)
    parts = _parts(rule)
    free = _endless(parts)
    if new.date() == old.date():
        kept, first, place = free, start + by, _step(by)
    elif parts["FREQ"] in ("DAILY", "WEEKLY"):
        kept, first, place = _one_weekday(free, start, old, new) or _whole_week(free, start, old, new)
    else:
        kept, first, place = _moved_month(free, start, old, new)
    if free == parts:
        return _text(kept), first, place

    # Later in the day, or a day later, the last ones could fall behind the end of the series. Moving is no reason to lose them.
    last = max((place(t) for t in _all(rule, start, tz_name)), default=first)
    if "COUNT" in parts:
        up_to_last = sum(1 for _ in takewhile(lambda t: t <= last, _series(_text(kept), first) or ()))
        end = {"COUNT": str(max(int(parts["COUNT"]), up_to_last))}
    else:
        until = _parts(_local_until(rule, tz_name))["UNTIL"]
        fits = f"{last:%Y%m%dT%H%M%S}" <= until.ljust(15, "0")
        end = {"UNTIL": parts["UNTIL"] if fits else _stamp(datetime.combine(last, time(23, 59, 59), tzinfo=zone(tz_name)))}
    return _text({**kept, **end}), first, place


def _step(by: timedelta) -> Place:
    return lambda t: t + by


def _all(rule: str, start: datetime, tz_name: str) -> list[datetime]:
    return list(islice(_series(_local_until(rule, tz_name), start) or (), _FAR))


def _weekdays(parts: Parts) -> list[str]:
    """The weekdays a rule names, without numbers: within a week they say nothing."""
    return [n[-2:] for n in parts["BYDAY"].split(",")] if "BYDAY" in parts and parts["FREQ"] in ("DAILY", "WEEKLY") else []


def _one_weekday(parts: Parts, start: datetime, old: datetime, new: datetime) -> tuple[Parts, datetime, Place] | None:
    """Another weekday in the place of one of several. None when the others could not stay where they are."""
    names, a, b = _weekdays(parts), _DAYS[old.weekday()], _DAYS[new.weekday()]
    if len(names) < 2 or a not in names or b in names or old.time() != new.time():
        return None

    def place(t: datetime) -> datetime:
        return t + (new - old) if t.weekday() == old.weekday() else t

    other = {**parts, "BYDAY": ",".join(sorted((b if n == a else n for n in names), key=_DAYS.index))}
    places = {place(t) for t in (old, *islice(_series(_text(parts), start) or (), 4 * len(names)))}
    first = min(places)
    # With "every second week" the day may have come into a week that is left out, and then this rule would move the others too.
    fits = places <= set(takewhile(lambda t: t <= max(places), _series(_text(other), first) or ()))
    return (other, first, place) if fits else None


def _whole_week(parts: Parts, start: datetime, old: datetime, new: datetime) -> tuple[Parts, datetime, Place]:
    """All weekdays move by as much."""
    days = (new.date() - old.date()).days

    def turn(name: str) -> str:
        return _DAYS[(_DAYS.index(name) + days) % 7]

    if names := _weekdays(parts):
        parts = {**parts, "BYDAY": ",".join(turn(n) for n in names)}
    if parts.get("INTERVAL", "1") != "1":
        # "Every second week" also depends on the day a week begins with.
        parts = {**parts, "WKST": turn(parts.get("WKST", "MO"))}
    return parts, start + (new - old), _step(new - old)


def comes_apart(rule: str, start: datetime, old: datetime, new: datetime) -> bool:
    """Whether one weekday has to leave its series to get from `old` to `new`, because the others keep their hour and their weeks."""
    if _stored(rule) is None or old.weekday() == new.weekday():
        return False
    parts = _endless(_parts(rule))
    names = _weekdays(parts)
    return len(names) > 1 and _DAYS[old.weekday()] in names and _one_weekday(parts, start, old, new) is None


def parted(rule: str, start: datetime, weekday: int, tz_name: str) -> tuple[tuple[str, datetime], tuple[str, datetime]] | None:
    """A series on several weekdays as two of them: the one of `weekday`, and the others. None when there is nothing to divide."""
    parts, days = _parts(rule), _all(rule, start, tz_name)
    mine, others = [t for t in days if t.weekday() == weekday], [t for t in days if t.weekday() != weekday]
    if not mine or not others:
        return None

    def part(names: list[str], left: list[datetime]) -> tuple[str, datetime]:
        count = {"COUNT": str(len(left))} if "COUNT" in parts else {}
        return _text({**parts, "BYDAY": ",".join(names), **count}), left[0]

    names, a = _weekdays(parts), _DAYS[weekday]
    return part([a], mine), part([n for n in names if n != a], others)


def _moved_month(parts: Parts, start: datetime, old: datetime, new: datetime) -> tuple[Parts, datetime, Place]:
    """Months and years. A rule that says its date in a way that cannot follow becomes "each month on the date of `new`"."""
    plain = {k: v for k, v in parts.items() if not k.startswith("BY")}
    ahead = (old.year - start.year) * 12 + old.month - start.month
    # On "the 1st and the 15th", begun on the 15th, one of the first month is left out.
    left_out = sum(1 for _ in takewhile(lambda t: t < start, _series(_text(parts), start.replace(day=1)) or ())) if plain != parts else 0
    options = [(p, _first_in_month(p, new, ahead, left_out)) for p in (_with_date(parts, old, new), plain)]
    kept, first = next(((p, t) for p, t in options if t and _holds(p, t, new)), (plain, new))

    def by_month(series: Parts, begin: datetime) -> dict[int, list[datetime]]:
        out: dict[int, list[datetime]] = {}
        for t in islice(_series(_text(series), begin) or (), MAX_OCCURRENCES):
            out.setdefault(t.year * 12 + t.month, []).append(t)
        return out

    # Months differ in length and some have no 31st, so the others are found by their month and not by a number of days.
    before, after = by_month(parts, start), by_month(kept, first)
    further = (new.year - old.year) * 12 + new.month - old.month
    table = {t: x for month, days in before.items() for t, x in zip(days, after.get(month + further, ()), strict=False)}
    table[old] = new
    return kept, first, lambda t: table.get(t, t + (new - old))


def _with_date(parts: Parts, old: datetime, new: datetime) -> Parts:
    """The same rule with the date of `new` in the place of the date of `old`."""
    def left(d: datetime) -> int:
        return monthrange(d.year, d.month)[1] - d.day + 1  # 1 is the last day of the month

    def week(n: int) -> int:
        return (n + 6) // 7

    a, b = _DAYS[old.weekday()], _DAYS[new.weekday()]
    # "The last Friday", put into the next month, is counted from the beginning there; "the 1st", put a day earlier, is the last day.
    turn = (new.year * 12 + new.month) - (old.year * 12 + old.month)
    from_start = (str(new.day), f"{week(new.day) if week(new.day) < 5 else -1}{b}")  # not every month has a fifth Monday
    from_end = (f"-{left(new)}", f"-{week(left(new))}{b}")
    swap = {
        "BYMONTHDAY": {str(old.day): (from_end if turn < 0 and left(new) == 1 else from_start)[0], f"-{left(old)}": (from_start if turn > 0 else from_end)[0]},
        "BYDAY": {
            a: b, f"{week(old.day)}{a}": (from_end if turn < 0 else from_start)[1],
            f"-{week(left(old))}{a}": (from_start if turn > 0 else from_end)[1],
        },
        "BYMONTH": {str(old.month): str(new.month)},
    }  # fmt: skip
    return {k: ",".join(dict.fromkeys(swap[k].get(n.lstrip("+"), n) for n in v.split(","))) if k in swap else v for k, v in parts.items()}


def _first_in_month(parts: Parts, new: datetime, ahead: int, left_out: int) -> datetime | None:
    """The first occurrence of a rule that comes to `new` after `ahead` months."""
    named = {k: v for k, v in _endless(parts).items() if k != "INTERVAL"}
    if not any(k.startswith("BY") for k in named):
        # Such a rule takes its date from the start.
        named["BYMONTHDAY"] = str(new.day)
        if named["FREQ"] == "YEARLY":
            named["BYMONTH"] = str(new.month)
    year, month = divmod(new.year * 12 + new.month - 1 - ahead, 12)
    return next(islice(_series(_text(named), new.replace(year=year, month=month + 1, day=1)) or (), left_out, None), None)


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
