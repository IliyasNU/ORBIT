"""A demonstration workspace: the sample documents imported as if the semester had begun three weeks ago.

Everything goes through the normal parse and apply pipeline. Only the dates of the drafts are moved, by whole weeks, so
that weekdays stay true. A marker row remembers what was created, and removing the sample takes away exactly that.
"""

from __future__ import annotations

import re
import uuid
from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from orbit.core import clock
from orbit.core.db import live
from orbit.core.errors import Conflict, OrbitError
from orbit.modules.accounts.models import User
from orbit.modules.accounts.service import prefs as user_prefs
from orbit.modules.areas.models import Area
from orbit.modules.planner.models import PlanBlock, Proposal, TimeEntry
from orbit.modules.rhythm.models import Goal, Habit, HabitLog
from orbit.modules.study.models import Course
from orbit.modules.wishlist.models import WishItem
from orbit.modules.work.models import Project, Task
from orbit.modules.work.service import refresh_spent

from . import service
from .facts import season_name
from .models import Import

MARK = "sample"  # Import.method of the marker row
FOLDERS = (Path(__file__).resolve().parents[4] / "samples", Path("/app/samples"))
TEACHING_STARTS = date(2027, 1, 18)
WEEKS_BEHIND = 3
DOCUMENTS = (
    "syllabus-data-structures.pdf", "syllabus-calculus.docx", "syllabus-physics.pdf", "syllabus-academic-writing.md",
    "syllabus-probability.txt", "timetable.xlsx", "roadmap-backend.md", "project-qadam.md", "notes-linked-lists.md",
)  # fmt: skip
_DATE_FIELDS = frozenset(("due_date", "date", "start", "end", "target_date"))
_ISO_DATE = re.compile(r"\d{4}-\d\d-\d\d")

_TEXT: dict[str, dict[str, Any]] = {
    "ru": {
        "areas": (("Университет", "blue", "graduation"), ("Карьера", "violet", "briefcase"), ("Здоровье", "green", "heart")),
        "goal": ("Стажировка бэкендером этим летом", "Хочу проверить себя на настоящей работе и понять, моё ли это."),
        "habits": (
            ("Читать 20 минут", "teal", "book-open", (), 7, 20, "evening", 0), ("Тренировка", "green", "barbell", (1, 4), 2, 75, "evening", 2),
            ("Английский", "orange", "translate", (1, 3, 5), 3, 30, "morning", None),
        ),
        "wishes": (("Иродов И. Е. Задачи по общей физике", 6500, 3), ("Клавиатура потише для библиотеки", 24000, 1)),
    },
    "en": {
        "areas": (("University", "blue", "graduation"), ("Career", "violet", "briefcase"), ("Health", "green", "heart")),
        "goal": ("A backend internship this summer", "I want to try real work and see whether it is for me."),
        "habits": (
            ("Read for 20 minutes", "teal", "book-open", (), 7, 20, "evening", 0), ("Workout", "green", "barbell", (1, 4), 2, 75, "evening", 2),
            ("English", "orange", "translate", (1, 3, 5), 3, 30, "morning", None),
        ),
        "wishes": (("Irodov I. E. Problems in General Physics", 6500, 3), ("A quieter keyboard for the library", 24000, 1)),
    },
}  # fmt: skip
_SCORES = (92, 85, 78, 100, 88, 74, 95, 81)
_MINUTES = {"reading": 50, "quiz": 75, "exam": 180, "lab": 110, "assignment": 95, "project": 120, "presentation": 90, "step": 80, "task": 60}


class SampleOut(BaseModel):
    created: dict[str, int] = Field(description='Rows by table, e.g. {"tasks": 120}')
    course_ids: list[uuid.UUID]
    project_ids: list[uuid.UUID]


class SampleState(BaseModel):
    active: bool


def folder() -> Path:
    for path in FOLDERS:
        if all((path / name).is_file() for name in DOCUMENTS):
            return path
    raise OrbitError("samples_missing", status=404)


def marker(db: Session, user: User) -> Import | None:
    return db.scalar(select(Import).where(Import.user_id == user.id, Import.method == MARK).with_for_update())


def shift_dates(value: Any, delta: timedelta, name: str = "") -> Any:
    """Move every date field of a draft; times and texts stay as they are."""
    if isinstance(value, dict):
        return {k: shift_dates(v, delta, k) for k, v in value.items()}
    if isinstance(value, list):
        return [shift_dates(v, delta, name) for v in value]
    if name in _DATE_FIELDS and isinstance(value, str) and _ISO_DATE.fullmatch(value):
        return (date.fromisoformat(value) + delta).isoformat()
    return value


# --- creating --------------------------------------------------------------------------------------


def create(db: Session, user: User) -> SampleOut:
    # Two quick clicks must not build two workspaces.
    db.execute(select(User.id).where(User.id == user.id).with_for_update())
    if marker(db, user):
        raise Conflict("sample_exists")
    source = folder()
    had_work = db.scalar(select(func.count()).select_from(live(Task, user.id).subquery())) or 0
    builder = _Builder(db, user)
    builder.areas()
    builder.documents(source)
    builder.history()
    builder.life()
    if not had_work:  # planning would otherwise rearrange the user's own calendar
        builder.plan()
    db.add(Import(user_id=user.id, kind="notes", name=MARK, status="applied", method=MARK, result={"sample": builder.record()}))
    db.flush()
    return SampleOut(created=builder.totals(), course_ids=builder.course_ids, project_ids=builder.project_ids)


class _Builder:
    def __init__(self, db: Session, user: User):
        self.db, self.user = db, user
        self.prefs = user_prefs(user)
        self.tz = clock.zone(self.prefs.timezone)
        self.now = clock.now()
        self.today = clock.today(self.prefs.timezone)
        self.start = clock.week_start(self.today) - timedelta(weeks=WEEKS_BEHIND)
        self.delta = self.start - TEACHING_STARTS
        self.text = _TEXT[self.prefs.locale]
        self.rows: list[Import] = []
        self.extra: dict[str, list[str]] = defaultdict(list)
        self.area_ids: list[uuid.UUID] = []
        self.evenings: dict[date, datetime] = {}

    # -- bookkeeping --

    def add(self, table: str, obj: Any) -> Any:
        obj.user_id = self.user.id
        self.db.add(obj)
        self.db.flush()
        self.extra[table].append(str(obj.id))
        return obj

    def created(self, table: str) -> list[uuid.UUID]:
        return [uuid.UUID(i) for row in self.rows for i in (row.result.get("created") or {}).get(table, [])]

    @property
    def course_ids(self) -> list[uuid.UUID]:
        return self.created("courses")

    @property
    def project_ids(self) -> list[uuid.UUID]:
        return self.created("projects")

    def record(self) -> dict[str, Any]:
        return {"imports": [str(r.id) for r in self.rows], **self.extra}

    def totals(self) -> dict[str, int]:
        out: dict[str, int] = {table: len(ids) for table, ids in self.extra.items()}
        for row in self.rows:
            for table, ids in (row.result.get("created") or {}).items():
                out[table] = out.get(table, 0) + len(ids)
        return out

    # -- steps --

    def areas(self) -> None:
        """Reuse areas with the same name: people set them up before they look at the sample."""
        known = {a.name.casefold(): a for a in self.db.scalars(select(Area).where(Area.user_id == self.user.id))}
        for i, (name, color, icon) in enumerate(self.text["areas"]):
            area = known.get(name.casefold()) or self.add("areas", Area(name=name, color=color, icon=icon, position=float(len(known) + i)))
            self.area_ids.append(area.id)

    def documents(self, source: Path) -> None:
        # The documents are read at the time they were written for, otherwise "до 14 февраля" could mean another year.
        token = clock.set_now(datetime.combine(TEACHING_STARTS, time(3), UTC))
        try:
            rows = [service.parse_file(self.db, self.user, name=n, data=(source / n).read_bytes()) for n in DOCUMENTS]
        finally:
            clock.reset_now(token)
        if any(r.status != "draft" for r in rows):
            raise OrbitError("samples_missing", status=404)
        middle = self.start + timedelta(weeks=7)
        season = "spring" if middle.month <= 5 or middle.month == 12 else "summer" if middle.month <= 7 else "fall"
        term_name = season_name(season, (self.start + timedelta(weeks=14)).year, self.prefs.locale == "ru")
        within: set[str] = set()
        for row in rows:
            draft = shift_dates(row.draft, self.delta)
            if draft.get("term"):
                draft["term"]["name"] = term_name
            draft["match_course_id"] = None
            for entry in draft.get("entries", []):
                entry["create_course"] = entry["create_course"] or entry["match_course_id"] is not None
                entry["match_course_id"] = None
            if row.kind == "notes" and within:
                draft["match_course_id"] = str(self.db.scalar(select(Course.id).where(Course.id.in_([uuid.UUID(i) for i in within]), Course.code == "CSCI 235")))
            row.draft = draft
            service.apply_import(self.db, self.user, row, within=within)
            self.rows.append(row)
            within |= {i for t in ("courses", "terms") for i in (row.result.get("created") or {}).get(t, [])}
        self.db.execute(update(Course).where(Course.id.in_(self.course_ids)).values(area_id=self.area_ids[0]))
        self.db.expire_all()

    def history(self) -> None:
        """Three lived-in weeks: finished work with results, time spent and one thing left undone."""
        tasks = self.db.scalars(
            select(Task).where(Task.id.in_(self.created("tasks")), Task.due_date < self.today, Task.course_id.is_not(None)).order_by(Task.due_date, Task.position)
        ).all()
        forgotten = next((t for t in reversed(tasks) if t.kind == "reading"), None)
        scored = 0
        for task in tasks:
            if task is forgotten or task.due_date is None:
                continue
            deadline = clock.at(task.due_date, task.due_time or time(22), self.tz)
            self._finish(task, deadline)
            if task.component_id:
                percent = _SCORES[scored % len(_SCORES)]
                task.max_score = task.max_score or 100.0
                task.score = round(task.max_score * percent / 100, 1)
                scored += 1
        plans = self.db.scalars(select(Task).where(Task.id.in_(self.created("tasks")), Task.project_id.is_not(None)).order_by(Task.position)).all()
        done = [t for t in plans if t.status == "done"]
        for i, task in enumerate(done):
            day = self.start + timedelta(days=5 + (i * 20) // max(1, len(done)))
            self._finish(task, clock.at(min(day, self.today - timedelta(days=1)), time(17), self.tz))
        for project_id in self.project_ids:
            current = next((t for t in plans if t.project_id == project_id and t.status == "todo"), None)
            if current:
                current.status, current.column_id = "doing", "doing"
        for course in self.db.scalars(select(Course).where(Course.id.in_(self.course_ids))):
            monday = clock.week_start(self.today)
            course.outline = [{**o, "done": bool(o.get("date") and date.fromisoformat(o["date"]) < monday)} for o in course.outline or []]
            course.target_percent = 90.0 if course.code == "CSCI 235" else 85.0 if course.code else None
        self.db.flush()

    def _finish(self, task: Task, before: datetime) -> None:
        """Mark as done with an evening of work on the day before."""
        minutes = task.estimate_min or _MINUTES.get(task.kind, 60)
        end = self._evening((before - timedelta(days=1)).astimezone(self.tz).date(), min(minutes, 150))
        start = end - timedelta(minutes=min(minutes, 150))
        block = self.add("blocks", PlanBlock(task_id=task.id, start_at=start, end_at=end, status="done"))
        self.add(
            "entries",
            TimeEntry(task_id=task.id, block_id=block.id, started_at=start, ended_at=end, minutes=round((end - start).total_seconds() / 60), source="block"),
        )
        task.status, task.completed_at = "done", end
        refresh_spent(self.db, task.id)

    def _evening(self, day: date, minutes: int) -> datetime:
        """End of the next free stretch after classes."""
        day = min(day, self.today - timedelta(days=1))
        while True:
            free = self.evenings.get(day) or clock.at(day, time(19, 45) if day.isoweekday() in (1, 4) else time(17, 30) if day.weekday() < 5 else time(15), self.tz)
            end = free + timedelta(minutes=minutes)
            if end <= clock.at(day, time(23, 30), self.tz):
                self.evenings[day] = end + timedelta(minutes=15)
                return end
            day -= timedelta(days=1)

    def life(self) -> None:
        title, why = self.text["goal"]
        projects = self.db.scalars(select(Project).where(Project.id.in_(self.project_ids))).all()
        target = max((p.due_date for p in projects if p.due_date), default=self.today + timedelta(weeks=24))
        goal = self.add("goals", Goal(title=title, why=why, area_id=self.area_ids[1], target_date=target))
        for project in projects:
            project.goal_id, project.area_id = goal.id, self.area_ids[1]
        for i, (name, color, icon, weekdays, per_week, minutes, window, skipped) in enumerate(self.text["habits"]):
            habit = self.add(
                "habits",
                Habit(
                    title=name, color=color, icon=icon, area_id=self.area_ids[2] if icon == "barbell" else None, weekdays=list(weekdays), per_week=per_week,
                    duration_min=minutes, window=window, position=float(i),
                ),
            )  # fmt: skip
            day = self.start
            while day < self.today:
                planned = not weekdays or day.isoweekday() in weekdays
                # A few honest gaps look more like life than a perfect streak.
                missed = (day - self.start).days % 7 == 6 if skipped == 0 else (day - self.start).days // 7 == skipped and day.isoweekday() == 4
                if planned and not missed:
                    self.db.add(HabitLog(user_id=self.user.id, habit_id=habit.id, day=day, status="done"))
                day += timedelta(days=1)
        for name, price, need in self.text["wishes"]:
            self.add("wishes", WishItem(title=name, price=price, currency=self.prefs.budget.currency, need=need))
        self.db.flush()

    def plan(self) -> None:
        from orbit.modules.planner import service as planner
        from orbit.modules.planner.schemas import ProposeIn

        proposal = planner.propose(self.db, self.user, ProposeIn())
        planner.apply(self.db, self.user, proposal)
        self.extra["proposals"].append(str(proposal.id))


# --- removing --------------------------------------------------------------------------------------


def remove(db: Session, user: User) -> None:
    """Take away what `create` made. Things the user has added to it meanwhile stay, as with any undone import."""
    row = marker(db, user)
    if row is None:
        return
    record: dict[str, list[str]] = (row.result or {}).get("sample") or {}
    ids = {table: [uuid.UUID(i) for i in values] for table, values in record.items()}
    imports = db.scalars(select(Import).where(Import.id.in_(ids.get("imports", [])), Import.user_id == user.id).order_by(Import.created_at.desc())).all()
    tasks = [uuid.UUID(i) for r in imports for i in ((r.result or {}).get("created") or {}).get("tasks", [])]
    db.execute(delete(TimeEntry).where(TimeEntry.user_id == user.id, TimeEntry.task_id.in_(tasks)))
    db.execute(delete(PlanBlock).where(PlanBlock.user_id == user.id, PlanBlock.task_id.in_(tasks)))
    for item in imports:
        if item.status == "applied":
            service.undo_import(db, user, item, everything=True)
    for table, model in (("proposals", Proposal), ("entries", TimeEntry), ("blocks", PlanBlock), ("wishes", WishItem), ("habits", Habit), ("goals", Goal)):
        if ids.get(table):
            db.execute(delete(model).where(model.user_id == user.id, model.id.in_(ids[table])))
    _remove_areas(db, user, ids.get("areas", []))
    files = [i.file_id for i in imports if i.file_id]
    for item in [*imports, row]:
        db.delete(item)
    db.flush()
    for file_id in dict.fromkeys(files):
        service.drop_file(db, user, file_id)
    db.expire_all()


def _remove_areas(db: Session, user: User, ids: list[uuid.UUID]) -> None:
    for area_id in ids:
        used = any(
            db.scalar(select(func.count()).select_from(live(model, user.id).where(model.area_id == area_id).subquery()))
            for model in (Task, Course, Project, Goal, Habit)
        )
        if not used:
            db.execute(delete(Area).where(Area.user_id == user.id, Area.id == area_id))
