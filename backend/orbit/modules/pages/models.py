from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from orbit.core.db import Base, Entity, SoftDelete


class Page(Entity, SoftDelete, Base):
    """A block document, a database (table with views), or a row of a database — all are pages."""

    __tablename__ = "pages"

    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("pages.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(10), default="page")  # page|database|row
    title: Mapped[str] = mapped_column(String(300), default="")
    icon: Mapped[str] = mapped_column(String(40), default="")
    content: Mapped[list[Any]] = mapped_column(default=list)  # block editor document
    text: Mapped[str] = mapped_column(Text, default="")  # plain text for search and the assistant
    version: Mapped[int] = mapped_column(default=1)
    position: Mapped[float] = mapped_column(default=0.0)
    favorite: Mapped[bool] = mapped_column(default=False)
    is_template: Mapped[bool] = mapped_column(default=False)
    course_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("courses.id", ondelete="SET NULL"), index=True)
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("projects.id", ondelete="SET NULL"), index=True
    )
    # database: {"properties": [{"id","name","type","options"}]}
    schema: Mapped[dict[str, Any]] = mapped_column(default=dict)
    # database: [{"id","name","type":"table|board|list|calendar","group","sort","filters","hidden"}]
    views: Mapped[list[dict[str, Any]]] = mapped_column(default=list)
    # row: values keyed by property id
    properties: Mapped[dict[str, Any]] = mapped_column(default=dict)
    import_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("imports.id", ondelete="SET NULL"), index=True)


class PageVersion(Entity, Base):
    __tablename__ = "page_versions"

    page_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pages.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(300), default="")
    content: Mapped[list[Any]] = mapped_column(default=list)
