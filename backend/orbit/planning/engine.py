"""The scheduling engine. Pure logic: no database, no clock, fully deterministic.

How it works
------------
1. Free time is computed per day from the user's focus windows minus fixed commitments.
2. Work is cut into sessions of a comfortable length. Each session gets an *ideal day*: exam
   preparation is spread out, assignments finish before the deadline with a margin, protected weekly
   time is spread across the week, and undated work fills what is left.
3. Sessions are placed earliest-deadline-first. Every candidate slot is scored for closeness to the
   ideal day, day load, energy, variety, fragmentation and stability (staying where it already was).
4. What does not fit is relaxed in steps (use the safety margin, stretch the day a little, shorten
   sessions) and finally reported honestly with the amount of missing time. Days are never overfilled.

Every placed block carries machine-readable reasons, so the interface can explain itself.
"""

from __future__ import annotations

import math
from bisect import insort
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from datetime import date, datetime, time, timedelta, tzinfo
from heapq import heappop, heappush
from typing import Any

GRID = 15  # minutes; block starts snap to this grid

PEAKS: dict[str, tuple[time, time]] = {
    "morning": (time(8), time(12)),
    "afternoon": (time(13), time(17)),
    "evening": (time(18), time(22)),
}
HABIT_WINDOWS: dict[str, tuple[time, time]] = {
    "morning": (time(6), time(11)),
    "day": (time(11), time(17)),
    "evening": (time(17), time(23)),
}
ERRAND_HOURS = (time(10), time(20))  # shops are open, people pick up the phone


@dataclass(frozen=True, slots=True)
class Span:
    start: datetime
    end: datetime

    @property
    def minutes(self) -> int:
        return int((self.end - self.start).total_seconds() // 60)


@dataclass(slots=True)
class Work:
    """A task as the engine sees it. `minutes` is the remaining effort still to be planned."""

    id: str
    title: str
    minutes: int
    due: datetime | None = None
    not_before: datetime | None = None
    priority: int = 0
    deep: bool | None = None
    group: str | None = None  # course or project: used for variety
    spread: bool = False  # exam preparation: many short returns beat one long session
    depends_on: tuple[str, ...] = ()
    order: float = 0.0  # stable order inside a project or roadmap
    weekly: str | None = None  # name of the protected-time budget this task is drawn from
    estimated: bool = True  # False when the duration is a default guess
    soft: bool = False  # `due` is only a pace (interim date of a project), not a promise to anyone
    window: str = "any"  # part of the day the user has asked for
    follows: tuple[str, ...] = ()  # better after these, but not at any price: an essay after the text it is about


@dataclass(slots=True)
class Routine:
    """Something small that wants a moment of the day and no focus: a habit, or an errand for a certain day."""

    id: str
    title: str
    minutes: int
    per_week: int = 1
    weekdays: tuple[int, ...] = ()
    window: str = "any"
    fixed: time | None = None
    done_days: frozenset[date] = frozenset()  # days already logged or already planned by hand
    on: date | None = None  # an errand and its day


@dataclass(slots=True)
class Existing:
    """A currently planned movable block; the engine prefers to leave it where it is."""

    id: str
    item: str
    start: datetime
    end: datetime
    reasons: list[dict[str, Any]] = field(default_factory=list)


@dataclass(slots=True)
class Rules:
    tz: tzinfo
    windows: dict[int, list[tuple[time, time]]]  # ISO weekday → focus windows
    wake: time = time(7, 30)
    sleep: time = time(23, 30)
    max_focus: int = 240
    block: int = 60
    block_max: int = 90
    block_floor: int = 25
    buffer: int = 10
    peak: str = "morning"
    deadline_buffer_days: int = 1
    allow_stretch: bool = True
    # Per-day multiplier of max_focus, e.g. lighter first days after a break.
    capacity: dict[date, float] = field(default_factory=dict)
    # Protected weekly minutes per budget name (projects and roadmaps).
    weekly_budgets: dict[str, int] = field(default_factory=dict)


@dataclass(slots=True)
class Placed:
    item: str
    kind: str  # task|habit
    title: str
    start: datetime
    end: datetime
    reasons: list[dict[str, Any]]
    existing_id: str | None = None


@dataclass(slots=True)
class Unplaced:
    item: str
    title: str
    minutes: int  # missing minutes
    reason: str  # no_time_before_due|overdue|blocked|horizon|no_free_time
    due: datetime | None = None


@dataclass(slots=True)
class DayLoad:
    day: date
    capacity: int
    focus: int
    fixed: int
    free: int


@dataclass(slots=True)
class Plan:
    blocks: list[Placed]
    unplaced: list[Unplaced]
    days: list[DayLoad]


@dataclass(slots=True)
class _Session:
    work: Work
    index: int
    count: int
    minutes: int
    earliest: datetime
    latest: datetime  # preferred limit, includes the safety margin
    hard: datetime  # true limit
    ideal: float  # day offset from the horizon start
    reason: dict[str, Any]
    rank: float | None = None  # order among sessions with the same limit; defaults to index / count


class Calendar:
    """Free time bookkeeping for the horizon."""

    def __init__(
        self,
        start: datetime,
        days: int,
        rules: Rules,
        busy: Iterable[Span],
        fixed_work: Iterable[tuple[Span, Work]] = (),
    ):
        self.rules = rules
        self.now = start
        self.first = start.astimezone(rules.tz).date()
        self.days = [self.first + timedelta(days=i) for i in range(days)]
        self.busy: dict[date, list[Span]] = {d: [] for d in self.days}
        for span in busy:
            self._add_busy(span)
        self.focus: dict[date, int] = dict.fromkeys(self.days, 0)
        self.fixed: dict[date, int] = {
            d: sum(s.minutes for s in _merge(self.busy[d])) for d in self.days
        }
        self.work_blocks: dict[date, list[tuple[Span, Work]]] = {d: [] for d in self.days}
        self._initial_free = {d: sum(s.minutes for s in self.free(d)) for d in self.days}
        # Blocks pinned by the user are commitments, but they also use up the day's focus.
        for span, w in fixed_work:
            day = span.start.astimezone(rules.tz).date()
            self._add_busy(span)
            if day in self.focus:
                self.focus[day] += span.minutes
                self.work_blocks[day].append((span, w))

    def _add_busy(self, span: Span) -> None:
        tz = self.rules.tz
        day = span.start.astimezone(tz).date()
        last = (span.end - timedelta(microseconds=1)).astimezone(tz).date()
        while day <= last:
            if day in self.busy:
                lo = max(span.start, datetime.combine(day, time.min, tz))
                hi = min(span.end, datetime.combine(day + timedelta(days=1), time.min, tz))
                if hi > lo:
                    insort(self.busy[day], Span(lo, hi), key=lambda s: s.start)
            day += timedelta(days=1)

    def occupy(self, day: date, span: Span) -> None:
        insort(self.busy[day], span, key=lambda s: s.start)

    def limit(self, day: date) -> int:
        """Focus minutes we are willing to plan on this day."""
        base = self.rules.max_focus * self.rules.capacity.get(day, 1.0)
        return int(min(base, self._initial_free[day]))

    def free(self, day: date, *, waking: bool = False) -> list[Span]:
        """Free spans inside focus windows (or all waking hours), keeping buffers around busy time."""
        r = self.rules
        ranges = [(r.wake, r.sleep)] if waking else r.windows.get(day.isoweekday(), [])
        pad = timedelta(minutes=r.buffer)
        out: list[Span] = []
        for lo, hi in ranges:
            start = datetime.combine(day, lo, r.tz)
            end = datetime.combine(day, hi, r.tz)
            if hi <= lo:  # a waking day that ends after midnight
                end += timedelta(days=1)
            cursor = max(start, _snap(self.now))
            for b in _merge(self.busy[day]):
                if b.end + pad <= cursor:
                    continue
                if b.start - pad >= end:
                    break
                if b.start - pad > cursor:
                    out.append(Span(cursor, min(b.start - pad, end)))
                cursor = max(cursor, b.end + pad)
            if cursor < end:
                out.append(Span(cursor, end))
        return [Span(_snap(s.start), s.end) for s in out if s.end > _snap(s.start)]


def _merge(spans: Iterable[Span]) -> list[Span]:
    out: list[Span] = []
    for s in spans:
        if out and s.start <= out[-1].end:
            if s.end > out[-1].end:
                out[-1] = Span(out[-1].start, s.end)
        else:
            out.append(s)
    return out


def _snap(t: datetime) -> datetime:
    """Round up to the grid."""
    base = t.replace(second=0, microsecond=0)
    if base < t:
        base += timedelta(minutes=1)
    extra = (-(base.hour * 60 + base.minute)) % GRID
    return base + timedelta(minutes=extra)


def split_minutes(total: int, ideal: int, longest: int, floor: int) -> list[int]:
    """Cut an amount of work into comfortable sessions, in 5-minute steps, without tiny leftovers."""
    total = max(5, 5 * math.ceil(total / 5))
    if total <= max(ideal, floor):
        return [total]
    count = max(1, round(total / ideal))
    while total / count > longest:
        count += 1
    base = 5 * (total // count // 5)
    sizes = [base] * count
    rest = total - base * count
    i = 0
    while rest > 0:
        sizes[i % count] += 5
        rest -= 5
        i += 1
    return sizes


def plan(
    *,
    now: datetime,
    days: int,
    rules: Rules,
    work: list[Work],
    routines: list[Routine] = (),  # type: ignore[assignment]
    busy: list[Span] = (),  # type: ignore[assignment]
    existing: list[Existing] = (),  # type: ignore[assignment]
    pinned: list[tuple[Span, Work]] = (),  # type: ignore[assignment]
    keep: bool = False,
) -> Plan:
    """Build a plan. With `keep`, blocks that are still valid stay exactly where they are and only the
    rest is planned. If a deadline then runs short, first only the less urgent blocks standing before that
    deadline give way, and only as a last resort the whole plan is reconsidered."""

    def attempt(anchored: bool, yield_to: datetime | None = None) -> Plan:
        copies = [replace(w) for w in work]
        return _plan(now, days, rules, copies, routines, busy, existing, pinned, anchored, yield_to)

    if not keep or not existing:
        return attempt(False)
    result = attempt(True)
    short = [u for u in result.unplaced if u.reason == "no_time_before_due" and u.due]
    if _shortage(result) >= GRID and short:
        limit = max(u.due for u in short if u.due)
        for other in (lambda: attempt(True, limit), lambda: attempt(False)):
            candidate = other()
            if _shortage(result) - _shortage(candidate) >= GRID:
                result = candidate
            if _shortage(result) < GRID:
                break
    return result


def _shortage(p: Plan) -> int:
    return sum(u.minutes for u in p.unplaced if u.reason == "no_time_before_due")


def _plan(
    now: datetime,
    days: int,
    rules: Rules,
    work: list[Work],
    routines: Iterable[Routine],
    busy: Iterable[Span],
    existing: Iterable[Existing],
    pinned: Iterable[tuple[Span, Work]],
    anchored: bool,
    yield_to: datetime | None,
) -> Plan:
    cal = Calendar(now, days, rules, busy, pinned)
    horizon_end = datetime.combine(cal.days[-1] + timedelta(days=1), time.min, rules.tz)
    old: dict[str, list[Existing]] = defaultdict(list)
    for e in sorted(existing, key=lambda e: e.start):
        old[e.item].append(e)

    blocks: list[Placed] = []
    unplaced: list[Unplaced] = []

    ready, blocked = _resolve_dependencies(work, now)
    for w in blocked:
        unplaced.append(Unplaced(w.id, w.title, w.minutes, "blocked", w.due))

    finish: dict[str, datetime] = {}  # when the last session of a task ends
    if anchored:
        blocks += _anchor(cal, ready, list(routines), old, finish, yield_to)
        routines = [replace(r, done_days=r.done_days | _days_of(blocks, r.id, rules.tz)) for r in routines]
    placed_routines, no_room = _place_routines(cal, routines, old)
    blocks += placed_routines
    unplaced += no_room

    sessions, later = _sessions(cal, ready, horizon_end)
    unplaced += later

    stream: dict[str, datetime] = {}  # roadmap steps follow each other inside a weekly budget
    parts: dict[str, int] = defaultdict(int)
    missing: dict[str, int] = defaultdict(int)
    by_id = {w.id: w for w in ready}

    for s in sessions:
        earliest = s.earliest
        for dep in s.work.depends_on:
            if dep in by_id:
                if missing.get(dep):
                    earliest = horizon_end  # its prerequisite does not fit, so neither does this
                    break
                earliest = max(earliest, finish.get(dep, earliest))
        s = replace(s, earliest=earliest)
        lane = s.work.weekly
        placed = []
        read = max((finish[i] for i in s.work.follows if i in finish), default=earliest)
        if read > earliest:
            placed = _place(cal, replace(s, earliest=read), old)
        if not placed and lane in stream and stream[lane] > earliest:
            placed = _place(cal, replace(s, earliest=stream[lane]), old)
        placed = placed or _place(cal, s, old)
        if not placed:
            missing[s.work.id] += s.minutes
            continue
        for block in placed:
            blocks.append(block)
            finish[s.work.id] = max(finish.get(s.work.id, block.end), block.end)
            if lane:
                stream[lane] = max(stream.get(lane, block.end), block.end)
            parts[s.work.id] += 1
        covered = sum(int((b.end - b.start).total_seconds() // 60) for b in placed)
        if covered < s.minutes:
            missing[s.work.id] += s.minutes - covered

    for item in list(missing):
        if missing[item] > 0 and by_id[item].due is not None:
            missing[item] -= _extend(cal, by_id[item], blocks, missing[item])

    for item, minutes in missing.items():
        if minutes <= 0:
            continue
        w = by_id[item]
        if w.due and now < w.due <= horizon_end and not w.soft:
            reason = "no_time_before_due"
        else:
            reason = "no_free_time"
        unplaced.append(Unplaced(w.id, w.title, minutes, reason, w.due))

    _resequence(blocks, by_id)
    blocks.sort(key=lambda b: (b.start, b.title))
    _number_parts(blocks)
    _reuse_ids(blocks, old)
    loads = [
        DayLoad(
            day=d,
            capacity=cal.limit(d),
            focus=cal.focus[d],
            fixed=cal.fixed[d],
            free=max(0, sum(s.minutes for s in cal.free(d))),
        )
        for d in cal.days
    ]
    return Plan(blocks, unplaced, loads)


def _anchor(
    cal: Calendar,
    ready: list[Work],
    routines: list[Routine],
    old: dict[str, list[Existing]],
    finish: dict[str, datetime],
    yield_to: datetime | None,
) -> list[Placed]:
    """Keep existing blocks that still make sense and subtract them from the remaining work.

    Blocks before `yield_to` are released when their own deadline is later than that."""
    tz = cal.rules.tz
    out: list[Placed] = []
    loose: set[str] = set()  # tasks that need new sessions; whatever depends on them must be replanned too

    def fits(e: Existing) -> bool:
        day = e.start.astimezone(tz).date()
        if e.start < cal.now or day not in cal.busy:
            return False
        return all(e.end <= b.start or e.start >= b.end for b in cal.busy[day])

    for r in routines:
        for e in old.get(r.id, []):
            day = e.start.astimezone(tz).date()
            wrong_day = day != r.on if r.on else r.weekdays and day.isoweekday() not in r.weekdays
            if day in r.done_days or wrong_day or Span(e.start, e.end).minutes != r.minutes or not fits(e):
                continue
            cal.occupy(day, Span(e.start, e.end))
            out.append(_routine_block(r, e.start))

    for w in ready:
        left = w.minutes
        after = max((finish[d] for d in w.depends_on if d in finish), default=cal.now)
        if not loose.intersection(w.depends_on):
            for e in old.get(w.id, []):
                minutes = Span(e.start, e.end).minutes
                late = w.due is not None and w.due > cal.now and e.end > w.due
                early = w.not_before is not None and e.start < w.not_before
                gives_way = yield_to is not None and e.start < yield_to and (w.due is None or w.soft or w.due > yield_to)
                if minutes > left + 10 or late or early or gives_way or e.start < after or not fits(e):
                    continue
                day = e.start.astimezone(tz).date()
                span = Span(e.start, e.end)
                cal.occupy(day, span)
                cal.focus[day] += minutes
                cal.work_blocks[day].append((span, w))
                left -= minutes
                finish[w.id] = max(finish.get(w.id, e.end), e.end)
                reasons = [dict(x) for x in e.reasons] or [{"code": "kept"}]
                for x in reasons:
                    if "days" in x and w.due:
                        x["days"] = max(0, (w.due.astimezone(tz).date() - cal.first).days)
                out.append(Placed(w.id, "task", w.title, e.start, e.end, reasons))
        # Rounding leftovers of a few minutes are not worth a session of their own.
        w.minutes = left if left > 10 else 0
        if w.minutes:
            loose.add(w.id)
    return out


def _days_of(blocks: list[Placed], item: str, tz: tzinfo) -> frozenset[date]:
    return frozenset(b.start.astimezone(tz).date() for b in blocks if b.item == item)


def _resequence(blocks: list[Placed], by_id: dict[str, Work]) -> None:
    """Protected time keeps its slots; if steps got out of order, the steps swap places, not the slots."""
    lanes: dict[tuple[str, int], list[Placed]] = defaultdict(list)
    for b in blocks:
        w = by_id.get(b.item)
        if w and w.weekly:
            lanes[(w.weekly, int((b.end - b.start).total_seconds()))].append(b)
    for rows in lanes.values():
        rows.sort(key=lambda b: b.start)
        wanted = sorted(rows, key=lambda b: (by_id[b.item].order, b.start))
        contents = [(b.item, b.title, b.reasons) for b in wanted]
        for b, (item, title, reasons) in zip(rows, contents, strict=True):
            b.item, b.title, b.reasons = item, title, reasons


# --------------------------------------------------------------------------------------------------
# Habits


def _routine_block(r: Routine, start: datetime) -> Placed:
    kind, code = ("task", "on_day") if r.on else ("habit", "habit")
    return Placed(r.id, kind, r.title, start, start + timedelta(minutes=r.minutes), [{"code": code, "window": r.window}])


def _place_routines(
    cal: Calendar, routines: Iterable[Routine], old: dict[str, list[Existing]]
) -> tuple[list[Placed], list[Unplaced]]:
    out: list[Placed] = []
    no_room: list[Unplaced] = []
    # An errand has only its day, a habit has the whole week.
    for r in sorted((r for r in routines if r.on), key=lambda r: (-r.minutes, r.title)):
        if r.on not in cal.busy or r.on in r.done_days:
            continue
        if block := _place_routine(cal, r, r.on, old.get(r.id, [])):
            out.append(block)
        else:
            end = datetime.combine(r.on, time(23, 59), cal.rules.tz)
            no_room.append(Unplaced(r.id, r.title, r.minutes, "no_time_before_due", end))
    weeks: dict[tuple[int, int], list[date]] = defaultdict(list)
    for d in cal.days:
        weeks[d.isocalendar()[:2]].append(d)

    ordered = sorted((r for r in routines if not r.on), key=lambda r: (r.fixed is None, len(r.weekdays) == 0, -r.minutes, r.title))
    for r in ordered:
        for days in weeks.values():
            done = {d for d in r.done_days if d.isocalendar()[:2] == days[0].isocalendar()[:2]}
            if r.weekdays:
                wanted = [d for d in days if d.isoweekday() in r.weekdays and d not in done]
            else:
                # A partial week gets a proportional share, so Friday does not receive five workouts.
                share = math.ceil(max(0, r.per_week - len(done)) * min(1.0, len(days) / 7 + 1e-9))
                free_days = [d for d in days if d not in done]
                kept = [e.start.astimezone(cal.rules.tz).date() for e in old.get(r.id, [])]
                wanted = _spread_days(free_days, min(share, len(free_days)), done, kept)
            for d in wanted:
                block = _place_routine(cal, r, d, old.get(r.id, []))
                if block is None and not r.weekdays:
                    for alt in [x for x in days if x not in wanted and x not in done]:
                        block = _place_routine(cal, r, alt, [])
                        if block:
                            break
                if block:
                    out.append(block)
    return out, no_room


def _spread_days(days: list[date], count: int, done: set[date], kept: list[date]) -> list[date]:
    """Pick `count` days that are far apart, preferring days that already hold the habit."""
    if count <= 0 or not days:
        return []
    chosen = [d for d in days if d in kept][:count]
    if not chosen and not done:
        step = len(days) / count
        return [days[min(len(days) - 1, int(step * i + step / 2))] for i in range(count)]
    while len(chosen) < count:
        taken = [*chosen, *done]
        rest = [d for d in days if d not in chosen]
        if not rest:
            break
        chosen.append(max(rest, key=lambda d: (min((abs((d - t).days) for t in taken), default=99), -d.toordinal())))
    return sorted(chosen)


def _place_routine(cal: Calendar, r: Routine, day: date, old: list[Existing]) -> Placed | None:
    tz = cal.rules.tz
    length = timedelta(minutes=r.minutes)
    window = HABIT_WINDOWS.get(r.window) or (ERRAND_HOURS if r.on else None)
    lo, hi = window or (cal.rules.wake, cal.rules.sleep)
    prior = next((e for e in old if e.start.astimezone(tz).date() == day), None)
    best: tuple[float, datetime] | None = None
    focus = [
        Span(datetime.combine(day, a, tz), datetime.combine(day, b, tz))
        for a, b in cal.rules.windows.get(day.isoweekday(), [])
    ]
    for span in cal.free(day, waking=True):
        t = span.start
        while t + length <= span.end:
            local = t.astimezone(tz)
            minute = local.hour * 60 + local.minute
            score = 0.0
            if r.fixed:
                score += abs(minute - (r.fixed.hour * 60 + r.fixed.minute)) / 15
            elif window:
                a, b = lo.hour * 60 + lo.minute, hi.hour * 60 + hi.minute
                if minute < a:
                    score += (a - minute) / 15 + 4
                elif minute + r.minutes > b:
                    score += (minute + r.minutes - b) / 15 + 4
            if not r.fixed:
                # Habits prefer to live outside focus windows, but not at the very edge of the day.
                overlap = sum(max(0, (min(t + length, f.end) - max(t, f.start)).total_seconds() / 60) for f in focus)
                score += 3 * overlap / r.minutes
                wake = cal.rules.wake.hour * 60 + cal.rules.wake.minute
                score += max(0, 30 - (minute - wake)) / 30
                score += minute / 1440
            if prior and prior.start == t:
                score -= 3
            if best is None or score < best[0] - 1e-9:
                best = (score, t)
            t += timedelta(minutes=GRID)
    if best is None or (r.fixed and best[0] > 8 and not prior):
        return None  # a fixed habit moves by at most two hours; otherwise the day is simply skipped
    start = best[1]
    span = Span(start, start + length)
    cal.occupy(day, span)
    return _routine_block(r, span.start)


# --------------------------------------------------------------------------------------------------
# Work


def _resolve_dependencies(work: list[Work], now: datetime) -> tuple[list[Work], list[Work]]:
    """Topological order; deadlines propagate backwards so prerequisites finish in time."""
    by_id = {w.id: w for w in work}
    children: dict[str, list[str]] = defaultdict(list)
    degree: dict[str, int] = {}
    for w in work:
        deps = [d for d in w.depends_on if d in by_id]
        degree[w.id] = len(deps)
        for d in deps:
            children[d].append(w.id)
    queue = sorted((w for w in work if degree[w.id] == 0), key=lambda w: w.order)
    topo: list[Work] = []
    while queue:
        w = queue.pop(0)
        topo.append(w)
        for c in children[w.id]:
            degree[c] -= 1
            if degree[c] == 0:
                queue.append(by_id[c])
    cyclic = [w for w in work if degree[w.id] > 0]

    due: dict[str, datetime | None] = {w.id: w.due for w in topo}
    for w in reversed(topo):
        for c in children[w.id]:
            child_due = due.get(c)
            if child_due is None or child_due <= now:
                continue
            # Leave room for the dependent work itself: a day per ~3 hours, or half of what is left when time is short.
            limit = max(child_due - timedelta(days=math.ceil(by_id[c].minutes / 180)), now + (child_due - now) / 2)
            current = due[w.id]
            due[w.id] = limit if current is None else min(current, limit)
    return [replace(w, due=due[w.id], soft=w.soft or w.due is None) for w in topo], cyclic


def _sessions(cal: Calendar, work: list[Work], horizon_end: datetime) -> tuple[list[_Session], list[Unplaced]]:
    rules, tz, now = cal.rules, cal.rules.tz, cal.now
    out: list[_Session] = []
    later: list[Unplaced] = []

    def offset(t: datetime) -> float:
        return (t - datetime.combine(cal.first, time.min, tz)).total_seconds() / 86400

    budgets: dict[str, dict[tuple[int, int], int]] = defaultdict(dict)
    for d, rows in cal.work_blocks.items():  # time that is already reserved counts towards the weekly amount
        for span, w in rows:
            if w.weekly:
                week = d.isocalendar()[:2]
                budgets[w.weekly][week] = budgets[w.weekly].get(week, 0) + span.minutes
    undated_ideal = 0.0
    daily = max(60.0, rules.max_focus * 0.5)

    def urgency(w: Work) -> tuple:
        return (w.due is None, w.due or horizon_end, -w.priority, w.order)

    topo_rank = {w.id: i for i, w in enumerate(work)}
    # Priority still matters between deadlines that are close to each other.
    ranked = sorted(work, key=lambda w: (*urgency(w)[:1], _bucket(w, horizon_end), topo_rank[w.id]))

    for w in ranked:
        if w.minutes <= 0:
            continue
        earliest = max(now, w.not_before) if w.not_before else now
        if earliest >= horizon_end:
            later.append(Unplaced(w.id, w.title, w.minutes, "horizon", w.due))
            continue

        ideal_len = rules.block
        longest = rules.block_max
        if w.spread:
            ideal_len = min(rules.block, 60)
        sizes = split_minutes(w.minutes, ideal_len, longest, rules.block_floor)
        n = len(sizes)

        if w.weekly and rules.weekly_budgets.get(w.weekly) and w.due is None:
            out += _weekly_sessions(cal, w, sizes, earliest, horizon_end, budgets, later)
            continue

        if w.due is None:
            total = 0
            for i, m in enumerate(sizes):
                ideal = max(offset(earliest), undated_ideal + 0.4)
                undated_ideal += (m / daily) * (1.0 if w.priority < 2 else 0.6)
                if ideal > len(cal.days):
                    break
                total += m
                out.append(
                    _Session(w, i, n, m, earliest, horizon_end, horizon_end, ideal, {"code": "backlog", "priority": w.priority})
                )
            if total < w.minutes:
                later.append(Unplaced(w.id, w.title, w.minutes - total, "horizon", None))
            continue

        overdue = w.due <= now
        if overdue:
            # Late work is still worth doing soon; it just no longer has a real limit.
            soon = min(horizon_end, now + timedelta(days=4))
            for i, m in enumerate(sizes):
                out.append(_Session(w, i, n, m, earliest, soon, horizon_end, offset(earliest) + i * 0.6, {"code": "overdue"}))
            continue

        lead = _lead_days(w, n)
        room = (w.due - earliest).total_seconds() / 86400
        margin = min(rules.deadline_buffer_days, max(0.0, room * 0.25))
        if w.spread:
            margin = min(margin, 0.5)  # a calm review the day before the exam is welcome
        latest = w.due - timedelta(days=margin)
        begin = max(offset(earliest), offset(latest) - lead)
        finish = offset(latest) - 0.35
        planned = 0
        for i, m in enumerate(sizes):
            # Preparation gets slightly denser towards the exam, other work is evenly spaced.
            x = (i + 0.5) / n
            x = x**0.85 if w.spread else x
            ideal = begin + (finish - begin) * x
            if ideal >= len(cal.days):
                break
            planned += m
            days_left = max(0, (w.due.astimezone(tz).date() - cal.first).days)
            reason = (
                {"code": "spread", "part": i + 1, "of": n, "days": days_left}
                if w.spread
                else {"code": "deadline", "days": days_left}
            )
            out.append(_Session(w, i, n, m, earliest, min(latest, horizon_end), min(w.due, horizon_end), ideal, reason))
        if planned < w.minutes:
            later.append(Unplaced(w.id, w.title, w.minutes - planned, "horizon", w.due))

    # Earliest deadline first; protected weekly time competes as work due at the end of its week.
    order = {w.id: i for i, w in enumerate(ranked)}
    out.sort(key=lambda s: (s.latest.date() if s.latest < horizon_end else date.max, -s.work.priority, s.index / s.count if s.rank is None else s.rank, order[s.work.id]))
    return _keep_dependency_order(out), later


def _bucket(w: Work, horizon_end: datetime) -> tuple:
    if w.due is None:
        return (0, -w.priority, w.order)
    return (w.due.date().toordinal() // 2, -w.priority, w.order)


def _lead_days(w: Work, n: int) -> float:
    """How long before the deadline work should begin."""
    if w.spread:
        return float(min(21, max(5, n * 2)))
    return float(min(12, max(2, math.ceil(n * 1.4) + 1)) + (1 if w.priority >= 3 else 0))


def _weekly_sessions(
    cal: Calendar,
    w: Work,
    sizes: list[int],
    earliest: datetime,
    horizon_end: datetime,
    budgets: dict[str, dict[tuple[int, int], int]],
    later: list[Unplaced],
) -> list[_Session]:
    """Draw sessions from a project's protected weekly minutes, week by week."""
    tz = cal.rules.tz
    budget = cal.rules.weekly_budgets[w.weekly]  # type: ignore[index]
    used = budgets[w.weekly]  # type: ignore[index]
    weeks: dict[tuple[int, int], list[date]] = defaultdict(list)
    for d in cal.days:
        weeks[d.isocalendar()[:2]].append(d)
    out: list[_Session] = []
    queue = list(enumerate(sizes))
    for key, days in weeks.items():
        limit = budget * min(1.0, len(days) / 7 + 0.05)
        end = datetime.combine(days[-1] + timedelta(days=1), time.min, tz)
        if end <= earliest:
            continue
        while queue:
            i, m = queue[0]
            already = used.get(key, 0)
            if already > 0 and already + m > limit * 1.15:
                break
            if already == 0 and m > limit * 1.6:
                break
            queue.pop(0)
            used[key] = already + m
            pos = min(0.95, (already + m / 2) / max(limit, m))
            first = (days[0] - cal.first).days
            out.append(
                _Session(
                    w, i, len(sizes), m, earliest, min(end, horizon_end), min(end, horizon_end),
                    first + pos * len(days), {"code": "weekly", "budget": budget, "name": w.weekly}, rank=pos,
                )
            )  # fmt: skip
        if not queue:
            break
    if queue:
        later.append(Unplaced(w.id, w.title, sum(m for _, m in queue), "horizon", None))
    return out


def _keep_dependency_order(sessions: list[_Session]) -> list[_Session]:
    """The most urgent session first, but never before the tasks it builds on."""
    pending: dict[str, int] = defaultdict(int)
    for s in sessions:
        pending[s.work.id] += 1
    waiting: dict[str, list[int]] = defaultdict(list)
    missing = []
    for i, s in enumerate(sessions):
        needs = {d for d in (*s.work.depends_on, *s.work.follows) if d in pending and d != s.work.id}
        missing.append(len(needs))
        for d in needs:
            waiting[d].append(i)
    ready = [i for i, n in enumerate(missing) if not n]
    order: list[int] = []
    while ready:
        i = heappop(ready)
        order.append(i)
        work = sessions[i].work.id
        pending[work] -= 1
        if not pending[work]:
            for j in waiting[work]:
                missing[j] -= 1
                if not missing[j]:
                    heappush(ready, j)
    rest = set(range(len(sessions))) - set(order)  # only a cycle leaves something behind
    return [sessions[i] for i in [*order, *sorted(rest)]]


def _place(cal: Calendar, s: _Session, old: dict[str, list[Existing]]) -> list[Placed]:
    """Try the comfortable slot first, then relax constraints step by step."""
    attempts: list[tuple[int, datetime, float]] = [(s.minutes, s.latest, 1.0)]
    if s.hard > s.latest:
        attempts.append((s.minutes, s.hard, 1.0))
    if cal.rules.allow_stretch and s.work.due is not None:
        attempts.append((s.minutes, s.hard, 1.25))
    for minutes, limit, stretch in attempts:
        block = _best_slot(cal, s, minutes, limit, stretch, old)
        if block:
            return [block]
    # Last resort: shorter sessions that fit the gaps which are left.
    if s.work.due is not None and s.minutes >= 2 * cal.rules.block_floor:
        half = 5 * math.ceil(s.minutes / 10)
        return [b for m in (half, s.minutes - half) for b in _place(cal, replace(s, minutes=m), old)]
    return []


def _extend(cal: Calendar, w: Work, blocks: list[Placed], missing: int) -> int:
    """Lengthen already placed sessions into adjacent free time. Returns the minutes gained."""
    rules, tz = cal.rules, cal.rules.tz
    gained = 0
    stretch = 1.25 if rules.allow_stretch else 1.0
    for b in sorted((b for b in blocks if b.item == w.id), key=lambda b: b.start):
        if gained >= missing:
            break
        day = b.start.astimezone(tz).date()
        span = Span(b.start, b.end)
        others = [x for x in cal.busy[day] if x != span]
        pad = timedelta(minutes=rules.buffer)
        limit = min((x.start - pad for x in others if x.start >= b.end), default=None)
        for lo, hi in rules.windows.get(day.isoweekday(), []):
            if lo <= b.start.astimezone(tz).time() < hi:
                end = datetime.combine(day, hi, tz)
                limit = end if limit is None else min(limit, end)
        if limit is None:
            continue
        if w.due:
            limit = min(limit, w.due) if w.due > cal.now else limit
        room = min(
            int((limit - b.end).total_seconds() // 60),
            rules.block_max - span.minutes,
            int(cal.limit(day) * stretch) - cal.focus[day],
            missing - gained,
        )
        room -= room % 5
        if room <= 0:
            continue
        b.end += timedelta(minutes=room)
        cal.busy[day] = sorted([*others, Span(b.start, b.end)], key=lambda x: x.start)
        cal.focus[day] += room
        cal.work_blocks[day] = [(Span(b.start, b.end) if sp == span else sp, x) for sp, x in cal.work_blocks[day]]
        gained += room
    return gained


def _number_parts(blocks: list[Placed]) -> None:
    """Spread sessions are numbered in the order they actually happen."""
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for b in blocks:
        for r in b.reasons:
            if r["code"] == "spread":
                groups[b.item].append(r)
    for rows in groups.values():
        for i, r in enumerate(rows, 1):
            r["part"], r["of"] = i, max(r["of"], len(rows))


def _best_slot(
    cal: Calendar, s: _Session, minutes: int, limit: datetime, stretch: float, old: dict[str, list[Existing]]
) -> Placed | None:
    rules, tz = cal.rules, cal.rules.tz
    length = timedelta(minutes=minutes)
    peak = PEAKS.get(rules.peak)
    prior = {e.start for e in old.get(s.work.id, ())}
    prior_days = {e.start.astimezone(tz).date() for e in old.get(s.work.id, ())}
    best: tuple[float, date, datetime] | None = None

    for di, day in enumerate(cal.days):
        day_start = datetime.combine(day, time.min, tz)
        if day_start >= limit:
            break
        if day_start + timedelta(days=1) <= s.earliest:
            continue
        cap = cal.limit(day)
        if cap <= 0:
            continue
        load = cal.focus[day]
        # A single short session is allowed on a nearly empty day even if the cap is small.
        if load + minutes > cap * stretch and not (load == 0 and minutes <= cap * 1.1):
            continue

        delta = (di + 0.5) - s.ideal
        base = 1.1 * abs(delta) if delta <= 0 else 1.6 * delta
        ratio = (load + minutes) / max(1, cap)
        base += 2.4 * ratio * ratio
        same = [span for span, w in cal.work_blocks[day] if w.id == s.work.id]
        base += (2.2 if s.work.spread else 1.0) * len(same)
        group_min = sum(sp.minutes for sp, w in cal.work_blocks[day] if w.group and w.group == s.work.group)
        base += 0.4 * max(0, group_min + minutes - 120) / 60
        if day in prior_days:
            base -= 0.8
        if best is not None and base - 2.5 > best[0]:
            continue

        for span in cal.free(day):
            lo = max(span.start, _snap(s.earliest))
            hi = min(span.end, limit)
            if hi - lo < length:
                continue
            for t in _candidates(lo, hi, length, prior, peak, day, tz):
                score = base + _slot_cost(cal, s, day, t, length, Span(lo, hi), peak)
                if t in prior:
                    score -= 1.6
                if best is None or score < best[0] - 1e-9:
                    best = (score, day, t)

    if best is None:
        return None
    _, day, start = best
    span = Span(start, start + length)
    cal.occupy(day, span)
    cal.focus[day] += minutes
    cal.work_blocks[day].append((span, s.work))
    reasons = [dict(s.reason)]
    if peak and s.work.deep is not False:
        p_lo, p_hi = (datetime.combine(day, p, tz) for p in peak)
        if start >= p_lo and span.end <= p_hi and s.work.deep:
            reasons.append({"code": "peak", "peak": rules.peak})
    if s.work.due is not None and span.end > s.latest and s.reason["code"] != "overdue":
        reasons.append({"code": "tight"})
    if stretch > 1 and cal.focus[day] > cal.limit(day):
        reasons.append({"code": "stretched"})
    if not s.work.estimated:
        reasons.append({"code": "guess"})
    return Placed(s.work.id, "task", s.work.title, span.start, span.end, reasons)


def _candidates(
    lo: datetime, hi: datetime, length: timedelta, prior: set[datetime], peak, day: date, tz: tzinfo
) -> list[datetime]:
    last = hi - length
    out = {lo}
    tail = last - timedelta(minutes=(last.hour * 60 + last.minute) % GRID)
    if tail >= lo:
        out.add(tail)
    if peak:
        p = datetime.combine(day, peak[0], tz)
        if lo <= p <= last:
            out.add(p)
    out.update(p for p in prior if lo <= p <= last)
    t = lo
    while t <= last:
        out.add(t)
        t += timedelta(minutes=30)
    return sorted(out)


def _slot_cost(
    cal: Calendar, s: _Session, day: date, start: datetime, length: timedelta, free: Span, peak
) -> float:
    rules = cal.rules
    tz = rules.tz
    end = start + length
    cost = 0.0
    if wanted := HABIT_WINDOWS.get(s.work.window):
        w_lo, w_hi = (datetime.combine(day, p, tz) for p in wanted)
        cost += 2.5 * (1 - max(0.0, (min(end, w_hi) - max(start, w_lo)) / length))
    elif peak:
        p_lo, p_hi = (datetime.combine(day, p, tz) for p in peak)
        inside = max(0.0, (min(end, p_hi) - max(start, p_lo)) / length)
        if s.work.deep:
            cost += 0.9 * (1 - inside)
        elif s.work.deep is False:
            cost += 0.5 * inside
    before = (start - free.start).total_seconds() / 60
    after = (free.end - end).total_seconds() / 60
    for gap in (before, after):
        if 0 < gap < rules.block_floor:
            cost += 0.35  # leaves an unusable sliver
    # Long uninterrupted runs are tiring: prefer a real pause after ~2.5 hours.
    run = length.total_seconds() / 60
    pad = timedelta(minutes=rules.buffer + 5)
    for span, w in cal.work_blocks[day]:
        gap = max(start - span.end, span.start - end)
        if timedelta(0) <= gap <= pad:
            run += span.minutes
            if w.group == s.work.group and w.group:
                cost += 0.25
    if run > 150:
        cost += 0.8 * (run - 150) / 60
    local = start.astimezone(tz)
    cost += 0.12 * (local.hour + local.minute / 60) / 24
    return cost


def _reuse_ids(blocks: list[Placed], old: dict[str, list[Existing]]) -> None:
    """Match new blocks to existing ones, so an unchanged plan produces an empty diff."""
    for item, rows in old.items():
        mine = [b for b in blocks if b.item == item]
        rest = list(rows)
        for b in mine:
            hit = next((e for e in rest if e.start == b.start and e.end == b.end), None)
            if hit:
                b.existing_id = hit.id
                rest.remove(hit)
        for b in mine:
            if b.existing_id is None and rest:
                near = min(rest, key=lambda e: abs((e.start - b.start).total_seconds()))
                b.existing_id = near.id
                rest.remove(near)


# --------------------------------------------------------------------------------------------------
# Long-range forecast


@dataclass(slots=True)
class WeekLoad:
    week: date  # Monday
    capacity: int
    demand: int
    fixed: int
    by_group: dict[str, int]
    norms: int = 0  # of `demand`: protected time of projects, which gives way when a week is full


def forecast(
    *, now: datetime, until: date, rules: Rules, work: list[Work], busy: list[Span], weekly: dict[str, int] | None = None
) -> list[WeekLoad]:
    """Expected effort per week until the end of the term, for spotting crunch weeks early."""
    tz = rules.tz
    first = now.astimezone(tz).date()
    days = max(1, (until - first).days + 1)
    cal = Calendar(now, days, rules, busy)
    weeks: dict[date, WeekLoad] = {}
    for d in cal.days:
        monday = d - timedelta(days=d.weekday())
        row = weeks.setdefault(monday, WeekLoad(monday, 0, 0, 0, {}))
        row.capacity += cal.limit(d)
        row.fixed += cal.fixed[d]

    def add(day: date, minutes: int, group: str) -> None:
        day = min(max(day, first), cal.days[-1])
        row = weeks[day - timedelta(days=day.weekday())]
        row.demand += minutes
        row.by_group[group] = row.by_group.get(group, 0) + minutes

    ready, _ = _resolve_dependencies(work, now)
    for w in ready:
        if w.minutes <= 0 or w.weekly:
            continue
        sizes = split_minutes(w.minutes, rules.block, rules.block_max, rules.block_floor)
        n = len(sizes)
        start = max(now, w.not_before) if w.not_before else now
        if w.due is None:
            continue  # undated work has no place on a timeline; it fills free time
        limit = max(start, w.due - timedelta(days=rules.deadline_buffer_days))
        lead = _lead_days(w, n)
        begin = max(start, limit - timedelta(days=lead))
        for i, m in enumerate(sizes):
            t = begin + (limit - begin) * ((i + 0.5) / n)
            add(t.astimezone(tz).date(), m, w.group or "")
    for name, minutes in (weekly or {}).items():
        for monday in list(weeks):
            in_week = sum(1 for d in cal.days if d - timedelta(days=d.weekday()) == monday)
            share = round(minutes * in_week / 7)
            add(max(monday, first), share, name)
            weeks[monday].norms += share
    return [weeks[k] for k in sorted(weeks)]
