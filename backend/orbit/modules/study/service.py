from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Iterable, Sequence
from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from orbit.core import clock
from orbit.core.colors import pick_color
from orbit.core.db import live
from orbit.modules.accounts.models import User
from orbit.modules.accounts.service import prefs as user_prefs
from orbit.modules.work.models import Project, Task
from orbit.modules.work.service import OPEN, deadline
from orbit.nlp.match import nickname

from .models import Course, GradeComponent, Term
from .schemas import ComponentOut, CourseOut, GradeSummary


def _percent(task: Task) -> float | None:
    if task.score is None:
        return None
    return 100 * task.score / (task.max_score or 100)


def component_view(c: GradeComponent, tasks: list[Task]) -> tuple[ComponentOut, float, float]:
    """Returns the component with its current result, points earned and points lost (of its weight)."""
    out = ComponentOut.model_validate(c)
    if c.score_percent is not None:
        out.percent = c.score_percent
        out.graded = out.total = max(1, len(tasks))
        return out, c.weight * c.score_percent / 100, c.weight * max(0.0, 1 - c.score_percent / 100)
    counted = [t for t in tasks if t.status != "dropped"]
    scores = sorted(p for t in counted if (p := _percent(t)) is not None)
    out.graded, out.total = len(scores), len(counted)
    if not scores:
        return out, 0.0, 0.0
    drop = min(c.drop_lowest, len(scores) - 1)
    kept = scores[drop:]
    slots = max(len(kept), len(counted) - c.drop_lowest, 1)
    share = c.weight / slots
    out.percent = sum(kept) / len(kept)
    earned = sum(share * p / 100 for p in kept)
    lost = sum(share * max(0.0, 1 - p / 100) for p in kept)
    return out, earned, lost


def grade_summary(course: Course, tasks: list[Task]) -> tuple[list[ComponentOut], GradeSummary]:
    by_component: dict[uuid.UUID | None, list[Task]] = defaultdict(list)
    for t in tasks:
        by_component[t.component_id].append(t)
    views, earned, lost, total = [], 0.0, 0.0, 0.0
    for c in course.components:
        view, plus, minus = component_view(c, by_component.get(c.id, []))
        views.append(view)
        earned += plus
        lost += minus
        total += c.weight
    graded = earned + lost
    remaining = max(0.0, total - graded)
    needed = None
    if course.target_percent is not None and remaining > 0.01:
        # Targets are given on a 0–100 scale even if the listed weights do not add up to 100.
        scale = (total or 100) / 100
        needed = round(100 * (course.target_percent * scale - earned) / remaining, 1)
    return views, GradeSummary(
        current=round(100 * earned / graded, 1) if graded > 0.01 else None,
        secured=round(earned, 1),
        ceiling=round(total - lost, 1),
        graded_weight=round(graded, 1),
        total_weight=round(total, 1),
        target=course.target_percent,
        needed=needed,
    )


def courses_out(db: Session, user: User, courses: Sequence[Course]) -> list[CourseOut]:
    if not courses:
        return []
    tasks: dict[uuid.UUID, list[Task]] = defaultdict(list)
    rows = db.scalars(
        live(Task, user.id)
        .where(Task.course_id.in_([c.id for c in courses]), Task.parent_id.is_(None))
        .order_by(Task.due_date.nulls_last(), Task.position)
    )
    for t in rows:
        tasks[t.course_id].append(t)
    now, tz = clock.now(), user_prefs(user).timezone
    out = []
    for c in courses:
        mine = tasks.get(c.id, [])
        components, grade = grade_summary(c, mine)
        due = [(t, deadline(t, tz)) for t in mine if t.status in OPEN and t.due_date]
        # A quiz is over when its time is, not at midnight.
        upcoming = next((t for t, at in due if at and at + timedelta(minutes=t.duration_min or 0) > now), None)
        counted = [t for t in mine if t.status != "dropped"]
        out.append(
            CourseOut.model_validate(
                {
                    **{k.key: getattr(c, k.key) for k in Course.__table__.columns},
                    "components": components,
                    "short_hint": "" if c.short_name else nickname(c.title),
                    "grade": grade,
                    "tasks_total": len(counted),
                    "tasks_done": sum(t.status == "done" for t in counted),
                    "passed": sum(at is not None and at + timedelta(minutes=t.duration_min or 0) <= now for t, at in due),
                    "next_due": upcoming.due_date if upcoming else None,
                    "next_due_title": upcoming.title if upcoming else None,
                }
            )
        )
    return out


def current_term(db: Session, user: User) -> Term | None:
    """The running term, else the next one, else the most recent one."""
    today = clock.today(user_prefs(user).timezone)
    terms = db.scalars(select(Term).where(Term.user_id == user.id).order_by(Term.start_date)).all()
    for t in terms:
        if t.start_date <= today <= t.end_date:
            return t
    ahead = [t for t in terms if t.start_date > today]
    return ahead[0] if ahead else (terms[-1] if terms else None)


def new_course_color(db: Session, user: User) -> str:
    used = list(db.scalars(live(Course, user.id).where(Course.archived.is_(False)).with_only_columns(Course.color)))
    used += list(db.scalars(live(Project, user.id).with_only_columns(Project.color)))
    return pick_color(used)


def with_short_names(rows: Iterable[Any]) -> list[tuple[uuid.UUID, str, str]]:
    """Courses for the text parsers. One with a short name is listed under both names."""
    out = []
    for c in rows:
        out.append((c.id, c.title, c.code))
        if c.short_name:
            out.append((c.id, c.short_name, ""))
    return out
