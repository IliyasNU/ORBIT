"""What the model is told with each message: the moment, the settings, what is on the screen and the shape of the workspace."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select

from orbit.core.db import live
from orbit.modules.calendar.service import calendar_events
from orbit.modules.pages.models import Page
from orbit.modules.planner import service as planner
from orbit.modules.rhythm.models import Goal, Habit
from orbit.modules.study.models import Course
from orbit.modules.work import service as work
from orbit.modules.work.models import Project, Task

from .models import Action
from .models import Message as Row
from .schemas import ViewIn
from .tools.base import Ctx, compact, short
from .tools.reading import event_row, task_row

REMIND_AFTER = 6  # messages; by then an earlier summary may have been cut from the conversation

_VIEWED = {"task": Task, "course": Course, "project": Project, "page": Page}


def block(ctx: Ctx, view: ViewIn, earlier: list[Row], conversation_id: uuid.UUID) -> dict[str, Any]:
    """A hidden text block for the beginning of the user's message. It is stored with the message and never rewritten."""
    before = [b for row in earlier if row.role == "user" for b in row.content if b.get("hidden")]
    known: dict[str, str] = {}
    for b in before:
        known |= b.get("reported", {})
    actions = ctx.db.scalars(select(Action).where(Action.conversation_id == conversation_id).order_by(Action.created_at)).all()
    news = [a for a in actions if a.status != known.get(str(a.id), "pending")]
    summary = workspace(ctx)
    digest = hashlib.sha256(json.dumps(summary, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
    # Repeated only when it has changed or was long ago, which keeps conversations short.
    repeat = not before or before[-1].get("digest") != digest or not any(b.get("summary", True) for b in before[-REMIND_AFTER:])
    data = {
        "now": f"{ctx.now:%A, %Y-%m-%d %H:%M}",
        "timezone": ctx.prefs.timezone,
        "language": ctx.pick("Russian", "English"),
        "week_starts_on": "Monday" if ctx.prefs.week_start == 1 else "Sunday",
        "looking_at": viewed(ctx, view),
        "decisions_since_last_message": [compact({"card": a.preview.get("title"), "decision": a.status, "error": a.error}) for a in news],
        "workspace": summary if repeat else None,
    }
    # Escaped so that a title cannot close the block and continue as if it were outside of it.
    text = json.dumps(compact(data), ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e")
    return {
        "type": "text", "hidden": True, "text": f"<context>\n{text}\n</context>", "digest": digest, "summary": repeat,
        "reported": {str(a.id): a.status for a in news},
    }  # fmt: skip


def viewed(ctx: Ctx, view: ViewIn) -> dict[str, Any]:
    out: dict[str, Any] = {"screen": view.route.split("?")[0], "date": str(view.date) if view.date else None}
    for name, model in _VIEWED.items():
        id_ = getattr(view, f"{name}_id")
        row = ctx.db.get(model, id_) if id_ else None
        if row is None or row.user_id != ctx.user.id or row.deleted_at is not None:
            continue
        out[name] = task_row(ctx, work.task_out(ctx.db, ctx.user, row)) if name == "task" else {"id": short(row.id), "title": row.title}
    return out


def workspace(ctx: Ctx) -> dict[str, Any]:
    db, user = ctx.db, ctx.user
    open_tasks = live(Task, user.id).where(Task.status.in_(work.OPEN), Task.parent_id.is_(None))
    soon = open_tasks.where(Task.due_date >= ctx.today, Task.due_date <= ctx.today + timedelta(days=7))
    due = db.scalars(soon.order_by(Task.due_date, Task.due_time.nulls_last()).limit(8)).all()
    lo, hi = ctx.bounds(ctx.today)
    courses = db.scalars(live(Course, user.id).where(Course.archived.is_(False)).order_by(Course.position).limit(15))
    projects = db.scalars(live(Project, user.id).where(Project.status == "active").order_by(Project.position).limit(15))
    return compact(
        {
            "open_tasks": db.scalar(select(func.count()).select_from(open_tasks.subquery())),
            "date_has_passed": db.scalar(select(func.count()).select_from(open_tasks.where(Task.due_date < ctx.today).subquery())),
            "due_within_a_week": [{"id": short(t.id), "title": t.title, "due": str(t.due_date), "in": ctx.group(t)} for t in due],
            "today": [event_row(ctx, e) for e in calendar_events(db, user, lo, hi)][:12],
            "courses": [{"id": short(c.id), "title": c.title, "code": c.code} for c in courses],
            "projects": [{"id": short(p.id), "title": p.title, "kind": p.kind} for p in projects],
            "goals": list(db.scalars(live(Goal, user.id).where(Goal.status == "active").with_only_columns(Goal.title).limit(8))),
            "habits": list(db.scalars(live(Habit, user.id).where(Habit.paused.is_(False)).with_only_columns(Habit.title).limit(12))),
            "plan": planner.plan_status(db, user).suggestion.replace("none", "in order"),
        }
    )
