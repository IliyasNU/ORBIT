"""Weekly timetables: grids in either orientation, lists, plain text and calendar files."""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime, time, timedelta
from itertools import pairwise
from typing import Any, Literal
from zoneinfo import ZoneInfo

from orbit.nlp.dates import Reference, find_dates, find_times, find_weekdays, week_of
from orbit.nlp.text import clip, fold, is_cyrillic, squash

from .document import Extracted, Table, readable
from .facts import _code_text, _find_code, clean_person, find_breaks, find_term, season_name, season_of
from .schedule import daytime, find_location
from .schemas import BreakDraft, DraftWarning, EntryDraft, EntryKind, TermDraft, TimetableDraft
from .sections import annotate


def _i(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE)


ClassType = Literal["lecture", "seminar", "lab", ""]


@dataclass(slots=True)
class Slot:
    """One class of a timetable cell."""

    title: str
    start: time | None = None
    end: time | None = None
    days: tuple[int, ...] = ()
    day: date | None = None
    code: str = ""
    type: ClassType = ""
    location: str = ""
    teacher: str = ""
    every: int = 1
    parity: Literal["odd", "even"] | None = None
    source: str = ""
    uid: str | None = None
    order: int = field(default=0, compare=False)


# --- contents of a cell ----------------------------------------------------------------------------

_ODD = r"\bтақ\b(?:\s+апта\w*)?|числ(?:ит(?:ель)?)?\b\.?|неч[её]т\w*\.?(?:\s*нед\w*\.?)?|верхн\w+(?:\s*нед\w*\.?)?|\b(?:1|I)\s?-?\s?(?:я|ая)?\s*нед\w*\.?|\bodd(?:\s+weeks?)?\b|\bweek\s+A\b|\bнед\w*\s+(?:А|1)\b"
_EVEN = r"\bжұп\b(?:\s+апта\w*)?|знам(?:ен(?:атель)?)?\b\.?|(?<!не)ч[её]т\w*\.?(?:\s*нед\w*\.?)?|нижн\w+(?:\s*нед\w*\.?)?|\b(?:2|II)\s?-?\s?(?:я|ая)?\s*нед\w*\.?|\beven(?:\s+weeks?)?\b|\bweek\s+B\b|\bнед\w*\s+(?:Б|B|2)\b"
_PARITY = _i(rf"[(\[]?\s*(?:(?P<odd>{_ODD})|(?P<even>{_EVEN}))\s*[)\]]?\s*[:.—–-]?\s*")
_BIWEEKLY = _i(r"[(\[]?\b(?:раз\s+в\s+(?:2|две)\s+недели|через\s+неделю|every\s+(?:other|second|2nd)\s+week|bi-?weekly|every\s+2\s+weeks)\b[)\]]?")
_WEEK_SPAN = _i(r"[(\[]?\b(?:\d{1,2}\s*[-–—]\s*\d{1,2}\s*нед\w*\.?|нед\w*\.?\s*\d{1,2}\s*[-–—]\s*\d{1,2}|weeks?\s*\d{1,2}\s*[-–—]\s*\d{1,2})[)\]]?")
_TYPES: tuple[tuple[ClassType, re.Pattern[str]], ...] = (
    ("lab", _i(r"[(\[]?\s*(?<!\w)(?:зертханалық(?:\s+саба\w+)?|зерт|лаб(?:ораторн\w+(?:\s+(?:работ\w*|занят\w+))?)?|лр|labs?|laborator(?:y|ies))\b\.?\s*[)\]]?")),
    ("seminar", _i(r"[(\[]?\s*(?<!\w)(?:практикалық(?:\s+саба\w+)?|тәжірибелік(?:\s+саба\w+)?|практ(?:ика|ическ\w+(?:\s+занят\w+)?)?|практич\w*|пз|пр(?=\.|\))|семинар\w*|сем(?=\.|\))|seminar|tutorial|recitation|practice|discussion|tut|sem)\b\.?\s*[)\]]?")),
    ("lecture", _i(r"[(\[]?\s*(?<!\w)(?:дәріс|лекци\w+|лек|лк|л(?=\.|\))|lectures?|lec)\b\.?\s*[)\]]?")),
)
_TEACHER = re.compile(
    r"(?:(?:проф|доц|ст\.?\s*пр(?:еп)?|преп|асс?|ассоц\.?\s*проф|Dr|Prof|Mr|Mrs|Ms)\b\.?\s*)*"
    r"(?:[А-ЯЁӘҒҚҢӨҰҮҺІ][а-яёәғқңөұүһі]+(?:-[А-ЯЁ][а-яё]+)?\s+[А-ЯЁӘҒҚҢӨҰҮҺІ]\.(?:\s?[А-ЯЁӘҒҚҢӨҰҮҺІ]\.)?|[А-ЯЁ]\.\s?(?:[А-ЯЁ]\.)?\s?[А-ЯЁ][а-яё]+|[A-Z][a-z]+\s+[A-Z]\.(?![\w.]*\d)|(?:Dr|Prof)\.?\s+[A-Z][\w'’-]+(?:\s+[A-Z][\w'’-]+)?)"
)
_KINDS: tuple[tuple[EntryKind, re.Pattern[str]], ...] = (
    ("workout", _i(r"тренировк|спортзал|\bзал\b|фитнес|\bйог|бассейн|футбол|волейбол|баскетбол|пробежк|\bgym\b|workout|yoga|\btraining\b|swimming|fitness")),
    ("work", _i(r"^\W*работа\b|\bсмена\b|подработк|дежурств|стажировк|\bshift\b|^\W*work\b|part-?time|internship|\bjob\b")),
    ("meeting", _i(r"\bвстреча|созвон|совещани|\bmeeting\b|собрани|\bstand-?up\b")),
    ("personal", _i(r"\bобед\b|\bсон\b|\bпрогулк|\bличн|\blunch\b|\bперерыв\b|\bbreak\b|свободное\s+время|\bдорога\b|commute")),
)
_NOT_COURSE = _i(r"кураторск|консультаци|office\s+hours|при[её]м\s|окно\b|самоподготовк|self-?study|свободн")
_EMPTY = re.compile(r"^[\s—–\-./*_]*$|^(?:нет|окно|free|n/?a)$", re.IGNORECASE)


def read_cell(text: str) -> list[Slot]:
    """Everything written in one cell; numerator and denominator weeks become separate classes."""
    if _EMPTY.match(text.strip()):
        return []
    pieces: list[tuple[str, Literal["odd", "even"] | None]] = []
    marks = list(_PARITY.finditer(text))
    if marks:
        head = text[: marks[0].start()].strip(" \n/|;,")
        for i, m in enumerate(marks):
            end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
            body = text[m.end() : end].strip(" \n/|;,")
            # "Физика (числ.)" marks the text before it, "числ.: Физика" the text after it.
            pieces.append((body or head, "odd" if m["odd"] else "even"))
            if not body:
                head = ""
        if head and all(b for b, _ in pieces) and len(marks) == 1:
            pieces = [(f"{head}\n{pieces[0][0]}", pieces[0][1])]
    else:
        halves = re.split(r"\n\s*(?:/{1,2}|-{3,}|—{2,})\s*\n|\s//\s", text)
        pieces = [(h, None) for h in halves]
    return [slot for body, parity in pieces if (slot := _read_class(body, parity))]


def _read_class(text: str, parity: Literal["odd", "even"] | None) -> Slot | None:
    slot = Slot("", parity=parity, every=2 if parity else 1, source=clip(squash(text), 200))
    rest = text
    if _BIWEEKLY.search(rest):
        slot.every, rest = 2, _BIWEEKLY.sub(" ", rest)
    rest = _WEEK_SPAN.sub(" ", rest)
    for hit in reversed([h for h in find_times(rest, dotted=False) if h.until]):
        slot.start, slot.end = daytime(hit.time), daytime(hit.until or hit.time)
        rest = rest[: hit.start] + "\n" + rest[hit.end :]
    if m := _find_code(rest):
        slot.code = _code_text(m)
        rest = rest[: m.start()] + " " + rest[m.end() :]
    teachers = [m for m in _TEACHER.finditer(rest)]
    if teachers:
        slot.teacher = clip(", ".join(dict.fromkeys(squash(m.group()) for m in teachers)), 200)
        for m in reversed(teachers):
            rest = rest[: m.start()] + "\n" + rest[m.end() :]
    spot = find_location(rest) or _venue(rest)
    if spot and not re.search(r"(?<!\w)(?:в|на|at|in)\s+$", rest[: spot[0]], re.IGNORECASE):
        slot.location = clip(spot[2], 300)
        rest = rest[: spot[0]] + "\n" + rest[spot[1] :]
    for kind, pattern in _TYPES:
        if m := pattern.search(rest):
            if slot.code or rest[: m.start()].strip(" \n(,") or rest[m.end() :].strip(" \n),.:"):
                slot.type = kind
                rest = rest[: m.start()] + "\n" + rest[m.end() :]
            break
    lines = [squash(re.sub(r"[(\[]\s*[)\]]", "", x)).strip(" ,;:.|/—–-()") for x in rest.split("\n")]
    lines = [x for x in lines if re.search(r"[^\W\d_]{2}", x)]
    slot.title = clip(max(lines[:1], key=len, default="") if lines else slot.code, 300)
    if not slot.location and len(lines) > 1 and len(lines[1]) < 40 and not find_dates(lines[1]):
        slot.location = lines[1]
    if not slot.title and slot.location and not re.search(r"\d", slot.location):
        slot.title, slot.location = slot.location, ""  # "Gym"
    if not slot.title:
        return None
    slot.title = slot.title[:1].upper() + slot.title[1:]
    return slot


def _venue(text: str) -> tuple[int, int, str] | None:
    m = re.search(r"(?:^|[,\n(])\s*((?:зал|клуб|стадион|корт|студия|gym|club|studio|stadium)\b[^,\n()]{0,40}|(?:а|a)[.\s-]\s?\d{2,4}|[A-Z]?\d{2,4}[a-zа-я]?)\s*(?=$|[,\n)])", text, re.IGNORECASE)
    return (m.start(1), m.end(1), squash(m[1])) if m else None


# --- tables ----------------------------------------------------------------------------------------


def _span(text: str) -> tuple[time, time] | None:
    text = re.sub(r"(?<!\d)([01]?\d|2[0-3])\s?([0-5]\d)(?=\s*[-–—]\s*\d{3,4}(?!\d))|(?<=[-–—])\s*([01]?\d|2[0-3])([0-5]\d)(?!\d)", lambda m: f"{m[1] or m[3]}:{m[2] or m[4]}", text)
    hits = find_times(text, dotted=True)
    ranged = next((h for h in hits if h.until), None)
    if ranged and ranged.until:
        return daytime(ranged.time), daytime(ranged.until)
    if len(hits) == 2 and hits[0].time < hits[1].time:
        return daytime(hits[0].time), daytime(hits[1].time)  # start and end on separate lines
    return None


def _day(text: str) -> int | None:
    hits = find_weekdays(text) or find_weekdays(text.strip()[:3].capitalize())
    return hits[0].days[0] if hits and len(hits[0].days) == 1 and len(squash(text)) <= 26 else None


def _day_columns(table: Table) -> tuple[int, dict[int, int]] | None:
    """Header row that names weekdays."""
    for i, row in enumerate(table.rows[:12]):
        days = {c: d for c, text in enumerate(row) if (d := _day(text))}
        if len(set(days.values())) >= 2 and len(days) >= 0.4 * len([c for c in row if c.strip()]):
            return i, days
    return None


def _read_grid(table: Table, header: int, days: dict[int, int]) -> list[Slot]:
    """Days in columns, times in rows. A time that covers two rows separates odd and even weeks."""
    rows: list[tuple[tuple[time, time], list[str]]] = []
    span: tuple[time, time] | None = None
    for row in table.rows[header + 1 :]:
        found = next((s for c, text in enumerate(row) if c not in days and (s := _span(text))), None)
        blank = all(not row[c].strip() for c in range(len(row)) if c not in days)
        span = found or (span if blank else None)
        if span:
            rows.append((span, row))
        elif any(row[c].strip() for c in days):
            rows.append(((time(0), time(0)), row))  # the time may stand inside the cell
    out: list[Slot] = []
    used: set[tuple[int, int]] = set()
    for i, (when, row) in enumerate(rows):
        for c, day in days.items():
            text = row[c] if c < len(row) else ""
            if not text.strip() or (i, c) in used or (len({row[x] for x in days if x < len(row)}) == 1 and len(days) > 2 and not find_times(text)):
                continue
            start, end = when
            pair = [j for j, (w, _) in enumerate(rows) if w == when]
            parity: Literal["odd", "even"] | None = None
            if len(pair) == 2 and when != (time(0), time(0)):
                other = rows[pair[0] if pair[1] == i else pair[1]][1][c]
                if squash(other) == squash(text):
                    used.add((pair[1], c))
                else:
                    parity = "odd" if i == pair[0] else "even"
            j = i + 1
            while j < len(rows) and rows[j][0] != when and squash(rows[j][1][c]) == squash(text) and _gap(end, rows[j][0][0]) <= 35:
                end = rows[j][0][1]
                used.add((j, c))
                j += 1
            for slot in read_cell(text):
                if slot.start is None:
                    slot.start, slot.end = start, end
                if slot.start == slot.end:
                    continue
                if parity and slot.parity is None:
                    slot.parity, slot.every = parity, 2
                out.append(replace(slot, days=(day,)))
    return out


def _gap(a: time, b: time) -> int:
    minutes = (b.hour * 60 + b.minute) - (a.hour * 60 + a.minute)
    return minutes if minutes >= 0 else 10_000


def _read_transposed(table: Table) -> list[Slot]:
    """Days in rows, times in columns."""
    for i, row in enumerate(table.rows[:6]):
        spans = {c: s for c, text in enumerate(row) if (s := _span(text))}
        if len(spans) < 2:
            continue
        flipped = Table([[""] + [r[0] for r in table.rows[i + 1 :]]] + [[row[c]] + [r[c] for r in table.rows[i + 1 :]] for c in spans])
        header = _day_columns(flipped)
        if header:
            return _read_grid(flipped, *header)
    return []


_COLUMNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("day", _i(r"^(?:апта\s+күн\w+|күні?$|день|day|дни|days|weekday|день\s+недели)")),
    ("date", _i(r"\bдата|\bdate")),
    ("time", _i(r"время|time|часы|пара|уақыт")),
    ("room", _i(r"ауд|каб|бөлме|мест|room|location|venue|where|корпус")),
    ("teacher", _i(r"препод|учител|teacher|instructor|lecturer|лектор|фио|оқытушы")),
    ("type", _i(r"^(?:сабақ\w*\s+түрі|түрі|вид|тип|type|форма|format)")),
    ("code", _i(r"^(?:код|code|шифр|пән\w*\s+код\w*)")),
    ("weeks", _i(r"\bапта|недел|week|ч[её]тн|периодич")),
    ("title", _i(r"\bпән|предмет|дисциплин|курс|занят|назван|subject|course|class|title|event|событ|активност")),
)


def _read_list(table: Table) -> list[Slot]:
    """One class per row: day, time, subject, room, teacher."""
    roles: dict[str, int] = {}
    header = -1
    for i, row in enumerate(table.rows[:6]):
        found: dict[str, int] = {}
        for c, text in enumerate(row):
            name = next((n for n, p in _COLUMNS if p.search(squash(text)) and len(text) < 40), None)
            if name:
                found.setdefault(name, c)
        if len(found) > len(roles) and not any(_span(t) for t in row):
            roles, header = found, i
    rows = table.rows[header + 1 :]
    if "time" not in roles or "title" not in roles:
        for c in range(table.width):
            cells = [r[c] for r in rows if r[c].strip()]
            if cells and "time" not in roles and sum(_span(t) is not None for t in cells) > 0.7 * len(cells):
                roles["time"] = c
            elif cells and "day" not in roles and sum(_day(t) is not None for t in cells) > 0.7 * len(cells):
                roles["day"] = c
        free = [c for c in range(table.width) if c not in roles.values()]
        if "title" not in roles and free:
            roles["title"] = max(free, key=lambda c: sum(len(r[c]) for r in rows))
    if "time" not in roles or not ({"day", "date"} & roles.keys()):
        return []
    out = []
    days: tuple[int, ...] = ()
    for row in rows:
        cell = {name: row[c].strip() for name, c in roles.items()}
        filled = {t for t in row if t.strip()}
        if len(filled) == 1 and (only := _day(next(iter(filled)))):
            days = (only,)
            continue
        if hits := find_weekdays(cell.get("day", "")):
            days = hits[0].days
        span = _span(cell["time"])
        dates = [h for h in find_dates(cell.get("date", "") or cell.get("day", ""), Reference(today=date(2000, 1, 1))) if h.year_given]
        slots = read_cell(cell.get("title", ""))
        if span is None or not slots or not (days or dates):
            continue
        for slot in slots[:2]:
            slot.start, slot.end = span
            slot.days, slot.day = (days, None) if days and not dates else ((), dates[0].date if dates else None)
            slot.location = clip(squash(cell.get("room", "")), 300) or slot.location
            slot.teacher = clip(clean_person(cell["teacher"]), 200) if cell.get("teacher") else slot.teacher
            slot.code = cell.get("code", "") or slot.code
            if kind := next((k for k, p in _TYPES if p.search(cell.get("type", ""))), None):
                slot.type = kind
            weeks = cell.get("weeks", "")
            if weeks and (m := _PARITY.search(weeks)):
                slot.every, slot.parity = 2, "odd" if m["odd"] else "even"
            slot.source = clip(" | ".join(dict.fromkeys(squash(t) for t in row if t.strip())), 200)
            out.append(slot)
    return out


# --- text ------------------------------------------------------------------------------------------


def _read_text(doc: Extracted, ref: Reference) -> list[Slot]:
    out: list[Slot] = []
    current: tuple[int, ...] = ()
    for line in doc.lines:
        if line.kind == "row":
            continue
        text = line.text
        days, times = find_weekdays(text), [t for t in find_times(text) if t.until]
        if days and not times and len(re.sub(r"\W", "", text)) - sum(h.end - h.start for h in days) <= 14:
            current = days[0].days
            continue
        if not times:
            continue
        dates = [h for h in find_dates(text, ref) if not h.weak]
        for i, hit in enumerate(times):
            end = times[i + 1].start if i + 1 < len(times) else len(text)
            begin = 0 if i == 0 else times[i - 1].end
            near = [d for d in days if begin <= d.start < end]
            if not near and not current and not dates:
                continue
            body = text[begin if i == 0 else hit.start : end]
            for d in sorted(find_weekdays(body), key=lambda d: -d.start):
                body = body[: d.start] + " " + body[d.end :]
            for h in sorted(find_dates(body, ref), key=lambda h: -h.start):
                body = body[: h.start] + " " + body[h.end :]
            for slot in read_cell(re.sub(r"\s(?:—|–|-)\s|\s*[;|]\s*", "\n", body).strip(" :,\n"))[:2]:
                slot.start, slot.end = daytime(hit.time), daytime(hit.until or hit.time)
                slot.days = near[0].days if near else current if not dates else ()
                slot.day = dates[0].date if dates and not near else None
                slot.source = clip(text, 200)
                out.append(slot)
    return out


# --- calendar files --------------------------------------------------------------------------------

_ICS_DAYS = {"MO": 1, "TU": 2, "WE": 3, "TH": 4, "FR": 5, "SA": 6, "SU": 7}


def _local(value: Any, tz: ZoneInfo) -> datetime | None:
    if not isinstance(value, datetime):
        return None
    return value.astimezone(tz).replace(tzinfo=None) if value.tzinfo else value


def _read_events(events: Sequence[dict[str, Any]], tz: ZoneInfo) -> tuple[list[Slot], TermDraft]:
    singles: dict[tuple, list[tuple[datetime, dict[str, Any]]]] = defaultdict(list)
    out: list[Slot] = []
    first: list[date] = []
    last: list[date] = []
    skipped: dict[int, set[date]] = defaultdict(set)
    for event in events:
        start, end = _local(event["start"], tz), _local(event["end"], tz)
        if start is None or end is None or end <= start:
            continue
        rule = event["rrule"]
        if not rule or str(rule.get("FREQ", [""])[0]).upper() != "WEEKLY":
            singles[(event["summary"], start.isoweekday(), start.time(), end.time(), event["location"])].append((start, event))
            continue
        slot = _event_slot(event, start, end)
        days = [_ICS_DAYS[str(d)[-2:].upper()] for d in rule.get("BYDAY", []) if str(d)[-2:].upper() in _ICS_DAYS]
        slot.days = tuple(sorted(set(days))) or (start.isoweekday(),)
        slot.every = 2 if int(rule.get("INTERVAL", [1])[0]) == 2 else 1
        slot.day = start.date()
        first.append(start.date())
        if until := next(iter(rule.get("UNTIL", [])), None):
            moment = _local(until, tz)
            last.append(moment.date() if moment else until)
        elif count := next(iter(rule.get("COUNT", [])), None):
            last.append(start.date() + timedelta(weeks=slot.every * (int(count) // len(slot.days) - 1)))
        for excluded in event["exdates"]:
            moment = _local(excluded, tz)
            day = moment.date() if moment else excluded
            skipped[day.isoweekday()].add(day)
        out.append(slot)
    for group in singles.values():
        group.sort(key=lambda g: g[0])
        gaps = [(b[0] - a[0]).days for a, b in pairwise(group)]
        slot = _event_slot(group[0][1], group[0][0], _local(group[0][1]["end"], tz) or group[0][0])
        slot.day = group[0][0].date()
        if len(group) >= 3 and gaps and all(g % 7 == 0 for g in gaps):
            slot.days, slot.every = (group[0][0].isoweekday(),), 2 if sorted(gaps)[len(gaps) // 2] == 14 else 1
            first.append(group[0][0].date())
            last.append(group[-1][0].date())
            out.append(slot)
        else:
            out += [replace(slot, day=g[0].date(), days=(), uid=g[1]["uid"] or None) for g in group]
    term = TermDraft(start=min(first, default=None), end=max(last, default=None))
    for slot in out:
        if slot.days and slot.every == 2 and slot.day and term.start:
            slot.parity = "odd" if week_of(slot.day, term.start) % 2 else "even"
        if slot.days:
            slot.day = None
    term.breaks = _breaks_from({d for days in skipped.values() for d in days})
    return out, term


def _breaks_from(days: set[date]) -> list[BreakDraft]:
    out: list[BreakDraft] = []
    for day in sorted(days):
        if out and (day - out[-1].end).days <= (3 if day.weekday() == 0 else 1):
            out[-1].end = day
        else:
            out.append(BreakDraft(start=day, end=day))
    return out


_TEACHER_LINE = _i(r"(?:преподаватель|лектор|teacher|instructor|lecturer|professor)\s*[:—–-]\s*([^\n;]+)")


def _event_slot(event: dict[str, Any], start: datetime, end: datetime) -> Slot:
    slot = _read_class(event["summary"], None) or Slot(event["summary"] or "—")
    details = f"{event['categories']}\n{event['description']}"
    slot.type = slot.type or next((k for k, p in _TYPES if p.search(details)), "")
    slot.location = clip(event["location"], 300) or slot.location
    if m := _TEACHER_LINE.search(details):
        slot.teacher = clip(squash(m[1]), 200)
    slot.start, slot.end = start.time(), end.time()
    slot.uid = event["uid"] or None
    slot.source = clip(event["summary"], 200)
    return slot


# --- draft -----------------------------------------------------------------------------------------


def _entry_kind(slot: Slot) -> EntryKind:
    if slot.type or slot.code:
        return "class"
    text = f"{slot.title} {slot.source}"
    return next((kind for kind, pattern in _KINDS if pattern.search(text)), "class")


def _combine(slots: Sequence[Slot]) -> list[Slot]:
    """The same class on several days is one entry."""
    out: list[Slot] = []
    for i, slot in enumerate(slots):
        slot.order = i
        key = (fold(slot.title), slot.code, slot.type, slot.start, slot.end, fold(slot.location), fold(slot.teacher), slot.every, slot.parity)
        twin = next(
            (o for o in out if o.days and slot.days and key == (fold(o.title), o.code, o.type, o.start, o.end, fold(o.location), fold(o.teacher), o.every, o.parity)),
            None,
        )
        if twin:
            twin.days = tuple(sorted({*twin.days, *slot.days}))
        else:
            out.append(slot)
    return out


def parse_timetable(doc: Extracted, *, name: str = "", today: date, tz: ZoneInfo) -> TimetableDraft:
    warnings: list[DraftWarning] = []
    doc = readable(doc)
    parts = annotate(doc)
    facts = find_term(parts, doc.text if "events" not in doc.meta else "", today)
    term = facts.draft
    if "events" in doc.meta:
        slots, dated = _read_events(doc.meta["events"], tz)
        title = doc.meta.get("calendar", "")
        russian = is_cyrillic(title or " ".join(s.title for s in slots))
        season = season_of(title)
        if season is None and dated.start:
            season = ("spring" if dated.start.month < 6 else "fall", dated.start.year)
        term = TermDraft(name=season_name(*season, russian) if season else "", start=dated.start, end=dated.end, breaks=dated.breaks)
        for b in term.breaks:
            long = b.end > b.start
            b.name = ("Каникулы" if long else "Праздничный день") if russian else ("Break" if long else "Public holiday")
    else:
        term.breaks = find_breaks(parts, facts.ref)
        slots = []
        for table in doc.tables:
            columns = _day_columns(table)
            slots += (_read_grid(table, *columns) if columns else []) or _read_list(table) or _read_transposed(table)
        slots += _read_text(doc, facts.ref)
    entries = [
        EntryDraft(
            key=f"e{i}", title=clip(s.title, 300), code=clip(s.code, 40), kind=(kind := _entry_kind(s)), class_type=s.type,
            weekdays=list(s.days), date=s.day, start=s.start, end=s.end, location=clip(s.location, 300), teacher=clip(s.teacher, 200),
            every_weeks=2 if s.every == 2 else 1, first_week=s.parity,
            create_course=kind == "class" and not _NOT_COURSE.search(s.title) and bool(s.days), source=s.source, uid=s.uid,
        )
        for i, s in enumerate(_combine([s for s in slots if s.start and s.end and (s.days or s.day)]), start=1)
    ]  # fmt: skip
    if not entries:
        warnings.append(DraftWarning(code="no_entries"))
    if term.start is None:
        warnings.append(DraftWarning(code="no_term_dates"))
    return TimetableDraft(term=term, entries=entries[:500], warnings=warnings)
