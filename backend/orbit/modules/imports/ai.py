"""Optional help from a language model with documents that the rules did not fully understand.

The rules always come first and are instant. A model only reads documents that left doubts, several at a time, and what
it returns is checked against the document: a line it cannot quote or a date nobody wrote is marked for review.
"""

from __future__ import annotations

import datetime as dt
import logging
import re
from collections import Counter
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as Late
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError

from orbit.core.errors import OrbitError
from orbit.modules.assistant.providers import factory
from orbit.modules.assistant.providers.base import ProviderError
from orbit.modules.work.schemas import TaskKind
from orbit.nlp.match import title_score
from orbit.nlp.text import fold, squash

from .outline import break_cycles
from .schemas import NotesDraft, OutlineDraft, SyllabusDraft, TimetableDraft

log = logging.getLogger("orbit.imports")

AnyDraft = SyllabusDraft | TimetableDraft | OutlineDraft | NotesDraft

AT_ONCE = 4
PATIENCE_S = 75  # for a whole upload; whatever is not ready by then keeps the reading of the rules
MAX_CHARS = 120_000
SURE, DOUBTFUL = 0.9, 0.5
_DOUBTS = frozenset(("no_dates", "ambiguous_dates", "no_entries", "no_steps", "no_course_title", "week_dates"))


def needs_help(draft: AnyDraft) -> bool:
    if isinstance(draft, NotesDraft):
        return False
    if any(w.code in _DOUBTS for w in draft.warnings):
        return True
    if isinstance(draft, SyllabusDraft):
        total = sum(c.weight for c in draft.components)
        doubtful = sum(i.confidence < 0.7 for i in draft.items)
        return not draft.items or not draft.components or not 99 <= total <= 101 or doubtful * 4 > len(draft.items)
    return not (draft.entries if isinstance(draft, TimetableDraft) else draft.stages)


# --- what the model is asked for -------------------------------------------------------------------


class _Item(BaseModel):
    title: str = Field(max_length=500, description="Short name in the language of the document, e.g. Problem set 3")
    kind: TaskKind = "assignment"
    due_date: dt.date | None = None
    due_time: dt.time | None = None
    duration_min: int | None = Field(None, description="Length of an exam or quiz")
    component: str = Field("", description="Name of the grading component it counts towards")
    max_score: float | None = None
    location: str = ""
    source: str = Field("", description="The line of the document that says so, copied word for word")


class _Component(BaseModel):
    name: str
    weight: float = Field(description="Percent of the final grade")


class _Class(BaseModel):
    kind: Literal["lecture", "seminar", "lab", "class"] = "class"
    weekdays: list[int] = Field(description="1 is Monday, 7 is Sunday")
    start: dt.time
    end: dt.time
    location: str = ""


class _Topic(BaseModel):
    week: int | None = None
    title: str
    date: dt.date | None = None


class _Material(BaseModel):
    title: str
    url: str = ""
    kind: Literal["book", "article", "video", "link"] = "link"
    required: bool = False


class _Syllabus(BaseModel):
    title: str = ""
    code: str = ""
    instructor: str = ""
    email: str = ""
    office_hours: str = ""
    location: str = ""
    term_start: dt.date | None = None
    term_end: dt.date | None = None
    components: list[_Component] = []
    items: list[_Item] = Field([], description="Everything with a deadline or a date of its own: homework, labs, quizzes, exams, projects, readings")
    classes: list[_Class] = Field([], description="Weekly classes")
    topics: list[_Topic] = []
    materials: list[_Material] = []


class _Entry(BaseModel):
    title: str
    code: str = ""
    kind: Literal["class", "work", "meeting", "workout", "personal", "event"] = "class"
    class_type: Literal["lecture", "seminar", "lab", ""] = ""
    weekdays: list[int] = Field([], description="1 is Monday, 7 is Sunday; empty for a one-off entry")
    date: dt.date | None = Field(None, description="Only for a one-off entry")
    start: dt.time
    end: dt.time
    location: str = ""
    teacher: str = ""
    every_weeks: Literal[1, 2] = 1
    first_week: Literal["odd", "even"] | None = None
    source: str = Field("", description="The line or cell of the document, copied word for word")


class _Timetable(BaseModel):
    term_start: dt.date | None = None
    term_end: dt.date | None = None
    entries: list[_Entry] = []


class _Step(BaseModel):
    title: str
    notes: str = ""
    done: bool = False
    estimate_min: int | None = Field(None, description="Work in minutes, only if the document gives an effort")
    due_date: dt.date | None = None
    links: list[_Material] = []


class _Stage(BaseModel):
    title: str
    due_date: dt.date | None = None
    steps: list[_Step] = []


class _Outline(BaseModel):
    title: str = ""
    summary: str = ""
    target_date: dt.date | None = None
    stages: list[_Stage] = Field([], description="Phases in the order of the document; use one stage if there are none")


_RULES = """You read documents for a personal planner. Today is {today}. The rule-based reader was not sure about this one.

- Copy names in the language of the document. Do not translate, explain or add anything.
- Resolve "week 5" or "Friday of week 3" only if the document says when the weeks begin.
- If the year is missing, take the one that fits the term. If a date cannot be settled, leave it out.
- Every deadline is one entry, also when a table lists several in one row."""
_TASKS: dict[type, tuple[type[BaseModel], str]] = {
    SyllabusDraft: (_Syllabus, "The document is a course syllabus."),
    TimetableDraft: (_Timetable, "The document is a weekly timetable. Every class or appointment is one entry."),
    OutlineDraft: (_Outline, "The document is a plan: a learning roadmap or a project description with stages and steps."),
}


# --- reading ---------------------------------------------------------------------------------------


def available(user: Any) -> bool:
    choice = factory.choose(user)
    return bool(choice.kind and not choice.problem)


def improve(jobs: Sequence[tuple[AnyDraft, str]], user: Any, today: dt.date, *, strict: bool = False) -> list[AnyDraft | None]:
    """Corrected drafts of the same kinds, None where the reading of the rules stays.

    Never raises unless `strict` is set, which is for a person who explicitly asked for the model and wants to know why
    it did not help.
    """
    choice = factory.choose(user)
    if not jobs or not choice.kind or choice.problem:
        return [None] * len(jobs)

    def read(draft: AnyDraft, text: str) -> AnyDraft | None:
        task = _TASKS.get(type(draft))
        if task is None or len(text) > MAX_CHARS:
            return None
        schema, about = task
        try:
            provider = factory.build(choice)
            if provider is None:
                return None
            with provider:
                found = provider.extract(f"{_RULES.format(today=today)}\n\n{about}", text, schema)
            return _MERGE[type(draft)](draft, found, _Quotes(text))
        except ValidationError as exc:
            log.warning("the model's reading does not fit: %s", exc.error_count())
            if strict:
                raise ProviderError("ai_bad_response") from exc
        except OrbitError as exc:
            log.warning("the model could not read a document: %s", exc.code)
            if strict:
                raise
        return None

    pool = ThreadPoolExecutor(AT_ONCE, thread_name_prefix="import-ai")
    try:
        running = [pool.submit(read, draft, text) for draft, text in jobs]
        end = dt.datetime.now(dt.UTC) + dt.timedelta(seconds=PATIENCE_S)
        out: list[AnyDraft | None] = []
        for future in running:
            try:
                out.append(future.result(timeout=max(0.0, (end - dt.datetime.now(dt.UTC)).total_seconds())))
            except Late:
                if strict:
                    raise ProviderError("ai_unavailable") from None
                out.append(None)
        return out
    finally:
        pool.shutdown(wait=False, cancel_futures=True)


class _Quotes:
    """Whether a line really stands in the document, however it was wrapped or marked up."""

    def __init__(self, text: str):
        self.text = self._plain(text)

    @staticmethod
    def _plain(text: str) -> str:
        return re.sub(r"[\W_]+", "", fold(text))

    def has(self, line: str) -> bool:
        plain = self._plain(line)
        return len(plain) >= 4 and plain in self.text


def _merge_syllabus(old: SyllabusDraft, new: Any, quotes: _Quotes) -> SyllabusDraft:
    draft = old.model_copy(deep=True)
    course = draft.course
    for name in ("title", "code", "instructor", "email", "office_hours", "location"):
        if value := squash(getattr(new, name)):
            # A name that is not in the document would create a course nobody knows.
            if name in ("title", "code") and not quotes.has(value):
                continue
            setattr(course, name, value)
    if new.term_start and new.term_end and new.term_start < new.term_end:
        draft.term.start, draft.term.end = new.term_start, new.term_end
    if new.components and 95 <= sum(c.weight for c in new.components) <= 110:
        draft.components = _validated(old, "components", [{"key": f"c{i}", **c.model_dump()} for i, c in enumerate(new.components)])
    keys = {c.key: c.name for c in draft.components}
    items: list[dict[str, Any]] = []
    for i, x in enumerate(new.items):
        inside = x.due_date is None or _inside(x.due_date, draft.term.start, draft.term.end)
        items.append({
            "key": f"i{i}", "title": x.title, "kind": x.kind, "due_date": x.due_date, "due_time": x.due_time if x.due_date else None,
            "duration_min": x.duration_min if x.duration_min and 5 <= x.duration_min <= 1440 else None, "location": x.location,
            "max_score": x.max_score or None, "component_key": _component(x.component or x.title, keys), "source": x.source[:500],
            "confidence": SURE if quotes.has(x.source) and inside else DOUBTFUL,
        })  # fmt: skip
    # What the rules were sure about does not disappear because the model overlooked it.
    for item in old.items:
        if item.confidence >= 0.8 and item.due_date and not any(x["due_date"] == item.due_date for x in items):
            items.append({**item.model_dump(), "key": f"r{len(items)}", "component_key": _component(item.title, keys), "confidence": DOUBTFUL})
    if items:
        draft.items = _validated(old, "items", items)
    classes = [c for c in new.classes if c.weekdays and c.start < c.end]
    if classes:
        draft.classes = _validated(old, "classes", [{"key": f"l{i}", **c.model_dump()} for i, c in enumerate(classes)])
    if len(new.topics) > len(old.outline):
        draft.outline = _validated(old, "outline", [t.model_dump() for t in new.topics if t.title.strip()])
    if len(new.materials) > len(old.materials):
        draft.materials = _validated(old, "materials", [m.model_dump() for m in new.materials if m.title.strip()])
    return _checked(draft)


def _merge_timetable(old: TimetableDraft, new: Any, quotes: _Quotes) -> TimetableDraft | None:
    entries = [e for e in new.entries if e.start < e.end and (e.weekdays or e.date) and e.title.strip()]
    if len(entries) < len(old.entries):
        return None
    draft = old.model_copy(deep=True)
    if new.term_start and new.term_end and new.term_start < new.term_end:
        draft.term.start, draft.term.end = new.term_start, new.term_end
    draft.entries = _validated(
        old, "entries",
        [{**e.model_dump(), "key": f"e{i}", "create_course": e.kind == "class", "source": e.source if quotes.has(e.source) else ""} for i, e in enumerate(entries)],
    )  # fmt: skip
    return _checked(draft)


def _merge_outline(old: OutlineDraft, new: Any, quotes: _Quotes) -> OutlineDraft | None:
    if sum(len(s.steps) for s in new.stages) < sum(len(s.steps) for s in old.stages):
        return None
    draft = old.model_copy(deep=True)
    if new.title.strip() and quotes.has(new.title):
        draft.title = new.title
    draft.summary = draft.summary or new.summary[:5000]
    draft.target_date = draft.target_date or new.target_date
    draft.stages = _validated(old, "stages", [
        {
            "key": f"s{i}", "title": s.title or f"{i + 1}", "due_date": s.due_date,
            "steps": [
                {
                    "key": f"s{i}t{j}", "title": x.title, "notes": x.notes, "done": x.done, "due_date": x.due_date,
                    "estimate_min": x.estimate_min if x.estimate_min and x.estimate_min >= 5 else None,
                    "resources": [{"title": m.title or m.url, "url": m.url, "kind": m.kind} for m in x.links if m.title.strip() or m.url.strip()],
                }
                for j, x in enumerate(s.steps) if x.title.strip()
            ],
        }
        for i, s in enumerate(new.stages)
    ])  # fmt: skip
    _keep_order(old, draft)
    return _checked(draft)


def _keep_order(old: OutlineDraft, draft: OutlineDraft) -> None:
    """The model is not asked what comes after what, so the order the rules have found is carried over by name.

    Every stage can have its own "Practice". Such a step is recognised within its stage, or else not at all.
    """
    def by_name(d: OutlineDraft) -> dict[str, str]:
        steps = [(fold(stage.title), fold(s.title), s.key) for stage in d.stages for s in stage.steps]
        once = Counter(title for _, title, _ in steps)
        exact = Counter((stage, title) for stage, title, _ in steps)
        return {
            **{f"{stage} / {title}": key for stage, title, key in steps if exact[stage, title] == 1},
            **{title: key for _, title, key in steps if once[title] == 1},
        }

    new = by_name(draft)
    same: dict[str, str] = {}  # old key → new key
    for name, key in by_name(old).items():
        if name in new:
            same.setdefault(key, new[name])
    after = {same[s.key]: [same[d] for d in s.depends_on if d in same] for stage in old.stages for s in stage.steps if s.key in same}
    for step in (s for stage in draft.stages for s in stage.steps):
        step.depends_on = [key for key in dict.fromkeys(after.get(step.key, [])) if key != step.key]
    break_cycles(draft.stages)


_MERGE: dict[type, Callable[[Any, Any, _Quotes], AnyDraft | None]] = {
    SyllabusDraft: _merge_syllabus, TimetableDraft: _merge_timetable, OutlineDraft: _merge_outline,
}  # fmt: skip


def _inside(day: dt.date, start: dt.date | None, end: dt.date | None) -> bool:
    slack = dt.timedelta(days=30)
    return (start is None or day >= start - slack) and (end is None or day <= end + slack)


def _component(name: str, components: dict[str, str]) -> str | None:
    """The grading component an item belongs to, by the name the document uses."""
    if not name.strip():
        return None
    score, key = max(((title_score(name, title), key) for key, title in components.items()), default=(0.0, None))
    return key if score >= 0.6 else None


def _validated(draft: AnyDraft, name: str, rows: list[dict[str, Any]]) -> Any:
    """Rows of one list of a draft, checked with the limits of the draft itself."""
    return getattr(type(draft).model_validate({**draft.model_dump(), name: rows}), name)


def _checked(draft: Any) -> Any:
    """Validate the whole and say again what is still missing."""
    gone = {"no_dates": lambda: any(i.due_date for i in draft.items), "ambiguous_dates": lambda: True, "week_dates": lambda: True}
    gone |= {"no_entries": lambda: bool(draft.entries), "no_steps": lambda: any(s.steps for s in draft.stages)}
    gone |= {"no_course_title": lambda: bool(draft.course.title), "no_term_dates": lambda: bool(draft.term.start and draft.term.end)}
    draft.warnings = [w for w in draft.warnings if not (w.code in gone and gone[w.code]())]
    return type(draft).model_validate(draft.model_dump())

