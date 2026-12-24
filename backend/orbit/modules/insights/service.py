"""Analytics that answer questions, and recommendations that can be applied with one tap.

Every recommendation states its evidence and comes with a concrete action. Nothing is computed from
fewer observations than would convince a reasonable person.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from statistics import median

from sqlalchemy import select
from sqlalchemy.orm import Session

from orbit.core import clock
from orbit.core.db import live
from orbit.modules.accounts.models import User
from orbit.modules.accounts.service import prefs as user_prefs
from orbit.modules.calendar.service import expand
from orbit.modules.planner import service as planner
from orbit.modules.planner.models import PlanBlock, TimeEntry
from orbit.modules.rhythm.models import Habit
from orbit.modules.rhythm.service import habits_out
from orbit.modules.study.models import Course
from orbit.modules.study.service import courses_out
from orbit.modules.work.models import Project, Task
from orbit.modules.work.service import OPEN, expected_minutes, projects_out

from .schemas import (
    Accuracy,
    CourseHealth,
    DayFocus,
    HabitRhythm,
    InsightsOut,
    Recommendation,
    ReviewOut,
    TimeSlice,
    WeekSummary,
)


def _groups(db: Session, user: User) -> dict[uuid.UUID, tuple[str, str, str]]:
    out = {c.id: ("course", c.title, c.color) for c in db.scalars(select(Course).where(Course.user_id == user.id))}
    out |= {p.id: (p.kind, p.title, p.color) for p in db.scalars(select(Project).where(Project.user_id == user.id))}
    return out


def insights(db: Session, user: User, weeks: int) -> InsightsOut:
    prefs = user_prefs(user)
    tz = clock.zone(prefs.timezone)
    now = clock.now()
    today = now.astimezone(tz).date()
    this_week = clock.week_start(today, prefs.week_start)
    first = this_week - timedelta(weeks=weeks - 1)
    lo, hi = clock.at(first, time.min, tz), clock.at(this_week + timedelta(days=7), time.min, tz)

    entries = db.execute(
        select(TimeEntry, Task)
        .join(Task, Task.id == TimeEntry.task_id)
        .where(TimeEntry.user_id == user.id, TimeEntry.started_at >= lo, TimeEntry.started_at < hi, TimeEntry.minutes > 0)
    ).all()
    groups = _groups(db, user)

    # Where time went
    slices: dict[tuple, int] = defaultdict(int)
    by_day: dict[date, int] = defaultdict(int)
    by_hour = [[0] * 24 for _ in range(7)]
    for e, t in entries:
        key = groups.get(t.course_id) or groups.get(t.project_id) or ("other", "", "slate")
        slices[(str(t.course_id or t.project_id or ""), *key)] += e.minutes
        start = e.started_at.astimezone(tz)
        by_day[start.date()] += e.minutes
        left, cursor = e.minutes, start
        while left > 0:
            chunk = min(left, 60 - cursor.minute)
            by_hour[cursor.weekday()][cursor.hour] += chunk
            left -= chunk
            cursor += timedelta(minutes=chunk)

    # Plan versus reality, week by week
    blocks = db.scalars(
        select(PlanBlock).where(
            PlanBlock.user_id == user.id, PlanBlock.task_id.is_not(None), PlanBlock.start_at >= lo, PlanBlock.start_at < hi
        )
    ).all()
    finished = db.scalars(
        live(Task, user.id).where(Task.status == "done", Task.completed_at >= lo, Task.completed_at < hi, Task.parent_id.is_(None))
    ).all()
    summary: list[WeekSummary] = []
    for i in range(weeks):
        week = first + timedelta(weeks=i)
        end = week + timedelta(days=7)
        past = [b for b in blocks if week <= b.start_at.astimezone(tz).date() < end and (b.end_at <= now or b.status == "done")]
        summary.append(
            WeekSummary(
                week=week,
                planned=sum(planner._block_minutes(b) for b in past),
                kept=sum(planner._block_minutes(b) for b in past if b.status == "done"),
                focus=sum(m for d, m in by_day.items() if week <= d < end),
                finished=sum(1 for t in finished if t.completed_at and week <= t.completed_at.astimezone(tz).date() < end),
            )
        )

    for w in summary:
        w.away = w.planned > 0 and not (w.kept or w.focus or w.finished)

    accuracy = _accuracy(db, user, groups)
    forecast = planner.forecast(db, user, None)
    courses = db.scalars(live(Course, user.id).where(Course.archived.is_(False)).order_by(Course.position)).all()
    health = [
        CourseHealth(
            id=c.id, title=c.title, code=c.code, color=c.color, current=c.grade.current, target=c.grade.target,
            needed=c.grade.needed, ceiling=c.grade.ceiling, graded_weight=c.grade.graded_weight,
            tasks_done=c.tasks_done, tasks_total=c.tasks_total,
        )
        for c in courses_out(db, user, courses)
    ]  # fmt: skip
    habits = [
        HabitRhythm(id=h.id, title=h.title, color=h.color, weeks=h.weeks)
        for h in habits_out(db, user, db.scalars(live(Habit, user.id).where(Habit.paused.is_(False)).order_by(Habit.position)).all())
    ]
    out = InsightsOut(
        since=first,
        until=this_week + timedelta(days=6),
        slices=sorted(
            (TimeSlice(id=k[0], type=k[1], title=k[2], color=k[3], minutes=m) for k, m in slices.items()),
            key=lambda s: -s.minutes,
        ),
        days=[DayFocus(day=first + timedelta(days=i), minutes=by_day.get(first + timedelta(days=i), 0)) for i in range(7 * weeks)],
        hours=by_hour,
        weeks=summary,
        accuracy=accuracy,
        outlook=forecast.weeks,
        courses=health,
        habits=habits,
        recommendations=[],
        total_focus=sum(by_day.values()),
        total_finished=len(finished),
    )
    if prefs.insights.recommendations:
        muted = set(prefs.insights.muted)
        out.recommendations = [r for r in _recommend(db, user, out, set(forecast.flexible)) if r.key not in muted and r.code not in muted]
    return out


def _accuracy(db: Session, user: User, groups: dict) -> list[Accuracy]:
    """How real durations compare with estimates, for courses and kinds with at least four finished tasks."""
    rows = db.scalars(
        live(Task, user.id)
        .where(Task.status == "done", Task.estimate_min.is_not(None), Task.spent_min >= 10)
        .order_by(Task.completed_at.desc())
        .limit(400)
    ).all()
    samples: dict[tuple[str, str, str, str], list[float]] = defaultdict(list)
    for t in rows:
        ratio = t.spent_min / (t.estimate_min or 1)
        samples[("kind", t.kind, "", "slate")].append(ratio)
        if t.course_id in groups:
            _, title, color = groups[t.course_id]
            samples[("course", str(t.course_id), title, color)].append(ratio)
    out = [
        Accuracy(scope=k[0], key=k[1], title=k[2], color=k[3], ratio=round(median(v[:20]), 2), count=len(v))  # type: ignore[arg-type]
        for k, v in samples.items()
        if len(v) >= 4
    ]
    return sorted(out, key=lambda a: (a.scope, -a.count))


# --- recommendations -------------------------------------------------------------------------------


def _recommend(db: Session, user: User, data: InsightsOut, norms: set[str]) -> list[Recommendation]:
    prefs = user_prefs(user)
    today = clock.today(prefs.timezone)
    out: list[Recommendation] = []

    # 1. A crunch week is coming: start earlier while there is still slack.
    for i, w in enumerate(data.outlook[:8]):
        if i == 0 or not w.capacity or w.demand - w.norms < w.capacity * 1.05:
            continue
        heavy = max(((k, m) for k, m in w.by_group.items() if k not in norms), key=lambda g: g[1], default=("", 0))[0]
        out.append(
            Recommendation(
                key=f"crunch:{w.week}", code="crunch_week", weight=90 + min(9, i),
                params={"week": w.week.isoformat(), "demand": w.demand - w.norms, "capacity": w.capacity, "group": heavy, "deadlines": len(w.deadlines)},
                action={"type": "open", "link": "/plan?view=term"},
            )
        )  # fmt: skip
        break

    # 2. Estimates are consistently off: correct open tasks instead of planning wishful thinking.
    for a in data.accuracy:
        if a.scope != "course" or 0.75 <= a.ratio <= 1.3:
            continue
        open_ids = db.scalars(
            live(Task, user.id)
            .with_only_columns(Task.id)
            .where(Task.course_id == uuid.UUID(a.key), Task.status.in_(OPEN), Task.estimate_min.is_not(None), Task.spent_min == 0)
        ).all()
        if not open_ids:
            continue
        out.append(
            Recommendation(
                key=f"estimate:{a.key}:{round(a.ratio, 1)}", code="estimates_off", weight=70,
                params={"title": a.title, "ratio": a.ratio, "count": a.count, "tasks": len(open_ids)},
                action={"type": "scale_estimates", "course_id": a.key, "ratio": a.ratio},
            )
        )  # fmt: skip

    # 3. A course where the target is slipping away or already needs near-perfect work.
    for c in data.courses:
        if c.target is None or c.needed is None or c.graded_weight < 10:
            continue
        if c.needed > 100:
            out.append(
                Recommendation(
                    key=f"target:{c.id}:{round(c.ceiling)}", code="target_unreachable", weight=80,
                    params={"title": c.title, "target": c.target, "ceiling": c.ceiling},
                    action={"type": "set_target", "course_id": str(c.id), "target": int(c.ceiling)},
                )
            )  # fmt: skip
        elif c.needed >= 90 and c.current is not None and c.current < c.target:
            out.append(
                Recommendation(
                    key=f"target_tight:{c.id}:{round(c.needed)}", code="target_tight", weight=60,
                    params={"title": c.title, "target": c.target, "needed": c.needed, "current": c.current},
                    action={"type": "open", "link": f"/courses/{c.id}"},
                )
            )  # fmt: skip

    # 4. Focus really happens at another time of day than the planner assumes.
    best = _real_peak(data.hours)
    if best and best != prefs.planning.peak and prefs.planning.peak != "any":
        out.append(
            Recommendation(
                key=f"peak:{best}", code="peak_differs", weight=50,
                params={"peak": best, "configured": prefs.planning.peak},
                action={"type": "set_peak", "peak": best},
            )
        )  # fmt: skip

    # 5. Plans are regularly larger than what gets done: a smaller plan is a better plan.
    closed = [w for w in data.weeks[:-1] if w.planned >= 180 and not w.away]
    if len(closed) >= 2:
        share = sum(w.kept for w in closed) / sum(w.planned for w in closed)
        if share < 0.6:
            current = prefs.planning.max_focus_min
            suggested = max(60, 15 * round(current * max(0.5, share + 0.1) / 15))
            if suggested < current:
                out.append(
                    Recommendation(
                        key=f"capacity:{suggested}", code="plan_too_big", weight=65,
                        params={"share": round(share, 2), "current": current, "suggested": suggested},
                        action={"type": "set_capacity", "minutes": suggested},
                    )
                )  # fmt: skip

    # 6. A project that has quietly stopped moving: decide, instead of feeling bad about it.
    projects = db.scalars(live(Project, user.id).where(Project.status == "active")).all()
    for p in projects_out(db, user, projects):
        if not p.tasks_total or p.tasks_done == p.tasks_total:
            continue
        last = _last_touch(db, p.id)
        idle = (today - last.astimezone(clock.zone(prefs.timezone)).date()).days if last else 0
        if idle >= 21:
            out.append(
                Recommendation(
                    key=f"idle:{p.id}:{idle // 14}", code="project_idle", weight=40,
                    params={"title": p.title, "days": idle},
                    action={"type": "pause_project", "project_id": str(p.id)},
                )
            )  # fmt: skip

    # 7. A habit that keeps missing its target works better with a smaller one.
    for h in data.habits:
        full = h.weeks[:-1][-4:]
        if len(full) == 4:
            real = sum(w.done for w in full) / 4
            target = full[-1].target
            if target >= 3 and 0.5 <= real <= target * 0.6:
                out.append(
                    Recommendation(
                        key=f"habit:{h.id}:{round(real)}", code="habit_target", weight=30,
                        params={"title": h.title, "real": round(real, 1), "target": target, "suggested": max(1, round(real))},
                        action={"type": "set_habit_target", "habit_id": str(h.id), "per_week": max(1, round(real))},
                    )
                )  # fmt: skip
    return sorted(out, key=lambda r: -r.weight)[:6]


def _last_touch(db: Session, project_id: uuid.UUID) -> datetime | None:
    done = db.scalar(select(Task.completed_at).where(Task.project_id == project_id, Task.completed_at.is_not(None)).order_by(Task.completed_at.desc()).limit(1))
    worked = db.scalar(
        select(TimeEntry.started_at).join(Task, Task.id == TimeEntry.task_id).where(Task.project_id == project_id).order_by(TimeEntry.started_at.desc()).limit(1)
    )
    made = db.scalar(select(Task.created_at).where(Task.project_id == project_id).order_by(Task.created_at.desc()).limit(1))
    return max((x for x in (done, worked, made) if x), default=None)


def _real_peak(hours: list[list[int]]) -> str | None:
    parts = {"morning": range(6, 12), "afternoon": range(12, 18), "evening": range(18, 24)}
    totals = {name: sum(hours[d][h] for d in range(7) for h in r) for name, r in parts.items()}
    everything = sum(totals.values())
    if everything < 600:  # ten hours of evidence
        return None
    name = max(totals, key=lambda k: totals[k])
    return name if totals[name] >= 0.55 * everything else None


# --- weekly review ---------------------------------------------------------------------------------


def review(db: Session, user: User, week: date | None) -> ReviewOut:
    """A two-minute look back and ahead. The facts are filled in; the user only adds a thought if they like."""
    from orbit.modules.pages.models import Page
    from orbit.modules.work.service import tasks_out

    prefs = user_prefs(user)
    tz = clock.zone(prefs.timezone)
    today = clock.today(prefs.timezone)
    start = clock.week_start(week or today, prefs.week_start)
    end = start + timedelta(days=7)
    lo, hi = clock.at(start, time.min, tz), clock.at(end, time.min, tz)

    done = db.scalars(
        live(Task, user.id)
        .where(Task.status == "done", Task.completed_at >= lo, Task.completed_at < hi, Task.parent_id.is_(None))
        .order_by(Task.completed_at)
    ).all()
    carried = db.scalars(
        live(Task, user.id)
        .where(Task.status.in_(OPEN), Task.due_date >= start, Task.due_date < min(end, today), Task.parent_id.is_(None))
        .order_by(Task.due_date)
    ).all()
    ahead = db.scalars(
        live(Task, user.id)
        .where(Task.status.in_(OPEN), Task.due_date >= end, Task.due_date < end + timedelta(days=7))
        .order_by(Task.due_date, Task.due_time.nulls_last())
    ).all()
    entries = db.execute(
        select(TimeEntry.minutes, Task.course_id, Task.project_id)
        .join(Task, Task.id == TimeEntry.task_id)
        .where(TimeEntry.user_id == user.id, TimeEntry.started_at >= lo, TimeEntry.started_at < hi)
    ).all()
    groups = _groups(db, user)
    slices: dict[tuple, int] = defaultdict(int)
    for minutes, course_id, project_id in entries:
        key = groups.get(course_id) or groups.get(project_id) or ("other", "", "slate")
        slices[(str(course_id or project_id or ""), *key)] += minutes
    note = db.scalar(
        live(Page, user.id).where(Page.properties["review_week"].astext == start.isoformat()).limit(1)
    )
    classes = expand(db, user, clock.at(end, time.min, tz), clock.at(end + timedelta(days=7), time.min, tz))
    load = sum(max(0, expected_minutes(t, prefs) - t.spent_min) for t in ahead)
    return ReviewOut(
        week=start,
        done=tasks_out(db, user, done),
        carried=tasks_out(db, user, carried),
        ahead=tasks_out(db, user, ahead),
        focus=sum(slices.values()),
        slices=sorted((TimeSlice(id=k[0], type=k[1], title=k[2], color=k[3], minutes=m) for k, m in slices.items()), key=lambda s: -s.minutes),
        next_load=load,
        next_events=len(classes),
        page_id=note.id if note else None,
    )
