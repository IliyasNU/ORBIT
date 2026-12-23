from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Sequence
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from orbit.core import clock
from orbit.core.db import live
from orbit.modules.accounts.models import User
from orbit.modules.accounts.service import prefs as user_prefs
from orbit.modules.study.models import Course
from orbit.modules.study.service import courses_out
from orbit.modules.work.models import Project, Task
from orbit.modules.work.service import projects_out

from .models import Goal, Habit, HabitLog
from .schemas import GoalLink, GoalOut, HabitOut, HabitWeek

WEEKS = 8


def habits_out(db: Session, user: User, habits: Sequence[Habit]) -> list[HabitOut]:
    if not habits:
        return []
    prefs = user_prefs(user)
    today = clock.today(prefs.timezone)
    this_week = clock.week_start(today, prefs.week_start)
    first = this_week - timedelta(weeks=WEEKS - 1)
    logs: dict[uuid.UUID, dict] = defaultdict(dict)
    for log in db.scalars(select(HabitLog).where(HabitLog.habit_id.in_([h.id for h in habits]), HabitLog.day >= first)):
        logs[log.habit_id][log.day] = log.status
    out = []
    for h in habits:
        row = HabitOut.model_validate(h)
        mine = logs.get(h.id, {})
        target = len(h.weekdays) or h.per_week
        born = clock.week_start(h.created_at.astimezone(clock.zone(prefs.timezone)).date(), prefs.week_start)
        for i in range(WEEKS):
            week = first + timedelta(weeks=i)
            done = sum(1 for d, s in mine.items() if s == "done" and week <= d < week + timedelta(days=7))
            if week >= born or done:
                row.weeks.append(HabitWeek(week=week, done=done, target=target))
        row.days = dict(sorted(mine.items()))
        out.append(row)
    return out


def goals_out(db: Session, user: User, goals: Sequence[Goal]) -> list[GoalOut]:
    if not goals:
        return []
    ids = [g.id for g in goals]
    links: dict[uuid.UUID, list[GoalLink]] = defaultdict(list)

    projects = db.scalars(live(Project, user.id).where(Project.goal_id.in_(ids)).order_by(Project.position)).all()
    for p, row in zip(projects_out(db, user, projects), projects, strict=True):
        share = (p.minutes_done / p.minutes_total) if p.minutes_total else (1.0 if p.status == "done" else None)
        links[row.goal_id].append(  # type: ignore[index]
            GoalLink(type=p.kind, id=p.id, title=p.title, color=p.color, progress=share,
                     detail_done=p.tasks_done, detail_total=p.tasks_total)
        )  # fmt: skip
    courses = db.scalars(live(Course, user.id).where(Course.goal_id.in_(ids)).order_by(Course.position)).all()
    for c, row in zip(courses_out(db, user, courses), courses, strict=True):
        links[row.goal_id].append(  # type: ignore[index]
            GoalLink(type="course", id=c.id, title=c.title, color=c.color,
                     progress=c.tasks_done / c.tasks_total if c.tasks_total else None,
                     detail_done=c.tasks_done, detail_total=c.tasks_total)
        )  # fmt: skip
    habits = db.scalars(live(Habit, user.id).where(Habit.goal_id.in_(ids)).order_by(Habit.position)).all()
    for h, row in zip(habits_out(db, user, habits), habits, strict=True):
        recent = h.weeks[-4:]
        done, target = sum(min(w.done, w.target) for w in recent), sum(w.target for w in recent)
        links[row.goal_id].append(  # type: ignore[index]
            GoalLink(type="habit", id=h.id, title=h.title, color=h.color, progress=done / target if target else None,
                     detail_done=done, detail_total=target)
        )  # fmt: skip
    tasks = db.scalars(
        live(Task, user.id).where(Task.goal_id.in_(ids), Task.status != "dropped").order_by(Task.position)
    )
    for t in tasks:
        done = t.status == "done"
        links[t.goal_id].append(  # type: ignore[index]
            GoalLink(type="task", id=t.id, title=t.title, progress=1.0 if done else 0.0, detail_done=int(done), detail_total=1)
        )

    out = []
    for g in goals:
        row = GoalOut.model_validate({c.key: getattr(g, c.key) for c in Goal.__table__.columns})
        row.links = links.get(g.id, [])
        if g.metric == "number":
            span = (g.target_value or 0) - g.start_value
            row.progress = max(0.0, min(1.0, (g.current_value - g.start_value) / span)) if span else None
        else:
            # Habits support a goal but never "complete" it, so they do not count towards its progress.
            measured = [x.progress for x in row.links if x.progress is not None and x.type != "habit"]
            row.progress = sum(measured) / len(measured) if measured else None
        out.append(row)
    return out
