from __future__ import annotations

import hashlib
import uuid
from collections import Counter, defaultdict
from collections.abc import Sequence
from datetime import date, datetime, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from orbit.core import clock
from orbit.core.db import check_ref, live, owned
from orbit.core.errors import Conflict, OrbitError
from orbit.modules.accounts.models import User
from orbit.modules.accounts.service import prefs as user_prefs
from orbit.modules.calendar.service import calendar_events
from orbit.modules.rhythm.models import Habit, HabitLog
from orbit.modules.study.models import Course
from orbit.modules.work import service as work
from orbit.modules.work.models import Project, Task
from orbit.modules.work.schemas import ReopenIn
from orbit.planning import engine

from .inputs import Inputs, build_rules, collect
from .models import PlanBlock, Proposal, TimeEntry
from .schemas import (
    BlockDoneOut,
    BlockOut,
    DraftBlockPatch,
    FocusOut,
    FocusStopped,
    ForecastOut,
    Issue,
    PlanStatus,
    ProposalOut,
    ProposeIn,
    TimeEntryOut,
    WeekLoadOut,
)

GRACE = timedelta(minutes=5)


# --- reading blocks --------------------------------------------------------------------------------


def blocks_out(db: Session, user: User, blocks: Sequence[PlanBlock]) -> list[BlockOut]:
    if not blocks:
        return []
    tasks = {t.id: t for t in db.scalars(select(Task).where(Task.id.in_({b.task_id for b in blocks if b.task_id})))}
    habits = {h.id: h for h in db.scalars(select(Habit).where(Habit.id.in_({b.habit_id for b in blocks if b.habit_id})))}
    colors = {c.id: c.color for c in db.scalars(select(Course).where(Course.user_id == user.id))}
    colors |= {p.id: p.color for p in db.scalars(select(Project).where(Project.user_id == user.id))}
    out = []
    for b in blocks:
        t, h = tasks.get(b.task_id), habits.get(b.habit_id)
        o = BlockOut.model_validate(b)
        if t:
            o.title, o.kind, o.course_id, o.project_id, o.area_id = t.title, t.kind, t.course_id, t.project_id, t.area_id
            o.color = colors.get(t.course_id) or colors.get(t.project_id)
            o.task_done = t.status == "done"
            o.due_date = t.due_date
        elif h:
            o.title, o.kind, o.color, o.area_id = h.title, "habit", h.color, h.area_id
        out.append(o)
    return out


def blocks_between(db: Session, user: User, lo: datetime, hi: datetime) -> list[PlanBlock]:
    return list(
        db.scalars(
            select(PlanBlock)
            .where(PlanBlock.user_id == user.id, PlanBlock.end_at > lo, PlanBlock.start_at < hi)
            .order_by(PlanBlock.start_at)
        )
    )


# --- proposals -------------------------------------------------------------------------------------


def _weekly_shortfall(result: engine.Plan, data: Inputs) -> dict[str, tuple[int, int]]:
    """Protected time that found its place and the amount the projects are meant to get, for projects that come up short."""
    lanes = {w.id: w.weekly for w in data.work if w.weekly}
    placed: dict[str, int] = defaultdict(int)
    for b in result.blocks:
        if b.item in lanes:
            placed[lanes[b.item]] += int((b.end - b.start).total_seconds()) // 60
    for span, item in data.pinned:
        if item.weekly:
            placed[item.weekly] += span.minutes
    missing: dict[str, int] = defaultdict(int)
    for u in result.unplaced:
        if u.reason == "no_free_time" and u.item in lanes:
            missing[lanes[u.item]] += u.minutes
    weeks = Counter(d.day.isocalendar()[:2] for d in result.days)
    out = {}
    for pid, minutes in missing.items():
        # A week that is only partly in view counts for its share, and nobody is owed more than there is work.
        share = sum(min(1.0, n / 7) for n in weeks.values()) * data.weekly[pid]
        out[pid] = (placed[pid], round(min(share, placed[pid] + minutes) / 30) * 30)
    return out


def propose(db: Session, user: User, body: ProposeIn, *, capacity: dict[date, float] | None = None) -> Proposal:
    prefs = user_prefs(user)
    days = body.days or prefs.planning.horizon_days
    now = clock.now()
    tz = clock.zone(prefs.timezone)
    data = collect(
        db, user, days=days, intensity=body.intensity, capacity=capacity, skip=set(body.skip_task_ids)
    )
    result = engine.plan(
        now=now.astimezone(tz), days=days, rules=data.rules, work=data.work, routines=data.routines,
        busy=data.busy, existing=data.existing, pinned=data.pinned,
        keep=not (body.rebuild or body.intensity != "normal" or capacity),
    )  # fmt: skip

    colors = {c.id: c.color for c in db.scalars(live(Course, user.id))}
    colors |= {p.id: p.color for p in db.scalars(live(Project, user.id))}
    names = {str(k): v for k, v in db.execute(select(Project.id, Project.title).where(Project.user_id == user.id))}

    rows, used = [], set()
    counts = {"new": 0, "moved": 0, "kept": 0}
    for i, b in enumerate(result.blocks):
        old = data.blocks.get(b.existing_id) if b.existing_id else None
        if old:
            used.add(b.existing_id)
        change = "new" if not old else "kept" if (old.start_at == b.start and old.end_at == b.end) else "moved"
        counts[change] += 1
        t, h = data.tasks.get(b.item), data.habits.get(b.item)
        reasons = [{**r, "name": names.get(r["name"], "")} if r["code"] == "weekly" else r for r in b.reasons]
        rows.append(
            {
                "key": f"b{i}",
                "block_id": b.existing_id if old else None,
                "task_id": b.item if t else None,
                "habit_id": b.item if h else None,
                "title": b.title,
                "start_at": b.start.isoformat(),
                "end_at": b.end.isoformat(),
                "change": change,
                "from_start": old.start_at.isoformat() if old and change == "moved" else None,
                "from_end": old.end_at.isoformat() if old and change == "moved" else None,
                "pinned": False,
                "reasons": reasons,
                "kind": t.kind if t else "habit",
                "course_id": str(t.course_id) if t and t.course_id else None,
                "project_id": str(t.project_id) if t and t.project_id else None,
                "due_date": t.due_date.isoformat() if t and t.due_date else None,
                "color": (colors.get(t.course_id) or colors.get(t.project_id)) if t else (h.color if h else None),
            }
        )
    movable = {e.id for e in data.existing}
    gone = [data.blocks[i] for i in movable - used]
    titles = {b.id: o.title for b, o in zip(gone, blocks_out(db, user, gone), strict=True)}
    removed = [
        {"title": titles[b.id], "start_at": b.start_at.isoformat(), "end_at": b.end_at.isoformat()}
        for b in sorted(gone, key=lambda b: b.start_at)
    ]
    task_rows = [r for r in rows if r["task_id"]]
    # Only missed promises are worth mentioning: deadlines that cannot be met and protected time that is too large.
    # Work without a date that simply waits for a later week is normal.
    unplaced = [
        {
            "task_id": u.item, "title": u.title, "minutes": u.minutes, "reason": u.reason,
            "due": u.due.isoformat() if u.due else None,
            "course_id": str(data.tasks[u.item].course_id) if data.tasks[u.item].course_id else None,
            "project_id": str(data.tasks[u.item].project_id) if data.tasks[u.item].project_id else None,
        }
        for u in result.unplaced
        if u.reason == "no_time_before_due" and data.tasks[u.item].due_date
    ]  # fmt: skip
    unplaced += [
        {"task_id": None, "project_id": pid, "course_id": None, "title": names.get(pid, ""), "minutes": wanted - placed, "planned": placed,
         "reason": "weekly", "due": None}
        for pid, (placed, wanted) in _weekly_shortfall(result, data).items()
        if wanted - placed >= 60
    ]
    proposal = Proposal(
        user_id=user.id,
        trigger=body.trigger,
        start_date=result.days[0].day,
        end_date=result.days[-1].day,
        blocks=rows,
        unplaced=unplaced,
        days=[
            {"day": d.day.isoformat(), "capacity": d.capacity, "focus": d.focus, "fixed": d.fixed, "free": d.free}
            for d in result.days
        ],
        summary={
            **counts,
            "removed": removed,
            "focus_min": sum(_minutes(r) for r in task_rows),
            "tasks": len({r["task_id"] for r in task_rows}),
            "intensity": body.intensity,
        },
    )
    # Only one draft at a time: an older one describes a plan that no longer matches reality.
    for old_draft in db.scalars(select(Proposal).where(Proposal.user_id == user.id, Proposal.status == "draft")):
        old_draft.status = "discarded"
    db.add(proposal)
    db.flush()
    return proposal


def _minutes(row: dict) -> int:
    return int((datetime.fromisoformat(row["end_at"]) - datetime.fromisoformat(row["start_at"])).total_seconds() // 60)


def edit_draft(db: Session, user: User, proposal: Proposal, key: str, patch: DraftBlockPatch) -> Proposal:
    if proposal.status != "draft":
        raise Conflict("proposal_closed")
    rows = [dict(r) for r in proposal.blocks]
    row = next((r for r in rows if r["key"] == key), None)
    if row is None:
        raise OrbitError("not_found", status=404)
    if patch.remove:
        rows.remove(row)
    else:
        start = patch.start_at or datetime.fromisoformat(row["start_at"])
        end = patch.end_at or start + timedelta(minutes=_minutes(row))
        if end <= start:
            raise OrbitError("invalid_range", status=422)
        row.update(start_at=start.isoformat(), end_at=end.isoformat(), pinned=True)
        if row["change"] == "kept":
            row["change"] = "moved"
        rows.sort(key=lambda r: datetime.fromisoformat(r["start_at"]))
    tz = clock.zone(user_prefs(user).timezone)
    focus: dict[str, int] = defaultdict(int)
    for r in rows:
        if r["task_id"]:
            focus[datetime.fromisoformat(r["start_at"]).astimezone(tz).date().isoformat()] += _minutes(r)
    proposal.blocks = rows
    proposal.days = [{**d, "focus": focus.get(d["day"], 0)} for d in proposal.days]
    proposal.summary = {**proposal.summary, "focus_min": sum(focus.values())}
    db.flush()
    return proposal


def apply(db: Session, user: User, proposal: Proposal) -> Proposal:
    """Replace the movable part of the plan. Anything that became impossible meanwhile is skipped."""
    if proposal.status != "draft":
        raise Conflict("proposal_closed")
    prefs = user_prefs(user)
    tz = clock.zone(prefs.timezone)
    now = clock.now()
    lo = max(now, clock.at(proposal.start_date, time.min, tz))
    hi = clock.at(proposal.end_date + timedelta(days=1), time.min, tz)

    current = db.scalars(
        select(PlanBlock).where(
            PlanBlock.user_id == user.id, PlanBlock.status == "planned", PlanBlock.start_at >= lo, PlanBlock.start_at < hi
        )
    ).all()
    movable = {b.id: b for b in current if not b.pinned}
    fixed = [(b.start_at, b.end_at) for b in current if b.pinned]
    fixed += [(e.start_at, e.end_at) for e in calendar_events(db, user, lo, hi) if e.busy]
    open_tasks = set(
        db.scalars(live(Task, user.id).with_only_columns(Task.id).where(Task.status.in_(work.OPEN)))
    )
    live_habits = set(db.scalars(live(Habit, user.id).with_only_columns(Habit.id)))

    previous = [_snapshot(b) for b in movable.values()]
    created: list[str] = []
    applied = skipped = 0
    keep: set[uuid.UUID] = set()
    for r in proposal.blocks:
        start, end = datetime.fromisoformat(r["start_at"]), datetime.fromisoformat(r["end_at"])
        task_id = uuid.UUID(r["task_id"]) if r["task_id"] else None
        habit_id = uuid.UUID(r["habit_id"]) if r["habit_id"] else None
        alive = task_id in open_tasks if task_id else habit_id in live_habits
        clash = any(start < b and end > a for a, b in fixed) and not r["pinned"]
        if not alive or clash or start < now - GRACE:
            skipped += 1
            continue
        applied += 1
        row = movable.get(uuid.UUID(r["block_id"])) if r["block_id"] else None
        if row is None:
            row = PlanBlock(user_id=user.id, id=uuid.uuid4(), task_id=task_id, habit_id=habit_id)
            db.add(row)
            created.append(str(row.id))
        row.start_at, row.end_at, row.reasons = start, end, r["reasons"]
        row.pinned = bool(r["pinned"])
        keep.add(row.id)
    for i, b in movable.items():
        if i not in keep:
            db.delete(b)

    # Blocks from the past that were never confirmed are history now, not a to-do.
    day_start = clock.at(now.astimezone(tz).date(), time.min, tz)
    for b in db.scalars(
        select(PlanBlock).where(
            PlanBlock.user_id == user.id, PlanBlock.status == "planned", PlanBlock.end_at <= day_start
        )
    ):
        previous.append(_snapshot(b))
        b.status = "missed"

    proposal.status = "applied"
    proposal.decided_at = now
    proposal.previous = [*previous, *({"id": i, "created": True} for i in created)]
    proposal.summary = {**proposal.summary, "applied": applied, "skipped": skipped}
    db.flush()
    return proposal


def _snapshot(b: PlanBlock) -> dict:
    return {
        "id": str(b.id), "task_id": str(b.task_id) if b.task_id else None,
        "habit_id": str(b.habit_id) if b.habit_id else None, "title": b.title, "start_at": b.start_at.isoformat(),
        "end_at": b.end_at.isoformat(), "status": b.status, "pinned": b.pinned, "reasons": b.reasons,
    }  # fmt: skip


def undo(db: Session, user: User, proposal: Proposal) -> Proposal:
    """Return to the plan as it was before applying. Work confirmed since then is left alone."""
    # A later plan was built on this one: bringing back what was there before it would leave a mixture of both.
    later = select(Proposal.id).where(Proposal.user_id == user.id, Proposal.status == "applied", Proposal.decided_at > proposal.decided_at)
    if proposal.status != "applied" or db.scalar(later.limit(1)):
        raise Conflict("proposal_closed")
    open_tasks = set(db.scalars(live(Task, user.id).with_only_columns(Task.id).where(Task.status.in_(work.OPEN))))
    live_habits = set(db.scalars(live(Habit, user.id).with_only_columns(Habit.id)))
    for r in proposal.previous:
        row = db.get(PlanBlock, uuid.UUID(r["id"]))
        if row and row.user_id != user.id:
            continue
        if r.get("created"):
            if row and row.status == "planned":
                db.delete(row)
            continue
        if row and row.status in ("done", "skipped"):
            continue
        task_id = uuid.UUID(r["task_id"]) if r["task_id"] else None
        habit_id = uuid.UUID(r["habit_id"]) if r["habit_id"] else None
        if (task_id and task_id not in open_tasks) or (habit_id and habit_id not in live_habits):
            continue
        if row is None:
            row = PlanBlock(id=uuid.UUID(r["id"]), user_id=user.id, task_id=task_id, habit_id=habit_id)
            db.add(row)
        row.title, row.status, row.pinned, row.reasons = r["title"], r["status"], r["pinned"], r["reasons"]
        row.start_at, row.end_at = datetime.fromisoformat(r["start_at"]), datetime.fromisoformat(r["end_at"])
    proposal.status = "undone"
    proposal.decided_at = clock.now()
    db.flush()
    return proposal


def proposal_out(p: Proposal) -> ProposalOut:
    return ProposalOut.model_validate(
        {k: getattr(p, k) for k in ("id", "status", "trigger", "start_date", "end_date", "created_at", "blocks",
                                    "unplaced", "days", "summary")}
    )  # fmt: skip


# --- plan health -----------------------------------------------------------------------------------


def plan_status(db: Session, user: User) -> PlanStatus:
    """What drifted from the plan since it was made. Quiet by design: only things worth acting on."""
    prefs = user_prefs(user)
    tz = clock.zone(prefs.timezone)
    now = clock.now()
    day_start = clock.at(now.astimezone(tz).date(), time.min, tz)
    horizon = now + timedelta(days=prefs.planning.horizon_days)

    future = db.scalars(
        select(PlanBlock)
        .where(PlanBlock.user_id == user.id, PlanBlock.status == "planned", PlanBlock.end_at > now)
        .order_by(PlanBlock.start_at)
    ).all()
    last = db.scalar(
        select(Proposal)
        .where(Proposal.user_id == user.id, Proposal.status == "applied")
        .order_by(Proposal.decided_at.desc())
        .limit(1)
    )
    issues: list[Issue] = []

    missed = db.execute(
        select(PlanBlock, Task)
        .join(Task, Task.id == PlanBlock.task_id)
        .where(
            PlanBlock.user_id == user.id, PlanBlock.status == "planned", PlanBlock.end_at <= day_start,
            PlanBlock.end_at > day_start - timedelta(days=21), Task.status.in_(work.OPEN), Task.deleted_at.is_(None),
        )
    ).all()  # fmt: skip
    for b, t in missed:
        issues.append(Issue(code="missed", title=t.title, task_id=t.id, block_id=b.id, minutes=_block_minutes(b)))

    if future:
        events = [e for e in calendar_events(db, user, now, future[-1].end_at) if e.busy]
        names = {o.id: o.title for o in blocks_out(db, user, future)}
        for b in future:
            if any(b.start_at < e.end_at and b.end_at > e.start_at for e in events):
                issues.append(Issue(code="conflict", title=names[b.id], task_id=b.task_id, block_id=b.id, minutes=_block_minutes(b)))

    known = {u["task_id"] for u in (last.unplaced if last else []) if u["task_id"]}
    known |= {str(i.task_id) for i in issues}  # already explained by a missed or conflicting block
    if future or last:
        near = live(Task, user.id).where(
            Task.status.in_(work.OPEN), Task.auto_plan, Task.parent_id.is_(None),
            Task.due_date.is_not(None), Task.due_date >= now.astimezone(tz).date(),
            Task.due_date <= min(horizon, now + timedelta(days=7)).astimezone(tz).date(),
        )  # fmt: skip
        for t in work.tasks_out(db, user, db.scalars(near).all()):
            gap = t.expected_min - t.spent_min - t.planned_min
            if t.on_day and t.due_time:
                continue  # it stands on the calendar by itself
            if gap >= (10 if t.on_day else 20) and str(t.id) not in known and not t.blocked:
                issues.append(Issue(code="uncovered", title=t.title, task_id=t.id, minutes=gap, due=t.due_date))

    suggestion = "none"
    if prefs.planning.autopilot != "off":
        if issues:
            suggestion = "repair"
        elif not future and _has_work(db, user):
            suggestion = "first" if last is None else "repair"
    digest = hashlib.sha256(
        "|".join(sorted(f"{i.code}:{i.task_id}:{i.block_id}" for i in issues)).encode() + suggestion.encode()
    ).hexdigest()[:16]
    return PlanStatus(
        has_plan=bool(future),
        planned_until=max((b.end_at for b in future), default=now).astimezone(tz).date() if future else None,
        suggestion=suggestion,  # type: ignore[arg-type]
        issues=issues,
        signature=digest,
        last_applied_id=last.id if last else None,
    )


def _has_work(db: Session, user: User) -> bool:
    return (
        db.scalar(live(Task, user.id).with_only_columns(Task.id).where(Task.status.in_(work.OPEN), Task.auto_plan).limit(1))
        is not None
    )


def _block_minutes(b: PlanBlock) -> int:
    return int((b.end_at - b.start_at).total_seconds() // 60)


def auto_repair(db: Session, user: User) -> Proposal | None:
    """With autopilot on, small drifts are fixed quietly. The user is told and can undo it."""
    prefs = user_prefs(user)
    if prefs.planning.autopilot != "auto" or user.away_since is not None:
        return None
    status = plan_status(db, user)
    if status.suggestion != "repair" or not status.has_plan:
        return None
    proposal = propose(db, user, ProposeIn(trigger="repair"))
    if not (proposal.summary["new"] or proposal.summary["moved"] or proposal.summary["removed"]):
        proposal.status = "discarded"
        return None
    return apply(db, user, proposal)


# --- blocks and time -------------------------------------------------------------------------------


def complete_block(db: Session, user: User, block: PlanBlock, minutes: int | None, complete_task: bool) -> BlockDoneOut:
    """The work of a block has been done. The answer carries what takes it back, also when a small thing was finished by it."""
    tz = clock.zone(user_prefs(user).timezone)
    task = owned(db, Task, block.task_id, user.id, deleted=True) if block.task_id else None
    undo = ReopenIn(status=task.status) if task and task.status in work.OPEN else None  # type: ignore[arg-type]
    counted: TimeEntry | None = None
    if block.status != "done":
        end = block.start_at + timedelta(minutes=minutes) if minutes else block.end_at
        timer = work.running_timer(db, user)
        if timer and timer.block_id == block.id:
            # A timer that was running for this block knows better than the plan how long it took.
            counted = work.stop_timer(db, timer, minutes)
            if undo and counted:
                undo.timer = counted.id
        elif task or block.habit_id:
            counted = work.log_time(
                db, user, task_id=block.task_id, habit_id=block.habit_id, block_id=block.id, start=block.start_at, end=end, source="block"
            )
        block.status = "done"
        if task and task.status == "todo":
            work.update_task(db, user, task, {"status": "doing"})
        if block.habit_id:
            set_habit_log(db, user, block.habit_id, block.start_at.astimezone(tz).date(), "done")
    if task:
        # The call has been made, the plants are watered: nobody wants to say it twice.
        small = work.is_errand(task) and task.spent_min >= work.expected_minutes(task, user_prefs(user))
        if task.status in work.OPEN and task.deleted_at is None and (complete_task or small):
            more = work.complete(db, user, task).undo
            undo = more.model_copy(update={"status": undo.status, "timer": undo.timer}) if undo else more
    db.flush()
    return BlockDoneOut(**blocks_out(db, user, [block])[0].model_dump(), minutes=counted.minutes if counted else 0, undo=undo)


def reopen_block(db: Session, user: User, block: PlanBlock, undo: ReopenIn | None = None) -> PlanBlock:
    """Take back "done" or "skipped": the logged time disappears again, and what the block had finished is open again."""
    work.uncount(db, [block])
    if block.habit_id:
        tz = clock.zone(user_prefs(user).timezone)
        set_habit_log(db, user, block.habit_id, block.start_at.astimezone(tz).date(), None)
    task = db.get(Task, block.task_id) if block.task_id else None
    if task and undo:
        work.reopen(db, user, task, undo)
    elif task:
        work.refresh_spent(db, task.id)
    return block


def set_habit_log(db: Session, user: User, habit_id: uuid.UUID, day: date, status: str | None) -> None:
    row = db.scalar(select(HabitLog).where(HabitLog.habit_id == habit_id, HabitLog.day == day))
    if status is None:
        if row:
            db.delete(row)
    elif row:
        row.status = status
    else:
        db.add(HabitLog(user_id=user.id, habit_id=habit_id, day=day, status=status))
    db.flush()


def focus_out(db: Session, user: User) -> FocusOut:
    entry = work.running_timer(db, user)
    if entry is None:
        return FocusOut(entry=None)
    task = db.get(Task, entry.task_id) if entry.task_id else None
    block = db.get(PlanBlock, entry.block_id) if entry.block_id else None
    return FocusOut(
        entry=TimeEntryOut.model_validate(entry),
        task=work.task_out(db, user, task) if task else None,
        block=blocks_out(db, user, [block])[0] if block else None,
    )


def start_focus(db: Session, user: User, task_id: uuid.UUID | None, block_id: uuid.UUID | None) -> FocusOut:
    block = owned(db, PlanBlock, block_id, user.id) if block_id else None
    task_id = task_id or (block.task_id if block else None)
    if task_id is None:
        raise OrbitError("focus_needs_task", status=422)
    task = owned(db, Task, task_id, user.id)
    stop_focus(db, user, None, False)
    now = clock.now()
    if block is None:
        # Attach the session to a block that is already on the calendar around this moment.
        block = db.scalar(
            select(PlanBlock)
            .where(
                PlanBlock.task_id == task.id, PlanBlock.status == "planned",
                PlanBlock.start_at <= now + timedelta(minutes=30), PlanBlock.end_at > now,
            )
            .order_by(PlanBlock.start_at)
            .limit(1)
        )  # fmt: skip
    if task.status != "doing":
        work.update_task(db, user, task, {"status": "doing"})
    db.add(TimeEntry(user_id=user.id, task_id=task.id, block_id=block.id if block else None, started_at=now, source="focus"))
    db.flush()
    return focus_out(db, user)


def stop_focus(db: Session, user: User, minutes: int | None, complete_task: bool) -> FocusStopped:
    timer = work.running_timer(db, user)
    if timer is None:
        return FocusStopped()
    task = db.get(Task, timer.task_id) if timer.task_id else None
    entry = work.stop_timer(db, timer, minutes)
    undo = None
    if complete_task and task and task.deleted_at is None and task.status in work.OPEN:
        undo = work.complete(db, user, task).undo
    return FocusStopped(task_id=task.id if task else None, entry=TimeEntryOut.model_validate(entry) if entry else None, undo=undo)


# --- semester outlook ------------------------------------------------------------------------------


def forecast(db: Session, user: User, until: date | None) -> ForecastOut:
    from orbit.modules.study.service import current_term

    prefs = user_prefs(user)
    tz = clock.zone(prefs.timezone)
    now = clock.now()
    today = now.astimezone(tz).date()
    term = current_term(db, user)
    end = until or (term.end_date if term and term.end_date > today else today + timedelta(weeks=12))
    end = min(max(end, today + timedelta(days=6)), today + timedelta(weeks=30))
    data = collect(db, user, days=(end - today).days + 1)
    # Pinned time was subtracted for planning; the outlook needs the full remaining effort.
    pinned: dict[str, int] = defaultdict(int)
    for span, w in data.pinned:
        pinned[w.id] += span.minutes
    for w in data.work:
        w.minutes += pinned.get(w.id, 0)
    weeks = engine.forecast(
        now=now.astimezone(tz), until=end, rules=build_rules(prefs), work=data.work, busy=data.busy, weekly=data.weekly
    )
    due = db.scalars(
        live(Task, user.id)
        .where(Task.due_date >= today - timedelta(days=today.weekday()), Task.due_date <= end, Task.status != "dropped")
        .order_by(Task.due_date, Task.due_time.nulls_last())
    ).all()
    out = []
    for w in weeks:
        ids = [t.id for t in due if w.week <= t.due_date <= w.week + timedelta(days=6)]  # type: ignore[operator]
        out.append(WeekLoadOut(week=w.week, capacity=w.capacity, demand=w.demand, fixed=w.fixed, norms=w.norms, by_group=w.by_group, deadlines=ids))
    return ForecastOut(until=end, weeks=out, flexible=sorted(data.weekly), tasks=work.tasks_out(db, user, due))


def entries_for(db: Session, user: User, task_id: uuid.UUID) -> list[TimeEntry]:
    check_ref(db, Task, task_id, user.id)
    return list(
        db.scalars(
            select(TimeEntry)
            .where(TimeEntry.task_id == task_id, TimeEntry.ended_at.is_not(None))
            .order_by(TimeEntry.started_at.desc())
        )
    )


def focus_minutes(db: Session, user: User, lo: datetime, hi: datetime) -> int:
    return int(
        db.scalar(
            select(func.coalesce(func.sum(TimeEntry.minutes), 0)).where(
                TimeEntry.user_id == user.id, TimeEntry.task_id.is_not(None),
                TimeEntry.started_at >= lo, TimeEntry.started_at < hi,
            )
        )
        or 0
    )  # fmt: skip
