"""Finding the thing somebody means: by id, by the beginning of an id, or by a loosely written title."""

from __future__ import annotations

import re
import uuid
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from difflib import SequenceMatcher
from functools import lru_cache
from typing import Any, TypeVar

from sqlalchemy import String, cast, select

from orbit.core.db import live
from orbit.modules.calendar.schemas import EventOut
from orbit.modules.calendar.service import calendar_events
from orbit.modules.pages.models import Page
from orbit.modules.planner.models import PlanBlock
from orbit.modules.planner.schemas import BlockOut
from orbit.modules.planner.service import blocks_out
from orbit.modules.rhythm.models import Goal, Habit
from orbit.modules.study.models import Course
from orbit.modules.work.models import Project, Task
from orbit.modules.work.service import OPEN
from orbit.nlp.lexicon import find_work
from orbit.nlp.match import mention_score, skeleton
from orbit.nlp.text import fold

from .base import Ctx, ToolError, compact, short

T = TypeVar("T")

ENOUGH = 0.7
CLOSE = 0.06  # two titles that fit this equally are a question for the user
_ID = re.compile(r"^[0-9a-f]{8}(?:-[0-9a-f]{4}){0,3}(?:-[0-9a-f]{12})?$", re.IGNORECASE)
_WORD = re.compile(r"[^\W\d_]+|\d+")  # "ДЗ4" is "ДЗ 4"
_ENDING = re.compile(r"(?:ому|ему|ого|его|ами|ах|ам|ом|ем|ой|ою|ей|ов|у|ю|е|и|ы|а|я)$")
# Words that name a kind of thing or connect others; they decide nothing unless there is nothing else.
_FILLER = frozenset(
    _WORD.findall(
        "задача задачу задачи задаче событие события событию блок блока курс курса курсу проект проекта проекту роадмап "
        "страница страницу привычка привычку цель мой моя мою моё мое по на про для в во с со и к ко о об из "
        "task event block course project roadmap page habit goal the a an my on in for to of and with"
    )
)


# --- how well a title fits -------------------------------------------------------------------------


def _same_word(a: str, b: str) -> float:
    if a == b:
        return 1.0
    if a.isdigit() or b.isdigit():
        return 0.0
    longest = max(len(a), len(b))
    prefix = next((i for i, (x, y) in enumerate(zip(a, b, strict=False)) if x != y), min(len(a), len(b)))
    if prefix >= 3 and prefix >= longest - 3 and prefix >= 0.6 * longest:
        return 0.92  # another grammatical form
    if len(a) >= 3 and b.startswith(a):
        return 0.85
    if min(len(a), len(b)) >= 3 and skeleton(a) == skeleton(b):
        return 0.88
    if min(len(a), len(b)) >= 5 and SequenceMatcher(None, a, b).ratio() >= 0.8:
        return 0.78  # a typo
    return 0.0


@lru_cache(maxsize=4096)
def _families(text: str) -> frozenset[str]:
    """Kinds of coursework a text names: "лаба", "лабораторная" and "lab" are one."""
    return frozenset(w.family for w in find_work(text))


def _forms(word: str) -> set[str]:
    """A word and its likely dictionary forms: "терверу" → "тервер", "проге" → "прога", "базам" → "базы"."""
    stem = _ENDING.sub("", fold(word))
    return {word, stem, f"{stem}а", f"{stem}ы"} if len(stem) >= 3 else {word}


def course_score(name: str, title: str, code: str = "") -> float:
    return max(mention_score(form, title, code) for form in _forms(name))


def courses_named(name: str, rows: Iterable[Any]) -> list[Any]:
    """Courses that a code or an everyday name stands for: normally one, several when it fits them about equally."""
    scored = sorted(((max(course_score(name, r.title, r.code), _is_called(name, r.short_name)), r) for r in rows), key=lambda s: -s[0])
    best = scored[0][0] if scored else 0.0
    return [r for score, r in scored if best >= ENOUGH and score > best - 0.09]


def _is_called(name: str, short_name: str) -> float:
    """1.0 for the short name the user has given, also in another case: "теорверу"."""
    said, known = fold(name.strip()), fold(short_name.strip())
    if not known:
        return 0.0
    return float(said == known or (len(known) > 4 and said.startswith(known.rstrip("аяоеьйиы")) and len(said) - len(known) <= 2))


def similarity(query: str, title: str, group: str = "", code: str = "") -> float:
    """0..1, or 2 for the exact title. Words may also name the course or project the thing belongs to."""
    if fold(query) == fold(title):
        return 2.0
    words = _WORD.findall(fold(query))
    words = [w for w in words if w not in _FILLER] or words
    names = _WORD.findall(fold(title))
    if not words or not names:
        return 0.0
    total, used, missed_number = 0.0, set(), False
    for w in words:
        best, name = max(((_same_word(w, n), n) for n in names), key=lambda s: s[0])
        if best:
            used.add(name)
        elif w.isdigit():
            missed_number = True
        elif _families(w) & _families(title) or (group and course_score(w, group, code) >= ENOUGH):
            best = 0.85
        total += best
    score = total / len(words) + 0.05 * len(used) / len(names)
    return score * 0.3 if missed_number else score


@dataclass(slots=True)
class _Option:
    value: Any
    title: str
    about: dict[str, Any]  # what tells it apart from others
    group: str = ""
    code: str = ""
    likely: bool = True  # open rather than finished, ahead rather than past


def _choose(kind: str, ref: str, options: Sequence[_Option]) -> Any:
    scored = sorted(((similarity(ref, o.title, o.group, o.code), o) for o in options), key=lambda s: -s[0])
    best = scored[0][0] if scored else 0.0
    if best < ENOUGH:
        nearest = [{"title": o.title, **o.about} for score, o in scored[:3] if score >= 0.4]
        raise ToolError("not_found", f"No {kind} matches '{ref}'.", kind=kind, query=ref, similar=nearest)
    fitting = [o for score, o in scored if score >= best - CLOSE or score >= 2]
    fitting = [o for o in fitting if o.likely] or fitting
    if len(fitting) > 1:
        candidates = [compact({"title": o.title, **o.about}) for o in fitting[:6]]
        message = f"Several {kind}s match '{ref}'. Ask which one is meant, or use an id."
        raise ToolError("ambiguous", message, kind=kind, query=ref, candidates=candidates)
    return fitting[0].value


def _by_id(ctx: Ctx, model: type[T], ref: str) -> T | None:
    if not _ID.match(ref):
        return None
    if len(ref) == 36:
        row = ctx.db.get(model, uuid.UUID(ref))
        if row is not None and row.user_id == ctx.user.id and getattr(row, "deleted_at", None) is None:  # type: ignore[attr-defined]
            return row
        raise ToolError("not_found", "There is nothing with this id any more.", query=ref)
    rows = ctx.db.scalars(live(model, ctx.user.id).where(cast(model.id, String).like(f"{ref.lower()}%")).limit(2)).all()  # type: ignore[attr-defined]
    return rows[0] if len(rows) == 1 else None


def _find(ctx: Ctx, model: type[T], kind: str, ref: str, stmt: Any, option: Callable[[Any], _Option]) -> T:
    ref = ref.strip().strip("«»\"'")
    if not ref:
        raise ToolError("not_found", f"No {kind} was named.", kind=kind, query=ref)
    if (row := _by_id(ctx, model, ref)) is not None:
        return row
    return ctx.db.get_one(model, _choose(kind, ref, [option(r) for r in ctx.db.execute(stmt)]))


# --- one function per kind of thing ----------------------------------------------------------------


def task(ctx: Ctx, ref: str, *, within: uuid.UUID | None = None) -> Task:
    """`within` limits titles to one course."""
    codes = {id_: code for id_, code in ctx.db.execute(select(Course.id, Course.code).where(Course.user_id == ctx.user.id))}
    columns = (Task.id, Task.title, Task.status, Task.due_date, Task.course_id, Task.project_id)
    stmt = live(Task, ctx.user.id).with_only_columns(*columns)
    if within:
        stmt = stmt.where(Task.course_id == within)

    def option(r: Any) -> _Option:
        about = {"id": short(r.id), "due": r.due_date.isoformat() if r.due_date else None, "in": ctx.group(r)}
        return _Option(r.id, r.title, about, ctx.group(r), codes.get(r.course_id, ""), r.status in OPEN)

    return _find(ctx, Task, "task", ref, stmt, option)


def course(ctx: Ctx, ref: str) -> Course:
    ref = ref.strip()
    rows = ctx.db.execute(live(Course, ctx.user.id).with_only_columns(Course.id, Course.title, Course.code, Course.short_name, Course.archived)).all()
    if not _ID.match(ref):
        found = courses_named(ref, [r for r in rows if not r.archived])
        if len(found) == 1:
            return ctx.db.get_one(Course, found[0].id)
        if found and not any(fold(r.title) == fold(ref) for r in found):
            candidates = [compact({"title": r.title, "id": short(r.id), "code": r.code}) for r in found[:6]]
            raise ToolError("ambiguous", f"Several courses match '{ref}'. Ask which one is meant.", kind="course", query=ref, candidates=candidates)
    stmt = live(Course, ctx.user.id).with_only_columns(Course.id, Course.title, Course.code, Course.archived)
    return _find(
        ctx, Course, "course", ref, stmt,
        lambda r: _Option(r.id, r.title, {"id": short(r.id), "code": r.code}, likely=not r.archived),
    )  # fmt: skip


def project(ctx: Ctx, ref: str) -> Project:
    stmt = live(Project, ctx.user.id).with_only_columns(Project.id, Project.title, Project.kind, Project.status)
    return _find(
        ctx, Project, "project", ref, stmt,
        lambda r: _Option(r.id, r.title, {"id": short(r.id), "kind": r.kind}, likely=r.status == "active"),
    )  # fmt: skip


def _titled(ctx: Ctx, model: Any, kind: str, ref: str) -> Any:
    stmt = live(model, ctx.user.id).with_only_columns(model.id, model.title)
    return _find(ctx, model, kind, ref, stmt, lambda r: _Option(r.id, r.title or "—", {"id": short(r.id)}))


def goal(ctx: Ctx, ref: str) -> Goal:
    return _titled(ctx, Goal, "goal", ref)


def habit(ctx: Ctx, ref: str) -> Habit:
    return _titled(ctx, Habit, "habit", ref)


def page(ctx: Ctx, ref: str) -> Page:
    return _titled(ctx, Page, "page", ref)


def event(ctx: Ctx, ref: str, day: date | None = None) -> EventOut:
    """One occurrence: on the given day, or the next one from now on (else the most recent of the last month)."""
    ref = ref.strip().strip("«»\"'")
    if day:
        found = calendar_events(ctx.db, ctx.user, *ctx.bounds(day))
    else:
        lo, _ = ctx.bounds(ctx.today)
        found = calendar_events(ctx.db, ctx.user, lo, lo + timedelta(days=90))
        found += [e for e in calendar_events(ctx.db, ctx.user, lo - timedelta(days=30), lo) if e.start_at < lo][::-1]
    if _ID.match(ref):
        match = next((e for e in found if str(e.id).startswith(ref.lower())), None)
        if match:
            return match
    options, seen = [], set()
    for e in found:
        # Further occurrences of a series are not alternatives to its next one.
        if e.id in seen:
            continue
        seen.add(e.id)
        about = {"id": short(e.id), "when": f"{ctx.local(e.start_at):%Y-%m-%d %H:%M}"}
        options.append(_Option(e, e.title, about, ctx.group(e), likely=e.end_at > ctx.now or day is not None))
    return _choose("event", ref, options)


def block(ctx: Ctx, ref: str, day: date | None = None) -> tuple[PlanBlock, BlockOut]:
    """A block of the plan: by its id, or the next one of a task or habit (on the given day)."""
    ref = ref.strip().strip("«»\"'")
    lo, hi = ctx.bounds(day) if day else (ctx.now, ctx.now + timedelta(days=60))
    stmt = select(PlanBlock).where(PlanBlock.user_id == ctx.user.id, PlanBlock.status == "planned")
    rows = ctx.db.scalars(stmt.where(PlanBlock.end_at > lo, PlanBlock.start_at < hi).order_by(PlanBlock.start_at)).all()
    outs = list(zip(rows, blocks_out(ctx.db, ctx.user, rows), strict=True))
    if _ID.match(ref):
        for pair in outs:
            if any(str(x).startswith(ref.lower()) for x in (pair[0].id, pair[0].task_id, pair[0].habit_id) if x):
                return pair
    options, seen = [], set()
    for row, out in outs:
        key = row.task_id or row.habit_id or row.id
        if key in seen:
            continue
        seen.add(key)
        about = {"id": short(row.id), "when": f"{ctx.local(row.start_at):%Y-%m-%d %H:%M}"}
        options.append(_Option((row, out), out.title, about, ctx.group(out)))
    return _choose("plan block", ref, options)


def tasks(ctx: Ctx, refs: Iterable[str]) -> list[Task]:
    return list({t.id: t for t in (task(ctx, ref) for ref in refs)}.values())
