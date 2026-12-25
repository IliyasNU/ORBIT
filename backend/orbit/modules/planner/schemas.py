from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from orbit.modules.calendar.schemas import EventOut
from orbit.modules.work.schemas import ReopenIn, TaskOut

BlockStatus = Literal["planned", "done", "missed", "skipped"]
Intensity = Literal["light", "normal", "intense"]
Trigger = Literal["manual", "repair", "return", "onboarding", "assistant"]


class BlockOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    task_id: uuid.UUID | None
    habit_id: uuid.UUID | None
    title: str
    start_at: datetime
    end_at: datetime
    status: BlockStatus
    pinned: bool
    reasons: list[dict[str, Any]]
    # Context of the task, so that a calendar can be drawn without further requests
    kind: str = "task"
    course_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    area_id: uuid.UUID | None = None
    color: str | None = None
    task_done: bool = False
    due_date: date | None = None


class BlockIn(BaseModel):
    task_id: uuid.UUID | None = None
    habit_id: uuid.UUID | None = None
    title: str = Field("", max_length=300)
    start_at: datetime
    end_at: datetime

    @model_validator(mode="after")
    def _check(self):
        if self.start_at.tzinfo is None or self.end_at.tzinfo is None:
            raise ValueError("times must include a timezone offset")
        if self.end_at <= self.start_at:
            raise ValueError("block must end after it starts")
        if not (self.task_id or self.habit_id or self.title.strip()):
            raise ValueError("block needs a task, a habit or a title")
        return self


class BlockPatch(BaseModel):
    start_at: datetime | None = None
    end_at: datetime | None = None
    pinned: bool | None = None
    title: str | None = Field(None, max_length=300)


class BlockDone(BaseModel):
    minutes: int | None = Field(None, ge=1, le=1440, description="Actual time, when it differs from the plan")
    complete_task: bool = False


class BlockDoneOut(BlockOut):
    minutes: int = Field(description="Time that was counted")
    undo: ReopenIn | None = Field(None, description="What has happened to the task; goes back as it is to undo it")


class BlockReopen(BaseModel):
    undo: ReopenIn | None = None


class ProposeIn(BaseModel):
    days: int | None = Field(None, ge=1, le=28)
    intensity: Intensity = "normal"
    trigger: Trigger = "manual"
    rebuild: bool = Field(False, description="Reconsider every movable block instead of keeping what still works")
    skip_task_ids: list[uuid.UUID] = Field(default_factory=list, max_length=500)


class ProposedBlock(BaseModel):
    key: str
    block_id: uuid.UUID | None = None
    task_id: uuid.UUID | None = None
    habit_id: uuid.UUID | None = None
    title: str
    start_at: datetime
    end_at: datetime
    change: Literal["new", "moved", "kept"]
    from_start: datetime | None = None
    from_end: datetime | None = None
    pinned: bool = False
    reasons: list[dict[str, Any]] = Field(default_factory=list)
    kind: str = "task"
    course_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    color: str | None = None
    due_date: date | None = None


class UnplacedOut(BaseModel):
    """A task that cannot be finished before its deadline, or a project whose weekly time does not fit."""

    task_id: uuid.UUID | None
    title: str
    minutes: int = Field(description="How much is missing")
    planned: int | None = Field(None, description="For weekly time: how much found its place")
    reason: str
    due: datetime | None = None
    course_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None


class DayLoadOut(BaseModel):
    day: date
    capacity: int
    focus: int
    fixed: int
    free: int


class RemovedBlock(BaseModel):
    title: str
    start_at: datetime
    end_at: datetime


class ProposalSummary(BaseModel):
    new: int = 0
    moved: int = 0
    kept: int = 0
    removed: list[RemovedBlock] = Field(default_factory=list)
    focus_min: int = 0
    tasks: int = 0
    intensity: Intensity = "normal"
    applied: int = 0
    skipped: int = 0


class ProposalOut(BaseModel):
    id: uuid.UUID
    status: Literal["draft", "applied", "discarded", "undone"]
    trigger: Trigger
    start_date: date
    end_date: date
    created_at: datetime
    blocks: list[ProposedBlock]
    unplaced: list[UnplacedOut]
    days: list[DayLoadOut]
    summary: ProposalSummary


class DraftBlockPatch(BaseModel):
    start_at: datetime | None = None
    end_at: datetime | None = None
    remove: bool = False


class Issue(BaseModel):
    code: Literal["missed", "conflict", "uncovered"]
    title: str
    task_id: uuid.UUID | None = None
    block_id: uuid.UUID | None = None
    minutes: int = 0
    due: date | None = None


class PlanStatus(BaseModel):
    has_plan: bool
    planned_until: date | None
    suggestion: Literal["none", "first", "repair"]
    issues: list[Issue]
    signature: str = Field(description="Changes when the set of issues changes; lets a dismissed hint stay dismissed")
    last_applied_id: uuid.UUID | None = None
    auto_applied: bool = False


class WeekLoadOut(BaseModel):
    week: date
    capacity: int
    demand: int
    fixed: int
    norms: int = Field(0, description="Of `demand`: weekly norms of projects. They give way, so they do not make a week dense")
    by_group: dict[str, int] = Field(description="Minutes per course or project id; empty key = other tasks")
    deadlines: list[uuid.UUID]


class ForecastOut(BaseModel):
    until: date
    weeks: list[WeekLoadOut]
    flexible: list[str] = Field(default_factory=list, description="Groups whose minutes are weekly norms")
    tasks: list[TaskOut] = Field(description="Tasks with deadlines inside the period")


class TimeEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    task_id: uuid.UUID | None
    habit_id: uuid.UUID | None
    block_id: uuid.UUID | None
    started_at: datetime
    ended_at: datetime | None
    minutes: int
    source: str


class TimeEntryIn(BaseModel):
    task_id: uuid.UUID
    started_at: datetime | None = None
    minutes: int = Field(ge=1, le=1440)


class FocusStart(BaseModel):
    task_id: uuid.UUID | None = None
    block_id: uuid.UUID | None = None


class FocusStop(BaseModel):
    minutes: int | None = Field(None, ge=0, le=1440, description="Correction of the measured time; 0 discards it")
    complete_task: bool = False


class FocusStopped(BaseModel):
    task_id: uuid.UUID | None = None
    entry: TimeEntryOut | None = Field(None, description="Nothing when the timer had only just begun")
    undo: ReopenIn | None = Field(None, description="Set when the task was finished as well")


class FocusOut(BaseModel):
    entry: TimeEntryOut | None
    task: TaskOut | None = None
    block: BlockOut | None = None


class HabitToday(BaseModel):
    id: uuid.UUID
    title: str
    icon: str
    color: str
    window: str
    duration_min: int
    status: Literal["done", "skipped"] | None
    due: bool = Field(description="Expected today: a chosen weekday, or still short of the weekly amount")
    week_done: int
    per_week: int


class TodayOut(BaseModel):
    day: date
    events: list[EventOut]
    blocks: list[BlockOut]
    habits: list[HabitToday]
    due: list[TaskOut] = Field(description="Open tasks due today or tomorrow")
    decide: list[TaskOut] = Field(description="Open tasks whose date has passed and need a decision")
    done: list[TaskOut] = Field(description="Tasks finished today")
    unconfirmed: list[BlockOut] = Field(description="Blocks of the last days that ended without an answer")
    free_min: int
    focus_planned: int
    focus_done: int
    status: PlanStatus
    focus: FocusOut


class ReturnItem(BaseModel):
    task: TaskOut
    suggestion: Literal["done", "keep", "drop"]
    why: str
    suggested_due: date | None


class ReturnOut(BaseModel):
    active: bool
    since: datetime | None = None
    days: int = 0
    items: list[ReturnItem] = Field(default_factory=list)
    missed_blocks: int = 0
    upcoming: list[TaskOut] = Field(default_factory=list)


class ReturnDecision(BaseModel):
    task_id: uuid.UUID
    action: Literal["done", "keep", "drop"]
    due_date: date | None = None


class ReturnResolve(BaseModel):
    decisions: list[ReturnDecision] = Field(default_factory=list, max_length=1000)
    gentle: bool = True
