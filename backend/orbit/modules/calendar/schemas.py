from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

from orbit.core.colors import Color
from orbit.core.rrules import valid_rrule

EventKind = Literal["class", "event", "work", "meeting", "personal", "workout"]
Scope = Literal["this", "following", "all"]
# Dates at the edge of the calendar cannot be shown in every timezone.
YEARS = (1900, 2200)
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


class EventIn(BaseModel):
    title: Title
    kind: EventKind = "event"
    start_at: datetime
    end_at: datetime
    all_day: bool = False
    rrule: str | None = None
    location: str = Field("", max_length=300)
    notes: str = Field("", max_length=20_000)
    busy: bool = True
    color: Color | None = None
    course_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    area_id: uuid.UUID | None = None

    @field_validator("rrule")
    @classmethod
    def _rrule(cls, v: str | None) -> str | None:
        return valid_rrule(v)

    @model_validator(mode="after")
    def _order(self):
        if self.start_at.tzinfo is None or self.end_at.tzinfo is None:
            raise ValueError("times must include a timezone offset")
        if self.end_at <= self.start_at:
            raise ValueError("event must end after it starts")
        if not (YEARS[0] <= self.start_at.year and self.end_at.year <= YEARS[1]):
            raise ValueError("this date is too far away")
        return self


class EventPatch(BaseModel):
    title: Title = ""
    kind: EventKind = "event"
    start_at: datetime | None = None
    end_at: datetime | None = None
    all_day: bool = False
    rrule: str | None = None
    location: str = Field("", max_length=300)
    notes: str = Field("", max_length=20_000)
    busy: bool = True
    color: Color | None = None
    course_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    area_id: uuid.UUID | None = None

    @field_validator("rrule")
    @classmethod
    def _rrule(cls, v: str | None) -> str | None:
        return valid_rrule(v)


class EventOut(BaseModel):
    """One occurrence on the calendar. `id` + `occurrence` identify it for edits."""

    id: uuid.UUID
    occurrence: datetime
    title: str
    kind: EventKind | Literal["exam", "task"]
    start_at: datetime
    end_at: datetime
    all_day: bool = False
    recurring: bool = False
    done: bool = Field(False, description="For exams and errands, which are tasks: whether the task is finished")
    rrule: str | None = None
    changed: bool = False
    location: str = ""
    notes: str = ""
    busy: bool = True
    color: Color | None = None
    course_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    area_id: uuid.UUID | None = None
    task_id: uuid.UUID | None = Field(None, description="Set for exams, which are tasks shown as events")
    source_id: uuid.UUID | None = None
    readonly: bool = False


class SourceIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    url: str = Field(min_length=8, max_length=2000)
    color: Color = "slate"
    busy: bool = True


class SourcePatch(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)] = ""
    color: Color = "slate"
    busy: bool = True
    enabled: bool = True


class SourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    color: Color
    busy: bool
    enabled: bool
    synced_at: datetime | None
    error: str
