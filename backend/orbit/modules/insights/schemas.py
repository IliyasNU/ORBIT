from __future__ import annotations

import datetime as dt
import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field

from orbit.modules.planner.schemas import WeekLoadOut
from orbit.modules.rhythm.schemas import HabitWeek
from orbit.modules.work.schemas import TaskOut


class TimeSlice(BaseModel):
    id: str
    type: Literal["course", "project", "roadmap", "other"]
    title: str
    color: str
    minutes: int


class DayFocus(BaseModel):
    day: dt.date
    minutes: int


class WeekSummary(BaseModel):
    week: dt.date
    planned: int = Field(description="Minutes of blocks that have already passed")
    kept: int = Field(description="Of those, minutes that were done")
    focus: int = Field(description="All tracked minutes")
    finished: int
    away: bool = Field(False, description="Nothing at all was recorded: a pause, which says nothing about the plan")


class Accuracy(BaseModel):
    scope: Literal["kind", "course"]
    key: str
    title: str
    color: str
    ratio: float = Field(description="Median of actual time divided by estimate")
    count: int


class CourseHealth(BaseModel):
    id: uuid.UUID
    title: str
    code: str
    color: str
    current: float | None
    target: float | None
    needed: float | None
    ceiling: float
    graded_weight: float
    tasks_done: int
    tasks_total: int


class HabitRhythm(BaseModel):
    id: uuid.UUID
    title: str
    color: str
    weeks: list[HabitWeek]


class Recommendation(BaseModel):
    key: str
    code: str
    params: dict[str, Any]
    action: dict[str, Any]
    weight: int = 0


class InsightsOut(BaseModel):
    since: dt.date
    until: dt.date
    slices: list[TimeSlice]
    days: list[DayFocus]
    hours: list[list[int]] = Field(description="Minutes by weekday (Monday first) and hour")
    weeks: list[WeekSummary]
    accuracy: list[Accuracy]
    outlook: list[WeekLoadOut]
    courses: list[CourseHealth]
    habits: list[HabitRhythm]
    recommendations: list[Recommendation]
    total_focus: int
    total_finished: int


class RecommendationAction(BaseModel):
    type: Literal["scale_estimates", "set_target", "set_peak", "set_capacity", "pause_project", "set_habit_target"]
    course_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    habit_id: uuid.UUID | None = None
    ratio: float | None = Field(None, gt=0.1, lt=10)
    target: float | None = Field(None, ge=0, le=100)
    peak: Literal["morning", "afternoon", "evening"] | None = None
    minutes: int | None = Field(None, ge=30, le=720)
    per_week: int | None = Field(None, ge=1, le=7)


class ReviewOut(BaseModel):
    week: dt.date
    done: list[TaskOut]
    carried: list[TaskOut]
    ahead: list[TaskOut]
    focus: int
    slices: list[TimeSlice]
    next_load: int
    next_events: int
    page_id: uuid.UUID | None


class ReviewNote(BaseModel):
    week: dt.date
    text: str = Field(min_length=1, max_length=20_000)
