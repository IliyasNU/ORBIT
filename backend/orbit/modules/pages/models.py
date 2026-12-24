from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import Column, Computed, ForeignKey, Index, String, Text, Uuid, event, inspect
from sqlalchemy.dialects.postgresql import ARRAY, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from orbit.core.db import Base, Entity, SoftDelete

from .blocks import blocks_to_text, linked_pages


class Page(Entity, SoftDelete, Base):
    """A block document, a database (table with views), or a row of a database — all are pages."""

    __tablename__ = "pages"
    __table_args__ = (Index("ix_pages_links", "links", postgresql_using="gin"),)

    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("pages.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(10), default="page")  # page|database|row
    title: Mapped[str] = mapped_column(String(300), default="")
    icon: Mapped[str] = mapped_column(String(40), default="")
    content: Mapped[list[Any]] = mapped_column(default=list)  # block editor document
    text: Mapped[str] = mapped_column(Text, default="")  # plain text for search and the assistant
    # Pages this one links to, derived from the content; answers "what links here".
    links: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(Uuid), default=list, server_default="{}")
    version: Mapped[int] = mapped_column(default=1)
    position: Mapped[float] = mapped_column(default=0.0)
    favorite: Mapped[bool] = mapped_column(default=False)
    is_template: Mapped[bool] = mapped_column(default=False)
    course_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("courses.id", ondelete="SET NULL"), index=True
    )
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("projects.id", ondelete="SET NULL"), index=True
    )
    # database: {"properties": [{"id","name","type","options"}]}
    schema: Mapped[dict[str, Any]] = mapped_column(default=dict)
    # database: [{"id","name","type":"table|board|list|calendar","group","sort","filters","hidden"}]
    views: Mapped[list[dict[str, Any]]] = mapped_column(default=list)
    # row: values keyed by property id
    properties: Mapped[dict[str, Any]] = mapped_column(default=dict)
    import_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("imports.id", ondelete="SET NULL"), index=True
    )


# Indexed words of page texts, maintained by the database and never loaded with a page. The `russian`
# configuration stems Latin words with the English stemmer, so one vector serves both languages. The text is
# cut because a vector cannot exceed one megabyte.
Page.__table__.append_column(  # type: ignore[attr-defined]
    Column(
        "words",
        TSVECTOR,
        Computed("to_tsvector('russian', translate(left(text, 100000), 'ёЁ', 'еЕ'))", persisted=True),
    )
)
Index("ix_pages_words", Page.__table__.c.words, postgresql_using="gin")


class PageVersion(Entity, Base):
    __tablename__ = "page_versions"

    page_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pages.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(300), default="")
    content: Mapped[list[Any]] = mapped_column(default=list)
    # database: state before a change of its structure, {"schema": ..., "views": ..., "values": {row id: {...}}}
    data: Mapped[dict[str, Any]] = mapped_column(default=dict, server_default="{}")


@event.listens_for(Page, "before_insert")
@event.listens_for(Page, "before_update")
def _derive_from_content(_mapper: Any, _connection: Any, page: Page) -> None:
    """Text and links follow the content no matter which module writes the page."""
    attrs = inspect(page).attrs
    if attrs.content.history.has_changes():
        page.links = linked_pages(page.content)
        # The text of a row also holds its properties and is written together with them.
        given = page.text if page.kind == "row" else attrs.text.history.has_changes()
        if not given:
            page.text = blocks_to_text(page.content)
