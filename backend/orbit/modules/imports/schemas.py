"""Editable drafts produced by the parsers and shown for review before anything is created."""

from __future__ import annotations

import datetime as dt
import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, StringConstraints, field_validator

from orbit.core.colors import Color
from orbit.modules.work.schemas import TaskKind

ImportKind = Literal["syllabus", "timetable", "roadmap", "project", "notes"]
ImportStatus = Literal["draft", "applied", "discarded", "undone", "failed"]
ClassType = Literal["lecture", "seminar", "lab", "class"]
EntryKind = Literal["class", "work", "meeting", "workout", "personal", "event"]
ResourceKind = Literal["book", "article", "video", "link"]

Key = Annotated[str, StringConstraints(min_length=1, max_length=40)]
Weekday = Annotated[int, Field(ge=1, le=7)]
Url = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]


def _text(limit: int) -> Any:
    return Annotated[str, StringConstraints(strip_whitespace=True, max_length=limit)]


def _required(limit: int) -> Any:
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=limit)]


class DraftWarning(BaseModel):
    code: str = Field(max_length=60)
    params: dict[str, Any] = Field(default_factory=dict)


class BreakDraft(BaseModel):
    name: _text(120) = ""
    start: dt.date
    end: dt.date


class TermDraft(BaseModel):
    name: _text(120) = ""
    start: dt.date | None = None
    end: dt.date | None = None
    breaks: list[BreakDraft] = Field(
        default_factory=list, max_length=30, description="Holidays named in the document; classes do not repeat on them"
    )


# --- syllabus --------------------------------------------------------------------------------------


class CourseDraft(BaseModel):
    title: _text(200) = ""
    code: _text(40) = ""
    instructor: _text(200) = ""
    email: _text(320) = ""
    office_hours: _text(300) = ""
    location: _text(200) = ""
    credits: float | None = Field(None, ge=0, le=100)
    description: _text(20_000) = ""
    color: Color | None = None


class ComponentDraft(BaseModel):
    key: Key
    name: _required(160)
    weight: float = Field(0, ge=0, le=1000)
    drop_lowest: int = Field(0, ge=0, le=20)


class ItemDraft(BaseModel):
    key: Key
    include: bool = True
    title: _required(500)
    kind: TaskKind = "assignment"
    due_date: dt.date | None = None
    due_time: dt.time | None = None
    duration_min: int | None = Field(None, ge=5, le=1440)
    location: _text(200) = ""
    estimate_min: int | None = Field(None, ge=5, le=10_000)
    component_key: Key | None = None
    max_score: float | None = Field(None, gt=0, le=100_000)
    source: _text(500) = Field("", description="The line of the document this came from")
    confidence: float = Field(1, ge=0, le=1)
    by_week: bool = Field(False, description="The document names the week only; the day follows from the timetable of the course")


class ClassDraft(BaseModel):
    key: Key
    include: bool = True
    title: _text(300) = ""
    kind: ClassType = "class"
    weekdays: list[Weekday] = Field(default_factory=list, max_length=7)
    start: dt.time
    end: dt.time
    location: _text(300) = ""


class OutlineEntry(BaseModel):
    week: int | None = Field(None, ge=0, le=60)
    title: _required(500)
    date: dt.date | None = None


class MaterialDraft(BaseModel):
    title: _required(300)
    url: Url = ""
    kind: ResourceKind = "link"
    required: bool = False

    @field_validator("url")
    @classmethod
    def _web(cls, v: str) -> str:
        return web_url(v)


class SyllabusDraft(BaseModel):
    kind: Literal["syllabus"] = "syllabus"
    course: CourseDraft = Field(default_factory=CourseDraft)
    term: TermDraft = Field(default_factory=TermDraft)
    components: list[ComponentDraft] = Field(default_factory=list, max_length=60)
    items: list[ItemDraft] = Field(default_factory=list, max_length=400)
    classes: list[ClassDraft] = Field(default_factory=list, max_length=60)
    outline: list[OutlineEntry] = Field(default_factory=list, max_length=200)
    materials: list[MaterialDraft] = Field(default_factory=list, max_length=200)
    match_course_id: uuid.UUID | None = Field(None, description="Existing course this document belongs to")
    warnings: list[DraftWarning] = Field(default_factory=list, max_length=100)


# --- timetable -------------------------------------------------------------------------------------


class EntryDraft(BaseModel):
    key: Key
    include: bool = True
    title: _required(300)
    code: _text(40) = ""
    kind: EntryKind = "class"
    class_type: Literal["lecture", "seminar", "lab", ""] = ""
    weekdays: list[Weekday] = Field(default_factory=list, max_length=7)
    date: dt.date | None = Field(None, description="Set for a one-off entry")
    start: dt.time
    end: dt.time
    location: _text(300) = ""
    teacher: _text(200) = ""
    every_weeks: Literal[1, 2] = 1
    first_week: Literal["odd", "even"] | None = None
    match_course_id: uuid.UUID | None = None
    create_course: bool = False
    source: _text(500) = ""
    uid: _text(400) | None = None


class TimetableDraft(BaseModel):
    kind: Literal["timetable"] = "timetable"
    term: TermDraft = Field(default_factory=TermDraft)
    entries: list[EntryDraft] = Field(default_factory=list, max_length=500)
    warnings: list[DraftWarning] = Field(default_factory=list, max_length=100)


# --- roadmap and project ---------------------------------------------------------------------------


class ResourceDraft(BaseModel):
    title: _required(300)
    url: Url = ""
    kind: ResourceKind = "link"

    @field_validator("url")
    @classmethod
    def _web(cls, v: str) -> str:
        return web_url(v)


class StepDraft(BaseModel):
    key: Key
    include: bool = True
    title: _required(500)
    notes: _text(20_000) = ""
    done: bool = False
    estimate_min: int | None = Field(None, ge=5, le=100_000)
    due_date: dt.date | None = None
    depends_on: list[Key] = Field(default_factory=list, max_length=50)
    resources: list[ResourceDraft] = Field(default_factory=list, max_length=50)


class StageDraft(BaseModel):
    key: Key
    title: _required(200)
    summary: _text(5000) = ""
    due_date: dt.date | None = None
    steps: list[StepDraft] = Field(default_factory=list, max_length=500)


class OutlineDraft(BaseModel):
    kind: Literal["roadmap", "project"]
    title: _text(200) = ""
    summary: _text(5000) = ""
    target_date: dt.date | None = None
    weekly_min: int | None = Field(None, ge=0, le=10_080)
    color: Color | None = None
    stages: list[StageDraft] = Field(default_factory=list, max_length=100)
    warnings: list[DraftWarning] = Field(default_factory=list, max_length=100)


# --- notes -----------------------------------------------------------------------------------------


class NotesDraft(BaseModel):
    kind: Literal["notes"] = "notes"
    title: _text(300) = ""
    markdown: str = Field("", max_length=1_000_000)
    match_course_id: uuid.UUID | None = None
    warnings: list[DraftWarning] = Field(default_factory=list, max_length=100)


Draft = Annotated[SyllabusDraft | TimetableDraft | OutlineDraft | NotesDraft, Field(discriminator="kind")]


def web_url(value: str) -> str:
    """Only web addresses are kept: a document must not smuggle `javascript:` links into the workspace."""
    value = value.strip()
    if value.lower().startswith("www."):
        value = "https://" + value
    return value if value.lower().startswith(("http://", "https://")) else ""


# --- API -------------------------------------------------------------------------------------------


class ImportResult(BaseModel):
    """What applying or undoing did, in numbers, and where to find it."""

    created: dict[str, int] = Field(default_factory=dict, description='Rows by table, e.g. {"tasks": 14}')
    updated: int = 0
    skipped: int = Field(0, description="Entries that already existed")
    kept: dict[str, int] = Field(default_factory=dict, description="Rows left in place by undo because they are in use")
    course_ids: list[uuid.UUID] = Field(default_factory=list)
    project_id: uuid.UUID | None = None
    page_id: uuid.UUID | None = None
    term_id: uuid.UUID | None = None
    warnings: list[DraftWarning] = Field(default_factory=list)


class ImportOut(BaseModel):
    id: uuid.UUID
    kind: ImportKind
    status: ImportStatus
    name: str
    method: str
    draft: Draft | None = None
    result: ImportResult | None = None
    error: str | None = None
    created_at: datetime
    counts: dict[str, int] = Field(default_factory=dict)


class ImportPatch(BaseModel):
    """Either replace the draft with an edited one or read the same document as another kind."""

    draft: Draft | None = None
    kind: ImportKind | None = None


class ApplyAll(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1, max_length=50)
