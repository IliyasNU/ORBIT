from __future__ import annotations

import datetime as dt
import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from orbit.core.colors import Color
from orbit.modules.work.schemas import TaskOut

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
MaterialKind = Literal["link", "book", "video", "article", "file", "page", "repo"]


class Break(BaseModel):
    name: str = Field("", max_length=120)
    start: date
    end: date


class TermIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    start_date: date
    end_date: date
    breaks: list[Break] = Field(default_factory=list, max_length=30)

    @model_validator(mode="after")
    def _order(self):
        if self.end_date < self.start_date:
            raise ValueError("term must end after it starts")
        return self


class TermOut(TermIn):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID


class ComponentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    weight: float
    drop_lowest: int
    score_percent: float | None
    position: float
    # Derived
    percent: float | None = Field(None, description="Current result in this component, 0–100")
    graded: int = 0
    total: int = 0


class ComponentIn(BaseModel):
    id: uuid.UUID | None = None
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
    weight: float = Field(0, ge=0, le=200)
    drop_lowest: int = Field(0, ge=0, le=20)
    score_percent: float | None = Field(None, ge=0, le=200)


class GradeSummary(BaseModel):
    current: float | None = Field(description="Average over what has been graded so far")
    secured: float = Field(description="Points of the final grade already earned")
    ceiling: float = Field(description="Best final result still possible")
    graded_weight: float
    total_weight: float
    target: float | None
    needed: float | None = Field(description="Average required on the remaining work to reach the target")


class OutlineItem(BaseModel):
    week: int | None = None
    title: str = Field(max_length=500)
    date: dt.date | None = None
    done: bool = False


class CourseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    term_id: uuid.UUID | None
    area_id: uuid.UUID | None
    goal_id: uuid.UUID | None
    page_id: uuid.UUID | None
    title: str
    code: str
    short_name: str
    short_hint: str = Field("", description="A likely short name for a long title, offered but never applied by itself")
    color: Color
    instructor: str
    email: str
    location: str
    office_hours: str
    description: str
    credits: float | None
    target_percent: float | None
    outline: list[OutlineItem]
    archived: bool
    position: float
    components: list[ComponentOut]
    grade: GradeSummary
    tasks_total: int = 0
    tasks_done: int = 0
    passed: int = Field(0, description="Open work whose date has passed")
    next_due: date | None = None
    next_due_title: str | None = None


class CourseIn(BaseModel):
    title: Name
    code: str = Field("", max_length=40)
    short_name: str = Field("", max_length=40)
    color: Color | None = None
    term_id: uuid.UUID | None = None
    area_id: uuid.UUID | None = None
    goal_id: uuid.UUID | None = None
    instructor: str = Field("", max_length=200)
    email: str = Field("", max_length=320)
    location: str = Field("", max_length=200)
    office_hours: str = Field("", max_length=300)
    description: str = Field("", max_length=20_000)
    credits: float | None = Field(None, ge=0, le=100)
    target_percent: float | None = Field(None, ge=0, le=100)


class CoursePatch(CourseIn):
    title: Name = ""
    color: Color = "blue"
    page_id: uuid.UUID | None = None
    outline: list[OutlineItem] = Field(default_factory=list, max_length=200)
    archived: bool = False
    position: float = 0


class MaterialOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    course_id: uuid.UUID | None
    project_id: uuid.UUID | None
    task_id: uuid.UUID | None
    file_id: uuid.UUID | None
    page_id: uuid.UUID | None
    title: str
    url: str
    kind: MaterialKind
    required: bool
    done: bool
    position: float


class MaterialIn(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
    url: str = Field("", max_length=2000)
    kind: MaterialKind = "link"
    required: bool = False
    course_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    task_id: uuid.UUID | None = None
    file_id: uuid.UUID | None = None
    page_id: uuid.UUID | None = None


class MaterialPatch(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)] = ""
    url: str = Field("", max_length=2000)
    kind: MaterialKind = "link"
    required: bool = False
    done: bool = False
    position: float = 0


class ClassSeries(BaseModel):
    id: uuid.UUID
    next_at: datetime | None = Field(None, description="Next occurrence within the coming weeks")
    begins: date | None = Field(None, description="First day, when the series has not begun yet")
    title: str
    weekdays: list[int]
    start: str
    end: str
    location: str


class CourseDetail(BaseModel):
    course: CourseOut
    tasks: list[TaskOut]
    materials: list[MaterialOut]
    classes: list[ClassSeries]
