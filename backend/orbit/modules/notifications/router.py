from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Query, Request
from sqlalchemy.orm import Session

from orbit.core.db import check_ref, owned
from orbit.core.deps import Auth, Db, Me
from orbit.core.errors import Conflict
from orbit.modules.accounts.service import prefs as user_prefs
from orbit.modules.calendar.models import Event
from orbit.modules.work.models import Task

from . import links, push, reminders, service
from .language import lang
from .models import Reminder
from .schemas import (
    NotificationsOut,
    PushKeyOut,
    PushSubscriptionIn,
    PushTestOut,
    PushUnsubscribeIn,
    ReadIn,
    ReminderIn,
    ReminderOut,
    ReminderPatch,
    UnreadOut,
)

router = APIRouter(prefix="/api", tags=["notifications"])


@router.get("/notifications")
def list_notifications(
    user: Me, db: Db, limit: int = Query(50, ge=1, le=200), before: datetime | None = None
) -> NotificationsOut:
    """Delivered notifications, newest first. Pass `before` (a `deliver_at`) to load older ones."""
    return service.listing(db, user, limit, before)


@router.post("/notifications/read")
def read_notifications(body: ReadIn, user: Me, db: Db) -> UnreadOut:
    left = service.mark_read(db, user, None if body.all else body.ids)
    db.commit()
    return UnreadOut(unread=left)


@router.delete("/notifications/{notification_id}", status_code=204)
def delete_notification(notification_id: uuid.UUID, user: Me, db: Db) -> None:
    service.remove(db, user, notification_id)
    db.commit()


# --- reminders -------------------------------------------------------------------------------------


def _out(db: Session, rows: list[Reminder]) -> list[ReminderOut]:
    names = reminders.subjects(db, rows)
    return [ReminderOut.model_validate(r).model_copy(update={"subject": names[r.id]}) for r in rows]


@router.get("/reminders")
def list_reminders(
    user: Me, db: Db, task_id: uuid.UUID | None = None, event_id: uuid.UUID | None = None
) -> list[ReminderOut]:
    """Reminders that are still ahead, the nearest first."""
    check_ref(db, Task, task_id, user.id)
    check_ref(db, Event, event_id, user.id)
    return _out(db, reminders.pending(db, user, task_id=task_id, event_id=event_id))


@router.post("/reminders", status_code=201)
def create_reminder(body: ReminderIn, user: Me, db: Db) -> ReminderOut:
    row = reminders.create(db, user, **body.model_dump())
    db.commit()
    return _out(db, [row])[0]


@router.patch("/reminders/{reminder_id}")
def update_reminder(reminder_id: uuid.UUID, body: ReminderPatch, user: Me, db: Db) -> ReminderOut:
    row = owned(db, Reminder, reminder_id, user.id)
    reminders.save(db, user, row, **body.model_dump(exclude_unset=True))
    db.commit()
    return _out(db, [row])[0]


@router.delete("/reminders/{reminder_id}", status_code=204)
def delete_reminder(reminder_id: uuid.UUID, user: Me, db: Db) -> None:
    db.delete(owned(db, Reminder, reminder_id, user.id))
    db.commit()


# --- web push --------------------------------------------------------------------------------------


@router.get("/push/key")
def get_push_key(user: Me) -> PushKeyOut:
    return PushKeyOut(key=push.public_key())


@router.post("/push/subscribe", status_code=204)
def subscribe_push(body: PushSubscriptionIn, request: Request, auth: Auth, db: Db) -> None:
    push.subscribe(db, auth[1], body.endpoint, body.keys, request.headers.get("user-agent", ""))
    db.commit()


@router.post("/push/unsubscribe", status_code=204)
def unsubscribe_push(body: PushUnsubscribeIn, user: Me, db: Db) -> None:
    push.unsubscribe(db, user, body.endpoint)
    db.commit()


@router.post("/push/test")
def send_test_push(user: Me, db: Db) -> PushTestOut:
    """Send a sample message to all devices of the user, whatever the notification preferences are."""
    targets = push.subscriptions(db, user)
    if not targets:
        raise Conflict("push_not_subscribed")
    text = lang(user_prefs(user).locale)
    body = text.pick("Уведомления на этом устройстве работают", "Notifications work on this device")
    out = push.send(db, targets, push.message("test", "ORBIT", body, links.TODAY, "test"), ttl=60)
    db.commit()
    return PushTestOut(sent=out.sent, failed=out.failed, removed=out.removed)
