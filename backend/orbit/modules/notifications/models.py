from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from orbit.core.db import Base, Entity


class Reminder(Entity, Base):
    """A reminder the user asked for explicitly, at a moment or relative to a deadline/event."""

    __tablename__ = "reminders"

    task_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), index=True)
    event_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(300), default="")
    remind_at: Mapped[datetime] = mapped_column(index=True)
    # Minutes before the deadline or event. When set, `remind_at` follows that moment if it is moved.
    before_min: Mapped[int | None]
    fired_at: Mapped[datetime | None]


class Notification(Entity, Base):
    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint("user_id", "dedupe_key"),
        Index("ix_notifications_user_due", "user_id", "deliver_at"),
    )

    kind: Mapped[str] = mapped_column(String(20))  # digest|event|block|deadline|reminder|review|plan
    title: Mapped[str] = mapped_column(String(300))
    body: Mapped[str] = mapped_column(Text, default="")
    link: Mapped[str] = mapped_column(String(300), default="")
    meta: Mapped[dict[str, Any]] = mapped_column(default=dict)
    dedupe_key: Mapped[str] = mapped_column(String(200))
    deliver_at: Mapped[datetime]
    pushed_at: Mapped[datetime | None]
    read_at: Mapped[datetime | None]


class PushSubscription(Entity, Base):
    __tablename__ = "push_subscriptions"

    # Signing out, being signed out from elsewhere and changing the password all end the messages to that device.
    session_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("login_sessions.id", ondelete="CASCADE"), index=True)
    endpoint: Mapped[str] = mapped_column(Text, unique=True)
    p256dh: Mapped[str] = mapped_column(String(200))
    auth: Mapped[str] = mapped_column(String(100))
    user_agent: Mapped[str] = mapped_column(String(300), default="")
