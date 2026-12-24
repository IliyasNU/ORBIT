"""Everything the interface needs at start, in one request."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from orbit.core import clock
from orbit.core.db import live
from orbit.core.deps import Db, Me
from orbit.modules.accounts.router import UserOut, user_out
from orbit.modules.accounts.service import prefs as user_prefs
from orbit.modules.accounts.service import touch_activity
from orbit.modules.areas.models import Area
from orbit.modules.areas.router import AreaOut
from orbit.modules.calendar.models import Event
from orbit.modules.notifications.models import Notification
from orbit.modules.notifications.service import catch_up
from orbit.modules.pages.models import Page
from orbit.modules.planner.schemas import ProposalOut
from orbit.modules.planner.service import auto_repair, proposal_out
from orbit.modules.rhythm.models import Goal, Habit
from orbit.modules.study.models import Course, Term
from orbit.modules.study.router import list_courses
from orbit.modules.study.schemas import CourseOut, TermOut
from orbit.modules.work.models import Project, Task
from orbit.modules.work.router import list_projects
from orbit.modules.work.schemas import ProjectOut

router = APIRouter(prefix="/api", tags=["home"])


class OpenOut(BaseModel):
    user: UserOut
    now: datetime
    areas: list[AreaOut]
    terms: list[TermOut]
    courses: list[CourseOut]
    projects: list[ProjectOut]
    unread: int
    empty: bool = Field(description="Nothing has been created yet")
    repaired: ProposalOut | None = Field(None, description="A small plan repair that autopilot has just applied")


@router.post("/open")
def open_app(user: Me, db: Db) -> OpenOut:
    touch_activity(db, user)
    repaired = auto_repair(db, user)
    now = clock.now()
    catch_up(db, user, now)
    db.commit()
    return OpenOut(
        user=user_out(user),
        now=now,
        areas=[AreaOut.model_validate(a) for a in db.scalars(select(Area).where(Area.user_id == user.id).order_by(Area.position, Area.created_at))],
        terms=[TermOut.model_validate(t) for t in db.scalars(select(Term).where(Term.user_id == user.id).order_by(Term.start_date.desc()))],
        courses=list_courses(user, db),
        projects=list_projects(user, db),
        unread=db.scalar(
            select(func.count()).select_from(Notification).where(
                Notification.user_id == user.id, Notification.read_at.is_(None), Notification.deliver_at <= now
            )
        ) or 0,
        empty=not any(
            db.scalar(select(m.id).where(m.user_id == user.id).limit(1)) for m in (Task, Course, Project, Event, Page, Habit, Goal)
        ),
        repaired=proposal_out(repaired) if repaired else None,
    )  # fmt: skip


# --- trash -----------------------------------------------------------------------------------------

_TRASH: dict[str, Any] = {"task": Task, "course": Course, "project": Project, "event": Event, "goal": Goal, "habit": Habit, "page": Page}


class TrashItem(BaseModel):
    type: Literal["task", "course", "project", "event", "goal", "habit", "page"]
    id: uuid.UUID
    title: str
    deleted_at: datetime
    purge_on: date


@router.get("/trash")
def list_trash(user: Me, db: Db) -> list[TrashItem]:
    """Deleted items, newest first. Contents of a deleted course, project or page are not listed separately."""
    from orbit.modules.notifications.cleanup import KEEP

    containers = {
        m.id: m.deleted_at
        for model in (Course, Project, Page)
        for m in db.scalars(select(model).where(model.user_id == user.id, model.deleted_at.is_not(None)))
    }
    out = []
    tz = clock.zone(user_prefs(user).timezone)
    for name, model in _TRASH.items():
        rows = db.scalars(
            select(model).where(model.user_id == user.id, model.deleted_at.is_not(None)).order_by(model.deleted_at.desc()).limit(300)
        )
        for r in rows:
            parents = [getattr(r, k, None) for k in ("course_id", "project_id", "parent_id")]
            if any(p in containers and containers[p] == r.deleted_at for p in parents if p):
                continue
            if name == "task" and r.parent_id and (p := db.get(Task, r.parent_id)) and p.deleted_at == r.deleted_at:
                continue
            out.append(TrashItem(type=name, id=r.id, title=r.title, deleted_at=r.deleted_at,
                                 purge_on=(r.deleted_at + KEEP).astimezone(tz).date()))  # type: ignore[arg-type]  # fmt: skip
    return sorted(out, key=lambda i: i.deleted_at, reverse=True)


class TrashRef(BaseModel):
    type: Literal["task", "course", "project", "event", "goal", "habit", "page"]
    id: uuid.UUID


@router.post("/trash/purge", status_code=204)
def purge_trash(user: Me, db: Db, body: list[TrashRef] | None = None) -> None:
    """Permanently delete the given items, or everything in the trash."""
    if body:
        for ref in body:
            model = _TRASH[ref.type]
            row = db.scalar(select(model).where(model.user_id == user.id, model.id == ref.id, model.deleted_at.is_not(None)))
            if row:
                db.delete(row)
    else:
        for model in _TRASH.values():
            for row in db.scalars(select(model).where(model.user_id == user.id, model.deleted_at.is_not(None))):
                db.delete(row)
            db.flush()
    db.commit()


__all__ = ["live", "router"]
