from __future__ import annotations

import uuid
from datetime import date, time
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from orbit.core.colors import Color

GoalStatus = Literal["active", "paused", "done", "dropped"]
HabitWindow = Literal["morning", "day", "evening", "any"]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class GoalFields(BaseModel):
    why: str = Field("", max_length=5000)
    area_id: uuid.UUID | None = None
    target_date: date | None = None
    status: GoalStatus = "active"
    metric: Literal["linked", "number"] = "linked"
    unit: str = Field("", max_length=30)
    start_value: float = 0
    current_value: float = 0
    target_value: float | None = None


class GoalIn(GoalFields):
    title: Name


class GoalPatch(GoalFields):
    title: Name = ""
    position: float = 0


class GoalLink(BaseModel):
    type: Literal["project", "roadmap", "course", "habit", "task"]
    id: uuid.UUID
    title: str
    color: str | None = None
    progress: float | None = Field(None, description="0–1; null when it cannot be measured yet")
    detail_done: int = 0
    detail_total: int = 0


class GoalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    title: str
    why: str
    area_id: uuid.UUID | None
    target_date: date | None
    status: GoalStatus
    metric: Literal["linked", "number"]
    unit: str
    start_value: float
    current_value: float
    target_value: float | None
    position: float
    progress: float | None = None
    links: list[GoalLink] = Field(default_factory=list)


class LinkIn(BaseModel):
    type: Literal["project", "roadmap", "course", "habit", "task"]
    id: uuid.UUID


class HabitFields(BaseModel):
    color: Color = "green"
    icon: str = Field("", max_length=40)
    area_id: uuid.UUID | None = None
    goal_id: uuid.UUID | None = None
    per_week: int = Field(7, ge=1, le=7)
    weekdays: list[int] = Field(default_factory=list, max_length=7)
    duration_min: int = Field(30, ge=5, le=480)
    window: HabitWindow = "any"
    fixed_time: time | None = None
    in_plan: bool = False
    paused: bool = False

    @field_validator("weekdays")
    @classmethod
    def _days(cls, v: list[int]) -> list[int]:
        if any(d < 1 or d > 7 for d in v):
            raise ValueError("weekdays are 1–7")
        return sorted(set(v))


class HabitIn(HabitFields):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]


class HabitPatch(HabitFields):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)] = ""
    position: float = 0


class HabitWeek(BaseModel):
    week: date
    done: int
    target: int


class HabitOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    title: str
    color: Color
    icon: str
    area_id: uuid.UUID | None
    goal_id: uuid.UUID | None
    per_week: int
    weekdays: list[int]
    duration_min: int
    window: HabitWindow
    fixed_time: time | None
    in_plan: bool
    paused: bool
    position: float
    # The last weeks as they were. A quiet week is just a quiet week: there is no streak to lose.
    weeks: list[HabitWeek] = Field(default_factory=list)
    days: dict[date, Literal["done", "skipped"]] = Field(default_factory=dict)


class HabitLogIn(BaseModel):
    day: date
    status: Literal["done", "skipped"] | None = None
