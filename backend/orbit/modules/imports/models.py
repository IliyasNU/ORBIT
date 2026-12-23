from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from orbit.core.db import Base, Entity


class Import(Entity, Base):
    """A document turned into an editable draft. Nothing reaches the workspace until it is applied."""

    __tablename__ = "imports"

    kind: Mapped[str] = mapped_column(String(20))  # syllabus|timetable|roadmap|project|notes
    status: Mapped[str] = mapped_column(String(20), default="draft")  # draft|applied|discarded|undone
    file_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("files.id", ondelete="SET NULL"))
    name: Mapped[str] = mapped_column(String(300), default="")
    source_text: Mapped[str] = mapped_column(Text, default="")
    method: Mapped[str] = mapped_column(String(10), default="rules")  # rules|ai
    draft: Mapped[dict[str, Any]] = mapped_column(default=dict)
    # What applying created, so an import can be undone as a whole.
    result: Mapped[dict[str, Any]] = mapped_column(default=dict)
    applied_at: Mapped[datetime | None]
