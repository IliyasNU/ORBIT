from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from orbit.core.db import Base, Entity


class PlanBlock(Entity, Base):
    """Time set aside for a task or habit. Moving a block by hand pins it."""

    __tablename__ = "plan_blocks"
    __table_args__ = (
        Index("ix_plan_blocks_user_start", "user_id", "start_at"),
        CheckConstraint("status in ('planned','done','missed','skipped')", name="status"),
        CheckConstraint("end_at > start_at", name="order"),
    )

    task_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), index=True)
    habit_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("habits.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(300), default="")
    start_at: Mapped[datetime]
    end_at: Mapped[datetime]
    status: Mapped[str] = mapped_column(String(20), default="planned")
    pinned: Mapped[bool] = mapped_column(default=False)
    # Why the planner chose this slot: [{"code": "deadline", ...}]
    reasons: Mapped[list[dict[str, Any]]] = mapped_column(default=list)


class Proposal(Entity, Base):
    """A generated schedule waiting for a decision. Applying is one transaction and can be undone."""

    __tablename__ = "proposals"

    trigger: Mapped[str] = mapped_column(String(20), default="manual")  # manual|repair|return|onboarding|assistant
    status: Mapped[str] = mapped_column(String(20), default="draft")  # draft|applied|discarded|undone
    start_date: Mapped[date]
    end_date: Mapped[date]
    blocks: Mapped[list[dict[str, Any]]] = mapped_column(default=list)
    unplaced: Mapped[list[dict[str, Any]]] = mapped_column(default=list)
    days: Mapped[list[dict[str, Any]]] = mapped_column(default=list)
    summary: Mapped[dict[str, Any]] = mapped_column(default=dict)
    # Snapshot of replaced blocks, used by undo.
    previous: Mapped[list[dict[str, Any]]] = mapped_column(default=list)
    decided_at: Mapped[datetime | None]


class TimeEntry(Entity, Base):
    """Time actually spent. Feeds estimates, analytics and remaining work."""

    __tablename__ = "time_entries"
    __table_args__ = (Index("ix_time_entries_user_start", "user_id", "started_at"),)

    task_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), index=True)
    habit_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("habits.id", ondelete="CASCADE"))
    block_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("plan_blocks.id", ondelete="SET NULL"))
    started_at: Mapped[datetime]
    ended_at: Mapped[datetime | None]  # null while a focus session is running
    minutes: Mapped[int] = mapped_column(default=0)
    source: Mapped[str] = mapped_column(String(10), default="manual")  # focus|block|manual
