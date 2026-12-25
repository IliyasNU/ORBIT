from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from orbit.core import clock
from orbit.core.db import check_ref, live, owned
from orbit.core.errors import OrbitError
from orbit.core.rrules import dated, next_after, one_less
from orbit.modules.accounts.models import User
from orbit.modules.accounts.preferences import Preferences
from orbit.modules.accounts.service import prefs as user_prefs
from orbit.modules.areas.models import Area
from orbit.modules.planner.models import PlanBlock, TimeEntry
from orbit.modules.rhythm.models import Goal
from orbit.modules.study.models import Course, GradeComponent
from orbit.nlp.lexicon import is_short_answer, takes_effort

from .models import Milestone, Project, Task, TaskDependency
from .schemas import (
    CompletionOut,
    DeletedOut,
    ProjectOut,
    ReleasedBlock,
    ReopenIn,
    RestoreIn,
    StoppedTimer,
    TaskOut,
)

OPEN = ("todo", "doing")

COLUMNS = {
    "ru": [("todo", "К работе", "todo"), ("doing", "В работе", "doing"), ("done", "Готово", "done")],
    "en": [("todo", "To do", "todo"), ("doing", "In progress", "doing"), ("done", "Done", "done")],
}


def default_columns(locale: str) -> list[dict[str, str]]:
    return [{"id": i, "name": n, "status": s} for i, n, s in COLUMNS.get(locale, COLUMNS["ru"])]


def is_errand(task: Task) -> bool:
    """A plain to-do of one's own life: call somebody, buy something, water the plants."""
    return task.kind == "task" and not (task.course_id or task.project_id or task.parent_id)


def is_on_day(task: Task) -> bool:
    """"Call mum on Wednesday" belongs to Wednesday, while homework for Wednesday is better done before."""
    return is_errand(task) and task.due_date is not None and task.start_date == task.due_date


def expected_minutes(task: Task, prefs: Preferences) -> int:
    if task.estimate_min:
        return task.estimate_min
    if is_errand(task) and not takes_effort(task.title):
        return prefs.planning.estimates.get("errand", 15)
    if task.kind == "assignment" and is_short_answer(task.title):
        return min(60, prefs.planning.estimates.get("assignment", 150))
    return prefs.planning.estimates.get(task.kind) or prefs.planning.estimates.get("task", 45)


def deadline(task: Task, tz_name: str) -> datetime | None:
    """The moment a task is due; a date without a time means the end of that day."""
    if task.due_date is None:
        return None
    return clock.at(task.due_date, task.due_time or time(23, 59), clock.zone(tz_name))


# --- reading ---------------------------------------------------------------------------------------


def tasks_out(db: Session, user: User, tasks: Sequence[Task]) -> list[TaskOut]:
    """Serialise tasks together with derived facts, using a constant number of queries."""
    if not tasks:
        return []
    prefs = user_prefs(user)
    ids = [t.id for t in tasks]
    now = clock.now()

    planned: dict[uuid.UUID, tuple[int, datetime]] = {}
    rows = db.execute(
        select(
            PlanBlock.task_id,
            func.sum(func.extract("epoch", PlanBlock.end_at - PlanBlock.start_at) / 60),
            func.min(PlanBlock.start_at),
        )
        .where(PlanBlock.task_id.in_(ids), PlanBlock.status == "planned", PlanBlock.end_at > now)
        .group_by(PlanBlock.task_id)
    )
    for task_id, minutes, first in rows:
        planned[task_id] = (int(minutes), first)

    deps: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
    blocked: set[uuid.UUID] = set()
    rows = db.execute(
        select(TaskDependency.task_id, TaskDependency.depends_on_id, Task.status)
        .join(Task, Task.id == TaskDependency.depends_on_id)
        .where(TaskDependency.task_id.in_(ids), Task.deleted_at.is_(None))
        .order_by(Task.position)
    )
    for task_id, dep, status in rows:
        deps[task_id].append(dep)
        if status in OPEN:
            blocked.add(task_id)

    subs: dict[uuid.UUID, tuple[int, int]] = {}
    rows = db.execute(
        select(Task.parent_id, func.count(), func.count().filter(Task.status == "done"))
        .where(Task.parent_id.in_(ids), Task.deleted_at.is_(None), Task.status != "dropped")
        .group_by(Task.parent_id)
    )
    for parent, total, done in rows:
        subs[parent] = (done, total)

    out = []
    for t in tasks:
        minutes, first = planned.get(t.id, (0, None))
        done, total = subs.get(t.id, (0, 0))
        out.append(
            TaskOut.model_validate(
                {
                    **{c.key: getattr(t, c.key) for c in Task.__table__.columns},
                    "expected_min": expected_minutes(t, prefs),
                    "planned_min": minutes,
                    "next_block": first,
                    "depends_on": deps.get(t.id, []),
                    "blocked": t.id in blocked,
                    "on_day": is_on_day(t),
                    "subtasks_done": done,
                    "subtasks_total": total,
                }
            )
        )
    return out


def task_out(db: Session, user: User, task: Task) -> TaskOut:
    return tasks_out(db, user, [task])[0]


def projects_out(db: Session, user: User, projects: Sequence[Project]) -> list[ProjectOut]:
    if not projects:
        return []
    prefs = user_prefs(user)
    ids = [p.id for p in projects]
    stats: dict[uuid.UUID, dict] = {i: {"total": 0, "done": 0, "min": 0, "min_done": 0, "next": None} for i in ids}
    rows = db.scalars(
        live(Task, user.id)
        .where(Task.project_id.in_(ids), Task.parent_id.is_(None), Task.status != "dropped")
        .order_by(Task.position, Task.created_at)
    ).all()
    done_ids = {t.id for t in rows if t.status == "done"}
    open_deps: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    if rows:
        for a, b in db.execute(
            select(TaskDependency.task_id, TaskDependency.depends_on_id).where(
                TaskDependency.task_id.in_([t.id for t in rows])
            )
        ):
            if b not in done_ids:
                open_deps[a].add(b)
    for t in rows:
        s = stats[t.project_id]
        minutes = expected_minutes(t, prefs)
        s["total"] += 1
        s["min"] += minutes
        if t.status == "done":
            s["done"] += 1
            s["min_done"] += minutes
        elif s["next"] is None and not open_deps.get(t.id):
            s["next"] = t.title
    return [
        ProjectOut.model_validate(
            {
                **{c.key: getattr(p, c.key) for c in Project.__table__.columns},
                "tasks_total": stats[p.id]["total"],
                "tasks_done": stats[p.id]["done"],
                "minutes_total": stats[p.id]["min"],
                "minutes_done": stats[p.id]["min_done"],
                "next_task": stats[p.id]["next"],
            }
        )
        for p in projects
    ]


# --- writing ---------------------------------------------------------------------------------------

_REFS = {
    "area_id": Area,
    "course_id": Course,
    "component_id": GradeComponent,
    "project_id": Project,
    "milestone_id": Milestone,
    "goal_id": Goal,
    "parent_id": Task,
}


def check_refs(db: Session, user: User, data: dict) -> None:
    for key, model in _REFS.items():
        if data.get(key) is not None:
            check_ref(db, model, data[key], user.id)


def next_position(db: Session, user: User, model, **where) -> float:
    stmt = select(func.max(model.position)).where(model.user_id == user.id)
    for k, v in where.items():
        stmt = stmt.where(getattr(model, k) == v)
    return (db.scalar(stmt) or 0.0) + 1.0


def _sync_context(db: Session, task: Task) -> None:
    """Keep milestone, component and column consistent with the container the task lives in."""
    if task.milestone_id and (m := db.get(Milestone, task.milestone_id)) and m.project_id != task.project_id:
        task.milestone_id = None
    if task.component_id and (c := db.get(GradeComponent, task.component_id)) and c.course_id != task.course_id:
        task.component_id = None
    if task.project_id is None:
        task.column_id = None
        return
    project = db.get(Project, task.project_id)
    if project is None:
        return
    columns = project.columns or []
    current = next((c for c in columns if c["id"] == task.column_id), None)
    status = "done" if task.status in ("done", "dropped") else task.status
    if current is None or current["status"] != status:
        match = next((c for c in columns if c["status"] == status), None)
        task.column_id = match["id"] if match else None


def create_task(db: Session, user: User, data: dict) -> Task:
    depends_on = data.pop("depends_on", []) or []
    check_refs(db, user, data)
    if data.get("position") is None:
        data["position"] = next_position(db, user, Task, project_id=data.get("project_id"))
    if data.get("parent_id"):
        parent = db.get(Task, data["parent_id"])
        for key in ("course_id", "project_id", "area_id", "milestone_id"):
            if data.get(key) is None:
                data[key] = getattr(parent, key)
        # Subtasks are steps of the parent; the parent is what gets scheduled.
        data.setdefault("auto_plan", False)
    task = Task(user_id=user.id, **data)
    if task.status in ("done", "dropped"):
        task.completed_at = clock.now()
    db.add(task)
    db.flush()
    if task.project_id and task.column_id is None:
        _sync_context(db, task)
    if depends_on:
        set_dependencies(db, user, task, depends_on)
    return task


def update_task(db: Session, user: User, task: Task, data: dict) -> Task:
    depends_on = data.pop("depends_on", None)
    check_refs(db, user, data)
    if data.get("parent_id") == task.id:
        raise OrbitError("dependency_cycle")
    status = data.pop("status", None)
    if "due_date" in data and "start_date" not in data and task.start_date and task.start_date == task.due_date:
        data["start_date"] = data["due_date"]  # what belongs to a day moves together with it
    if "column_id" in data and data["column_id"] and "status" not in data and status is None:
        project = db.get(Project, data.get("project_id") or task.project_id) if (data.get("project_id") or task.project_id) else None
        column = next((c for c in (project.columns if project else []) if c["id"] == data["column_id"]), None)
        if column and column["status"] != ("done" if task.status == "dropped" else task.status):
            status = column["status"]
    for k, v in data.items():
        if k == "position" and v is None:
            continue
        setattr(task, k, v)
    if status and status != task.status:
        if status in ("done", "dropped"):
            finish_task(db, user, task, status)
        else:
            task.status = status
            task.completed_at = None
    _sync_context(db, task)
    if depends_on is not None:
        set_dependencies(db, user, task, depends_on)
    db.flush()
    return task


@dataclass
class Finished:
    """What finishing a task has brought along."""

    follow_up: Task | None = None
    released: list[PlanBlock] = field(default_factory=list)
    counted: list[PlanBlock] = field(default_factory=list)
    timer: StoppedTimer | None = None


def finish_task(
    db: Session, user: User, task: Task, status: str = "done", *, worked: bool = True, repeat: bool | None = None
) -> Finished:
    """Close a task: count the work of today, free the time planned for later, bring the next occurrence.

    After a break somebody says that a thing is done, but not when; then `worked` is False and no work is counted today. A repeating task
    that is let go ends, unless `repeat` says that only this time is meant.
    """
    out = Finished()
    now = clock.now()
    tz = clock.zone(user_prefs(user).timezone)
    today_start, _ = clock.day_bounds(now.astimezone(tz).date(), tz)
    task.status = status
    task.completed_at = now
    _sync_context(db, task)

    out.timer = _end_timer_of(db, user, {task.id})
    blocks = db.scalars(
        select(PlanBlock).where(
            PlanBlock.task_id == task.id, PlanBlock.status == "planned", PlanBlock.end_at > today_start
        )
    ).all()
    for b in blocks:
        if b.start_at <= now and status == "done" and worked:
            # The block was today and has begun: the work evidently happened.
            end = min(b.end_at, now)
            b.status = "done"
            out.counted.append(b)
            count_block(db, user, b, end)
        else:
            out.released.append(b)
            db.delete(b)

    for sub in db.scalars(live(Task, user.id).where(Task.parent_id == task.id, Task.status.in_(OPEN))):
        sub.status = status
        sub.completed_at = now

    if task.rrule and (status == "done" if repeat is None else repeat):
        out.follow_up = _spawn_next(db, user, task)
    db.flush()
    return out


def count_block(db: Session, user: User, block: PlanBlock, end: datetime) -> TimeEntry | None:
    """Count the time of a block as work, without the part that a timer or somebody by hand has written down already."""
    start, known = block.start_at, timedelta(0)
    if block.task_id:
        entries = select(TimeEntry).where(TimeEntry.task_id == block.task_id, TimeEntry.started_at < end, TimeEntry.ended_at > start)
        known = sum((min(x.ended_at, end) - max(x.started_at, start) for x in db.scalars(entries) if x.ended_at), known)
    return log_time(
        db, user, task_id=block.task_id, habit_id=block.habit_id, block_id=block.id, start=start, end=max(start, end - known), source="block"
    )


def _spawn_next(db: Session, user: User, task: Task) -> Task | None:
    """The next occurrence of a repeating task, with its checklist and its reminders."""
    from orbit.modules.notifications.reminders import carry_over

    timezone = user_prefs(user).timezone
    today = clock.today(timezone)
    base = task.due_date or today
    moment = next_after(
        task.rrule or "",
        datetime.combine(base, task.due_time or time(0)),
        datetime.combine(max(base, today - timedelta(days=1)), time(23, 59, 59)),
        timezone,
    )
    rule = one_less(dated(task.rrule or "", base))
    if moment is None or rule is None:
        return None
    # One occurrence for each date: undoing and redoing completion must not multiply tasks, also when the next one is done already.
    twins = db.scalars(live(Task, user.id).where(Task.title == task.title, Task.rrule == rule, Task.due_date == moment.date())).all()
    if twins:
        return next((t for t in twins if t.status in OPEN), None)
    keep = {
        "title", "notes", "kind", "priority", "due_time", "duration_min", "location", "estimate_min", "auto_plan",
        "energy", "area_id", "course_id", "component_id", "project_id", "milestone_id", "goal_id", "position", "window",
    }  # fmt: skip
    start = moment.date() - (base - task.start_date) if task.start_date else None
    copy = Task(user_id=user.id, tags=list(task.tags), rrule=rule, due_date=moment.date(), start_date=start, **{k: getattr(task, k) for k in keep})
    db.add(copy)
    db.flush()
    steps = keep - {"due_time", "milestone_id"}
    for sub in db.scalars(live(Task, user.id).where(Task.parent_id == task.id).order_by(Task.position)):
        db.add(Task(user_id=user.id, parent_id=copy.id, milestone_id=copy.milestone_id, tags=list(sub.tags), **{k: getattr(sub, k) for k in steps}))
    carry_over(db, user, task, copy)
    _sync_context(db, copy)
    return copy


def complete(db: Session, user: User, task: Task, status: str = "done", repeat: bool = True) -> CompletionOut:
    if task.status == status:
        return CompletionOut(task=task_out(db, user, task), released_min=0, unblocked=[], undo=ReopenIn())
    before = "doing" if task.status == "doing" else "todo"
    steps = list(db.scalars(live(Task, user.id).where(Task.parent_id == task.id, Task.status.in_(OPEN)).with_only_columns(Task.id)))
    out = finish_task(db, user, task, status, repeat=repeat)
    return CompletionOut(
        task=task_out(db, user, task),
        next_task=task_out(db, user, out.follow_up) if out.follow_up else None,
        released_min=sum(int((b.end_at - b.start_at).total_seconds() // 60) for b in out.released),
        unblocked=_newly_available(db, user, task.id) if status == "done" else [],
        undo=ReopenIn(
            status=before,
            restore=[ReleasedBlock.model_validate(b) for b in out.released],
            remove_task_id=out.follow_up.id if out.follow_up else None,
            subtasks=steps,
            blocks=[b.id for b in out.counted],
            timer=out.timer,
        ),
    )


def _newly_available(db: Session, user: User, done_id: uuid.UUID) -> list[uuid.UUID]:
    children = db.scalars(select(TaskDependency.task_id).where(TaskDependency.depends_on_id == done_id)).all()
    if not children:
        return []
    still = set(
        db.scalars(
            select(TaskDependency.task_id)
            .join(Task, Task.id == TaskDependency.depends_on_id)
            .where(TaskDependency.task_id.in_(children), Task.status.in_(OPEN), Task.deleted_at.is_(None))
        )
    )
    return [c for c in children if c not in still]


def reopen(db: Session, user: User, task: Task, undo: ReopenIn) -> Task:
    task.status = undo.status
    task.completed_at = None
    for sub in db.scalars(live(Task, user.id).where(Task.parent_id == task.id, Task.id.in_(undo.subtasks))):
        sub.status, sub.completed_at = "todo", None
    _sync_context(db, task)
    _plan_again(db, user, undo.restore, {task.id})
    uncount(db, db.scalars(select(PlanBlock).where(PlanBlock.id.in_(undo.blocks), PlanBlock.task_id == task.id, PlanBlock.status == "done")).all())
    if undo.timer:
        resume_timer(db, user, undo.timer, {task.id})
    refresh_spent(db, task.id)
    if undo.remove_task_id:
        extra = db.get(Task, undo.remove_task_id)
        if extra and extra.user_id == user.id and extra.rrule and extra.title == task.title and untouched(db, extra):
            db.delete(extra)
    db.flush()
    return task


def untouched(db: Session, follow_up: Task) -> bool:
    """Whether the next occurrence of a repeating task is still as it appeared. Afterwards it is somebody's work, and an undo leaves it."""
    steps = db.scalars(select(Task).where(Task.parent_id == follow_up.id)).all()
    return follow_up.status in OPEN and all(t.created_at == t.updated_at == follow_up.created_at for t in (follow_up, *steps))


def _plan_again(db: Session, user: User, blocks: Iterable[ReleasedBlock], tasks: set[uuid.UUID]) -> None:
    for b in blocks:
        if b.task_id in tasks and b.end_at > b.start_at and db.get(PlanBlock, b.id) is None:
            db.add(PlanBlock(user_id=user.id, **b.model_dump()))
    db.flush()


def uncount(db: Session, blocks: Iterable[PlanBlock]) -> None:
    """Blocks that were counted as work are planned time again."""
    for b in blocks:
        db.execute(delete(TimeEntry).where(TimeEntry.block_id == b.id, TimeEntry.source == "block"))
        b.status = "planned"
    db.flush()


def delete_tasks(db: Session, user: User, tasks: Iterable[Task]) -> DeletedOut:
    """Move tasks and their subtasks to the trash and free their planned time."""
    now = clock.now()
    ids: list[uuid.UUID] = []
    freed: list[ReleasedBlock] = []
    timer: StoppedTimer | None = None
    queue = list(tasks)
    while queue:
        t = queue.pop()
        if t.deleted_at is not None:
            continue
        t.deleted_at = now
        ids.append(t.id)
        queue += db.scalars(live(Task, user.id).where(Task.parent_id == t.id)).all()
    if ids:
        timer = _end_timer_of(db, user, set(ids))
        # Also the block of this morning: nobody wants to be asked how the work on a deleted task went.
        for b in db.scalars(select(PlanBlock).where(PlanBlock.task_id.in_(ids), PlanBlock.status == "planned")).all():
            freed.append(ReleasedBlock.model_validate(b))
            db.delete(b)
    db.flush()
    return DeletedOut(ids=ids, blocks=freed, timer=timer)


def restore_tasks(db: Session, user: User, gone: RestoreIn) -> list[Task]:
    rows = list(db.scalars(select(Task).where(Task.user_id == user.id, Task.id.in_(gone.ids))))
    back = {t.id for t in rows if t.deleted_at is not None}
    for t in rows:
        t.deleted_at = None
    _plan_again(db, user, gone.blocks, back)
    if gone.timer:
        resume_timer(db, user, gone.timer, back)
    db.flush()
    return rows


def set_dependencies(db: Session, user: User, task: Task, depends_on: Iterable[uuid.UUID]) -> None:
    wanted = list(dict.fromkeys(depends_on))
    for dep in wanted:
        check_ref(db, Task, dep, user.id)
    if task.id in wanted or _reaches(db, wanted, task.id):
        raise OrbitError("dependency_cycle")
    db.execute(delete(TaskDependency).where(TaskDependency.task_id == task.id))
    db.add_all(TaskDependency(task_id=task.id, depends_on_id=d) for d in wanted)
    db.flush()


def _reaches(db: Session, start: list[uuid.UUID], target: uuid.UUID) -> bool:
    """Would following dependencies from `start` lead back to `target`?"""
    seen: set[uuid.UUID] = set()
    frontier = set(start)
    while frontier:
        if target in frontier:
            return True
        seen |= frontier
        rows = db.scalars(select(TaskDependency.depends_on_id).where(TaskDependency.task_id.in_(frontier)))
        frontier = set(rows) - seen
    return False


def log_time(
    db: Session,
    user: User,
    *,
    start: datetime,
    end: datetime,
    source: str,
    task_id: uuid.UUID | None = None,
    habit_id: uuid.UUID | None = None,
    block_id: uuid.UUID | None = None,
) -> TimeEntry | None:
    minutes = round((end - start).total_seconds() / 60)
    if minutes < 1:
        return None
    entry = TimeEntry(
        user_id=user.id, task_id=task_id, habit_id=habit_id, block_id=block_id,
        started_at=start, ended_at=end, minutes=minutes, source=source,
    )  # fmt: skip
    db.add(entry)
    db.flush()
    if task_id:
        refresh_spent(db, task_id)
    return entry


def running_timer(db: Session, user: User) -> TimeEntry | None:
    return db.scalar(
        select(TimeEntry)
        .where(TimeEntry.user_id == user.id, TimeEntry.source == "focus", TimeEntry.ended_at.is_(None))
        .order_by(TimeEntry.started_at.desc())
        .limit(1)
    )


def stop_timer(db: Session, entry: TimeEntry, minutes: int | None = None) -> TimeEntry | None:
    """End a running timer and count its time. None when it had only just begun."""
    block = db.get(PlanBlock, entry.block_id) if entry.block_id else None
    if minutes is None:
        # A timer forgotten overnight is not eleven hours of work.
        longest = max(180, round((block.end_at - block.start_at).total_seconds() / 60) + 60) if block else 180
        minutes = min(round((clock.now() - entry.started_at).total_seconds() / 60), longest)
    if minutes < 1:
        db.delete(entry)
        db.flush()
        return None
    entry.minutes = minutes
    entry.ended_at = entry.started_at + timedelta(minutes=minutes)
    if block and block.status == "planned":
        block.status = "done"
    db.flush()
    if entry.task_id:
        refresh_spent(db, entry.task_id)
    return entry


def _end_timer_of(db: Session, user: User, tasks: set[uuid.UUID]) -> StoppedTimer | None:
    """A timer ends with its task."""
    timer = running_timer(db, user)
    if timer is None or timer.task_id not in tasks:
        return None
    was = StoppedTimer(id=timer.id, task_id=timer.task_id, block_id=timer.block_id, started_at=timer.started_at)
    stop_timer(db, timer)
    return was


def resume_timer(db: Session, user: User, was: StoppedTimer, tasks: set[uuid.UUID]) -> None:
    """Let a timer go on as if it had never been stopped, unless another one is running by now."""
    if was.task_id not in tasks or running_timer(db, user) is not None:
        return
    entry = db.get(TimeEntry, was.id)
    block = db.get(PlanBlock, was.block_id) if was.block_id else None
    block = block if block and block.task_id == was.task_id else None
    if entry is None:  # it had only just begun, so nothing was written down
        entry = TimeEntry(id=was.id, user_id=user.id, task_id=was.task_id, started_at=min(was.started_at, clock.now()), source="focus")
        db.add(entry)
    elif entry.task_id != was.task_id or entry.source != "focus":
        return
    entry.ended_at, entry.minutes, entry.block_id = None, 0, block.id if block else None
    if block and block.status == "done":
        block.status = "planned"
    db.flush()
    refresh_spent(db, was.task_id)


def refresh_spent(db: Session, task_id: uuid.UUID) -> None:
    task = db.get(Task, task_id)
    if task:
        task.spent_min = int(
            db.scalar(select(func.coalesce(func.sum(TimeEntry.minutes), 0)).where(TimeEntry.task_id == task_id)) or 0
        )


# --- ordering --------------------------------------------------------------------------------------


def place_between(db: Session, user: User, model, row, after: uuid.UUID | None, before: uuid.UUID | None) -> None:
    """Fractional ordering: one write per move. Positions are respaced when precision runs out."""
    prev = owned(db, model, after, user.id).position if after else None
    nxt = owned(db, model, before, user.id).position if before else None
    if prev is not None and nxt is not None:
        row.position = (prev + nxt) / 2
        if abs(nxt - prev) < 1e-6:
            _respace(db, user, model, row)
    elif prev is not None:
        row.position = prev + 1
    elif nxt is not None:
        row.position = nxt - 1


def _respace(db: Session, user: User, model, row) -> None:
    stmt = select(model).where(model.user_id == user.id)
    if isinstance(row, Task):
        stmt = stmt.where(Task.project_id == row.project_id)
    for i, r in enumerate(db.scalars(stmt.order_by(model.position, model.created_at)).all(), 1):
        r.position = float(i)


# --- projects --------------------------------------------------------------------------------------


def create_project(db: Session, user: User, data: dict) -> Project:
    from orbit.core.colors import pick_color

    for key in ("area_id", "goal_id", "course_id"):
        if data.get(key):
            check_ref(db, _REFS[key], data[key], user.id)
    used = list(db.scalars(live(Project, user.id).with_only_columns(Project.color)))
    used += list(db.scalars(live(Course, user.id).with_only_columns(Course.color)))
    data["color"] = data.get("color") or pick_color(used)
    data["view"] = data.get("view") or ("map" if data["kind"] == "roadmap" else "board")
    project = Project(
        user_id=user.id,
        columns=default_columns(user_prefs(user).locale),
        position=next_position(db, user, Project),
        **data,
    )
    db.add(project)
    db.flush()
    return project


def update_columns(db: Session, project: Project, columns: list[dict]) -> None:
    ids = [c["id"] for c in columns]
    if len(set(ids)) != len(ids):
        raise OrbitError("duplicate_column", status=422)
    if {"todo", "done"} - {c["status"] for c in columns}:
        # Without a starting and a finishing column tasks would have nowhere to go.
        raise OrbitError("columns_incomplete", status=422)
    project.columns = columns
    for t in db.scalars(select(Task).where(Task.project_id == project.id)):
        if t.column_id not in ids:
            t.column_id = None
        _sync_context(db, t)
