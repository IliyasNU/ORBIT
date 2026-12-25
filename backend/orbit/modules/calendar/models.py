from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from orbit.core.db import Base, Entity, SoftDelete


class CalendarSource(Entity, Base):
    """A subscribed external calendar (Google, Outlook, Moodle… by private ICS address). Read-only."""

    __tablename__ = "calendar_sources"

    name: Mapped[str] = mapped_column(String(120))
    url: Mapped[str] = mapped_column(Text)
    color: Mapped[str] = mapped_column(String(20), default="slate")
    busy: Mapped[bool] = mapped_column(default=True)
    enabled: Mapped[bool] = mapped_column(default=True)
    etag: Mapped[str] = mapped_column(String(300), default="")
    synced_at: Mapped[datetime | None]
    error: Mapped[str] = mapped_column(String(60), default="")


class Event(Entity, SoftDelete, Base):
    """A fixed commitment: class, meeting, shift. Recurrence follows wall-clock time in `timezone`."""

    __tablename__ = "events"
    __table_args__ = (Index("ix_events_user_start", "user_id", "start_at"),)

    title: Mapped[str] = mapped_column(String(300))
    kind: Mapped[str] = mapped_column(String(20), default="event")  # class|event|work|meeting|personal|workout
    start_at: Mapped[datetime]
    end_at: Mapped[datetime]
    all_day: Mapped[bool] = mapped_column(default=False)
    timezone: Mapped[str] = mapped_column(String(64), default="UTC")
    rrule: Mapped[str | None] = mapped_column(String(300))
    until: Mapped[datetime | None]  # end of recurrence, denormalised for range queries
    location: Mapped[str] = mapped_column(String(300), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    busy: Mapped[bool] = mapped_column(default=True)
    color: Mapped[str | None] = mapped_column(String(20))
    course_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), index=True)
    project_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("projects.id", ondelete="SET NULL"))
    area_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("areas.id", ondelete="SET NULL"))
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("calendar_sources.id", ondelete="CASCADE"), index=True
    )
    external_uid: Mapped[str | None] = mapped_column(String(400), index=True)
    import_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("imports.id", ondelete="SET NULL"), index=True)


class EventException(Entity, Base):
    """One changed or cancelled occurrence of a recurring event."""

    __tablename__ = "event_exceptions"
    # Checked at the end of a change: when a series moves by a week, each day takes the place of the next one.
    __table_args__ = (UniqueConstraint("event_id", "original_start", deferrable=True, initially="DEFERRED"),)

    event_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), index=True)
    original_start: Mapped[datetime]
    cancelled: Mapped[bool] = mapped_column(default=False)
    start_at: Mapped[datetime | None]
    end_at: Mapped[datetime | None]
    # Only what differs is stored; everything else keeps following the series.
    title: Mapped[str | None] = mapped_column(String(300))
    location: Mapped[str | None] = mapped_column(String(300))
    notes: Mapped[str | None] = mapped_column(Text)

    @property
    def own(self) -> bool:
        """Whether this day has anything of its own, apart from being cancelled."""
        return any(v is not None for v in (self.start_at, self.title, self.location, self.notes))
