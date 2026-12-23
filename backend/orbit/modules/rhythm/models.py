from __future__ import annotations

import uuid
from datetime import date, time

from sqlalchemy import ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from orbit.core.db import Base, Entity, SoftDelete


class Goal(Entity, SoftDelete, Base):
    __tablename__ = "goals"

    title: Mapped[str] = mapped_column(String(200))
    why: Mapped[str] = mapped_column(Text, default="")
    area_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("areas.id", ondelete="SET NULL"))
    target_date: Mapped[date | None]
    status: Mapped[str] = mapped_column(String(20), default="active")  # active|paused|done|dropped
    # linked: progress comes from linked projects, roadmaps, courses, habits and tasks
    # number: current_value moves from start_value to target_value
    metric: Mapped[str] = mapped_column(String(10), default="linked")
    unit: Mapped[str] = mapped_column(String(30), default="")
    start_value: Mapped[float] = mapped_column(default=0.0)
    current_value: Mapped[float] = mapped_column(default=0.0)
    target_value: Mapped[float | None]
    position: Mapped[float] = mapped_column(default=0.0)


class Habit(Entity, SoftDelete, Base):
    __tablename__ = "habits"

    title: Mapped[str] = mapped_column(String(160))
    color: Mapped[str] = mapped_column(String(20), default="green")
    icon: Mapped[str] = mapped_column(String(40), default="")
    area_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("areas.id", ondelete="SET NULL"))
    goal_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("goals.id", ondelete="SET NULL"))
    per_week: Mapped[int] = mapped_column(default=7)
    # ISO weekdays; empty means "any days, per_week times"
    weekdays: Mapped[list[int]] = mapped_column(ARRAY(Integer), default=list)
    duration_min: Mapped[int] = mapped_column(default=30)
    window: Mapped[str] = mapped_column(String(10), default="any")  # morning|day|evening|any
    fixed_time: Mapped[time | None]
    in_plan: Mapped[bool] = mapped_column(default=False)  # reserve calendar time for it
    paused: Mapped[bool] = mapped_column(default=False)
    position: Mapped[float] = mapped_column(default=0.0)


class HabitLog(Entity, Base):
    __tablename__ = "habit_logs"
    __table_args__ = (UniqueConstraint("habit_id", "day"),)

    habit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("habits.id", ondelete="CASCADE"), index=True)
    day: Mapped[date]
    status: Mapped[str] = mapped_column(String(10), default="done")  # done|skipped
