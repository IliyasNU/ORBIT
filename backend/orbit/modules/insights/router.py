from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Query

from orbit.core import clock
from orbit.core.db import live, owned
from orbit.core.deps import Db, Me
from orbit.core.errors import OrbitError
from orbit.modules.accounts.service import prefs as user_prefs
from orbit.modules.accounts.service import update_prefs
from orbit.modules.pages.models import Page
from orbit.modules.rhythm.models import Habit
from orbit.modules.study.models import Course
from orbit.modules.work.models import Project, Task
from orbit.modules.work.service import OPEN

from . import service
from .schemas import InsightsOut, RecommendationAction, ReviewNote, ReviewOut

router = APIRouter(prefix="/api", tags=["insights"])


@router.get("/insights")
def get_insights(user: Me, db: Db, weeks: int = Query(4, ge=1, le=26)) -> InsightsOut:
    return service.insights(db, user, weeks)


@router.post("/insights/apply")
def apply_recommendation(body: RecommendationAction, user: Me, db: Db) -> dict[str, int]:
    """Carry out a recommendation. Returns how many records changed."""
    changed = 0
    if body.type == "scale_estimates" and body.course_id and body.ratio:
        owned(db, Course, body.course_id, user.id)
        for t in db.scalars(
            live(Task, user.id).where(
                Task.course_id == body.course_id, Task.status.in_(OPEN), Task.estimate_min.is_not(None), Task.spent_min == 0
            )
        ):
            t.estimate_min = max(5, 5 * round((t.estimate_min or 0) * body.ratio / 5))
            changed += 1
    elif body.type == "set_target" and body.course_id and body.target is not None:
        owned(db, Course, body.course_id, user.id).target_percent = body.target
        changed = 1
    elif body.type == "set_peak" and body.peak:
        update_prefs(user, {"planning": {"peak": body.peak}})
        changed = 1
    elif body.type == "set_capacity" and body.minutes:
        update_prefs(user, {"planning": {"max_focus_min": body.minutes}})
        changed = 1
    elif body.type == "pause_project" and body.project_id:
        owned(db, Project, body.project_id, user.id).status = "paused"
        changed = 1
    elif body.type == "set_habit_target" and body.habit_id and body.per_week:
        habit = owned(db, Habit, body.habit_id, user.id)
        habit.per_week, habit.weekdays = body.per_week, []
        changed = 1
    else:
        raise OrbitError("validation", status=422)
    db.commit()
    return {"changed": changed}


@router.post("/insights/mute", status_code=204)
def mute_recommendation(body: dict[str, str], user: Me, db: Db) -> None:
    """Hide one recommendation (`key`) or a whole kind of them (`code`)."""
    value = (body.get("key") or body.get("code") or "")[:120]
    if value:
        muted = [m for m in user_prefs(user).insights.muted if m != value]
        update_prefs(user, {"insights": {"muted": [*muted, value][-50:]}})
        db.commit()


@router.get("/review")
def get_review(user: Me, db: Db, week: date | None = None) -> ReviewOut:
    return service.review(db, user, week)


@router.post("/review/note", status_code=201)
def save_review_note(body: ReviewNote, user: Me, db: Db) -> dict[str, str]:
    """Save a reflection as an ordinary page, one per week, so it stays part of the workspace."""
    from orbit.modules.pages.blocks import blocks_to_text, markdown_to_blocks

    prefs = user_prefs(user)
    start = clock.week_start(body.week, prefs.week_start)
    page = db.scalar(live(Page, user.id).where(Page.properties["review_week"].astext == start.isoformat()).limit(1))
    blocks = markdown_to_blocks(body.text)
    if page is None:
        parent = db.scalar(live(Page, user.id).where(Page.properties["reviews"].astext == "true").limit(1))
        if parent is None:
            title = "Обзоры недель" if prefs.locale == "ru" else "Weekly reviews"
            parent = Page(user_id=user.id, title=title, icon="calendar-check", properties={"reviews": True})
            db.add(parent)
            db.flush()
        end = start.toordinal() + 6
        span = f"{start:%d.%m} – {date.fromordinal(end):%d.%m.%Y}"
        page = Page(user_id=user.id, parent_id=parent.id, title=span, properties={"review_week": start.isoformat()})
        db.add(page)
    page.content = blocks
    page.text = blocks_to_text(blocks)
    page.version = (page.version or 0) + 1
    db.commit()
    return {"page_id": str(page.id)}
