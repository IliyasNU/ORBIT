"""Pages: the tree, safe writing with history, databases and the trash. Functions here never commit."""

from __future__ import annotations

import json
import re
import uuid
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Literal

from sqlalchemy import CTE, Select, bindparam, delete, func, literal, select, update
from sqlalchemy.orm import Session, aliased, defer

from orbit.core import clock
from orbit.core.db import live, owned
from orbit.core.errors import Conflict, NotFound, OrbitError

from . import databases
from .blocks import (
    Block,
    block_text,
    blocks_to_text,
    clean_json,
    iter_blocks,
    linked_pages,
    rewrite_ids,
    with_new_ids,
)
from .databases import DatabaseSchema, DatabaseView
from .models import Page, PageVersion

Kind = Literal["page", "database", "row"]

MAX_CONTENT = 5 * 1024 * 1024
MAX_ROWS = 10_000
MAX_COPY = 5_000
MAX_TREE_DEPTH = 100
MAX_JSON_DEPTH = 200
VERSION_EVERY = timedelta(minutes=10)
KEEP_VERSIONS = 50
NEWEST_FIRST = (PageVersion.updated_at.desc(), PageVersion.created_at.desc())

_WORDS = {
    "ru": {"view": "Таблица", "copy": "копия"},
    "en": {"view": "Table", "copy": "copy"},
}


# ---------------------------------------------------------------------------------------------------------
# Tree


@dataclass(slots=True)
class Node:
    """A page as the sidebar needs it."""

    id: uuid.UUID
    parent_id: uuid.UUID | None
    kind: str
    title: str
    icon: str
    position: float
    favorite: bool
    is_template: bool
    course_id: uuid.UUID | None
    project_id: uuid.UUID | None
    updated_at: datetime
    has_children: bool = False


_NODE_COLUMNS = (
    Page.id, Page.parent_id, Page.kind, Page.title, Page.icon, Page.position, Page.favorite, Page.is_template,
    Page.course_id, Page.project_id, Page.updated_at,
)  # fmt: skip


def tree(db: Session, user_id: uuid.UUID) -> list[Node]:
    """All pages and databases in display order, every page before the pages inside it.

    Rows of databases are left out together with pages inside them: they open from their database.
    """
    parent = aliased(Page)
    rows = db.execute(
        select(*_NODE_COLUMNS, parent.deleted_at.is_not(None))
        .join(parent, parent.id == Page.parent_id, isouter=True)
        .where(Page.user_id == user_id, Page.deleted_at.is_(None), Page.kind != "row")
        .order_by(Page.position, Page.created_at, Page.id)
    )
    children: dict[uuid.UUID | None, list[Node]] = defaultdict(list)
    for *columns, detached in rows:
        node = Node(*columns)
        children[None if detached else node.parent_id].append(node)
    out: list[Node] = []
    stack = children[None][::-1]
    while stack:
        node = stack.pop()
        node.has_children = node.id in children
        stack += children.get(node.id, [])[::-1]
        out.append(node)
    return out


def descendants(ids: Iterable[uuid.UUID]) -> CTE:
    """Pages with everything below them; `depth` is 0 for the given ones."""
    root = (
        select(Page.id, literal(0).label("depth"))
        .where(Page.id.in_(list(ids)))
        .cte("subtree", recursive=True)
    )
    child = aliased(Page)
    return root.union_all(
        select(child.id, root.c.depth + 1)
        .join(root, child.parent_id == root.c.id)
        .where(root.c.depth < MAX_TREE_DEPTH)
    )


def ancestors(db: Session, page: Page) -> list[Page]:
    """The path to a page from the top level, without the page itself."""
    if page.parent_id is None:
        return []
    step = select(Page.id, Page.parent_id, literal(0).label("depth")).where(Page.id == page.parent_id)
    path = step.cte("path", recursive=True)
    parent = aliased(Page)
    path = path.union_all(
        select(parent.id, parent.parent_id, path.c.depth + 1)
        .join(path, parent.id == path.c.parent_id)
        .where(path.c.depth < MAX_TREE_DEPTH)
    )
    stmt = select(Page).join(path, Page.id == path.c.id).order_by(path.c.depth.desc())
    return list(db.scalars(stmt.options(defer(Page.content), defer(Page.text))))


def _lock_tree(db: Session, user_id: uuid.UUID) -> None:
    """Moves are checked against the tree as it is, so two of them must not run at the same time."""
    db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(f"pages:{user_id}", 0))))


def _siblings(user_id: uuid.UUID, parent_id: uuid.UUID | None) -> Select[tuple[Page]]:
    parent = Page.parent_id.is_(None) if parent_id is None else Page.parent_id == parent_id
    return live(Page, user_id).where(parent)


def _next_position(
    db: Session, user_id: uuid.UUID, parent_id: uuid.UUID | None, *, besides: uuid.UUID | None = None
) -> float:
    stmt = _siblings(user_id, parent_id).with_only_columns(func.max(Page.position))
    last = db.scalar(stmt.where(Page.id != besides) if besides else stmt)
    return 0.0 if last is None else last + 1


def place(
    db: Session,
    page: Page,
    parent_id: uuid.UUID | None,
    *,
    before: uuid.UUID | None = None,
    after: uuid.UUID | None = None,
) -> None:
    """Move a page under a parent, next to a sibling or to the end.

    A page that enters a database becomes a row of it and the other way round; its content stays.
    """
    _lock_tree(db, page.user_id)
    parent = owned(db, Page, parent_id, page.user_id) if parent_id else None
    if parent is not None and (parent.id == page.id or page.id in {p.id for p in ancestors(db, parent)}):
        raise Conflict("page_cycle")
    if parent is not None and parent.kind == "database":
        if page.kind == "database":
            raise OrbitError("invalid_parent", status=422)
        if page.kind == "row" and page.parent_id not in (None, parent.id):
            _carry_values(db, page, parent)
        page.kind = "row"
    elif page.kind == "row":
        page.kind = "page"
    page.parent_id = parent_id
    page.position = _position_between(db, page, before=before, after=after)


def _position_between(db: Session, page: Page, *, before: uuid.UUID | None, after: uuid.UUID | None) -> float:
    if before is None and after is None:
        return _next_position(db, page.user_id, page.parent_id, besides=page.id)
    rows = db.execute(
        _siblings(page.user_id, page.parent_id)
        .where(Page.id != page.id)
        .with_only_columns(Page.id, Page.position)
        .order_by(Page.position, Page.created_at, Page.id)
    ).all()
    ids = [row.id for row in rows]
    anchor = before or after
    if anchor not in ids:
        raise NotFound("pages")
    index = ids.index(anchor) + (0 if before else 1)
    low = rows[index - 1].position if index else rows[0].position - 2
    high = rows[index].position if index < len(rows) else rows[-1].position + 2
    if high - low > 1e-6:
        return (low + high) / 2
    # No room left between the neighbours (or equal positions): number the siblings afresh.
    _set_columns(db, "position", [(id_, float(i if i < index else i + 1)) for i, id_ in enumerate(ids)])
    return float(index)


def _carry_values(db: Session, row: Page, target: Page) -> None:
    """Moving a row to another database keeps values of properties with the same name."""
    source = db.get(Page, row.parent_id)
    if source is None or source.kind != "database":
        return
    old, new = databases.load_schema(source.schema), databases.load_schema(target.schema)
    by_name = {p.name.casefold(): p for p in new.properties}
    values = {}
    for prop in old.properties:
        match = by_name.get(prop.name.casefold())
        if match and row.properties.get(prop.id) is not None:
            value = databases.convert(prop, match, row.properties[prop.id])
            if value is not None:
                values[match.id] = value
    target.schema = new.model_dump(mode="json")  # conversion may have added options
    row.properties = values
    _index_row(row, new)


# ---------------------------------------------------------------------------------------------------------
# Creating and copying


def create_page(
    db: Session,
    user_id: uuid.UUID,
    *,
    title: str = "",
    content: list[Block] | None = None,
    kind: Kind = "page",
    parent_id: uuid.UUID | None = None,
    icon: str = "",
    course_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    import_id: uuid.UUID | None = None,
    schema: DatabaseSchema | None = None,
    views: list[DatabaseView] | None = None,
    properties: dict[str, Any] | None = None,
    locale: str = "ru",
) -> Page:
    """Add a page at the end of its parent. References must already be checked by the caller."""
    parent = owned(db, Page, parent_id, user_id) if parent_id else None
    if (parent is not None and parent.kind == "database") != (kind == "row"):
        raise OrbitError("invalid_parent", status=422)
    page = Page(
        user_id=user_id,
        kind=kind,
        parent_id=parent_id,
        title=clean_title(title),
        icon=icon,
        content=check_content(content or []),
        position=_next_position(db, user_id, parent_id),
        course_id=course_id,
        project_id=project_id,
        import_id=import_id,
    )
    if kind == "database":
        schema = schema or DatabaseSchema()
        page.schema = schema.model_dump(mode="json")
        page.views = _dump_views(databases.clean_views(views or [], schema, _WORDS[locale]["view"]))
    if kind == "row" and parent is not None:
        parent_schema = databases.load_schema(parent.schema)
        checked = databases.check_values(parent_schema, properties or {})
        page.properties = {k: v for k, v in checked.items() if v is not None}
        _index_row(page, parent_schema)
    db.add(page)
    db.flush()
    return page


def copy_page(
    db: Session,
    source: Page,
    *,
    title: str | None = None,
    parent_id: uuid.UUID | None = None,
    as_template_instance: bool = False,
    **links: uuid.UUID | None,
) -> Page:
    """Copy a page with everything inside it. Blocks get new ids and links between the copied pages lead to
    the copies. `links` may override `course_id` and `project_id` of the new page."""
    below = descendants([source.id])
    originals = list(
        db.scalars(
            select(Page)
            .join(below, Page.id == below.c.id)
            .where(Page.user_id == source.user_id, Page.deleted_at.is_(None))
            .order_by(below.c.depth)
            .limit(MAX_COPY + 1)
        )
    )
    if len(originals) > MAX_COPY:
        raise OrbitError("too_many_pages", status=422, limit=MAX_COPY)
    mapping = {str(page.id): str(uuid.uuid4()) for page in originals}
    copies: dict[uuid.UUID, Page] = {}
    for page in originals:
        copy = Page(
            id=uuid.UUID(mapping[str(page.id)]),
            user_id=page.user_id,
            parent_id=copies[page.parent_id].id if page.parent_id in copies else parent_id,
            kind=page.kind,
            title=page.title,
            icon=page.icon,
            content=rewrite_ids(with_new_ids(page.content), mapping),
            position=page.position,
            course_id=page.course_id,
            project_id=page.project_id,
            schema=page.schema,
            views=page.views,
            properties=page.properties,
        )
        copy.text, copy.links = page.text, linked_pages(copy.content)
        copies[page.id] = copy
        db.add(copy)
    root = copies[source.id]
    root.position = _next_position(db, source.user_id, parent_id)
    if title is not None:
        root.title = clean_title(title)
    for key, value in links.items():
        if value is not None:
            setattr(root, key, value)
    if as_template_instance and root.kind == "row":
        root.kind = "page"
    db.flush()
    return root


def copy_title(db: Session, page: Page, locale: str) -> str:
    """«Title (копия)», then «Title (копия 2)» and so on."""
    word = _WORDS[locale]["copy"]
    base = re.sub(r" \((?:копия|copy)(?: \d+)?\)$", "", page.title)
    taken = set(db.scalars(_siblings(page.user_id, page.parent_id).with_only_columns(Page.title)))
    number = 1
    while (name := f"{base} ({word}{'' if number == 1 else f' {number}'})".strip()) in taken:
        number += 1
    return name


def clean_title(title: str) -> str:
    return " ".join(clean_json(title).split())[:300]


# ---------------------------------------------------------------------------------------------------------
# Writing content


def check_content(content: Any) -> list[Block]:
    """Reject what cannot be a document. Unknown block types are fine: the editor may be newer than the server."""
    if not isinstance(content, list) or not all(
        isinstance(b, dict) and isinstance(b.get("type"), str) for b in content
    ):
        raise OrbitError("invalid_content", status=422)
    if _depth_exceeds(content, MAX_JSON_DEPTH):
        raise OrbitError("invalid_content", status=422)
    if len(json.dumps(content, ensure_ascii=False).encode("utf-8", "surrogatepass")) > MAX_CONTENT:
        raise OrbitError("page_too_large", status=413, max_mb=MAX_CONTENT // (1024 * 1024))
    content = clean_json(content)
    empty = all(b["type"] == "paragraph" and not b.get("children") and not block_text(b) for b in content)
    return [] if empty else content


def _depth_exceeds(value: Any, limit: int) -> bool:
    level = [value]
    for _ in range(limit):
        level = [
            child
            for item in level
            for child in (item.values() if isinstance(item, dict) else item)
            if isinstance(child, (dict, list)) and child
        ]
        if not level:
            return False
    return True


def lock_version(db: Session, page: Page, base_version: int | None) -> None:
    """Hold the page until the end of the transaction and make sure the client has seen its latest version."""
    db.refresh(page, with_for_update=True)
    if page.deleted_at is not None:
        raise NotFound("pages")
    if base_version is not None and base_version != page.version:
        raise Conflict("page_conflict", version=page.version, updated_at=page.updated_at.isoformat())


def save_content(db: Session, page: Page, content: list[Block], base_version: int | None = None) -> None:
    """Replace the document of a page. The state before it stays in the history.

    Without `base_version` the save is unconditional; that is for changes made by the server itself.
    """
    content = check_content(content)
    lock_version(db, page, base_version)
    if content == page.content:
        return
    remember(db, page, always=base_version is None or _is_large_deletion(page.content, content))
    page.content = content
    page.version += 1
    if page.kind == "row" and page.parent_id and (database := db.get(Page, page.parent_id)):
        _index_row(page, databases.load_schema(database.schema))


def _is_large_deletion(old: list[Block], new: list[Block]) -> bool:
    """Whether much text disappears, also when something else was pasted over it."""
    before = [(str(b.get("id")), block_text(b)) for b in iter_blocks(old)]
    after = {str(b.get("id")): block_text(b) for b in iter_blocks(new)}
    known = {id_ for id_, _ in before}
    recreated = Counter(text for id_, text in after.items() if id_ not in known)
    lost = 0
    for id_, text in before:
        if id_ in after:
            lost += max(0, len(text) - len(after[id_]))
        elif recreated[text]:  # the same text under a new id
            recreated[text] -= 1
        else:
            lost += len(text)
    return lost >= 1000 or (lost >= 200 and lost * 5 >= sum(len(text) for _, text in before))


def remember(
    db: Session, page: Page, *, always: bool = False, data: dict[str, Any] | None = None
) -> PageVersion | None:
    """Keep the current state in the history, at most once per ten minutes unless `always` is set."""
    if not page.content and not data:
        return None
    now = clock.now()
    mine = select(PageVersion).where(PageVersion.page_id == page.id)
    latest = db.scalar(mine.order_by(*NEWEST_FIRST).limit(1))
    if latest is not None:
        if not always and now - latest.updated_at < VERSION_EVERY:
            return None
        if (latest.content, latest.title, latest.data) == (page.content, page.title, data or {}):
            return latest
    version = PageVersion(
        user_id=page.user_id,
        page_id=page.id,
        title=page.title,
        content=page.content,
        data=data or {},
        created_at=page.updated_at,  # when this text was current, which is what a reader of the history looks for
        updated_at=now,
    )
    db.add(version)
    db.flush()
    stale = (
        mine.with_only_columns(PageVersion.id).order_by(PageVersion.updated_at.desc()).offset(KEEP_VERSIONS)
    )
    db.execute(delete(PageVersion).where(PageVersion.id.in_(stale)))
    return version


def restore_version(db: Session, page: Page, version: PageVersion) -> None:
    """Return to an earlier state. The current one is kept, so this can be undone the same way."""
    data, content, title = version.data, version.content, version.title
    lock_version(db, page, None)
    if data:
        schema = databases.load_schema(data.get("schema"))
        save_structure(db, page, schema, databases.load_views(data.get("views")))
        _overlay_values(db, page, schema, data.get("values") or {})
        return
    remember(db, page, always=True)
    page.content = content
    page.title = title or page.title
    page.version += 1
    if page.kind == "row" and page.parent_id and (database := db.get(Page, page.parent_id)):
        _index_row(page, databases.load_schema(database.schema))


# ---------------------------------------------------------------------------------------------------------
# Databases


def _dump_views(views: list[DatabaseView]) -> list[dict[str, Any]]:
    return [view.model_dump(mode="json") for view in views]


def _index_row(row: Page, schema: DatabaseSchema) -> None:
    row.text = _row_words(schema, row.properties or {}, row.content)


def _row_words(schema: DatabaseSchema, values: dict[str, Any], content: Any) -> str:
    return "\n".join(filter(None, (databases.row_text(schema, values), blocks_to_text(content))))


def save_structure(
    db: Session,
    page: Page,
    schema: DatabaseSchema | None = None,
    views: list[DatabaseView] | None = None,
    locale: str = "ru",
) -> PageVersion | None:
    """Change properties and views of a database, converting the values of all rows.

    When a property goes away or changes its type, values may not survive. The state before such a change is
    kept in the history and returned, so that it can be offered for undo.
    """
    old = databases.load_schema(page.schema)
    new = schema or old
    old_views = databases.load_views(page.views)
    version = None
    if schema is not None:
        affected = [
            (prop, match)
            for prop in old.properties
            if (match := new.get(prop.id)) is None
            or match.type != prop.type
            or any(match.option(o.id) is None for o in prop.options)
        ]
        renamed = any(
            (match := new.get(p.id))
            and any((o := match.option(x.id)) and o.name != x.name for x in p.options)
            for p in old.properties
        )
        before = _convert_rows(db, page, affected, new) if affected or renamed else {}
        if affected:
            data = {"schema": page.schema, "views": page.views, "values": before}
            version = remember(db, page, always=True, data=data)
    page.schema = new.model_dump(mode="json")
    page.views = _dump_views(
        databases.clean_views(old_views if views is None else views, new, _WORDS[locale]["view"])
    )
    page.version += 1
    return version


def _convert_rows(
    db: Session,
    page: Page,
    affected: Sequence[tuple[databases.PropertyDef, databases.PropertyDef | None]],
    schema: DatabaseSchema,
) -> dict[str, dict[str, Any]]:
    """Rewrite the values of affected properties; gives the previous ones where they changed."""
    before: dict[str, dict[str, Any]] = {}
    changed: list[tuple[uuid.UUID, dict[str, Any]]] = []
    texts: list[tuple[uuid.UUID, str]] = []
    # Rows in the trash are converted too: they can come back at any time.
    rows = db.execute(
        select(Page.id, Page.properties, Page.content).where(Page.parent_id == page.id, Page.kind == "row")
    )
    for id_, properties, content in rows:
        values, previous = dict(properties), {}
        for prop, target in affected:
            if prop.id not in values:
                continue
            value = databases.convert(prop, target, values[prop.id]) if target else None
            if value != values[prop.id]:
                previous[prop.id] = values.pop(prop.id)
                if value is not None:
                    values[prop.id] = value
        if previous:
            before[str(id_)] = previous
            changed.append((id_, values))
        texts.append((id_, _row_words(schema, values, content)))
    _set_columns(db, "properties", changed)
    _set_columns(db, "text", texts)
    return before


def _overlay_values(
    db: Session, page: Page, schema: DatabaseSchema, values: dict[str, dict[str, Any]]
) -> None:
    rows = db.execute(
        select(Page.id, Page.properties, Page.content).where(Page.parent_id == page.id, Page.kind == "row")
    )
    changed, texts = [], []
    for id_, properties, content in rows:
        if previous := values.get(str(id_)):
            merged = {**properties, **{k: v for k, v in previous.items() if schema.get(k)}}
            changed.append((id_, merged))
            texts.append((id_, _row_words(schema, merged, content)))
    _set_columns(db, "properties", changed)
    _set_columns(db, "text", texts)


def _set_columns(db: Session, column: str, values: Sequence[tuple[uuid.UUID, Any]]) -> None:
    """Write one column of many pages without marking them as edited."""
    if not values:
        return
    db.flush()
    table = Page.__table__
    stmt = (
        update(table)
        .where(table.c.id == bindparam("row_id"))
        .values({column: bindparam("value", type_=table.c[column].type), "updated_at": table.c.updated_at})
    )
    db.connection().execute(stmt, [{"row_id": id_, "value": value} for id_, value in values])
    db.expire_all()


def database_of(db: Session, page_id: uuid.UUID, user_id: uuid.UUID) -> Page:
    page = owned(db, Page, page_id, user_id)
    if page.kind != "database":
        raise OrbitError("not_a_database", status=422)
    return page


def rows_of(page: Page) -> Select[tuple[Page]]:
    return (
        live(Page, page.user_id)
        .where(Page.parent_id == page.id, Page.kind == "row")
        .order_by(Page.position, Page.created_at, Page.id)
    )


def check_room(db: Session, page: Page, adding: int) -> None:
    count = db.scalar(select(func.count()).select_from(rows_of(page).order_by(None).subquery())) or 0
    if count + adding > MAX_ROWS:
        raise OrbitError("too_many_rows", status=422, limit=MAX_ROWS)


def add_rows(
    db: Session, page: Page, schema: DatabaseSchema, rows: Iterable[tuple[str, dict[str, Any]]]
) -> list[Page]:
    """Append rows whose values are already in their stored form."""
    first = _next_position(db, page.user_id, page.id)
    added = []
    for i, (title, values) in enumerate(rows):
        row = Page(
            user_id=page.user_id,
            parent_id=page.id,
            kind="row",
            title=clean_title(title),
            content=[],
            properties=values,
            position=first + i,
        )
        _index_row(row, schema)
        added.append(row)
    db.add_all(added)
    db.flush()
    return added


def patch_values(db: Session, row: Page, values: dict[str, Any]) -> None:
    """Change some values of a row, leaving the others alone; `None` clears a value."""
    database = db.get(Page, row.parent_id) if row.kind == "row" and row.parent_id else None
    if database is None:
        raise OrbitError("not_a_row", status=422)
    schema = databases.load_schema(database.schema)
    merged = {**row.properties, **databases.check_values(schema, values)}
    row.properties = {k: v for k, v in merged.items() if v is not None}
    _index_row(row, schema)


def reorder_rows(db: Session, page: Page, ids: Sequence[uuid.UUID]) -> None:
    """Put the given rows into the given order. Together they take the places they had before."""
    _lock_tree(db, page.user_id)
    wanted = list(dict.fromkeys(ids))
    current = db.execute(rows_of(page).with_only_columns(Page.id, Page.position)).all()
    places = [i for i, row in enumerate(current) if row.id in set(wanted)]
    if len(places) != len(wanted):
        raise NotFound("pages")
    order = [row.id for row in current]
    for index, id_ in zip(places, wanted, strict=True):
        order[index] = id_
    before = {row.id: row.position for row in current}
    _set_columns(db, "position", [(id_, float(i)) for i, id_ in enumerate(order) if before[id_] != i])


# ---------------------------------------------------------------------------------------------------------
# Trash


def trash(db: Session, ids: Sequence[uuid.UUID]) -> list[uuid.UUID]:
    """Move pages with everything inside them to the trash. Gives the ids of all pages that went there."""
    below = descendants(ids)
    return _mark(db, below, Page.deleted_at.is_(None), clock.now())


def _mark(db: Session, below: CTE, condition: Any, value: datetime | None) -> list[uuid.UUID]:
    found = db.scalars(
        update(Page)
        .where(Page.id.in_(select(below.c.id)), condition)
        .values(deleted_at=value, updated_at=Page.updated_at)
        .returning(Page.id)
        .execution_options(synchronize_session=False)
    ).all()
    db.expire_all()
    return list(found)


def restore(db: Session, page: Page) -> list[uuid.UUID]:
    """Bring a page back together with what was deleted along with it.

    What had been deleted earlier stays in the trash. When the place of the page is gone, it returns to the
    nearest page above that still exists, or to the top level.
    """
    if page.deleted_at is None:
        raise OrbitError("not_in_trash", status=409)
    _lock_tree(db, page.user_id)
    path = ancestors(db, page)
    if path and path[-1].deleted_at is not None:
        home = next((p for p in reversed(path) if p.deleted_at is None and p.kind != "database"), None)
        _settle(db, page, home.id if home else None)
    db.flush()
    return _mark(db, descendants([page.id]), Page.deleted_at == page.deleted_at, None)


def _settle(db: Session, page: Page, parent_id: uuid.UUID | None) -> None:
    page.parent_id = parent_id
    page.position = _next_position(db, page.user_id, parent_id, besides=page.id)
    if page.kind == "row":
        page.kind = "page"


def delete_forever(db: Session, page: Page) -> list[uuid.UUID]:
    """Remove a page from the trash for good. Pages inside it that were deleted on their own stay there."""
    if page.deleted_at is None:
        raise OrbitError("not_in_trash", status=409)
    below = descendants([page.id])
    inside = db.scalars(
        select(Page).join(below, Page.id == below.c.id).options(defer(Page.content), defer(Page.text))
    ).all()
    batch = {p.id for p in inside if p.deleted_at == page.deleted_at}
    for other in inside:
        if other.id not in batch and other.parent_id in batch:
            _settle(db, other, None)
    db.flush()
    db.execute(delete(Page).where(Page.id == page.id))
    return sorted(batch)


def empty_trash(db: Session, user_id: uuid.UUID) -> list[uuid.UUID]:
    return list(
        db.scalars(
            delete(Page).where(Page.user_id == user_id, Page.deleted_at.is_not(None)).returning(Page.id)
        )
    )


@dataclass(slots=True)
class Trashed:
    """One deletion: a page and how many pages went to the trash with it."""

    page: Page
    parent: Page | None
    pages: int


def list_trash(db: Session, user_id: uuid.UUID) -> list[Trashed]:
    light = (defer(Page.content), defer(Page.text))
    deleted = {
        p.id: p
        for p in db.scalars(
            select(Page).where(Page.user_id == user_id, Page.deleted_at.is_not(None)).options(*light)
        )
    }

    def root_of(page: Page) -> Page:
        for _ in range(MAX_TREE_DEPTH):
            parent = deleted.get(page.parent_id) if page.parent_id else None
            if parent is None or parent.deleted_at != page.deleted_at:
                break
            page = parent
        return page

    counts: dict[uuid.UUID, int] = defaultdict(int)
    for page in deleted.values():
        counts[root_of(page).id] += 1
    roots = [deleted[id_] for id_ in counts]
    outside = {p.parent_id for p in roots if p.parent_id and p.parent_id not in deleted}
    parents = {
        p.id: p for p in db.scalars(select(Page).where(Page.id.in_(outside)).options(*light))
    } | deleted
    items = [Trashed(p, parents.get(p.parent_id) if p.parent_id else None, counts[p.id]) for p in roots]
    return sorted(items, key=lambda item: (item.page.deleted_at, item.page.title), reverse=True)


# ---------------------------------------------------------------------------------------------------------
# Links


@dataclass(slots=True)
class Backlink:
    page: Page
    context: str


def backlinks(db: Session, page: Page) -> list[Backlink]:
    """Pages that link to this one, with the text around the link."""
    found = db.scalars(
        live(Page, page.user_id)
        .where(Page.links.contains([page.id]), Page.id != page.id)
        .order_by(Page.updated_at.desc())
        .limit(200)
    )
    out = []
    for source in found:
        lines = (
            block_text(b)
            for b in iter_blocks(source.content)
            if b.get("type") != "pageLink" and page.id in linked_pages([{**b, "children": []}])
        )
        out.append(Backlink(source, " ".join(next((x for x in lines if x), "").split())[:300]))
    return out
