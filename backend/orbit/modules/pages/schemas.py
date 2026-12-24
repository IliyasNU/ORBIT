"""Request and response bodies of the pages API."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from .databases import DatabaseSchema, DatabaseView

PageKind = Literal["page", "database", "row"]
Position = Annotated[float, Field(allow_inf_nan=False)]
Title = Annotated[str, StringConstraints(max_length=300)]
Icon = Annotated[str, StringConstraints(max_length=40)]
Blocks = Annotated[list[dict[str, Any]], Field(description="Document of the block editor")]


class PageNode(BaseModel):
    """A page in the sidebar tree."""

    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    parent_id: uuid.UUID | None
    kind: PageKind
    title: str
    icon: str
    position: float
    favorite: bool
    is_template: bool
    course_id: uuid.UUID | None
    project_id: uuid.UUID | None
    has_children: bool
    updated_at: datetime


class PageRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    kind: PageKind
    title: str
    icon: str


class ParentDatabase(PageRef):
    """The database a row belongs to, with the definitions needed to show its properties."""

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)
    schema_: DatabaseSchema = Field(alias="schema")


class PageMeta(BaseModel):
    """Everything about a page except its document."""

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)
    id: uuid.UUID
    parent_id: uuid.UUID | None
    kind: PageKind
    title: str
    icon: str
    version: int = Field(
        description="Send it back as `base_version` with the next change of content or structure"
    )
    position: float
    favorite: bool
    is_template: bool
    course_id: uuid.UUID | None
    project_id: uuid.UUID | None
    schema_: DatabaseSchema | None = Field(alias="schema", description="Databases only")
    views: list[DatabaseView] = Field(description="Databases only")
    properties: dict[str, Any] = Field(description="Rows only: values by property id")
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None


class PageOut(PageMeta):
    content: Blocks
    breadcrumbs: list[PageRef] = Field(description="From the top level down to the parent")
    database: ParentDatabase | None = Field(description="Rows only")


class PageSaved(PageMeta):
    undo_version: uuid.UUID | None = Field(
        None,
        description="Set when a change of properties could lose values: restoring this version brings them back",
    )


class PageCreate(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    title: Title | None = None
    kind: Literal["page", "database"] = "page"
    icon: Icon | None = None
    parent_id: uuid.UUID | None = None
    template: str | None = Field(
        None, max_length=60, description="`ref` of a template, or the id of any page to use as one"
    )
    course_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    content: Blocks | None = None
    schema_: DatabaseSchema | None = Field(None, alias="schema")
    views: list[DatabaseView] | None = Field(None, max_length=50)


class PagePatch(BaseModel):
    """Only the given fields change. `content` and `schema` need `base_version`; with an outdated one the answer
    is 409 `page_conflict` with the current `version`, and nothing changes."""

    model_config = ConfigDict(populate_by_name=True)
    title: Title | None = None
    icon: Icon | None = None
    favorite: bool | None = None
    is_template: bool | None = None
    parent_id: uuid.UUID | None = None
    position: Position | None = None
    course_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    base_version: int | None = None
    content: Blocks | None = None
    schema_: DatabaseSchema | None = Field(None, alias="schema")
    views: list[DatabaseView] | None = Field(None, max_length=50)
    properties: dict[str, Any] | None = Field(
        None, description="Rows only: values to change by property id, null clears a value, others stay"
    )


class PageMove(BaseModel):
    """`before` or `after` is a sibling at the new place, whose parent is used unless `parent_id` is given.
    Without a sibling the page goes to the end of `parent_id`, or of the top level."""

    parent_id: uuid.UUID | None = None
    before: uuid.UUID | None = None
    after: uuid.UUID | None = None


class PageIds(BaseModel):
    ids: list[uuid.UUID]


class PageTrashItem(BaseModel):
    id: uuid.UUID
    kind: PageKind
    title: str
    icon: str
    deleted_at: datetime
    pages: int = Field(description="Pages in this deletion, including the page itself")
    parent: PageRef | None


class PageVersionItem(BaseModel):
    id: uuid.UUID
    kind: Literal["content", "structure"] = Field(
        description="`structure` keeps the properties, views and lost values of a database"
    )
    title: str
    created_at: datetime = Field(description="When this state was current")
    preview: str
    words: int


class PageVersionOut(PageVersionItem):
    model_config = ConfigDict(populate_by_name=True)
    content: Blocks
    schema_: DatabaseSchema | None = Field(None, alias="schema")


class PageTemplate(BaseModel):
    ref: str = Field(description="Value for `template` when creating a page")
    source: Literal["builtin", "own"]
    kind: Literal["page", "database"]
    title: str
    description: str
    icon: str
    preview: str = Field(description="First lines of the page, or property names of a database")


class PageBacklink(PageRef):
    context: str = Field(description="Text around the link, empty when the link stands on its own")
    updated_at: datetime


class RowOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    title: str
    icon: str
    properties: dict[str, Any]
    position: float
    has_content: bool
    created_at: datetime
    updated_at: datetime


class RowPage(BaseModel):
    total: int
    items: list[RowOut]


class RowCreate(BaseModel):
    title: Title = ""
    icon: Icon = ""
    properties: dict[str, Any] = Field(default_factory=dict)
    before: uuid.UUID | None = None
    after: uuid.UUID | None = None


class RowPatch(BaseModel):
    title: Title | None = None
    icon: Icon | None = None
    properties: dict[str, Any] | None = Field(None, description="Values to change; null clears a value")


class RowOrder(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1, max_length=10_000)


class RowSelection(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1, max_length=10_000)


class RowsImported(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    created: int
    added_properties: list[str] = Field(description="Names of properties that were created from the header")
    unread: int = Field(description="Cells left empty because their text did not fit the property")
    schema_: DatabaseSchema = Field(alias="schema")
    version: int
