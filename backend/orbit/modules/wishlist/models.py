from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import ForeignKey, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from orbit.core.db import Base, Entity, SoftDelete


class WishItem(Entity, SoftDelete, Base):
    __tablename__ = "wish_items"

    title: Mapped[str] = mapped_column(String(300))
    note: Mapped[str] = mapped_column(Text, default="")
    url: Mapped[str] = mapped_column(Text, default="")
    price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    currency: Mapped[str] = mapped_column(String(3), default="KZT")
    need: Mapped[int] = mapped_column(default=1)  # 1 nice to have · 2 useful · 3 necessary
    status: Mapped[str] = mapped_column(String(20), default="considering")  # considering|bought|dropped
    needed_by: Mapped[date | None]
    cool_off_until: Mapped[date | None]
    bought_on: Mapped[date | None]
    paid: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    course_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("courses.id", ondelete="SET NULL"))
    project_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("projects.id", ondelete="SET NULL"))
    goal_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("goals.id", ondelete="SET NULL"))
    material_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("materials.id", ondelete="SET NULL"))
