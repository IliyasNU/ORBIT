"""Housekeeping that runs once a day."""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import delete, or_, select, update
from sqlalchemy.orm import Session

from orbit.core import clock
from orbit.core.db import Base, SoftDelete
from orbit.modules.accounts.models import LoginSession
from orbit.modules.notifications.models import Notification
from orbit.modules.planner.models import Proposal

KEEP = timedelta(days=30)


def empty_trash(db: Session, before: datetime) -> None:
    """Delete for good what was thrown away before a moment, and only that.

    Deleting a row takes everything below it along. A task that was taken out of the trash, or got there later than its
    course, is therefore cut loose first.
    """
    models = [m.class_ for m in Base.registry.mappers if issubclass(m.class_, SoftDelete)]
    for parent in models:
        gone = select(parent.id).where(parent.deleted_at < before)
        for model in models:
            for fk in model.__table__.foreign_keys:
                if fk.column.table is parent.__table__ and fk.parent.nullable:
                    stays = or_(model.deleted_at.is_(None), model.deleted_at >= before)
                    db.execute(update(model).where(fk.parent.in_(gone), stays).values({fk.parent.key: None}))
    for model in models:
        db.execute(delete(model).where(model.deleted_at < before))


def run(db: Session) -> None:
    now = clock.now()
    empty_trash(db, now - KEEP)
    db.execute(delete(LoginSession).where(LoginSession.expires_at < now))
    db.execute(delete(Notification).where(Notification.deliver_at < now - timedelta(days=60)))
    db.execute(delete(Proposal).where(Proposal.created_at < now - timedelta(days=60)))
    db.commit()
