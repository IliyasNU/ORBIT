"""Turns approved drafts into rows and records everything needed to take them back."""

from __future__ import annotations

import re
import uuid
from collections import defaultdict
from collections.abc import Iterable, Sequence
from datetime import date, datetime, time, timedelta
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from orbit.core import clock
from orbit.core.db import Base, live
from orbit.core.rrules import with_until
from orbit.modules.accounts.models import User
from orbit.modules.accounts.service import prefs as user_prefs
from orbit.modules.areas.models import Area
from orbit.modules.calendar.models import Event
from orbit.modules.calendar.service import save_rule
from orbit.modules.pages.models import Page
from orbit.modules.planner.models import TimeEntry
from orbit.modules.study.models import Course, GradeComponent, Material, Term
from orbit.modules.study.service import current_term, new_course_color
from orbit.modules.work.models import Milestone, Project, Task, TaskDependency
from orbit.modules.work.service import default_columns, next_position
from orbit.nlp.dates import week_monday
from orbit.nlp.lexicon import find_work
from orbit.nlp.match import find_course, skeleton, title_score
from orbit.nlp.text import fold

from .facts import season_of
from .models import Import
from .schemas import (
    ClassDraft,
    DraftWarning,
    EntryDraft,
    ItemDraft,
    NotesDraft,
    OutlineDraft,
    SyllabusDraft,
    TermDraft,
    TimetableDraft,
)

BYDAY = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")
TYPE_LABELS = {
    "ru": {"lecture": "лекция", "seminar": "практика", "lab": "лабораторная"},
    "en": {"lecture": "lecture", "seminar": "seminar", "lab": "lab"},
}
_STUDY = re.compile(r"уч[её]б|универ|институт|колледж|школа|вуз|study|studies|universit|college|school|academic", re.IGNORECASE)

# Order of removal: children before the rows they point to.
TABLES: dict[str, type[Base]] = {
    "materials": Material, "tasks": Task, "milestones": Milestone, "events": Event, "pages": Page, "projects": Project,
    "components": GradeComponent, "courses": Course, "terms": Term,
}  # fmt: skip


def _json(value: Any) -> Any:
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, datetime | date | time):
        return value.isoformat()
    return value


class Applier:
    """Creates rows for one import inside the caller's transaction."""

    def __init__(self, db: Session, user: User, row: Import, *, within: set[str] | None = None):
        """`within` limits matching to the given courses and terms: the sample workspace must not mix with real data."""
        self.db, self.user, self.row, self.within = db, user, row, within
        self.prefs = user_prefs(user)
        self.tz = clock.zone(self.prefs.timezone)
        self.today = clock.today(self.prefs.timezone)
        self.created: dict[str, list[str]] = defaultdict(list)
        self.changes: list[dict[str, Any]] = []
        self.warnings: list[DraftWarning] = []
        self.skipped = 0
        self.course_ids: list[str] = []
        self.links: dict[str, str] = {}

    # -- bookkeeping --

    def add(self, table: str, obj: Any) -> Any:
        obj.user_id = self.user.id
        self.db.add(obj)
        self.db.flush()
        self.created[table].append(str(obj.id))
        return obj

    def change(self, table: str, obj: Any, **values: Any) -> None:
        """Update an existing row, remembering old and new values for undo."""
        for name, value in values.items():
            old = getattr(obj, name)
            if old != value:
                setattr(obj, name, value)
                self.changes.append({"table": table, "id": str(obj.id), "field": name, "old": _json(old), "new": _json(value)})
        self.db.flush()

    def fill(self, table: str, obj: Any, **values: Any) -> None:
        """Set only what is still empty."""
        self.change(table, obj, **{k: v for k, v in values.items() if v not in (None, "", []) and not getattr(obj, k)})

    def result(self) -> dict[str, Any]:
        return {
            "created": dict(self.created),
            "changes": self.changes,
            "skipped": self.skipped,
            "course_ids": list(dict.fromkeys(self.course_ids)),
            "warnings": [w.model_dump() for w in self.warnings],
            **self.links,
        }

    # -- terms --

    def term_for(self, draft: TermDraft, dates: Iterable[date] = ()) -> Term | None:
        """The user's term this document belongs to; created when there is none that fits."""
        terms = self.visible(self.db.scalars(select(Term).where(Term.user_id == self.user.id).order_by(Term.start_date)))
        found = sorted(d for d in dates if d)
        season = season_of(draft.name)
        match = None
        if draft.start:
            end = draft.end or draft.start + timedelta(days=100)
            close = [t for t in terms if abs((t.start_date - draft.start).days) <= 28 and abs((t.end_date - end).days) <= 60]
            match = min(close, key=lambda t: abs((t.start_date - draft.start).days), default=None)
        if match is None and season:
            match = next((t for t in terms if season_of(t.name) == season), None)
        if match is None and draft.name:
            match = next((t for t in terms if fold(t.name) == fold(draft.name)), None)
        if match is None and draft.start is None and not season and self.within is None:
            term = current_term(self.db, self.user)
            if term and (not found or term.start_date - timedelta(days=14) <= found[len(found) // 2] <= term.end_date + timedelta(days=30)):
                match = term
        if match is None:
            match = self._new_term(draft, season, found)
        elif draft.end and match.end_date < draft.end <= match.end_date + timedelta(days=21) and draft.start:
            self.change("terms", match, end_date=draft.end)
        if match is not None:
            self._add_breaks(match, draft)
            self.links["term_id"] = str(match.id)
        return match

    def _new_term(self, draft: TermDraft, season: tuple[str, int] | None, found: Sequence[date]) -> Term | None:
        start, end = draft.start, draft.end
        if start is None or end is None:
            if not (start or season or found):
                return None
            usual = _usual_range(*season) if season else None
            if start is None:
                early = week_monday(found[0], 1) - timedelta(weeks=2) if found else None
                start = max(early, usual[0] - timedelta(days=14)) if early and usual else early or (usual[0] if usual else self.today)
                start = min(start, usual[0]) if usual else start
                start -= timedelta(days=start.weekday())
            if end is None:
                late = [d for d in found if d <= start + timedelta(days=170)]
                end = max([start + timedelta(weeks=14, days=4), *late[-1:]])
                end = min(end, usual[1] + timedelta(days=21)) if usual and usual[1] > start else end
            self.warnings.append(DraftWarning(code="term_guessed", params={"start": start.isoformat(), "end": end.isoformat()}))
        name = draft.name or f"{start:%d.%m.%Y} – {end:%d.%m.%Y}"
        return self.add("terms", Term(name=name[:120], start_date=start, end_date=max(start, end), breaks=[]))

    def _add_breaks(self, term: Term, draft: TermDraft) -> None:
        known = [(date.fromisoformat(b["start"]), date.fromisoformat(b["end"])) for b in term.breaks or []]
        fresh = [
            {"name": b.name, "start": b.start.isoformat(), "end": b.end.isoformat()}
            for b in draft.breaks
            if term.start_date <= b.end and b.start <= term.end_date and not any(s <= b.start and b.end <= e for s, e in known)
        ]
        if fresh:
            self.change("terms", term, breaks=sorted([*(term.breaks or []), *fresh], key=lambda b: b["start"]))

    # -- courses --

    def courses(self) -> list[Course]:
        return self.visible(self.db.scalars(live(Course, self.user.id).where(Course.archived.is_(False))))

    def visible(self, rows: Iterable[Any]) -> list[Any]:
        return [r for r in rows if self.within is None or str(r.id) in self.within]

    def match_course(self, title: str, code: str, chosen: uuid.UUID | None) -> Course | None:
        """The course the user picked in the draft, else the same course under any of its spellings."""
        courses = self.courses()
        if chosen and (picked := next((c for c in courses if c.id == chosen), None)):
            return picked
        key = find_course(title, code, [(c.id, c.title, c.code) for c in courses])
        return next((c for c in courses if c.id == key), None)

    def new_course(self, term: Term | None, **values: Any) -> Course:
        values["color"] = values.get("color") or new_course_color(self.db, self.user)
        course = self.add(
            "courses",
            Course(term_id=term.id if term else None, area_id=self.study_area(), position=next_position(self.db, self.user, Course), **values),
        )
        self.course_ids.append(str(course.id))
        return course

    def study_area(self) -> uuid.UUID | None:
        areas = self.db.scalars(select(Area).where(Area.user_id == self.user.id).order_by(Area.position)).all()
        named = [a for a in areas if a.icon in ("graduation", "graduation-cap")] or [a for a in areas if _STUDY.search(a.name)]
        return named[0].id if named else None

    # -- syllabus --

    def syllabus(self, draft: SyllabusDraft) -> None:
        info = draft.course
        items = [i for i in draft.items if i.include]
        term = self.term_for(draft.term, [i.due_date for i in items if i.due_date] + [o.date for o in draft.outline if o.date])
        course = self.match_course(info.title, info.code, draft.match_course_id)
        outline = [
            {"week": o.week, "title": o.title, "date": o.date.isoformat() if o.date else None, "done": False} for o in draft.outline
        ]
        details = info.model_dump(include={"code", "instructor", "email", "office_hours", "location", "credits", "description"})
        if course is None:
            title = info.title or info.code or self.row.name or "—"
            course = self.new_course(term, title=title[:200], color=info.color, outline=outline, **details)
        else:
            self.course_ids.append(str(course.id))
            self._adopt_title(course, info.title)
            self.fill("courses", course, **details, term_id=term.id if term else None, area_id=self.study_area())
            if outline and outline != course.outline:
                done = {fold(o.get("title", "")) for o in course.outline or [] if o.get("done")}
                self.change("courses", course, outline=[{**o, "done": fold(o["title"]) in done} for o in outline])
        components = self._components(course, draft)
        self._items(course, items, components)
        for c in draft.classes:
            if c.include:
                self._class_event(course, term, c)
        self._materials(course, draft)

    def _adopt_title(self, course: Course, title: str) -> None:
        """A timetable knows only "Мат. анализ II"; the syllabus gives the full name. Names typed by the user stay."""
        if not title or title == course.title or len(title) <= len(course.title) or not self._named_by_import(course):
            return
        old = course.title
        self.change("courses", course, title=title[:200])
        for event in self.db.scalars(live(Event, self.user.id).where(Event.course_id == course.id)):
            if event.title.startswith(old):
                self.change("events", event, title=(title + event.title[len(old) :])[:300])

    def _named_by_import(self, course: Course) -> bool:
        rows = self.db.scalars(select(Import).where(Import.user_id == self.user.id, Import.status == "applied", Import.kind == "timetable"))
        for row in [*rows, self.row]:
            if str(course.id) in (row.result or {}).get("created", {}).get("courses", []):
                return any(e.get("title") == course.title for e in row.draft.get("entries", []))
        return False

    def _components(self, course: Course, draft: SyllabusDraft) -> dict[str, uuid.UUID]:
        current = list(self.db.scalars(select(GradeComponent).where(GradeComponent.course_id == course.id)))
        position = max((c.position for c in current), default=-1.0)
        out: dict[str, uuid.UUID] = {}
        for c in draft.components:
            twin = next((x for x in current if fold(x.name) == fold(c.name)), None)
            if twin is None:
                position += 1
                twin = self.add(
                    "components",
                    GradeComponent(course_id=course.id, name=c.name, weight=c.weight, drop_lowest=c.drop_lowest, position=position),
                )
            else:
                self.change("components", twin, weight=c.weight, drop_lowest=c.drop_lowest)
            out[c.key] = twin.id
        self.db.expire(course, ["components"])
        return out

    def _items(self, course: Course, items: Sequence[ItemDraft], components: dict[str, uuid.UUID]) -> None:
        known = list(self.db.scalars(live(Task, self.user.id).where(Task.course_id == course.id)))
        position = next_position(self.db, self.user, Task)
        for item in items:
            component = components.get(item.component_key or "")
            twin = next((t for t in known if _same_task(t, item)), None)
            if twin is not None:
                # A newer version of the same syllabus moves deadlines instead of doubling them.
                known.remove(twin)
                self.skipped += 1
                if item.due_date and twin.status in ("todo", "doing"):
                    self.change("tasks", twin, due_date=item.due_date, due_time=item.due_time or twin.due_time)
                self.fill("tasks", twin, duration_min=item.duration_min, location=item.location, component_id=component, max_score=item.max_score)
                continue
            self.add(
                "tasks",
                Task(
                    title=item.title, kind=item.kind, course_id=course.id, component_id=component, due_date=item.due_date,
                    due_time=item.due_time, duration_min=item.duration_min, location=item.location, estimate_min=item.estimate_min,
                    max_score=item.max_score, tags=[], position=position, import_id=self.row.id,
                ),
            )  # fmt: skip
            position += 1

    def _materials(self, course: Course, draft: SyllabusDraft) -> None:
        known = list(self.db.scalars(select(Material).where(Material.course_id == course.id)))
        seen = {fold(m.title) for m in known} | {m.url for m in known if m.url}
        for i, m in enumerate(draft.materials, start=len(known)):
            if fold(m.title) in seen or (m.url and m.url in seen):
                self.skipped += 1
                continue
            self.add("materials", Material(course_id=course.id, title=m.title, url=m.url, kind=m.kind, required=m.required, position=float(i)))

    # -- classes --

    def _class_event(self, course: Course, term: Term | None, c: ClassDraft) -> None:
        self._series(
            course, term, title=course.title, label=TYPE_LABELS[self.prefs.locale].get(c.kind, ""), weekdays=c.weekdays, start=c.start, end=c.end,
            location=c.location, kind="class",
        )  # fmt: skip

    def _series(
        self, course: Course | None, term: Term | None, *, title: str, label: str, weekdays: Sequence[int], start: time, end: time, location: str,
        kind: str, every: int = 1, parity: str | None = None, uid: str | None = None, notes: str = "",
    ) -> None:  # fmt: skip
        """A weekly event for the days that are not on the calendar yet."""
        fresh = []
        for day in sorted(set(weekdays)):
            twin = self._twin(course, title, day, start, end, every, parity)
            if twin is None:
                fresh.append(day)
                continue
            self.skipped += 1
            self.fill("events", twin, location=location, notes=notes)
            if label and twin.title == title:
                self.change("events", twin, title=f"{title} · {label}"[:300])
        if not fresh:
            return
        first_day = term.start_date if term else self.today
        last_day = term.end_date if term else first_day + timedelta(weeks=15)
        monday = week_monday(first_day, 1)
        if every == 2 and parity == "even":
            monday += timedelta(weeks=1)
        candidates = [monday + timedelta(weeks=w * every, days=d - 1) for w in range(3) for d in fresh]
        begin = min(d for d in candidates if d >= first_day)
        starts = clock.at(begin, start, self.tz)
        rule = "FREQ=WEEKLY" + (";INTERVAL=2" if every == 2 else "") + ";BYDAY=" + ",".join(BYDAY[d - 1] for d in fresh)
        event = Event(
            title=(f"{title} · {label}" if label else title)[:300], kind=kind, start_at=starts,
            end_at=clock.at(begin + timedelta(days=end <= start), end, self.tz), timezone=self.prefs.timezone, location=location[:300], notes=notes,
            rrule=with_until(rule, clock.at(max(last_day, begin), time(23, 59, 59), self.tz)), course_id=course.id if course else None,
            external_uid=uid, import_id=self.row.id,
        )  # fmt: skip
        save_rule(event)
        self.add("events", event)

    def _twin(self, course: Course | None, title: str, day: int, start: time, end: time, every: int, parity: str | None) -> Event | None:
        """An event on the same weekday at an overlapping time: the same class described by another document."""
        stmt = live(Event, self.user.id).where(Event.rrule.is_not(None))
        stmt = stmt.where(Event.course_id == course.id) if course else stmt.where(Event.course_id.is_(None))
        for e in self.db.scalars(stmt):
            first, last = e.start_at.astimezone(clock.zone(e.timezone)), e.end_at.astimezone(clock.zone(e.timezone))
            by = next((p[6:].split(",") for p in (e.rrule or "").split(";") if p.startswith("BYDAY=")), [BYDAY[first.weekday()]])
            if BYDAY[day - 1] not in {d[-2:] for d in by} or not (first.time() < end and start < last.time()):
                continue
            if course is None and title_score(e.title, title) < 0.78 and fold(e.title) != fold(title):
                continue
            both = every == 2 and "INTERVAL=2" in (e.rrule or "")
            if both and parity and self._parity(e, first.date()) not in (None, parity):
                continue  # odd and even weeks are two different classes
            return e
        return None

    def _parity(self, event: Event, first: date) -> str | None:
        term = self.db.scalar(select(Term).join(Course, Course.term_id == Term.id).where(Course.id == event.course_id)) if event.course_id else None
        if term is None:
            return None
        return "even" if ((first - week_monday(term.start_date, 1)).days // 7) % 2 else "odd"

    # -- timetable --

    def timetable(self, draft: TimetableDraft) -> None:
        entries = [e for e in draft.entries if e.include]
        term = self.term_for(draft.term, [e.date for e in entries if e.date]) if any(e.weekdays for e in entries) or draft.term.start else None
        for entry in entries:
            course = self._entry_course(entry, term)
            if entry.uid and self._imported(entry.uid):
                self.skipped += 1
                continue
            label = TYPE_LABELS[self.prefs.locale].get(entry.class_type, "") if course else ""
            title = course.title if course else entry.title
            notes = "" if course and _same_person(entry.teacher, course.instructor) else entry.teacher
            if entry.date and not entry.weekdays:
                self._single(entry, course, title, label, notes)
                continue
            self._series(
                course, term, title=title, label=label, weekdays=entry.weekdays, start=entry.start, end=entry.end, location=entry.location,
                kind=entry.kind, every=entry.every_weeks, parity=entry.first_week, uid=entry.uid, notes=notes,
            )  # fmt: skip

    def _entry_course(self, entry: EntryDraft, term: Term | None) -> Course | None:
        if entry.kind != "class" or not (entry.create_course or entry.match_course_id):
            return None
        course = self.match_course(entry.title, entry.code, entry.match_course_id)
        if course is None:
            return self.new_course(
                term, title=entry.title[:200], code=entry.code, instructor=entry.teacher if entry.class_type in ("lecture", "") else "", outline=[]
            )
        self.course_ids.append(str(course.id))
        teacher = entry.teacher if entry.class_type == "lecture" else ""
        self.fill("courses", course, code=entry.code, instructor=teacher, term_id=term.id if term else None)
        return course

    def _imported(self, uid: str) -> bool:
        return self.db.scalar(live(Event, self.user.id).where(Event.external_uid == uid).with_only_columns(func.count())) > 0

    def _single(self, entry: EntryDraft, course: Course | None, title: str, label: str, notes: str) -> None:
        assert entry.date is not None
        starts = clock.at(entry.date, entry.start, self.tz)
        if self.db.scalar(live(Event, self.user.id).where(Event.start_at == starts, Event.title.startswith(title, autoescape=True)).limit(1)):
            self.skipped += 1
            return
        self.add(
            "events",
            Event(
                title=(f"{title} · {label}" if label else title)[:300], kind=entry.kind, start_at=starts,
                end_at=clock.at(entry.date + timedelta(days=entry.end <= entry.start), entry.end, self.tz), timezone=self.prefs.timezone,
                location=entry.location, notes=notes, course_id=course.id if course else None, external_uid=entry.uid, import_id=self.row.id,
            ),
        )  # fmt: skip

    # -- roadmap and project --

    def outline(self, draft: OutlineDraft) -> None:
        roadmap = draft.kind == "roadmap"
        columns = default_columns(self.prefs.locale)
        project = self.add(
            "projects",
            Project(
                kind=draft.kind, title=(draft.title or self.row.name or "—")[:200], summary=draft.summary, due_date=draft.target_date,
                weekly_min=draft.weekly_min or None, color=draft.color or new_course_color(self.db, self.user), columns=columns,
                view="map" if roadmap else "board", position=next_position(self.db, self.user, Project),
            ),
        )  # fmt: skip
        self.links["project_id"] = str(project.id)
        ids: dict[str, uuid.UUID] = {}
        position = 0.0
        for i, stage in enumerate(draft.stages):
            steps = [s for s in stage.steps if s.include]
            if stage.steps and not steps:
                continue
            milestone = self.add(
                "milestones", Milestone(project_id=project.id, title=stage.title, summary=stage.summary, due_date=stage.due_date, position=float(i))
            )
            for step in steps:
                position += 1
                task = self.add(
                    "tasks",
                    Task(
                        title=step.title, notes=step.notes, kind="step" if roadmap else "task", status="done" if step.done else "todo",
                        project_id=project.id, milestone_id=milestone.id, estimate_min=step.estimate_min, due_date=step.due_date, tags=[],
                        column_id=next(c["id"] for c in columns if c["status"] == ("done" if step.done else "todo")), position=position,
                        import_id=self.row.id,
                    ),
                )  # fmt: skip
                ids[step.key] = task.id
                for n, r in enumerate(step.resources):
                    self.add("materials", Material(project_id=project.id, task_id=task.id, title=r.title, url=r.url, kind=r.kind, position=float(n)))
        for stage in draft.stages:
            for step in stage.steps:
                for key in dict.fromkeys(step.depends_on):
                    if step.key in ids and key in ids and key != step.key:
                        self.db.add(TaskDependency(task_id=ids[step.key], depends_on_id=ids[key]))
        self.db.flush()

    # -- notes --

    def notes(self, draft: NotesDraft) -> None:
        from orbit.modules.pages.blocks import markdown_to_blocks
        from orbit.modules.pages.service import create_page

        course = next((c for c in self.courses() if c.id == draft.match_course_id), None)
        page = create_page(
            self.db, self.user.id, title=draft.title or self.row.name, content=markdown_to_blocks(draft.markdown), course_id=course.id if course else None,
            import_id=self.row.id, locale=self.prefs.locale,
        )  # fmt: skip
        self.created["pages"].append(str(page.id))
        self.links["page_id"] = str(page.id)


def _usual_range(season: str, year: int) -> tuple[date, date]:
    """Typical teaching period, used only when a document names a semester without any dates."""
    first, last = {"spring": ((1, 18), (5, 7)), "fall": ((9, 1), (12, 18)), "summer": ((6, 1), (8, 13)), "winter": ((1, 6), (3, 20))}[season]
    return date(year, *first), date(year, *last)


def _same_person(a: str, b: str) -> bool:
    """`Сапарова А.` and `Dr. Aigerim Saparova`."""
    surnames = [skeleton(w) for w in re.findall(r"[^\W\d_]{3,}", a)]
    return bool(surnames) and max(surnames, key=len) in {skeleton(w) for w in re.findall(r"[^\W\d_]{3,}", b)}


def _same_task(task: Task, item: ItemDraft) -> bool:
    if fold(task.title) == fold(item.title):
        return True
    mine, other = find_work(task.title), find_work(item.title)
    if mine and other and mine[0].family == other[0].family and mine[0].numbers and mine[0].numbers == other[0].numbers:
        return title_score(task.title, item.title) >= 0.6 or fold(task.title) in fold(item.title) or fold(item.title) in fold(task.title)
    return task.kind == item.kind and task.due_date == item.due_date and task.due_date is not None and title_score(task.title, item.title) >= 0.8


# --- undo ------------------------------------------------------------------------------------------


def undo(db: Session, user: User, row: Import, *, everything: bool = False) -> tuple[dict[str, int], dict[str, list[str]]]:
    """Remove exactly what the import created. Rows that something else is built upon stay, and so does work that has been
    done: the button is still there at the end of a semester, when these tasks carry results. `everything` takes those too.

    Returns how many rows were kept, and which of them only other imports still need: they go together with the last
    of those imports, so undoing everything leaves nothing behind.
    """
    result = row.result or {}
    created = {table: {uuid.UUID(i) for i in ids} for table, ids in (result.get("created") or {}).items()}
    _revert_changes(db, user, result.get("changes") or [])
    kept: dict[str, int] = defaultdict(int)
    shared: dict[str, list[str]] = defaultdict(list)
    tasks = created.get("tasks", set())
    if tasks and not everything:
        spent = select(TimeEntry.task_id).where(TimeEntry.task_id.in_(tasks))
        touched = or_(Task.completed_at.is_not(None), Task.score.is_not(None), Task.id.in_(spent))
        done = set(db.scalars(select(Task.id).where(Task.id.in_(tasks), Task.user_id == user.id, touched)))
        tasks -= done  # they stay, so the course and the stage they belong to do as well
        if done:
            kept["tasks"] = len(done)
    if tasks:
        # Own subtasks and own materials belong to the user, not to the import.
        for sub in db.scalars(select(Task).where(Task.parent_id.in_(tasks), Task.id.not_in(tasks))):
            sub.parent_id = None
        for material in db.scalars(select(Material).where(Material.task_id.in_(tasks), Material.id.not_in(created.get("materials", {uuid.uuid4()})))):
            material.task_id = None
        db.flush()
    for table, model in TABLES.items():
        for id_ in list(created.get(table, ())):
            obj = db.get(model, id_)
            if obj is None or obj.user_id != user.id:  # type: ignore[attr-defined]
                continue
            if _in_use(db, table, obj, created):
                kept[table] += 1
                created[table].discard(id_)  # it stays, so the rows it needs must stay as well
                if table in ("courses", "terms") and not _in_use(db, table, obj, _imported(db, user, row)):
                    shared[table].append(str(id_))
                continue
            db.delete(obj)
        db.flush()
    _collect_shared(db, user, row)
    return dict(kept), dict(shared)


def _imported(db: Session, user: User, row: Import) -> dict[str, set[uuid.UUID]]:
    """Ids of everything that applied imports have created."""
    out: dict[str, set[uuid.UUID]] = defaultdict(set)
    for other in db.scalars(select(Import).where(Import.user_id == user.id, Import.status == "applied")):
        for table, ids in ((other.result or {}).get("created") or {}).items():
            out[table] |= {uuid.UUID(i) for i in ids}
    return out


def _collect_shared(db: Session, user: User, row: Import) -> None:
    """Remove rows left behind by earlier undos once no other import needs them."""
    others = db.scalars(select(Import).where(Import.user_id == user.id, Import.status == "undone", Import.id != row.id)).all()
    for table in ("courses", "terms"):
        for other in others:
            left = (other.result or {}).get("shared", {}).get(table, [])
            for id_ in left:
                obj = db.get(TABLES[table], uuid.UUID(id_))
                if obj is not None and obj.user_id == user.id and not _in_use(db, table, obj, {}):  # type: ignore[attr-defined]
                    db.delete(obj)
        db.flush()


def _in_use(db: Session, table: str, obj: Any, created: dict[str, set[uuid.UUID]]) -> bool:
    """Whether something that did not come from this import depends on the row."""

    def others(model: Any, column: Any, own: str) -> bool:
        stmt = select(func.count()).select_from(model).where(column == obj.id)
        if ids := created.get(own):
            stmt = stmt.where(model.id.not_in(ids))
        if hasattr(model, "deleted_at"):
            stmt = stmt.where(model.deleted_at.is_(None))
        return bool(db.scalar(stmt))

    if table == "courses":
        return (
            others(Task, Task.course_id, "tasks") or others(Event, Event.course_id, "events") or others(Material, Material.course_id, "materials")
            or others(Page, Page.course_id, "pages") or others(GradeComponent, GradeComponent.course_id, "components")
        )  # fmt: skip
    if table == "projects":
        return (
            others(Task, Task.project_id, "tasks") or others(Milestone, Milestone.project_id, "milestones") or others(Page, Page.project_id, "pages")
            or others(Material, Material.project_id, "materials") or others(Event, Event.project_id, "events")
        )  # fmt: skip
    if table == "terms":
        return others(Course, Course.term_id, "courses")
    if table == "pages":
        return obj.version > 1 or others(Page, Page.parent_id, "pages")
    if table == "components":
        course = db.get(Course, obj.course_id)
        return others(Task, Task.component_id, "tasks") and course is not None and _in_use(db, "courses", course, created)
    if table == "milestones":
        return others(Task, Task.milestone_id, "tasks")
    return False


def _revert_changes(db: Session, user: User, changes: Sequence[dict[str, Any]]) -> None:
    """Put old values back, unless the user has changed them again since."""
    for change in reversed(changes):
        model = TABLES.get(change["table"])
        obj = db.get(model, uuid.UUID(change["id"])) if model else None
        if obj is None or obj.user_id != user.id:  # type: ignore[attr-defined]
            continue
        name = change["field"]
        if _json(getattr(obj, name)) != change["new"]:
            continue
        setattr(obj, name, _parse(model, name, change["old"]))
    db.flush()


def _parse(model: Any, name: str, value: Any) -> Any:
    if value is None:
        return None
    kind = model.__table__.c[name].type.python_type
    if kind in (date, time, datetime):
        return kind.fromisoformat(value)
    return uuid.UUID(value) if kind is uuid.UUID else value
