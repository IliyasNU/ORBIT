from __future__ import annotations

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from orbit.core.db import Base, Entity


class Area(Entity, Base):
    """A sphere of life (university, bootcamp, health…). Gives colour and balance to everything else."""

    __tablename__ = "areas"

    name: Mapped[str] = mapped_column(String(80))
    color: Mapped[str] = mapped_column(String(20), default="slate")
    icon: Mapped[str] = mapped_column(String(40), default="circle")
    position: Mapped[float] = mapped_column(default=0.0)
