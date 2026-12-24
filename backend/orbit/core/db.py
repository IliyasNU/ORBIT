from __future__ import annotations

import uuid
from collections.abc import Iterator
from datetime import datetime
from typing import Any, TypeVar

from sqlalchemy import DateTime, ForeignKey, MetaData, create_engine, func, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from .config import settings
from .errors import NotFound


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s",
            "pk": "pk_%(table_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
        }
    )
    type_annotation_map = {
        dict[str, Any]: JSONB,
        list[dict[str, Any]]: JSONB,
        list[Any]: JSONB,
        datetime: DateTime(timezone=True),
    }


class Entity:
    """Primary key, owner and timestamps shared by every user-owned table."""

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class SoftDelete:
    """Deleted rows stay restorable from the trash until purged."""

    deleted_at: Mapped[datetime | None] = mapped_column(default=None, index=True)


engine = create_engine(settings().database_url, pool_pre_ping=True, pool_size=10, max_overflow=20)
SessionLocal = sessionmaker(engine, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    with SessionLocal() as db:
        yield db


def one_at_a_time(db: Session, user_id: uuid.UUID) -> None:
    """Let the changes of one person happen one after the other, until the transaction ends.

    A double click, a second tab or the background worker would otherwise both see the state before the change and both
    carry it out. What was read before the lock may be out of date, so it is read again.
    """
    db.flush()
    db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(f"user:{user_id}", 0))))
    db.expire_all()


M = TypeVar("M", bound=Base)


def owned(db: Session, model: type[M], id_: uuid.UUID | str, user_id: uuid.UUID, *, deleted: bool = False) -> M:
    """Load a row by id for its owner or raise 404. Never leaks other users' rows."""
    row = db.get(model, id_ if isinstance(id_, uuid.UUID) else uuid.UUID(str(id_)))
    if row is None or row.user_id != user_id:  # type: ignore[attr-defined]
        raise NotFound(model.__tablename__)
    if not deleted and getattr(row, "deleted_at", None) is not None:
        raise NotFound(model.__tablename__)
    return row


def check_ref(db: Session, model: type[M], id_: uuid.UUID | None, user_id: uuid.UUID) -> None:
    """Validate that a foreign reference supplied by a client belongs to the same user."""
    if id_ is not None:
        owned(db, model, id_, user_id)


def live(model: type[M], user_id: uuid.UUID):
    """SELECT for a user's rows, excluding soft-deleted ones."""
    stmt = select(model).where(model.user_id == user_id)  # type: ignore[attr-defined]
    if hasattr(model, "deleted_at"):
        stmt = stmt.where(model.deleted_at.is_(None))
    return stmt
