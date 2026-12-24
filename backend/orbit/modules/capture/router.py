"""The capture bar: one line of text becomes a task or an event."""

from __future__ import annotations

import uuid
from dataclasses import asdict
from datetime import date, datetime, time
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import select

from orbit.core import clock
from orbit.core.db import live
from orbit.core.deps import Db, Me
from orbit.modules.accounts.service import prefs as user_prefs
from orbit.modules.areas.models import Area
from orbit.modules.study.models import Course
from orbit.modules.study.service import with_short_names
from orbit.modules.work.models import Project
from orbit.nlp.quick_add import parse_quick_add

router = APIRouter(prefix="/api/capture", tags=["capture"])


class CaptureIn(BaseModel):
    text: str = Field(max_length=2000)
    ignore: list[str] = Field(default_factory=list, max_length=20, description="Phrases to leave as plain text")


class CaptureToken(BaseModel):
    start: int
    end: int
    field: str
    label: str


class CaptureOut(BaseModel):
    type: Literal["task", "event"]
    title: str
    kind: str
    due_date: date | None
    due_time: time | None
    start_date: date | None
    window: Literal["any", "morning", "day", "evening"] = Field(description="Part of the day, for example \"вечером\"")
    start: datetime | None
    end: datetime | None
    duration_min: int | None
    estimate_min: int | None
    priority: int
    tags: list[str]
    course_id: uuid.UUID | None
    project_id: uuid.UUID | None
    area_id: uuid.UUID | None
    rrule: str | None
    tokens: list[CaptureToken] = Field(description="What was understood, with positions in the text")


@router.post("/parse")
def parse_capture(body: CaptureIn, user: Me, db: Db) -> CaptureOut:
    prefs = user_prefs(user)
    courses = db.execute(
        select(Course.id, Course.title, Course.code, Course.short_name).where(
            Course.user_id == user.id, Course.deleted_at.is_(None), Course.archived.is_(False)
        )
    ).all()
    projects = db.execute(
        live(Project, user.id).with_only_columns(Project.id, Project.title).where(Project.status == "active")
    ).all()
    areas = db.execute(select(Area.id, Area.name).where(Area.user_id == user.id)).all()
    result = parse_quick_add(
        body.text,
        now=clock.local_now(prefs.timezone),
        tz=clock.zone(prefs.timezone),
        courses=with_short_names(courses),
        projects=[tuple(p) for p in projects],
        areas=[tuple(a) for a in areas],
        locale=prefs.locale,
        ignore=body.ignore,
    )
    return CaptureOut.model_validate(asdict(result))
