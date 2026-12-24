"""Translate the workspace into engine input."""

from __future__ import annotations

import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from orbit.core import clock
from orbit.core.db import live
from orbit.modules.accounts.models import User
from orbit.modules.accounts.preferences import Preferences
from orbit.modules.accounts.service import prefs as user_prefs
from orbit.modules.calendar.service import calendar_events
from orbit.modules.rhythm.models import Habit, HabitLog
from orbit.modules.study.models import Course
from orbit.modules.work.models import Milestone, Project, Task, TaskDependency
from orbit.modules.work.service import expected_minutes, is_on_day
from orbit.planning.engine import Existing, Routine, Rules, Span, Work

from .models import PlanBlock

DEEP_KINDS = {"assignment", "lab", "exam", "quiz", "project", "presentation", "step"}
SPREAD_KINDS = {"exam", "quiz"}
ERRAND_MIN, ERRAND_MAX = 10, 45  # minutes
INTENSITY = {"light": 0.7, "normal": 1.0, "intense": 1.3}


@dataclass
class Inputs:
    rules: Rules
    work: list[Work]
    routines: list[Routine]
    busy: list[Span]
    existing: list[Existing]
    pinned: list[tuple[Span, Work]]
    tasks: dict[str, Task]
    habits: dict[str, Habit]
    blocks: dict[str, PlanBlock]
    weekly: dict[str, int] = field(default_factory=dict)


def build_rules(prefs: Preferences, *, intensity: str = "normal", capacity: dict[date, float] | None = None) -> Rules:
    p = prefs.planning
    return Rules(
        tz=clock.zone(prefs.timezone),
        windows={int(d): [(w.start, w.end) for w in ws] for d, ws in p.windows.items()},
        wake=p.wake,
        sleep=p.sleep,
        max_focus=round(p.max_focus_min * INTENSITY.get(intensity, 1.0)),
        block=p.block_min,
        block_max=p.block_max,
        block_floor=p.block_floor,
        buffer=p.buffer_min,
        peak=p.peak,
        deadline_buffer_days=p.deadline_buffer_days,
        allow_stretch=p.allow_stretch and intensity != "light",
        capacity=capacity or {},
    )


def collect(
    db: Session,
    user: User,
    *,
    days: int,
    intensity: str = "normal",
    capacity: dict[date, float] | None = None,
    skip: set[uuid.UUID] | None = None,
) -> Inputs:
    prefs = user_prefs(user)
    rules = build_rules(prefs, intensity=intensity, capacity=capacity)
    tz = rules.tz
    now = clock.now()
    today = now.astimezone(tz).date()
    end = datetime.combine(today + timedelta(days=days), time.min, tz)

    events = calendar_events(db, user, now - timedelta(hours=1), end)
    busy = [Span(e.start_at, e.end_at) for e in events if e.busy]

    blocks = db.scalars(
        select(PlanBlock).where(
            PlanBlock.user_id == user.id, PlanBlock.status == "planned", PlanBlock.end_at > now, PlanBlock.start_at < end
        )
    ).all()

    tasks = _open_tasks(db, user, skip or set())
    errands = {str(t.id): t for t in tasks if is_on_day(t) and today <= t.due_date < end.date()}
    # With a time an errand is an event already, with an hour of work it needs focus like everything else.
    errands = {k: t for k, t in errands.items() if t.due_time or expected_minutes(t, prefs) <= ERRAND_MAX}
    habits = {str(h.id): h for h in db.scalars(live(Habit, user.id).where(Habit.in_plan, Habit.paused.is_(False)))}

    work_by_id, weekly = _work(db, user, prefs, [t for t in tasks if str(t.id) not in errands], now, end)
    rules.weekly_budgets = weekly

    existing: list[Existing] = []
    pinned: list[tuple[Span, Work]] = []
    held: dict[str, int] = defaultdict(int)
    habit_days: dict[str, set[date]] = defaultdict(set)
    for b in blocks:
        span = Span(b.start_at.astimezone(tz), b.end_at.astimezone(tz))
        key = str(b.task_id or b.habit_id or b.id)
        fixed = b.pinned or b.start_at <= now
        if not fixed:
            existing.append(Existing(str(b.id), key, span.start, span.end, list(b.reasons)))
        elif b.task_id:
            item = work_by_id.get(key) or Work(key, b.title, 0)
            pinned.append((span, item))
            held[key] += Span(max(span.start, now), span.end).minutes if span.end > now else 0
        else:
            busy.append(span)
            if b.habit_id:
                habit_days[key].add(span.start.date())
        if fixed and key in errands:
            habit_days[key].add(errands[key].due_date)  # type: ignore[arg-type]

    work: list[Work] = []
    for key, w in work_by_id.items():
        w.minutes -= held.get(key, 0)
        if w.minutes > 0:
            work.append(w)

    logs = db.execute(
        select(HabitLog.habit_id, HabitLog.day).where(
            HabitLog.user_id == user.id, HabitLog.day >= today - timedelta(days=7), HabitLog.status == "done"
        )
    )
    for habit_id, day in logs:
        habit_days[str(habit_id)].add(day)
    skipped = db.execute(
        select(HabitLog.habit_id, HabitLog.day).where(
            HabitLog.user_id == user.id, HabitLog.day >= today, HabitLog.status == "skipped"
        )
    )
    for habit_id, day in skipped:
        habit_days[str(habit_id)].add(day)
    routines = [
        Routine(
            id=k, title=h.title, minutes=h.duration_min, per_week=h.per_week, weekdays=tuple(h.weekdays or ()),
            window=h.window, fixed=h.fixed_time, done_days=frozenset(habit_days.get(k, ())),
        )
        for k, h in habits.items()
    ]  # fmt: skip
    routines += [
        Routine(
            id=k, title=t.title, minutes=max(ERRAND_MIN, expected_minutes(t, prefs) - t.spent_min), window=t.window, on=t.due_date,
            done_days=frozenset(habit_days.get(k, ())),
        )
        for k, t in errands.items()
        if not t.due_time
    ]  # fmt: skip
    return Inputs(
        rules=rules, work=work, routines=routines, busy=busy, existing=existing, pinned=pinned,
        tasks={str(t.id): t for t in tasks}, habits=habits, blocks={str(b.id): b for b in blocks}, weekly=weekly,
    )  # fmt: skip


def _open_tasks(db: Session, user: User, skip: set[uuid.UUID]) -> list[Task]:
    inactive = select(Project.id).where(
        Project.user_id == user.id, (Project.status != "active") | Project.deleted_at.is_not(None)
    )
    closed = select(Course.id).where(Course.user_id == user.id, Course.archived | Course.deleted_at.is_not(None))
    rows = db.scalars(
        live(Task, user.id)
        .where(
            Task.status.in_(("todo", "doing")),
            Task.auto_plan,
            Task.project_id.is_(None) | Task.project_id.not_in(inactive),
            Task.course_id.is_(None) | Task.course_id.not_in(closed),
        )
        .order_by(Task.position, Task.created_at)
    ).all()
    return [t for t in rows if t.id not in skip]


def _work(
    db: Session, user: User, prefs: Preferences, tasks: list[Task], now: datetime, end: datetime
) -> tuple[dict[str, Work], dict[str, int]]:
    tz = clock.zone(prefs.timezone)
    projects = {p.id: p for p in db.scalars(live(Project, user.id))}
    milestones = {m.id: m for m in db.scalars(select(Milestone).where(Milestone.user_id == user.id))}
    ids = {t.id for t in tasks}
    deps: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
    waiting: set[uuid.UUID] = set()
    if ids:
        rows = db.execute(
            select(TaskDependency.task_id, TaskDependency.depends_on_id, Task.status)
            .join(Task, Task.id == TaskDependency.depends_on_id)
            .where(TaskDependency.task_id.in_(ids), Task.deleted_at.is_(None))
        )
        for task_id, dep, status in rows:
            if status in ("done", "dropped"):
                continue
            if dep in ids:
                deps[task_id].append(dep)
            else:
                waiting.add(task_id)  # its prerequisite is open but not plannable

    out: dict[str, Work] = {}
    weekly: dict[str, int] = {}
    paced: dict[tuple, list[Work]] = defaultdict(list)

    for t in tasks:
        if t.id in waiting:
            continue
        expected = expected_minutes(t, prefs)
        remaining = expected - t.spent_min
        if remaining < prefs.planning.block_floor:
            # Estimates run out before the work does: keep a short session until the task is closed.
            remaining = min(prefs.planning.block_floor, expected) if t.spent_min else expected
        project = projects.get(t.project_id) if t.project_id else None
        milestone = milestones.get(t.milestone_id) if t.milestone_id else None
        due = None
        if t.due_date:
            default = time(9) if t.kind in SPREAD_KINDS else time(23, 59)
            due = clock.at(t.due_date, t.due_time or default, tz)
            if t.kind in SPREAD_KINDS and due <= now:
                continue  # nobody prepares for an exam that is over
        order = (milestone.position if milestone else 0) * 1000 + t.position
        w = Work(
            id=str(t.id),
            title=t.title,
            minutes=remaining,
            due=due,
            not_before=clock.at(t.start_date, time.min, tz) if t.start_date else None,
            priority=t.priority,
            deep={"deep": True, "light": False}.get(t.energy or "", True if t.kind in DEEP_KINDS else (False if t.kind == "reading" else None)),
            group=str(t.course_id or t.project_id or "") or None,
            spread=t.kind in SPREAD_KINDS and remaining >= 90,
            window=t.window,
            depends_on=tuple(str(d) for d in deps.get(t.id, ())),
            order=order,
            estimated=t.estimate_min is not None,
        )
        if project and due is None:
            if project.weekly_min:
                w.weekly = str(project.id)
                weekly[str(project.id)] = project.weekly_min
            elif milestone and milestone.due_date:
                paced[(project.id, milestone.due_date, milestone.position)].append(w)
            elif project.due_date:
                paced[(project.id, project.due_date, 1e9)].append(w)
        out[w.id] = w

    for t in tasks:
        if t.kind in ("assignment", "presentation") and t.course_id and t.due_date and str(t.id) in out:
            out[str(t.id)].follows = tuple(
                str(r.id) for r in tasks
                if r.kind == "reading" and r.course_id == t.course_id and r.due_date and 0 <= (t.due_date - r.due_date).days <= 3
            )  # fmt: skip
    _pace(paced, now, tz)
    _limit_backlog(out, prefs, now, end)
    return out, weekly


def _pace(groups: dict[tuple, list[Work]], now: datetime, tz) -> None:
    """Undated tasks of a project with a deadline get evenly spread interim deadlines, not one big pile at the end."""
    last: dict[uuid.UUID, datetime] = {}
    for (project_id, due_date, _), items in sorted(groups.items(), key=lambda g: (str(g[0][0]), g[0][1], g[0][2])):
        limit = clock.at(due_date, time(23, 59), tz)
        begin = max(now, last.get(project_id, now))
        last[project_id] = limit
        total = sum(w.minutes for w in items) or 1
        run = 0
        for w in sorted(items, key=lambda w: w.order):
            run += w.minutes
            if limit <= now:
                w.due = None  # the date has passed; treat as ordinary work until a new date is chosen
                continue
            w.due = begin + (limit - begin) * (run / total)
            w.soft = True


def _limit_backlog(work: dict[str, Work], prefs: Preferences, now: datetime, end: datetime) -> None:
    """Undated tasks may use at most a third of the period, so the calendar never fills up with "someday"."""
    days = max(1, (end - now).days)
    room = prefs.planning.max_focus_min * days * 0.33
    needed: set[str] = set()
    frontier = [w for w in work.values() if w.due is not None or w.weekly is not None]
    while frontier:  # prerequisites of dated work are not "someday"
        ids = {d for w in frontier for d in w.depends_on} - needed
        needed |= ids
        frontier = [work[i] for i in ids if i in work]
    loose = [w for w in work.values() if w.due is None and w.weekly is None and w.id not in needed]
    steps: dict[str | None, int] = defaultdict(int)
    dropped: set[str] = set()
    for w in sorted(loose, key=lambda w: (-w.priority, w.order)):
        steps[w.group] += 1
        if room <= 0 or (w.group and steps[w.group] > 3 and w.priority < 2):
            dropped.add(w.id)
            continue
        room -= w.minutes
    while True:
        orphans = {w.id for w in loose if w.id not in dropped and dropped.intersection(w.depends_on)}
        if not orphans:
            break
        dropped |= orphans
    for i in dropped:
        del work[i]
