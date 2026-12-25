"""The Today screen and the "welcome back" flow."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from orbit.core import clock
from orbit.core.db import live, owned
from orbit.core.rrules import next_after
from orbit.modules.accounts.models import User
from orbit.modules.accounts.service import prefs as user_prefs
from orbit.modules.calendar.service import FIXED_KINDS, calendar_events
from orbit.modules.rhythm.models import Habit, HabitLog
from orbit.modules.work import service as work
from orbit.modules.work.models import Project, Task
from orbit.planning.engine import Calendar, Span

from . import service
from .inputs import build_rules
from .models import PlanBlock, Proposal
from .schemas import HabitToday, ProposeIn, ReturnItem, ReturnOut, ReturnResolve, TodayOut


def today_view(db: Session, user: User, day: date | None = None) -> TodayOut:
    prefs = user_prefs(user)
    tz = clock.zone(prefs.timezone)
    now = clock.now()
    today = now.astimezone(tz).date()
    day = day or today
    lo, hi = clock.day_bounds(day, tz)

    events = calendar_events(db, user, lo, hi)
    blocks = service.blocks_between(db, user, lo, hi)
    visible = [b for b in blocks if b.status in ("planned", "done", "skipped")]

    open_tasks = live(Task, user.id).where(Task.status.in_(work.OPEN))
    due = db.scalars(
        open_tasks.where(Task.due_date >= day, Task.due_date <= day + timedelta(days=1))
        .order_by(Task.due_date, Task.due_time.nulls_last(), Task.priority.desc())
    ).all()
    # A quiz of this morning is over and nothing to do any more. What has its time in the plan is decided already.
    over = [t for t in due if t.due_date == today and _is_over(t, now, tz)]
    ahead = select(PlanBlock.task_id).where(
        PlanBlock.user_id == user.id, PlanBlock.status == "planned", PlanBlock.end_at > now, PlanBlock.task_id.is_not(None)
    )
    decide = over + list(
        db.scalars(open_tasks.where(Task.due_date < day, Task.id.not_in(ahead)).order_by(Task.due_date.desc()).limit(50))
    )
    done = db.scalars(
        live(Task, user.id)
        .where(Task.status == "done", Task.completed_at >= lo, Task.completed_at < hi)
        .order_by(Task.completed_at)
    ).all()
    unconfirmed = db.scalars(
        select(PlanBlock)
        .join(Task, Task.id == PlanBlock.task_id)
        .where(
            PlanBlock.user_id == user.id, PlanBlock.status == "planned", PlanBlock.end_at <= now,
            PlanBlock.end_at > lo - timedelta(days=2), Task.status.in_(work.OPEN), Task.deleted_at.is_(None),
        )
        .order_by(PlanBlock.start_at)
    ).all()  # fmt: skip

    # Free time left inside focus windows, after everything that is already on the calendar.
    busy = [Span(e.start_at, e.end_at) for e in events if e.busy]
    busy += [Span(b.start_at, b.end_at) for b in blocks if b.status == "planned"]
    start = max(now, lo)
    cal = Calendar(start.astimezone(tz), 1, build_rules(prefs), busy)
    free = sum(s.minutes for s in cal.free(day)) if day >= today else 0

    return TodayOut(
        day=day,
        events=events,
        blocks=service.blocks_out(db, user, visible),
        habits=habits_today(db, user, day),
        # An exam or an errand with a time is on the calendar of the day already.
        due=work.tasks_out(db, user, [t for t in due if t not in over and t.id not in {e.task_id for e in events}]),
        decide=work.tasks_out(db, user, decide),
        done=work.tasks_out(db, user, done),
        unconfirmed=service.blocks_out(db, user, unconfirmed),
        free_min=free,
        focus_planned=sum(service._block_minutes(b) for b in visible if b.task_id and b.status in ("planned", "done")),
        focus_done=service.focus_minutes(db, user, lo, hi),
        status=service.plan_status(db, user),
        focus=service.focus_out(db, user),
    )


def _is_over(t: Task, now: datetime, tz: ZoneInfo) -> bool:
    if t.kind not in FIXED_KINDS or t.due_date is None or t.due_time is None:
        return False
    return clock.at(t.due_date, t.due_time, tz) + timedelta(minutes=t.duration_min or 60) <= now


def habits_today(db: Session, user: User, day: date) -> list[HabitToday]:
    prefs = user_prefs(user)
    week = clock.week_start(day, prefs.week_start)
    habits = db.scalars(
        live(Habit, user.id).where(Habit.paused.is_(False)).order_by(Habit.position, Habit.created_at)
    ).all()
    logs: dict = defaultdict(dict)
    for log in db.scalars(
        select(HabitLog).where(HabitLog.user_id == user.id, HabitLog.day >= week, HabitLog.day < week + timedelta(days=7))
    ):
        logs[log.habit_id][log.day] = log.status
    out = []
    for h in habits:
        mine = logs.get(h.id, {})
        done = sum(s == "done" for s in mine.values())
        done_before = sum(s == "done" for d, s in mine.items() if d < day)
        expected = day.isoweekday() in h.weekdays if h.weekdays else done_before < h.per_week
        out.append(
            HabitToday(
                id=h.id, title=h.title, icon=h.icon, color=h.color, window=h.window, duration_min=h.duration_min,
                status=mine.get(day), due=expected, week_done=done, per_week=len(h.weekdays) or h.per_week,
            )
        )  # fmt: skip
    return out


# --- coming back after a break ---------------------------------------------------------------------


def return_view(db: Session, user: User) -> ReturnOut:
    if user.away_since is None or not user_prefs(user).welcome_back:
        return ReturnOut(active=False)
    prefs = user_prefs(user)
    tz = clock.zone(prefs.timezone)
    now = clock.now()
    today = now.astimezone(tz).date()
    since = user.away_since

    past = db.scalars(
        live(Task, user.id)
        .where(Task.status.in_(work.OPEN), Task.due_date < today, Task.parent_id.is_(None))
        .order_by(Task.due_date)
    ).all()
    items = []
    for t, out in zip(past, work.tasks_out(db, user, past), strict=True):
        suggestion, why, due = _suggest(t, today, prefs.timezone)
        items.append(ReturnItem(task=out, suggestion=suggestion, why=why, suggested_due=due))
    missed = db.scalar(
        select(func.count())
        .select_from(PlanBlock)
        .where(PlanBlock.user_id == user.id, PlanBlock.status == "planned", PlanBlock.end_at <= now, PlanBlock.end_at >= since)
    )
    upcoming = db.scalars(
        live(Task, user.id)
        .where(Task.status.in_(work.OPEN), Task.due_date >= today, Task.due_date <= today + timedelta(days=14))
        .order_by(Task.due_date, Task.due_time.nulls_last())
        .limit(12)
    ).all()
    return ReturnOut(
        active=True,
        since=since,
        days=(today - since.astimezone(tz).date()).days,
        items=items,
        missed_blocks=missed or 0,
        upcoming=work.tasks_out(db, user, upcoming),
    )


def _suggest(t: Task, today: date, timezone: str) -> tuple[str, str, date | None]:
    """A sensible starting point for each item; the user can change any of them with one tap."""
    late = (today - (t.due_date or today)).days
    if t.kind in ("exam", "quiz"):
        return "done", "event_passed", None
    if t.rrule:
        return "keep", "recurring", _next_from_rule(t, today, timezone)
    if t.kind == "reading":  # nobody collects it, but the class has moved on
        return ("drop", "old_reading", None) if late > 5 else ("keep", "reading_recent", today + timedelta(days=2))
    if t.course_id:
        # Whether it was handed in is for the student to say; ORBIT never claims work that nobody has confirmed.
        return ("drop", "coursework_closed", None) if late > 7 else ("keep", "coursework_recent", today + timedelta(days=3))
    if late > 45 and t.priority == 0:
        return "drop", "long_ago", None
    return "keep", "still_relevant", None


def _next_from_rule(t: Task, today: date, timezone: str) -> date | None:
    moment = next_after(
        t.rrule or "", datetime.combine(t.due_date or today, time(0)), datetime.combine(today, time(0)) - timedelta(seconds=1), timezone
    )
    return moment.date() if moment else None


def resolve_return(db: Session, user: User, body: ReturnResolve) -> Proposal:
    """Apply the decisions, then rebuild the plan with lighter first days."""
    prefs = user_prefs(user)
    tz = clock.zone(prefs.timezone)
    now = clock.now()
    today = now.astimezone(tz).date()
    for d in body.decisions:
        task = owned(db, Task, d.task_id, user.id)
        if d.action == "keep":
            if work.is_on_day(task):
                task.start_date = d.due_date
            task.due_date = d.due_date
            if d.due_date is None:
                task.due_time = None
                task.priority = max(task.priority, 1)
        else:
            work.finish_task(db, user, task, "done" if d.action == "done" else "dropped", worked=False, repeat=True)
    for b in db.scalars(
        select(PlanBlock).where(PlanBlock.user_id == user.id, PlanBlock.status == "planned", PlanBlock.end_at <= now)
    ):
        b.status = "missed"
    _shift_paused_projects(db, user, today)
    user.away_since = None
    user.last_active_at = now
    db.flush()
    ramp = {today: 0.5, today + timedelta(days=1): 0.65, today + timedelta(days=2): 0.8} if body.gentle else {}
    return service.propose(db, user, ProposeIn(trigger="return"), capacity=ramp)


def _shift_paused_projects(db: Session, user: User, today: date) -> None:
    """Milestones and personal project deadlines that passed during the break lose their meaning; move them forward."""
    from orbit.modules.work.models import Milestone

    away = user.away_since
    if away is None:
        return
    tz = clock.zone(user_prefs(user).timezone)
    gap = today - away.astimezone(tz).date()
    for p in db.scalars(live(Project, user.id).where(Project.status == "active", Project.course_id.is_(None))):
        rows = db.scalars(select(Milestone).where(Milestone.project_id == p.id, Milestone.due_date.is_not(None))).all()
        late = [m for m in rows if m.due_date and m.due_date < today]
        open_late = [
            m for m in late
            if db.scalar(live(Task, user.id).with_only_columns(Task.id).where(Task.milestone_id == m.id, Task.status.in_(work.OPEN)).limit(1))
        ]  # fmt: skip
        if open_late:
            first = min(m.due_date for m in open_late if m.due_date)
            for m in rows:
                if m.due_date and m.due_date >= first:
                    m.due_date += gap
            if p.due_date and p.due_date >= first:
                p.due_date += gap
