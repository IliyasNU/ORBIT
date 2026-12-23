"""Housekeeping that runs once a day."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import delete
from sqlalchemy.orm import Session

from orbit.core import clock
from orbit.core.db import Base, SoftDelete
from orbit.modules.accounts.models import LoginSession
from orbit.modules.notifications.models import Notification
from orbit.modules.planner.models import Proposal

KEEP = timedelta(days=30)


def run(db: Session) -> None:
    now = clock.now()
    for mapper in Base.registry.mappers:
        model = mapper.class_
        if issubclass(model, SoftDelete):
            db.execute(delete(model).where(model.deleted_at < now - KEEP))
    db.execute(delete(LoginSession).where(LoginSession.expires_at < now))
    db.execute(delete(Notification).where(Notification.deliver_at < now - timedelta(days=60)))
    db.execute(delete(Proposal).where(Proposal.created_at < now - timedelta(days=60)))
    db.commit()
