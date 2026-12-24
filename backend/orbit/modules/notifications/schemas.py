from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

NotificationKind = Literal["digest", "event", "block", "deadline", "reminder", "review", "plan"]


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    kind: NotificationKind
    title: str
    body: str
    link: str = Field(description="Address inside the interface, e.g. /plan?date=2027-01-18")
    meta: dict[str, Any]
    deliver_at: datetime
    read_at: datetime | None


class NotificationsOut(BaseModel):
    items: list[NotificationOut]
    unread: int


class ReadIn(BaseModel):
    ids: list[uuid.UUID] = Field(default_factory=list, max_length=500)
    all: bool = False


class UnreadOut(BaseModel):
    unread: int


class ReminderIn(BaseModel):
    """Either a moment (`remind_at`) or a distance to the deadline or event (`before_min`)."""

    task_id: uuid.UUID | None = None
    event_id: uuid.UUID | None = None
    title: str = Field("", max_length=300)
    remind_at: AwareDatetime | None = None
    before_min: int | None = Field(None, ge=0, le=60 * 24 * 60)

    @model_validator(mode="after")
    def _one_moment(self):
        if (self.remind_at is None) == (self.before_min is None):
            raise ValueError("give either remind_at or before_min")
        return self


class ReminderPatch(BaseModel):
    title: str | None = Field(None, max_length=300)
    remind_at: AwareDatetime | None = None
    before_min: int | None = Field(None, ge=0, le=60 * 24 * 60)


class ReminderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    task_id: uuid.UUID | None
    event_id: uuid.UUID | None
    title: str
    subject: str = Field("", description="What it is about: the own title, or the title of the task or event")
    remind_at: datetime
    before_min: int | None = Field(description="Set when the reminder follows its deadline or event")
    fired_at: datetime | None


class PushKeyOut(BaseModel):
    key: str = Field(description="VAPID public key, URL-safe base64, for PushManager.subscribe")


class PushKeys(BaseModel):
    p256dh: str = Field(min_length=80, max_length=200)
    auth: str = Field(min_length=16, max_length=100)


class PushSubscriptionIn(BaseModel):
    """What `PushSubscription.toJSON()` returns in the browser."""

    endpoint: str = Field(min_length=10, max_length=2000)
    keys: PushKeys


class PushUnsubscribeIn(BaseModel):
    endpoint: str = Field(max_length=2000)


class PushTestOut(BaseModel):
    sent: int
    failed: int = Field(description="Temporary failures; the subscription is kept")
    removed: int = Field(description="Subscriptions the push service no longer knows")
