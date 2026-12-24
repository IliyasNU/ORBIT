from __future__ import annotations

import uuid
from datetime import date
from typing import Any

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from orbit.core.db import Base, Entity, SoftDelete


class Term(Entity, Base):
    __tablename__ = "terms"

    name: Mapped[str] = mapped_column(String(120))
    start_date: Mapped[date]
    end_date: Mapped[date]
    # [{"name": "...", "start": "YYYY-MM-DD", "end": "YYYY-MM-DD"}] — classes do not repeat on these days
    breaks: Mapped[list[dict[str, Any]]] = mapped_column(default=list)


class Course(Entity, SoftDelete, Base):
    __tablename__ = "courses"

    term_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("terms.id", ondelete="SET NULL"), index=True)
    area_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("areas.id", ondelete="SET NULL"))
    goal_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("goals.id", ondelete="SET NULL"))
    page_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("pages.id", ondelete="SET NULL", use_alter=True)
    )
    title: Mapped[str] = mapped_column(String(200))
    code: Mapped[str] = mapped_column(String(40), default="")
    short_name: Mapped[str] = mapped_column(String(40), default="")  # what the student calls it: "Теорвер"
    color: Mapped[str] = mapped_column(String(20), default="blue")
    instructor: Mapped[str] = mapped_column(String(200), default="")
    email: Mapped[str] = mapped_column(String(320), default="")
    location: Mapped[str] = mapped_column(String(200), default="")
    office_hours: Mapped[str] = mapped_column(String(300), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    credits: Mapped[float | None]
    target_percent: Mapped[float | None]
    # Weekly topics from the syllabus: [{"week": 1, "title": "...", "date": "YYYY-MM-DD"|null, "done": false}]
    outline: Mapped[list[dict[str, Any]]] = mapped_column(default=list)
    archived: Mapped[bool] = mapped_column(default=False)
    position: Mapped[float] = mapped_column(default=0.0)

    components: Mapped[list[GradeComponent]] = relationship(
        order_by="GradeComponent.position", cascade="all, delete-orphan", passive_deletes=True
    )


class GradeComponent(Entity, Base):
    """A weighted part of the final grade, e.g. "Homework — 30%"."""

    __tablename__ = "grade_components"

    course_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    weight: Mapped[float] = mapped_column(default=0.0)
    drop_lowest: Mapped[int] = mapped_column(default=0)
    # Manual result for parts that are not tracked as tasks (participation, attendance).
    score_percent: Mapped[float | None]
    position: Mapped[float] = mapped_column(default=0.0)


class Material(Entity, Base):
    """A learning material: link, uploaded file or page, attached to a course, project or task."""

    __tablename__ = "materials"

    course_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), index=True)
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    task_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), index=True)
    file_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("files.id", ondelete="CASCADE"))
    page_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("pages.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(300))
    url: Mapped[str] = mapped_column(Text, default="")
    kind: Mapped[str] = mapped_column(String(20), default="link")  # link|book|video|article|file|page|repo
    required: Mapped[bool] = mapped_column(default=False)
    done: Mapped[bool] = mapped_column(default=False)
    position: Mapped[float] = mapped_column(default=0.0)
