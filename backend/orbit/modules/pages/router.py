from __future__ import annotations

import posixpath
import uuid
from collections.abc import Iterator, Sequence
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Query, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select

from orbit.core import clock
from orbit.core.db import SessionLocal, check_ref, live, owned
from orbit.core.deps import Db, Me
from orbit.core.errors import NotFound, OrbitError
from orbit.modules.accounts.models import User
from orbit.modules.accounts.service import prefs as user_prefs
from orbit.modules.files.archive import download, safe_filename, stream_zip
from orbit.modules.files.service import UploadRoute, upload_limit
from orbit.modules.study.models import Course
from orbit.modules.work.models import Project

from . import databases, service, templates
from .blocks import blocks_to_text
from .export import MarkdownExport
from .models import Page, PageVersion
from .schemas import (
    PageBacklink,
    PageCreate,
    PageIds,
    PageMeta,
    PageMove,
    PageNode,
    PageOut,
    PagePatch,
    PageRef,
    PageSaved,
    PageTemplate,
    PageTrashItem,
    PageVersionItem,
    PageVersionOut,
    ParentDatabase,
    RowCreate,
    RowOrder,
    RowOut,
    RowPage,
    RowPatch,
    RowSelection,
    RowsImported,
)

router = APIRouter(prefix="/api/pages", tags=["pages"], route_class=UploadRoute)


def _check_links(db: Db, user: User, data: dict[str, Any]) -> None:
    check_ref(db, Course, data.get("course_id"), user.id)
    check_ref(db, Project, data.get("project_id"), user.id)


def _meta(page: Page) -> dict[str, Any]:
    is_database = page.kind == "database"
    return {
        **{
            key: getattr(page, key)
            for key in PageMeta.model_fields
            if key not in ("schema_", "views", "properties")
        },
        "schema": databases.load_schema(page.schema) if is_database else None,
        "views": databases.load_views(page.views) if is_database else [],
        "properties": page.properties if page.kind == "row" else {},
    }


def _out(db: Db, page: Page) -> PageOut:
    path = service.ancestors(db, page)
    database = path[-1] if path and page.kind == "row" and path[-1].kind == "database" else None
    return PageOut(
        **_meta(page),
        content=page.content,
        breadcrumbs=[PageRef.model_validate(p) for p in path],
        database=ParentDatabase(
            **PageRef.model_validate(database).model_dump(), schema=databases.load_schema(database.schema)
        )
        if database
        else None,
    )


def _row(row: Page) -> RowOut:
    return RowOut(
        **{key: getattr(row, key) for key in RowOut.model_fields if key != "has_content"},
        has_content=bool(row.content),
    )


# -- tree -----------------------------------------------------------------------------------------------------


@router.get("/tree")
def page_tree(user: Me, db: Db) -> list[PageNode]:
    """All pages and databases in display order. Rows of databases and pages inside them are not included."""
    return [PageNode.model_validate(node) for node in service.tree(db, user.id)]


@router.post("", status_code=201)
def create_page(body: PageCreate, user: Me, db: Db) -> PageOut:
    """Create an empty page or database, one from a template, or one with the given content."""
    data = body.model_dump(include={"course_id", "project_id"})
    _check_links(db, user, data)
    prefs = user_prefs(user)
    if body.template:
        page = _from_template(db, user, body)
    else:
        page = service.create_page(
            db,
            user.id,
            title=body.title or "",
            icon=body.icon or "",
            kind=body.kind,
            parent_id=body.parent_id,
            content=body.content,
            schema=body.schema_,
            views=body.views,
            locale=prefs.locale,
            **data,
        )
    db.commit()
    db.refresh(page)
    return _out(db, page)


def _from_template(db: Db, user: User, body: PageCreate) -> Page:
    prefs = user_prefs(user)
    links = {"course_id": body.course_id, "project_id": body.project_id}
    if template := templates.get(body.template or ""):
        text = template.text(prefs.locale)
        today = clock.today(prefs.timezone)
        title = templates.fill(text.title, today, prefs.locale, prefs.week_start)
        content = templates.build_blocks(
            templates.fill(text.body, today, prefs.locale, prefs.week_start), links
        )
        return service.create_page(
            db,
            user.id,
            title=body.title or title,
            icon=template.icon if body.icon is None else body.icon,
            kind=template.kind,
            parent_id=body.parent_id,
            content=content,
            schema=text.schema,
            views=text.views,
            locale=prefs.locale,
            **links,
        )
    try:
        source = owned(db, Page, uuid.UUID(body.template or ""), user.id)
    except ValueError as exc:
        raise NotFound("template") from exc
    if body.parent_id and owned(db, Page, body.parent_id, user.id).kind == "database":
        raise OrbitError("invalid_parent", status=422)
    page = service.copy_page(
        db, source, title=body.title, parent_id=body.parent_id, as_template_instance=True, **links
    )
    if body.icon is not None:
        page.icon = body.icon
    return page


# -- templates and trash (before the routes with an id) -------------------------------------------------------


@router.get("/templates")
def list_page_templates(user: Me, db: Db) -> list[PageTemplate]:
    """The user's own templates first, then the built-in ones in the language of the interface."""
    locale = user_prefs(user).locale
    own = db.scalars(live(Page, user.id).where(Page.is_template).order_by(Page.title, Page.created_at))
    return [
        PageTemplate(
            ref=str(page.id),
            source="own",
            kind="database" if page.kind == "database" else "page",
            title=page.title,
            description="",
            icon=page.icon,
            preview="\n".join(p.name for p in databases.load_schema(page.schema).properties)
            if page.kind == "database"
            else "\n".join(page.text.split("\n")[:14])[:1000],
        )
        for page in own
    ] + [
        PageTemplate(
            ref=template.key,
            source="builtin",
            kind=template.kind,
            title=text.name,
            description=text.description,
            icon=template.icon,
            preview=templates.fill(
                templates.preview(text),
                clock.today(user_prefs(user).timezone),
                locale,
                user_prefs(user).week_start,
            ),
        )
        for template in templates.TEMPLATES
        for text in [template.text(locale)]
    ]


@router.get("/trash")
def page_trash(user: Me, db: Db) -> list[PageTrashItem]:
    """Deleted pages, latest first. What went to the trash together is one item."""
    return [
        PageTrashItem(
            **PageRef.model_validate(item.page).model_dump(),
            deleted_at=item.page.deleted_at,
            pages=item.pages,
            parent=PageRef.model_validate(item.parent) if item.parent else None,
        )
        for item in service.list_trash(db, user.id)
    ]


@router.delete("/trash")
def empty_page_trash(user: Me, db: Db) -> PageIds:
    ids = service.empty_trash(db, user.id)
    db.commit()
    return PageIds(ids=ids)


# -- one page -------------------------------------------------------------------------------------------------


@router.get("/{page_id}")
def get_page(page_id: uuid.UUID, user: Me, db: Db, deleted: bool = False) -> PageOut:
    """A page with its document. `deleted=true` also opens pages from the trash."""
    return _out(db, owned(db, Page, page_id, user.id, deleted=deleted))


@router.patch("/{page_id}")
def patch_page(page_id: uuid.UUID, body: PagePatch, user: Me, db: Db) -> PageSaved:
    page = owned(db, Page, page_id, user.id)
    data = body.model_dump(
        exclude_unset=True, exclude={"schema_", "views", "content", "base_version", "properties"}
    )
    _check_links(db, user, data)
    given = body.model_fields_set
    undo = None

    guarded = {"content", "schema_"} & given
    if guarded and body.base_version is None:
        raise OrbitError("base_version_required", status=422)
    if guarded or (body.base_version is not None and "views" in given):
        service.lock_version(db, page, body.base_version)
    if "content" in given:
        service.save_content(db, page, body.content or [], body.base_version)
    if (body.schema_ or body.views is not None) and page.kind != "database":
        raise OrbitError("not_a_database", status=422)
    if body.schema_ or body.views is not None:
        undo = service.save_structure(db, page, body.schema_, body.views, user_prefs(user).locale)
    if body.properties:
        service.patch_values(db, page, body.properties)

    if data.get("is_template") and page.kind == "row":
        raise OrbitError("rows_are_not_templates", status=422)
    if "parent_id" in data and data["parent_id"] != page.parent_id:
        service.place(db, page, data["parent_id"])
    data.pop("parent_id", None)
    if data.get("title") is not None:
        data["title"] = service.clean_title(data["title"])
    for key, value in data.items():
        if value is not None or key in ("course_id", "project_id"):
            setattr(page, key, value)
    db.commit()
    db.refresh(page)
    return PageSaved(**_meta(page), undo_version=undo.id if undo else None)


@router.post("/{page_id}/move")
def move_page(page_id: uuid.UUID, body: PageMove, user: Me, db: Db) -> PageSaved:
    """Move a page to another parent or place. A page put into a database becomes a row of it, and a row taken
    out of one becomes a page."""
    page = owned(db, Page, page_id, user.id)
    parent_id, sibling = body.parent_id, body.before or body.after
    if sibling and "parent_id" not in body.model_fields_set:
        parent_id = owned(db, Page, sibling, user.id).parent_id
    service.place(db, page, parent_id, before=body.before, after=body.after)
    db.commit()
    db.refresh(page)
    return PageSaved(**_meta(page))


@router.post("/{page_id}/duplicate", status_code=201)
def duplicate_page(page_id: uuid.UUID, user: Me, db: Db) -> PageOut:
    """Copy a page with everything inside it and put the copy right after the original."""
    source = owned(db, Page, page_id, user.id)
    if source.kind == "row":
        service.check_room(db, service.database_of(db, source.parent_id, user.id), 1)
    title = service.copy_title(db, source, user_prefs(user).locale)
    page = service.copy_page(db, source, title=title, parent_id=source.parent_id)
    service.place(db, page, source.parent_id, after=source.id)
    db.commit()
    db.refresh(page)
    return _out(db, page)


@router.delete("/{page_id}")
def delete_page(page_id: uuid.UUID, user: Me, db: Db, permanent: bool = False) -> PageIds:
    """Move a page to the trash with everything inside it. With `permanent=true` a page that is already in the
    trash is removed for good. Gives the ids of all pages concerned."""
    page = owned(db, Page, page_id, user.id, deleted=permanent)
    ids = service.delete_forever(db, page) if permanent else service.trash(db, [page.id])
    db.commit()
    return PageIds(ids=ids)


@router.post("/{page_id}/restore")
def restore_page(page_id: uuid.UUID, user: Me, db: Db) -> PageIds:
    """Bring a page back from the trash together with the pages deleted along with it."""
    ids = service.restore(db, owned(db, Page, page_id, user.id, deleted=True))
    db.commit()
    return PageIds(ids=ids)


@router.get("/{page_id}/backlinks")
def page_backlinks(page_id: uuid.UUID, user: Me, db: Db) -> list[PageBacklink]:
    """Pages that link to this one, recently changed first."""
    page = owned(db, Page, page_id, user.id)
    return [
        PageBacklink(
            **PageRef.model_validate(link.page).model_dump(),
            context=link.context,
            updated_at=link.page.updated_at,
        )
        for link in service.backlinks(db, page)
    ]


@router.get("/{page_id}/export", response_class=StreamingResponse)
def export_page(page_id: uuid.UUID, user: Me, db: Db) -> StreamingResponse:
    """The page as Markdown: one `.md` file (`.csv` for a plain database), or a `.zip` when it has pages inside
    or attached files."""
    page = owned(db, Page, page_id, user.id)
    prefs, user_id = user_prefs(user), user.id
    export = MarkdownExport(db, user_id, prefs, [page.id])
    if export.is_single():
        path, chunks = next(export.entries())
        kind = "text/csv" if path.endswith(".csv") else "text/markdown"
        return download(
            b"".join(chunks).splitlines(keepends=True), posixpath.basename(path), f"{kind}; charset=utf-8"
        )
    name = safe_filename(page.title, "orbit") + ".zip"

    def archive() -> Iterator[bytes]:
        with SessionLocal() as session:
            yield from stream_zip(MarkdownExport(session, user_id, prefs, [page_id]).entries(), clock.now())

    return download(archive(), name, "application/zip")


# -- history --------------------------------------------------------------------------------------------------


def _version(db: Db, page: Page, version_id: uuid.UUID) -> PageVersion:
    version = owned(db, PageVersion, version_id, page.user_id)
    if version.page_id != page.id:
        raise NotFound(PageVersion.__tablename__)
    return version


def _version_item(version: PageVersion) -> dict[str, Any]:
    text = blocks_to_text(version.content)
    schema = databases.load_schema(version.data.get("schema")) if version.data else None
    if schema:
        text = " · ".join(p.name for p in schema.properties)
    return {
        "id": version.id,
        "kind": "structure" if schema else "content",
        "title": version.title,
        "created_at": version.created_at,
        "preview": " ".join(text.split())[:200],
        "words": 0 if schema else len(text.split()),
        "schema": schema,
    }


@router.get("/{page_id}/versions")
def list_page_versions(page_id: uuid.UUID, user: Me, db: Db) -> list[PageVersionItem]:
    """Earlier states of a page, latest first."""
    page = owned(db, Page, page_id, user.id)
    versions = db.scalars(
        select(PageVersion).where(PageVersion.page_id == page.id).order_by(*service.NEWEST_FIRST)
    )
    return [PageVersionItem(**{k: v for k, v in _version_item(x).items() if k != "schema"}) for x in versions]


@router.get("/{page_id}/versions/{version_id}")
def get_page_version(page_id: uuid.UUID, version_id: uuid.UUID, user: Me, db: Db) -> PageVersionOut:
    version = _version(db, owned(db, Page, page_id, user.id), version_id)
    return PageVersionOut(**_version_item(version), content=version.content)


@router.post("/{page_id}/versions/{version_id}/restore")
def restore_page_version(page_id: uuid.UUID, version_id: uuid.UUID, user: Me, db: Db) -> PageOut:
    """Return to an earlier state. The current state is kept in the history first."""
    page = owned(db, Page, page_id, user.id)
    service.restore_version(db, page, _version(db, page, version_id))
    db.commit()
    db.refresh(page)
    return _out(db, page)


# -- rows of a database ---------------------------------------------------------------------------------------


def _database(page_id: uuid.UUID, user: Me, db: Db) -> Page:
    return service.database_of(db, page_id, user.id)


Database = Annotated[Page, Depends(_database)]


def _own_row(db: Db, database: Page, row_id: uuid.UUID) -> Page:
    row = owned(db, Page, row_id, database.user_id)
    if row.parent_id != database.id or row.kind != "row":
        raise NotFound(Page.__tablename__)
    return row


@router.get("/{page_id}/rows")
def list_rows(
    database: Database,
    db: Db,
    limit: Annotated[int, Query(ge=1, le=2000)] = 1000,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> RowPage:
    """Rows in their own order. Views are applied by the client, which has the whole table at hand."""
    stmt = service.rows_of(database)
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    filled = func.jsonb_array_length(Page.content) > 0
    columns = [getattr(Page, key) for key in RowOut.model_fields if key != "has_content"]
    rows = db.execute(
        stmt.with_only_columns(*columns, filled.label("has_content")).limit(limit).offset(offset)
    )
    return RowPage(total=total, items=[RowOut.model_validate(row) for row in rows])


@router.post("/{page_id}/rows", status_code=201)
def create_row(body: RowCreate, database: Database, db: Db) -> RowOut:
    service.check_room(db, database, 1)
    row = service.create_page(
        db,
        database.user_id,
        title=body.title,
        icon=body.icon,
        kind="row",
        parent_id=database.id,
        properties=body.properties,
    )
    if body.before or body.after:
        service.place(db, row, database.id, before=body.before, after=body.after)
    db.commit()
    db.refresh(row)
    return _row(row)


@router.patch("/{page_id}/rows/{row_id}")
def patch_row(row_id: uuid.UUID, body: RowPatch, database: Database, db: Db) -> RowOut:
    row = _own_row(db, database, row_id)
    if body.properties:
        db.refresh(row, with_for_update=True)
        service.patch_values(db, row, body.properties)
    if body.title is not None:
        row.title = service.clean_title(body.title)
    if body.icon is not None:
        row.icon = body.icon
    db.commit()
    db.refresh(row)
    return _row(row)


@router.post("/{page_id}/rows/reorder", status_code=204)
def reorder_rows(body: RowOrder, database: Database, db: Db) -> None:
    """Arrange rows in the given order. Rows that are not listed keep their places."""
    service.reorder_rows(db, database, body.ids)
    db.commit()


@router.post("/{page_id}/rows/delete")
def delete_rows(body: RowSelection, database: Database, db: Db) -> PageIds:
    """Move several rows to the trash."""
    known = set(db.scalars(service.rows_of(database).with_only_columns(Page.id)))
    if not known.issuperset(body.ids):
        raise NotFound(Page.__tablename__)
    ids = service.trash(db, body.ids)
    db.commit()
    return PageIds(ids=ids)


@router.post("/{page_id}/rows/import", status_code=201)
def import_rows(user: Me, database: Database, db: Db, file: Annotated[UploadFile, File()]) -> RowsImported:
    """Add rows from a CSV file. Columns are matched with properties by name, new ones become properties with a
    type inferred from their values."""
    style = databases.STYLES[user_prefs(user).locale]
    table = databases.read_csv(file.file.read(upload_limit()))
    service.lock_version(db, database, None)
    plan = databases.plan_import(table, databases.load_schema(database.schema), style)
    service.check_room(db, database, len(plan.rows))
    if plan.schema != databases.load_schema(database.schema):
        service.save_structure(db, database, plan.schema, locale=user_prefs(user).locale)
    service.add_rows(db, database, plan.schema, plan.rows)
    db.commit()
    db.refresh(database)
    return RowsImported(
        created=len(plan.rows),
        added_properties=[p.name for p in plan.added],
        unread=plan.unread,
        schema=databases.load_schema(database.schema),
        version=database.version,
    )


@router.get("/{page_id}/rows.csv", response_class=StreamingResponse)
def export_rows(
    user: Me,
    database: Database,
    db: Db,
    delimiter: Annotated[str | None, Query(pattern="^(,|;|\t)$")] = None,
) -> StreamingResponse:
    """All rows as CSV in the form spreadsheets of the user's language expect."""
    style = databases.STYLES[user_prefs(user).locale]
    rows: Sequence[tuple[str, dict[str, Any]]] = (
        db.execute(service.rows_of(database).with_only_columns(Page.title, Page.properties)).tuples().all()
    )
    chunks = databases.write_csv(databases.load_schema(database.schema), rows, style, delimiter)
    return download(chunks, safe_filename(database.title, "rows") + ".csv", "text/csv; charset=utf-8")
