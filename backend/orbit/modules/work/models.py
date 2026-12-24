from __future__ import annotations

import uuid
from datetime import date, datetime, time
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from orbit.core.db import Base, Entity, SoftDelete


class Project(Entity, SoftDelete, Base):
    """Container for work. `kind="roadmap"` opens as a map of steps, `kind="project"` as a board.

    Both share tasks, milestones, dependencies and every view, so nothing has to be entered twice.
    """

    __tablename__ = "projects"

    kind: Mapped[str] = mapped_column(String(20), default="project", index=True)
    title: Mapped[str] = mapped_column(String(200))
    summary: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="active")  # active|paused|done|archived
    color: Mapped[str] = mapped_column(String(20), default="violet")
    icon: Mapped[str] = mapped_column(String(40), default="")
    area_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("areas.id", ondelete="SET NULL"))
    goal_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("goals.id", ondelete="SET NULL"))
    course_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("courses.id", ondelete="SET NULL"))
    page_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("pages.id", ondelete="SET NULL", use_alter=True)
    )
    start_date: Mapped[date | None]
    due_date: Mapped[date | None]
    # Protected weekly time, so long-term work is not starved by urgent deadlines.
    weekly_min: Mapped[int | None]
    # Board columns: [{"id": "todo", "name": "...", "status": "todo|doing|done"}]
    columns: Mapped[list[dict[str, Any]]] = mapped_column(default=list)
    view: Mapped[str] = mapped_column(String(20), default="board")
    position: Mapped[float] = mapped_column(default=0.0)


class Milestone(Entity, Base):
    __tablename__ = "milestones"

    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    summary: Mapped[str] = mapped_column(Text, default="")
    due_date: Mapped[date | None]
    position: Mapped[float] = mapped_column(default=0.0)


class Task(Entity, SoftDelete, Base):
    """The one unit of work: to-dos, assignments, exams, project tasks and roadmap steps."""

    __tablename__ = "tasks"
    __table_args__ = (
        Index("ix_tasks_open_due", "user_id", "status", "due_date"),
        CheckConstraint("status in ('todo','doing','done','dropped')", name="status"),
        CheckConstraint("priority between 0 and 3", name="priority"),
    )

    title: Mapped[str] = mapped_column(String(500))
    notes: Mapped[str] = mapped_column(Text, default="")
    kind: Mapped[str] = mapped_column(String(20), default="task")
    status: Mapped[str] = mapped_column(String(20), default="todo")
    priority: Mapped[int] = mapped_column(default=0)  # 0 none · 1 low · 2 medium · 3 high

    # Deadlines are wall-clock values in the user's timezone.
    due_date: Mapped[date | None]
    due_time: Mapped[time | None]
    # Do not plan before. The same day as `due_date` means "on that very day", not "by that day".
    start_date: Mapped[date | None]
    window: Mapped[str] = mapped_column(String(10), default="any")  # any|morning|day|evening
    # For exams and quizzes: how long the event itself lasts and where it takes place.
    duration_min: Mapped[int | None]
    location: Mapped[str] = mapped_column(String(200), default="")

    estimate_min: Mapped[int | None]
    spent_min: Mapped[int] = mapped_column(default=0)
    auto_plan: Mapped[bool] = mapped_column(default=True)
    energy: Mapped[str | None] = mapped_column(String(10))  # deep|light

    area_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("areas.id", ondelete="SET NULL"))
    course_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), index=True)
    component_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("grade_components.id", ondelete="SET NULL")
    )
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    milestone_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("milestones.id", ondelete="SET NULL"))
    goal_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("goals.id", ondelete="SET NULL"))
    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), index=True)
    column_id: Mapped[str | None] = mapped_column(String(40))

    score: Mapped[float | None]
    max_score: Mapped[float | None]

    # RFC 5545 rule; completing the task creates the next occurrence.
    rrule: Mapped[str | None] = mapped_column(String(300))
    tags: Mapped[list[str]] = mapped_column(ARRAY(String(60)), default=list)
    position: Mapped[float] = mapped_column(default=0.0)
    completed_at: Mapped[datetime | None] = mapped_column(index=True)
    import_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("imports.id", ondelete="SET NULL"), index=True)


class TaskDependency(Base):
    __tablename__ = "task_dependencies"

    task_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), primary_key=True)
    depends_on_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tasks.id", ondelete="CASCADE"), primary_key=True, index=True
    )
