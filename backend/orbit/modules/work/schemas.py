from __future__ import annotations

import uuid
from datetime import date, datetime, time
from typing import Annotated, Any, Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from orbit.core.colors import Color
from orbit.core.rrules import valid_rrule

TaskKind = Literal[
    "task", "assignment", "lab", "reading", "quiz", "exam", "project", "presentation", "step"
]
TaskStatus = Literal["todo", "doing", "done", "dropped"]
Window = Literal["any", "morning", "day", "evening"]
ProjectStatus = Literal["active", "paused", "done", "archived"]
ProjectKind = Literal["project", "roadmap"]
ProjectView = Literal["board", "list", "timeline", "table", "map"]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
Tag = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]


class TaskFields(BaseModel):
    notes: str = Field("", max_length=50_000)
    kind: TaskKind = "task"
    priority: int = Field(0, ge=0, le=3)
    due_date: date | None = None
    due_time: time | None = None
    start_date: date | None = Field(None, description="Not before this day; equal to `due_date` it means on that very day")
    window: Window = "any"
    duration_min: int | None = Field(None, ge=5, le=1440)
    location: str = Field("", max_length=200)
    estimate_min: int | None = Field(None, ge=5, le=10_000)
    auto_plan: bool = True
    energy: Literal["deep", "light"] | None = None
    area_id: uuid.UUID | None = None
    course_id: uuid.UUID | None = None
    component_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    milestone_id: uuid.UUID | None = None
    goal_id: uuid.UUID | None = None
    parent_id: uuid.UUID | None = None
    column_id: str | None = Field(None, max_length=40)
    score: float | None = Field(None, ge=0)
    max_score: float | None = Field(None, gt=0)
    rrule: str | None = Field(None, max_length=300)
    tags: list[Tag] = Field(default_factory=list, max_length=20)
    position: float | None = None

    @field_validator("rrule")
    @classmethod
    def _rrule(cls, v: str | None) -> str | None:
        return valid_rrule(v)


class TaskCreate(TaskFields):
    title: Title
    status: TaskStatus = "todo"
    depends_on: list[uuid.UUID] = Field(default_factory=list, max_length=100)


class TaskPatch(TaskFields):
    """Only the fields that are present are changed."""

    title: Title = ""
    status: TaskStatus = "todo"
    depends_on: list[uuid.UUID] = Field(default_factory=list, max_length=100)

    @model_validator(mode="before")
    @classmethod
    def _no_null_title(cls, data):
        if isinstance(data, dict) and "title" in data and not (data["title"] or "").strip():
            raise ValueError("title must not be empty")
        return data


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    title: str
    notes: str
    kind: TaskKind
    status: TaskStatus
    priority: int
    due_date: date | None
    due_time: time | None
    start_date: date | None
    window: Window
    duration_min: int | None
    location: str
    estimate_min: int | None
    spent_min: int
    auto_plan: bool
    energy: Literal["deep", "light"] | None
    area_id: uuid.UUID | None
    course_id: uuid.UUID | None
    component_id: uuid.UUID | None
    project_id: uuid.UUID | None
    milestone_id: uuid.UUID | None
    goal_id: uuid.UUID | None
    parent_id: uuid.UUID | None
    column_id: str | None
    score: float | None
    max_score: float | None
    rrule: str | None
    tags: list[str]
    position: float
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime
    # Derived
    expected_min: int = Field(description="Own estimate, or the default for this kind of work")
    planned_min: int = Field(0, description="Minutes already on the calendar ahead")
    next_block: datetime | None = None
    depends_on: list[uuid.UUID] = Field(default_factory=list)
    blocked: bool = False
    on_day: bool = Field(False, description="To be done on `due_date` itself; with a time it stands on the calendar")
    subtasks_done: int = 0
    subtasks_total: int = 0


class ReleasedBlock(BaseModel):
    """Planned time that was given up. It returns as the same block: the plan it came from still knows it by its id."""

    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    task_id: uuid.UUID
    start_at: AwareDatetime
    end_at: AwareDatetime
    pinned: bool
    reasons: list[dict[str, Any]] = Field(default_factory=list, max_length=30)


class StoppedTimer(BaseModel):
    """A timer that ended together with its task, and what is needed to let it go on."""

    id: uuid.UUID
    task_id: uuid.UUID
    block_id: uuid.UUID | None
    started_at: AwareDatetime


class ReopenIn(BaseModel):
    """All that finishing a task has changed. It comes with the answer and goes back as it is, which undoes it completely."""

    status: Literal["todo", "doing"] = "todo"
    restore: list[ReleasedBlock] = Field(default_factory=list, max_length=200, description="Planned time that was freed")
    remove_task_id: uuid.UUID | None = Field(None, description="Next occurrence that appeared; it stays if somebody has worked with it")
    subtasks: list[uuid.UUID] = Field(default_factory=list, max_length=500, description="Subtasks that were still open and went with it")
    blocks: list[uuid.UUID] = Field(default_factory=list, max_length=200, description="Planned time that was counted as work")
    timer: StoppedTimer | None = None


class FinishIn(BaseModel):
    status: Literal["done", "dropped"] = "done"
    repeat: bool = Field(True, description="Whether a repeating task goes on with its next occurrence")


class CompletionOut(BaseModel):
    task: TaskOut
    next_task: TaskOut | None = Field(None, description="Next occurrence of a recurring task")
    released_min: int = Field(description="Planned time that is free again")
    unblocked: list[uuid.UUID] = Field(description="Tasks that became available")
    undo: ReopenIn


class BulkPatch(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1, max_length=500)
    patch: TaskPatch


class BulkIds(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1, max_length=500)


class DeletedOut(BaseModel):
    """What has gone to the trash. Sent back as it is, it returns completely, with its place in the plan."""

    ids: list[uuid.UUID]
    blocks: list[ReleasedBlock]
    timer: StoppedTimer | None


class RestoreIn(BulkIds):
    blocks: list[ReleasedBlock] = Field(default_factory=list, max_length=2000)
    timer: StoppedTimer | None = None


class ReorderIn(BaseModel):
    id: uuid.UUID
    after: uuid.UUID | None = None
    before: uuid.UUID | None = None
    column_id: str | None = None
    milestone_id: uuid.UUID | None = None
    set_milestone: bool = False


class Column(BaseModel):
    id: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=60)
    status: Literal["todo", "doing", "done"]


class ProjectCreate(BaseModel):
    kind: ProjectKind = "project"
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    summary: str = Field("", max_length=20_000)
    status: ProjectStatus = "active"
    color: Color | None = None
    icon: str = Field("", max_length=40)
    area_id: uuid.UUID | None = None
    goal_id: uuid.UUID | None = None
    course_id: uuid.UUID | None = None
    start_date: date | None = None
    due_date: date | None = None
    weekly_min: int | None = Field(None, ge=0, le=6000)
    view: ProjectView | None = None


class ProjectPatch(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)] = ""
    summary: str = Field("", max_length=20_000)
    status: ProjectStatus = "active"
    color: Color = "violet"
    icon: str = Field("", max_length=40)
    area_id: uuid.UUID | None = None
    goal_id: uuid.UUID | None = None
    course_id: uuid.UUID | None = None
    page_id: uuid.UUID | None = None
    start_date: date | None = None
    due_date: date | None = None
    weekly_min: int | None = Field(None, ge=0, le=6000)
    view: ProjectView = "board"
    columns: list[Column] = Field(default_factory=list, max_length=12)
    position: float = 0


class MilestoneOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    project_id: uuid.UUID
    title: str
    summary: str
    due_date: date | None
    position: float


class MilestoneIn(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    summary: str = Field("", max_length=5000)
    due_date: date | None = None
    position: float | None = None


class MilestonePatch(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)] = ""
    summary: str = Field("", max_length=5000)
    due_date: date | None = None
    position: float = 0


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    kind: ProjectKind
    title: str
    summary: str
    status: ProjectStatus
    color: Color
    icon: str
    area_id: uuid.UUID | None
    goal_id: uuid.UUID | None
    course_id: uuid.UUID | None
    page_id: uuid.UUID | None
    start_date: date | None
    due_date: date | None
    weekly_min: int | None
    columns: list[Column]
    view: ProjectView
    position: float
    created_at: datetime
    updated_at: datetime
    tasks_total: int = 0
    tasks_done: int = 0
    minutes_total: int = 0
    minutes_done: int = 0
    next_task: str | None = None


class ProjectDetail(BaseModel):
    project: ProjectOut
    milestones: list[MilestoneOut]
    tasks: list[TaskOut]
