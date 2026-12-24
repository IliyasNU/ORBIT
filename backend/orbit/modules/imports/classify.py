"""What kind of document is this? Evidence is counted, the strongest kind wins."""

from __future__ import annotations

import re
from datetime import date

from orbit.nlp.dates import Reference, find_dates, find_times, find_weekdays
from orbit.nlp.lexicon import find_work

from .document import Extracted, readable
from .facts import CODE
from .outline import _COLUMN, _STAGE_LINE, weekly_minutes
from .schemas import ImportKind
from .timetable import _day_columns, _read_list, _read_transposed


def _i(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE)


_NAMES: tuple[tuple[ImportKind, re.Pattern[str]], ...] = (
    ("syllabus", _i(r"syllab|силлаб|программа\s*(?:курса|дисц)|рпд")),
    ("timetable", _i(r"timetable|расписани|schedule|\bзанятия\b")),
    ("roadmap", _i(r"roadmap|роадмап|дорожн|план[\s_-]*(?:обучен|развит)|learning[\s_-]*(?:path|plan)|curriculum")),
    ("project", _i(r"project|проект|\btz\b|\bтз\b|backlog|бэклог")),
    ("notes", _i(r"notes?\b|конспект|заметк|лекци")),
)
_SYLLABUS = (
    (_i(r"\bsyllabus\b|силлабус|рабочая\s+программа"), 3.0),
    (_i(r"office\s+hours|часы\s+консультац|при[её]м\s+студент|консультаци\w+\s*:"), 1.5),
    (_i(r"\binstructor|\bprofessor|\blecturer|преподавател|лектор\b"), 1.0),
    (_i(r"\bgrad(?:e|ing)\b|assessment|оценивани|\bоценк|баллов|итоговая\s+оценка"), 1.5),
    (_i(r"\bcredits?\b|\bects\b|кредит|зач[её]тн\w+\s+единиц"), 1.0),
    (_i(r"prerequisit|пререквизит|learning\s+outcomes|результат\w*\s+обучения"), 1.0),
    (_i(r"textbook|литература|required\s+reading|учебник"), 0.8),
    (_i(r"midterm|final\s+exam|рубежн|экзамен|коллоквиум|контрольн\w+\s+работ"), 1.2),
    (_i(r"attendance|late\s+(?:work|submission|policy)|академическ\w+\s+честност|посещаемост"), 0.8),
)
_COURSE_LABEL = _i(r"^(?:course|курс|дисциплина|предмет)\s*:|\bmodule\b|bootcamp|буткемп")
_ANY = Reference(today=date(2020, 1, 1))  # only whether something is a date matters here
_ROADMAP = _i(r"roadmap|роадмап|дорожная\s+карта|план\s+(?:обучения|развития)|learning\s+(?:path|plan)|научиться|изучить|освоить|разработчик|стать\s|become\s+a|\blearn\b|навык|собеседовани|стажировк|bootcamp|буткемп")
_PROJECT = _i(r"\bрелиз\b|\brelease\b|\bmvp\b|\blaunch\b|запуск|приложени|прототип|prototype|бета|\bbeta\b|пользовател|\busers?\b|макет|дизайн|\bdesign\b|стек|\bstack\b|бэклог|backlog|требовани|requirements|команда|\bteam\b|\bproject\b|\bпроект\b")


def _is_plan_table(header: list[str]) -> bool:
    names = {n for text in header for n, p in _COLUMN.items() if len(text) < 40 and p.search(text)}
    return bool(names & {"stage", "title"}) and len(names) >= 3 and "status" in names | {"status" if "estimate" in names and "stage" in names else ""}


def classify(doc: Extracted, name: str = "") -> tuple[ImportKind, float]:
    """Returns the kind and a confidence between 0 and 1."""
    if "events" in doc.meta:
        return "timetable", 0.99
    doc = readable(doc)
    text = doc.text[:60_000]
    scores: dict[ImportKind, float] = dict.fromkeys(("syllabus", "timetable", "roadmap", "project"), 0.0)
    scores["notes"] = 1.6
    head = "\n".join(line.text for line in doc.lines[:6])
    for kind, pattern in _NAMES:
        if pattern.search(name):
            scores[kind] += 2.0
        if pattern.search(head):
            scores[kind] += 1.2 if kind != "notes" else 0.3

    # Timetable: weekdays crossed with times.
    grids = sum((_day_columns(t) is not None and any(find_times(c, dotted=True) for r in t.rows for c in r)) or len(_read_list(t)) >= 4 or bool(_read_transposed(t)) for t in doc.tables[:12] if len(t.rows) >= 2)
    timed = sum(bool(find_weekdays(x.text)) and any(t.until for t in find_times(x.text)) for x in doc.lines[:200] if x.kind != "row")
    ranges = sum(any(t.until for t in find_times(x.text)) for x in doc.lines[:200] if x.kind != "row")
    days = sum(bool(find_weekdays(x.text)) and len(x.text) < 25 for x in doc.lines[:200] if x.kind != "row")
    scores["timetable"] += 3.5 * bool(grids) + min(2.5, 0.6 * timed) + (2.5 if days >= 2 and ranges >= 3 else 0)

    percents = len(re.findall(r"\d\s*%", text))
    for pattern, weight in _SYLLABUS:
        scores["syllabus"] += weight * bool(pattern.search(text))
    scores["syllabus"] += 1.0 * (percents >= 3) + 0.8 * bool(CODE.search(head)) + min(1.5, 0.3 * sum(bool(find_work(x.text)) for x in doc.lines[:150]))
    dated = sum(bool(find_work(x.text)) and bool(find_dates(x.text, _ANY)) for x in doc.lines[:200])
    # "Подгруппа | ЛР 1 | ЛР 2 | ЛР 3" with the dates in the rows below
    dated += sum(3 for t in doc.tables[:12] if any(len(find_work(" | ".join(r))) >= 2 for r in t.rows[:2]) and any(len(find_dates(" | ".join(r), _ANY)) >= 2 for r in t.rows[1:]))
    scores["syllabus"] += 2.2 * (dated >= 3) + 1.0 * (percents >= 3 and bool(_COURSE_LABEL.search(head)))
    if scores["syllabus"] < 4 and grids:
        scores["syllabus"] *= 0.6

    # Plans: stages with steps, check boxes, a weekly pace.
    boxes = sum(x.done is not None for x in doc.lines)
    bullets = sum(x.kind == "bullet" for x in doc.lines)
    headings = [x for x in doc.lines if x.kind == "heading"]
    plan = 1.6 * (boxes >= 3) + 0.8 * (bullets >= 8 and len(headings) >= 3) + 1.0 * (len(headings) >= 2) * (sum(bool(_STAGE_LINE.match(x.text)) for x in headings) >= 2)
    plan += 1.6 * (sum(bool(_STAGE_LINE.match(x.text)) for x in doc.lines if x.kind != "row") >= 2 and bullets >= 3)
    plan += 2.0 * any(_is_plan_table(t.rows[0]) for t in doc.tables if len(t.rows) > 2)
    plan += 1.0 * bool(weekly_minutes(text)) + 1.6 * (doc.meta.get("format") in ("opml", "json"))
    learning, building = len(_ROADMAP.findall(text)), len(_PROJECT.findall(text))
    links = sum(len(x.links) for x in doc.lines)
    if plan >= 1.6:
        scores["roadmap"] += plan + min(2.0, 0.35 * learning) + min(0.8, 0.1 * links) + 1.0 * (doc.meta.get("format") in ("opml", "json"))
        scores["project"] += plan + min(2.0, 0.35 * building) + 0.3 * (learning == 0)
    else:
        scores["roadmap"] += 0.4 * plan + min(1.0, 0.2 * learning)
        scores["project"] += 0.4 * plan + min(1.0, 0.2 * building)

    ranked = sorted(scores.items(), key=lambda s: -s[1])
    (kind, best), (_, second) = ranked[0], ranked[1]
    return kind, round(min(0.98, 0.5 + 0.12 * (best - second) + 0.03 * best), 2)
