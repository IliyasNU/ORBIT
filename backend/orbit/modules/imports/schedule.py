"""Teaching weeks, weekly topics, class meetings and rooms."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, time, timedelta
from itertools import pairwise

from orbit.nlp.dates import (
    DateHit,
    Reference,
    TimeHit,
    find_dates,
    find_durations,
    find_times,
    find_weekdays,
    find_weeks,
    week_monday,
)
from orbit.nlp.lexicon import after_consultation, find_work
from orbit.nlp.text import clip, is_cyrillic, squash

from .facts import BREAK, cell_labels, sentences
from .schemas import BreakDraft, ClassDraft, ClassType, OutlineEntry
from .sections import Part, View


def _i(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE)


# --- teaching weeks --------------------------------------------------------------------------------


@dataclass(slots=True)
class Weeks:
    """Dates of numbered teaching weeks. A break in the middle of the term usually has no number of its own."""

    start: date | None
    spans: dict[int, tuple[date, date]] = field(default_factory=dict)
    skipped: list[date] = field(default_factory=list)  # Mondays of unnumbered weeks
    highest: int = 0  # largest week number the document mentions
    guessed: bool = False  # the document does not say when week 1 is

    def monday(self, week: int) -> date | None:
        if week in self.spans:
            first = self.spans[week][0]
            return first - timedelta(days=first.weekday())
        earlier = [w for w in self.spans if w < week]
        if earlier:
            base = max(earlier)
            monday = self.monday(base)
        elif self.start:
            base, monday = 1, week_monday(self.start, 1)
        elif self.spans:
            base = min(self.spans)
            first = self.monday(base)
            return first - timedelta(weeks=base - week) if first else None
        else:
            return None
        assert monday is not None
        for _ in range(week - base):
            monday += timedelta(weeks=1)
            while monday in self.skipped:
                monday += timedelta(weeks=1)
        return monday

    def day(self, week: int, weekday: int | None = None) -> date | None:
        """A weekday of the week, or its last teaching day."""
        monday = self.monday(week)
        if monday is None:
            return None
        if weekday:
            return monday + timedelta(days=weekday - 1)
        if week in self.spans:
            return self.spans[week][1]
        return monday + timedelta(days=4)


_UNNUMBERED = _i(r"not\s+(?:a\s+)?(?:numbered|counted)|isn.t\s+(?:numbered|counted)|не\s+(?:нумеру\w+|счита\w+|входит\s+в\s+нумерац\w+)")


def find_weeks_map(parts: Sequence[Part], views: Sequence[View], ref: Reference, start: date | None, end: date | None, breaks: Sequence[BreakDraft]) -> Weeks:
    weeks = Weeks(start)
    numbered_break = unnumbered = False
    highest = 0

    def learn(numbers: Sequence[int], hits: Sequence[DateHit]) -> None:
        strong = [h for h in hits if (h.last - h.date).days <= 13]
        if len(numbers) == 1 and strong:
            first, last = min(h.date for h in strong), max(h.last for h in strong)
            if last == first:
                last = first + timedelta(days=4 - first.weekday()) if first.weekday() < 4 else first
            known = weeks.spans.get(numbers[0])
            weeks.spans[numbers[0]] = (min(first, known[0]), max(last, known[1])) if known and abs((known[0] - first).days) < 7 else known or (first, last)

    for view in views:
        column, dates = view.column("week"), view.column("date")
        if column is None:
            continue
        current: tuple[int, ...] = ()
        for row in view.rows:
            text = row[column]
            found = _week_cell(text)
            is_break = BREAK.search(" ".join(row)) is not None and not any(find_work(c) for c in row)
            if found:
                current, highest = found, max(highest, *found)
                numbered_break |= is_break and _long_break(row, ref)
            elif is_break and not text.strip():
                unnumbered = True
                continue
            hits = find_dates(text, ref) + (find_dates(row[dates], ref) if dates is not None else [])
            if current and (found or text.strip() == ""):
                learn(current, hits)
    for part in parts:
        if part.line.kind == "row" or part.topic in ("policy", "materials"):
            continue
        for sentence in sentences(part.text):
            unnumbered |= _UNNUMBERED.search(sentence) is not None and BREAK.search(sentence) is not None
            for hit in find_weeks(sentence):
                highest = max(highest, *hit.weeks)
                tail = sentence[hit.end : hit.end + 60]
                hits = find_dates(tail, ref)
                if len(hit.weeks) == 1 and hits and re.fullmatch(r"\W*(?:begins?|starts?|начина\w+|с)?(?:\s+on)?\W*(?:\w+,\s*)?\W*", tail[: hits[0].start], re.IGNORECASE):
                    learn(hit.weeks, hits[:1])
        if part.line.number and part.topic == "schedule" and (hits := find_dates(part.text, ref)) and hits[-1].until:
            learn((part.line.number,), hits[-1:])
    long_breaks = [b for b in breaks if (b.end - b.start).days >= 3]
    if start and end and highest and long_breaks and not unnumbered:
        calendar_weeks = (end - week_monday(start, 1)).days // 7 + 1
        numbered_break |= highest >= calendar_weeks
    if not numbered_break:
        for b in long_breaks:
            monday = b.start - timedelta(days=b.start.weekday())
            while monday == b.start - timedelta(days=b.start.weekday()) or monday + timedelta(days=2) <= b.end:
                weeks.skipped.append(monday)
                monday += timedelta(weeks=1)
    weeks.highest = highest
    return weeks


def _long_break(row: Sequence[str], ref: Reference) -> bool:
    return any(h.until and (h.until - h.date).days >= 3 for c in row for h in find_dates(c, ref)) or bool(re.search(r"break|каникул|recess", " ".join(row), re.IGNORECASE))


def listed_weeks(text: str) -> tuple[int, ...]:
    """"2, 4, 6, 9, 11, 13" in a week column: the same kind of work is due in each of these weeks."""
    m = re.fullmatch(r"\s*(?:недел\w+\.?|weeks?|апта)?\s*(\d{1,2}(?:\s*(?:,|;|и|and|және)\s*\d{1,2})+)\s*(?:недел\w+\.?|weeks?|апта)?\s*", text, re.IGNORECASE)
    weeks = tuple(int(x) for x in re.findall(r"\d+", m[1])) if m else ()
    return weeks if len(weeks) > 1 and all(0 < a < b <= 30 for a, b in pairwise(weeks)) else ()


def _week_cell(text: str) -> tuple[int, ...]:
    if hits := find_weeks(text):
        return hits[0].weeks
    m = re.match(r"\s*(\d{1,2})(?:\s*[-–—,]\s*(\d{1,2}))?(?!\s*[./:]?\d)", text)
    if not m or not 0 < int(m[1]) <= 30:
        return ()
    first, last = int(m[1]), int(m[2] or m[1])
    return tuple(range(first, last + 1)) if first < last <= 20 else (first,)


@dataclass(slots=True)
class Moment:
    """The week or day a part of the document talks about, from the nearest heading."""

    week: int | None = None
    hit: DateHit | None = None


def week_headings(parts: Sequence[Part], ref: Reference) -> dict[int, Moment]:
    """Parts below headings such as "Week 3 (Feb 1–5): Linked lists" belong to that week."""
    out: dict[int, Moment] = {}
    current: Moment | None = None
    level = 0
    for part in parts:
        heading = part.line.kind == "heading"
        opens = _opens_week(part)
        if heading and current and part.line.level <= level and not opens:
            current = None
        if opens:
            hits = find_weeks(part.text)
            dates = [h for h in find_dates(part.text, ref) if not h.weak]
            current = Moment(hits[0].weeks[0], dates[0] if dates else None)
            level = part.line.level if heading else 9
            continue
        if current:
            out[part.index] = current
    return out


def _opens_week(part: Part) -> bool:
    if part.line.kind not in ("heading", "text"):
        return False
    hits = find_weeks(part.text)
    return bool(hits) and hits[0].start <= 3 and len(hits[0].weeks) == 1 and part.topic not in ("policy", "materials", "grading")


# --- weekly topics ---------------------------------------------------------------------------------

_TOPIC_LABEL = _i(
    r"^(?:(?:тема|лекция|занятие|модуль|раздел|topic|lecture|module|session|unit|class|lec\.?)\s*(?:№|#)?\s*\d{1,2}(?:\s*[-–,]\s*\d{1,2})?\s*[.:)—–-]\s*)+(?=\S)"
)
_ONLY_WORK = _i(r"(?:review|revision|повторение|обзор|разбор|q\s*&\s*a|консультаци\w+|makeup|резерв\w*|tba|-|—|–)?\W*")


# Calendars of Kazakh universities list everything of a week in one column:
# "Л1. Введение", "ЛЗ 1. Установка", "СРСП 1. Консультация", "СРС 1. Проект", "РК 1".
_NUMBERED_LABEL = r"\.?\s*(?:№|#)?\s*-?\s*\d{1,2}(?:\s*[-–,]\s*\d{1,2})?(?!\d)\s*[.:)—–-]*\s*"
_LECTURE = _i(rf"^\W*(?:(?-i:Л|L)|лек(?:ция)?|дәріс|lec(?:ture)?){_NUMBERED_LABEL}(?=\S)")
_LESSON = _i(
    r"^\W*(?:(?-i:ЛЗ|ПЗ|СЗ|СПЗ|ЛПЗ|ЗС|ТС)|лаб(?:ораторн\w+)?\.?\s*зан\w*|практ(?:ическ\w+)?\.?\s*зан\w*|семинар(?:ск\w+)?(?:\s*зан\w*)?|практика|(?:зертханалық|практикалық|семинар)\s+саба\w+|seminar|practice|tutorial)"
    rf"{_NUMBERED_LABEL}"
)


def lessons(text: str) -> list[tuple[str, str]]:
    """The lines of a calendar cell with what each one is: a lecture, another lesson, a consultation or nothing known."""
    out: list[tuple[str, str]] = []
    for line in text.split("\n"):
        if m := _LECTURE.match(line):
            out.append(("lecture", line[m.end() :]))
        elif m := _LESSON.match(line):
            out.append(("lesson", line[m.end() :]))
        elif (rest := after_consultation(line)) is not None:
            out.append(("consultation", rest))
        elif out and out[-1][0] and not (find_work(line[:40]) and find_work(line[:40])[0].start <= 2):
            out[-1] = (out[-1][0], f"{out[-1][1]} {line}")  # a wrapped line
        else:
            out.append(("", line))
    return out


def is_mixed(rows: Sequence[Sequence[str]], column: int) -> bool:
    return any(kind for row in rows for kind, _ in lessons(row[column]))


_TOKEN = re.compile(r"[^\W\d_]+|\d+|\S")


def _only_numbered(text: str) -> bool:
    """"Lab 2, HW 4 due": names of work with their numbers and hardly anything else."""
    words, numbered = 0, False
    for token in _TOKEN.findall(text):
        if token.isalpha():
            words += 1
        elif token.isdigit():
            if not words or words > (8 if numbered else 3) or len(token) > 2:
                return False
            words, numbered = 0, True
        elif token not in ".,№#":
            return False
    return numbered and words <= 5


def _topic_title(text: str) -> str:
    text = squash(re.sub(r"\s*\n\s*", ". ", text.strip()).replace("..", "."))
    # "Heaps. No class on March 8. HW 4" is about heaps.
    kept = [s for s in sentences(text) if not BREAK.search(s) and not (find_work(s) and _only_numbered(s.strip(" .")))]
    text = " ".join(kept) if kept else text
    text = _TOPIC_LABEL.sub("", text).strip(" ;,—–-")
    return clip(text.rstrip(".") if text.endswith(".") and not text.endswith("..") else text, 500)


def find_outline(parts: Sequence[Part], views: Sequence[View], weeks: Weeks, ref: Reference) -> list[OutlineEntry]:
    entries = _find_outline(parts, views, weeks, ref)
    for entry in entries:
        if entry.date is None and entry.week:
            entry.date = weeks.monday(entry.week)
    return entries


def _calendar_topics(view: View, weeks: Weeks, ref: Reference) -> list[OutlineEntry]:
    out = []
    for row in view.rows:
        number, hits = _week_cell(row[0]), find_dates(row[0], ref)
        monday = hits[0].date - timedelta(days=hits[0].date.weekday()) if hits else weeks.monday(number[0]) if number else None
        for c, weekday in view.days.items():
            kept = [s for x in re.split(r"\n|;", row[c]) for s in sentences(x) if s.strip() and not (find_work(s) or BREAK.search(s) or READING.match(s) or _ONLY_WORK.fullmatch(s))]
            if kept:
                out.append(OutlineEntry(week=number[0] if number else None, title=_topic_title(" ".join(kept)), date=monday + timedelta(days=weekday - 1) if monday else None))
    return out


def _find_outline(parts: Sequence[Part], views: Sequence[View], weeks: Weeks, ref: Reference) -> list[OutlineEntry]:
    if len(topics := [t for v in views if v.days for t in _calendar_topics(v, weeks, ref)]) >= 3:
        return topics[:200]
    tables = [(v, _outline_rows(v, weeks, ref)) for v in views if v.has("topic") and v.has("week", "date", "number") and v.topic not in ("deadlines", "exams", "grading", "materials")]
    tables = [(v, rows) for v, rows in tables if len(rows) >= 3 or (rows and any(is_mixed(v.rows, c) for c in v.columns("topic")))]
    if tables:
        best = max(tables, key=lambda t: (t[0].topic == "schedule", len(t[1])))
        # A schedule may continue in further tables of the same section.
        same = [rows for v, rows in tables if v.topic == best[0].topic and v.table.width == best[0].table.width]
        return [entry for rows in same for entry in rows][:200]
    return _outline_lines(parts, weeks, ref, {v.index for v in views if v.dated_list})[:200]


def _outline_rows(view: View, weeks: Weeks, ref: Reference) -> list[OutlineEntry]:
    topics = view.columns("topic")
    header = view.table.rows[view.header] if view.header >= 0 else []
    column = next((c for c in topics if header and re.search(r"topic|тем|содерж|lecture|лекц", header[c], re.IGNORECASE)), topics[0])
    week_column, date_column = view.column("week"), view.column("date")
    if week_column is None:
        week_column = view.column("number") if view.topic == "schedule" else None
    out: list[OutlineEntry] = []
    week: int | None = None
    kinds = {kind for row in view.rows for kind, _ in lessons(row[column]) if kind}
    for row in view.rows:
        text = row[column]
        if kinds:
            wanted = "lecture" if "lecture" in kinds else "lesson" if "lesson" in kinds else ""
            text = "\n".join(line for kind, line in lessons(text) if kind == wanted and not (kind == "" and _starts_with_work(line)))
        if week_column is not None and (found := _week_cell(row[week_column])):
            week = found[0]
        filled = {c for c in row if c.strip()}
        if not text.strip() or len(filled) == 1 or _is_break(text):
            continue
        title = _topic_title(text)
        if not title or _only_work(title):
            continue
        hits = find_dates(row[date_column], ref) if date_column is not None else []
        if not hits and week_column is not None:
            hits = [h for h in find_dates(row[week_column], ref) if h.until or not h.weak]
        out.append(OutlineEntry(week=week, title=title, date=hits[0].date if hits else None))
    return out


def _only_work(title: str) -> bool:
    """"Midterm 1", "Final exam, 1:00–3:00 pm": an entry of the calendar that is no topic."""
    works = find_work(title)
    if not works:
        return False
    rest = title.replace(works[0].text, "", 1)
    for t in reversed(find_times(rest)):
        rest = rest[: t.start] + rest[t.end :]
    return _ONLY_WORK.fullmatch(rest.strip(" .,:;()")) is not None


def _starts_with_work(text: str) -> bool:
    works = find_work(text[:60])
    return bool(works) and works[0].start <= 3


def _is_break(text: str) -> bool:
    cue = BREAK.search(text)
    return cue is not None and len(squash(text)) < 90 and cue.start() < 25 and not re.search(r"\.\s+\S+\s+\S+\s+\S+.*" + re.escape(cue.group()), text)


def _outline_lines(parts: Sequence[Part], weeks: Weeks, ref: Reference, listed: set[int]) -> list[OutlineEntry]:
    by_week: list[OutlineEntry] = []
    dated: list[OutlineEntry] = []
    numbered: list[OutlineEntry] = []
    plain: list[OutlineEntry] = []
    for part in parts:
        row = part.line.kind == "row" and part.line.table in listed
        if (part.line.kind == "row" and not row) or part.topic in ("policy", "materials", "grading", "contacts", "classes"):
            continue
        text = part.text
        hits = find_weeks(text)
        if part.topic in ("deadlines", "exams") and not row and not (hits and hits[0].start <= 3 and part.line.kind == "heading"):
            continue
        if hits and hits[0].start <= 3 and len(hits[0].weeks) <= 2:
            rest, day = _without_date(text[hits[0].end :], ref)
            title = _topic_title(rest.strip(" .:)—–-("))
            if title and not _is_break(title) and re.search(r"[^\W\d_]{3}", title) and not (_only_work(title) and find_work(title)[0].numbers):
                by_week.append(OutlineEntry(week=hits[0].weeks[0], title=title, date=day))
            continue
        if (row or (part.topic == "schedule" and part.line.kind == "text")) and (lead := leading_date(text, ref)):
            kept = [s for s in sentences(text[lead.end :].strip(" |.:)—–-,")) if not (find_work(s) or find_times(s) or READING.match(s) or BREAK.search(s))]
            if kept and re.search(r"[^\W\d_]{3}", title := _topic_title(" ".join(kept))):
                dated.append(OutlineEntry(title=title, date=lead.date))
            continue
        if part.topic != "schedule" or part.line.kind == "heading" or find_times(text):
            continue
        labelled = _TOPIC_LABEL.match(text)
        rest, day = _without_date(text, ref)
        title = _topic_title(rest)
        if len(title) < 4 or _is_break(title) or len(title) > 300:
            continue
        number = part.line.number or (int(m[1]) if labelled and (m := re.search(r"(\d{1,2})", labelled.group())) else None)
        if number:
            numbered.append(OutlineEntry(week=weeks_number(number, day, weeks), title=title, date=day))
        elif part.line.kind == "bullet" and part.line.level == 0 and not find_work(title):
            plain.append(OutlineEntry(title=title, date=day))
    for entries in (by_week, dated, numbered, plain):
        if len(entries) >= 3:
            return entries
    return by_week


READING = _i(r"^\W*(?:read(?:ings?)?|чтение|читать|прочитать)\s*(?:[:—–-]|(?=\s(?-i:[A-ZА-Я])))\s*")


def leading_date(text: str, ref: Reference) -> DateHit | None:
    """The date a line of a schedule starts with: "Thu 1/28  Primary-backup. HW1 due"."""
    hit = next(iter(find_dates(text, ref)), None)
    if hit is None:
        return None
    lead = text[: hit.start]
    for d in reversed(find_weekdays(lead)):
        lead = lead[: d.start] + lead[d.end :]
    return hit if not re.search(r"\w{2}", lead) else None


def weeks_number(number: int, day: date | None, weeks: Weeks) -> int | None:
    """A numbered topic is a numbered week when its date says so or when the list has one topic per week."""
    if day is None:
        return number if number <= 16 else None
    monday = weeks.monday(number)
    return number if monday is None or 0 <= (day - monday).days <= 6 else None


def _without_date(text: str, ref: Reference) -> tuple[str, date | None]:
    """Remove "(Jan 18–22)" at either end of a topic."""
    hits = [h for h in find_dates(text, ref) if not h.weak]
    if not hits:
        return text, None
    for hit in hits:
        head, tail = text[: hit.start], text[hit.end :]
        if len(head.strip(" (,:.—–-[")) <= 4 or not tail.strip(" ).,;:]"):
            return squash(f"{head.rstrip(' (,[—–-')} {tail.lstrip(' ),].:;—–-')}"), hit.date
    return text, hits[0].date


# --- rooms -----------------------------------------------------------------------------------------

_ROOM_CODE = r"№?\s*[A-ZА-Я]{0,3}[.-]?\d[\w./-]*(?<![./-])(?:\s+(?-i:[A-ZА-Я]{2,4})(?![\w-]|\s*\d))?"  # "ауд. 253 ГМК"
_PLACES = (
    re.compile(r"(?<!\w)(?:Main|Blue|Red|Green|White|Orange|Conference|Lecture|Assembly|Great|Grand|Concert|Exam)\s+Hall(?:\s+[A-Z]?\d[\w.-]*\w)?"),
    re.compile(r"(?<![\w.])(?:\d{1,4}\s+)?(?:[A-Z][\w'’&-]+\s+){1,3}(?:Hall|Auditorium|Building|Center|Centre|Library|Theatre|Theater)(?:\s+[A-Z]?\d[\w.-]*\w)?"),
    _i(rf"(?<!\w)(?:(?:компьютерн\w+\s+)?класс|ауд(?:итори[яиею])?\.?|каб(?:инет[еа]?)?\.?|комн(?:ат[аеы])?\.?|room|rm\.?|classroom|aud(?:itorium)?\.?|hall|зал)\s*{_ROOM_CODE}"),
    _i(r"(?<!\w)(?:lab(?:oratory)?|лаб(?:оратори[яи])?\.?)\s*№?\s*(?:[A-ZА-Я]{0,3}[.-]?\d{1,2}[./-]\d[\w./-]*(?<![./-])|[A-ZА-Я]{0,3}[.-]?\d{3,}\w?)"),  # "Лаб 1" is a piece of work
    _i(r"(?<!\w)(?:актовый\s+зал|большой\s+зал|малый\s+зал|спорткомплекс|спортзал|библиотек[аеи]|online|онлайн|дистанционно|zoom|ms\s+teams|google\s+meet|audimax)(?!\w)"),
    _i(r"(?<![\w.:/-])\d{1,4}[а-яa-z]?\s*(?:ауд|каб|бөлме)\b\.?"),
    re.compile(
        r"(?<![\w.])(?!(?:Week|Section|Group|Class|Lecture|Lab|Unit|Part|Level|Room|Spring|Fall|Winter|Summer|Autumn|Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec|Mon|Tue|Wed|Thu|Fri|Sat|Sun)[a-z]*\b)"
        r"[A-Z][a-z]{2,}(?:\s+[A-Z][a-z]+)?\s+\d{2,4}[A-Z]?(?![\w%]|[.:]\d)"  # "Hewlett 200"
    ),
    re.compile(r"(?<![\w.,:/-])(?:\d{1,2}[A-Za-z]?\.\d{2,3}[a-z]?|[A-Z]\d{0,2}[- ]\d{3,4}|[A-Z]{1,2}\d{2,4}|LT\s?\d{1,2})(?![\w%]|[.:]\d)"),
)  # fmt: skip


_OBLIQUE = tuple(
    (_i(rf"^{stem}\w*(?=\s)"), word)
    for stem, word in (("аудитори", "аудитория"), ("кабинет", "кабинет"), ("лаборатори", "лаборатория"), ("комнат", "комната"))
)


def find_location(text: str, *, codes: bool = True) -> tuple[int, int, str] | None:
    """Room or place; bare room codes such as "7.210" are accepted only where a room is expected."""
    for pattern in _PLACES if codes else _PLACES[:-2]:
        m = pattern.search(text)
        if m:
            place = squash(m.group()).strip(" ,;.")
            place = re.sub(r"^(\d\S*?)\s*(ауд|каб)$", r"\2. \1", place)
            for oblique, nominative in _OBLIQUE:
                place = oblique.sub(nominative, place)
            return m.start(), m.end(), place
    return None


# --- class meetings --------------------------------------------------------------------------------

_CLASS_KINDS: tuple[tuple[ClassType, re.Pattern[str]], ...] = (
    ("lab", _i(r"\blabs?\b|laborator|\bлаб|зертханалық")),
    ("seminar", _i(r"seminar|tutorial|recitation|\bexercises?\b|\bpractic|practice\s+session|discussion|workshop|практик|практич|семинар|тәжірибелік|\bпз\b|\bпр\.")),
    ("lecture", _i(r"\blectures?\b|\blec\b|лекци|\bлек\.|\bлк\b|дәріс")),
)
_LABELS_BY_KIND = {
    True: {"lecture": "Лекция", "seminar": "Семинар", "lab": "Лабораторная", "class": "Занятие"},
    False: {"lecture": "Lecture", "seminar": "Seminar", "lab": "Lab", "class": "Class"},
}
_OWN_WORDS = (
    (_i(r"практик|практич|\bпз\b|\bпр\."), "Практика"), (_i(r"tutorial"), "Tutorial"), (_i(r"recitation"), "Recitation"),
    (_i(r"discussion"), "Discussion"), (_i(r"workshop"), "Workshop"), (_i(r"\bpracti[cs]|\bexercise"), "Practice"),
)  # fmt: skip
_NOT_CLASS = _i(
    r"office\s+hours|\bhours\s*:|consultation|appointment|консультац|при[её]м\w*\s+(?:студент|час)|\bпри[её]м\b|офис\w*\s+час|срсп|help\s+(?:desk|session)|drop-in|student\s+hours|\bdue\b|deadline|submit|сда[тёюч]|дедлайн|exam|midterm|экзамен|рубежн|quiz|контрольн|библиотек\w+\s+работает|library\s+hours|hotline"
)


def class_kind(text: str) -> ClassType:
    return next((kind for kind, pattern in _CLASS_KINDS if pattern.search(text)), "class")


def class_label(kind: ClassType, text: str, russian: bool) -> str:
    """What the document itself calls the meeting: "Практика", "Recitation"."""
    if kind == "seminar":
        own = next((label for pattern, label in _OWN_WORDS if pattern.search(text)), "")
        if own:
            return own
    return _LABELS_BY_KIND[russian][kind]


@dataclass(slots=True)
class Meeting:
    kind: ClassType
    words: str  # text that names the kind of meeting
    days: tuple[int, ...]
    start: time
    end: time
    location: str = ""


def daytime(t: time) -> time:
    """Nobody teaches at two in the morning: "1:30–2:45" without a.m. or p.m. is the afternoon."""
    return t.replace(hour=t.hour + 12) if 1 <= t.hour < 7 else t


def find_classes(parts: Sequence[Part], views: Sequence[View], ref: Reference) -> list[ClassDraft]:
    found: list[Meeting] = []
    understood = set()
    forms = cell_labels(parts)
    for view in views:
        if view.has("weekday") and view.has("time") and view.topic not in ("schedule", "deadlines", "exams", "policy"):
            understood.add(view.index)
            found += _class_rows(view)
    for part in parts:
        if part.line.kind == "row" and (labels := forms.get(part.index)):
            if part.line.table not in understood and part.topic in ("", "info", "classes", "contacts", "description"):
                found += _class_cells(part.line.cells, labels, ref)
        elif part.line.kind == "row":
            if part.line.table in understood or part.topic not in ("", "info", "classes", "contacts") or _NOT_CLASS.search(part.line.cells[0]):
                continue
            chunks = [c for c in part.line.cells if c.strip()]
            if any(find_weekdays(c) and find_times(c, dotted=True) for c in chunks):
                heading = " ".join(chunks)
                for chunk in dict.fromkeys(chunks):
                    found += _class_text(chunk, heading, ref)
        elif part.topic in ("", "info", "classes", "contacts", "description", "schedule") and not _NOT_CLASS.search(part.heading):
            for sentence in sentences(part.text):
                found += _class_text(sentence, part.heading, ref)
    return _unique_classes(found, is_cyrillic(" ".join(p.text for p in parts[:40])))


def _class_cells(cells: Sequence[str], labels: dict[int, str], ref: Reference) -> list[Meeting]:
    """Meetings of a form, where every cell has its own label: "Лекции | Ср 11:00–12:50 | Лабораторные | Пт 9:00–9:50"."""
    room = next((squash(cells[c]) for c, label in labels.items() if re.search(r"\broom\b|аудитор|кабинет", label, re.IGNORECASE)), "")
    out = []
    for c, label in labels.items():
        if _NOT_CLASS.search(label):
            continue
        for sentence in sentences(cells[c]):
            for meeting in _class_text(sentence, label, ref):
                meeting.location = meeting.location or clip(room, 100)
                out.append(meeting)
    return out


def _class_rows(view: View) -> list[Meeting]:
    day_column, time_column, place = view.column("weekday"), view.column("time"), view.column("location")
    assert day_column is not None and time_column is not None
    out = []
    for row in view.rows:
        text = " ".join(dict.fromkeys(row))
        days = find_weekdays(row[day_column])
        times = [t for t in find_times(row[time_column], dotted=True) if t.until]
        if not days or not times or _NOT_CLASS.search(text):
            continue
        others = " ".join(c for i, c in enumerate(row) if i not in (day_column, time_column))
        location = squash(row[place]) if place is not None else ""
        if not location and (spot := find_location(others)):
            location = spot[2]
        words = others if class_kind(others) != "class" else view.heading
        for t in times:
            out.append(Meeting(class_kind(words), words, days[0].days, daytime(t.time), daytime(t.until or t.time), location))
    return out


def _class_text(text: str, heading: str, ref: Reference) -> list[Meeting]:
    if _NOT_CLASS.search(text):
        # "Lectures: Mon 9:00–10:15; office hours: Tue 14:00–15:00"
        pieces = [p for p in re.split(r"[;]|\.\s", text) if not _NOT_CLASS.search(p)]
        if len(pieces) == len(re.split(r"[;]|\.\s", text)) or not pieces:
            return []
        return [x for p in pieces for x in _class_text(p, heading, ref)]
    days = find_weekdays(text)
    times = [t for t in find_times(text) if t.until]
    if days and not times:
        times = _timed_by_duration(text)
    if not days or not times or any(not h.weak and not h.until for h in find_dates(text, ref)):
        return []
    out = []
    begin = 0
    # "Пн 14:00-15:50 (лекция), Ср 14:00-14:50 (практика)" names the kind after the time.
    after = class_kind(text[: times[0].start]) == "class" and class_kind(text[times[0].end : times[1].start if len(times) > 1 else len(text)]) != "class"
    for i, t in enumerate(times):
        end = times[i + 1].start if i + 1 < len(times) else len(text)
        near = [d for d in days if begin <= d.start < t.start] or [d for d in days if t.end <= d.start < end]
        if not near:
            near = [d for d in days if d.start < t.start][-1:]
        if not near:
            continue
        chosen = tuple(sorted({n for d in near for n in d.days}))
        lead = text[begin : t.start]
        tail_end = min([d.start for d in days if d.start >= t.end] + [end])
        tail = text[t.end : tail_end]
        spot = find_location(tail) or find_location(lead, codes=False)
        earlier = out[-1].words if out else tail  # "lectures (Tue 11:00–12:00; Fri 9:00–10:00)"
        words = next((w for w in ((tail, lead) if after else (lead, earlier)) + (heading,) if class_kind(w) != "class"), "")
        out.append(Meeting(class_kind(words), words, chosen, daytime(t.time), daytime(t.until or t.time), spot[2] if spot else ""))
        begin = tail_end if after else t.end + (room[1] if (room := find_location(tail)) else 0)
    return out


def _timed_by_duration(text: str) -> list[TimeHit]:
    """"Mondays at 14:00, 90 minutes"."""
    lengths = find_durations(text)
    starts = find_times(text)
    if len(lengths) != 1 or len(starts) != 1 or not 40 <= lengths[0].minutes <= 240:
        return []
    first = starts[0]
    minutes = first.time.hour * 60 + first.time.minute + lengths[0].minutes
    return [TimeHit(first.start, first.end, first.time, time(minutes // 60 % 24, minutes % 60))]


def _unique_classes(found: list[Meeting], russian: bool) -> list[ClassDraft]:
    merged: list[ClassDraft] = []
    for m in sorted(found, key=lambda m: not m.location):
        if not 20 <= (m.end.hour * 60 + m.end.minute) - (m.start.hour * 60 + m.start.minute) <= 360:
            continue
        fresh = [d for d in m.days if not any(d in c.weekdays and c.start < m.end and m.start < c.end for c in merged)]
        if not fresh:
            continue
        twin = next((c for c in merged if (c.kind, c.start, c.end, c.location) == (m.kind, m.start, m.end, m.location)), None)
        if twin:
            twin.weekdays = sorted({*twin.weekdays, *fresh})
            continue
        merged.append(
            ClassDraft(
                key="k", title=class_label(m.kind, m.words, russian), kind=m.kind, weekdays=fresh, start=m.start, end=m.end,
                location=clip(m.location, 300),
            )
        )  # fmt: skip
    order = {"lecture": 0, "class": 1, "seminar": 2, "lab": 3}
    merged.sort(key=lambda c: (order[c.kind], c.weekdays[0], c.start))
    for i, c in enumerate(merged, start=1):
        c.key = f"k{i}"
    return merged
