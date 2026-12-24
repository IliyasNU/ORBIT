"""Pages as Markdown files: subpages become folders, databases become CSV, links and images keep working."""

from __future__ import annotations

import posixpath
import uuid
from collections import defaultdict
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from itertools import batched
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from orbit.core import clock
from orbit.core.config import settings
from orbit.core.db import live
from orbit.modules.accounts.preferences import Preferences
from orbit.modules.files.archive import CHUNK, Names, safe_filename
from orbit.modules.files.models import File
from orbit.modules.files.service import file_path
from orbit.modules.work.models import Task

from . import databases, service, templates
from .blocks import FILE_HREF, PAGE_HREF, Block, blocks_to_markdown, linked_files, make_block
from .models import Page

_WORDS = {
    "ru": {"untitled": "Без названия", "inside": "Внутри", "due": "до"},
    "en": {"untitled": "Untitled", "inside": "Inside", "due": "due"},
}


@dataclass(slots=True)
class _Entry:
    id: uuid.UUID
    parent_id: uuid.UUID | None
    kind: str
    title: str
    has_content: bool
    markdown: str = ""  # path of the Markdown file
    table: str = ""  # path of the CSV file of a database


class MarkdownExport:
    def __init__(
        self,
        db: Session,
        user_id: uuid.UUID,
        prefs: Preferences,
        roots: Sequence[uuid.UUID] | None = None,
        folder: str = "",
    ) -> None:
        """Without `roots` all pages of the user are exported. `folder` is put before the paths of pages."""
        self.db, self.user_id, self.prefs = db, user_id, prefs
        self.words = _WORDS[prefs.locale]
        self.style = databases.STYLES[prefs.locale]
        self.names = Names()
        self.files: dict[uuid.UUID, tuple[str, File]] = {}
        self.pages = self._load(roots)
        self.children: dict[uuid.UUID | None, list[_Entry]] = defaultdict(list)
        for page in self.pages.values():
            self.children[page.parent_id if page.parent_id in self.pages else None].append(page)
        self._lay_out(folder)

    def _load(self, roots: Sequence[uuid.UUID] | None) -> dict[uuid.UUID, _Entry]:
        empty = func.jsonb_array_length(Page.content) == 0
        stmt = live(Page, self.user_id).with_only_columns(
            Page.id, Page.parent_id, Page.kind, Page.title, ~empty
        )
        if roots is not None:
            below = service.descendants(roots)
            stmt = stmt.join(below, below.c.id == Page.id)
        rows = self.db.execute(stmt.order_by(Page.position, Page.created_at, Page.id))
        return {row[0]: _Entry(*row) for row in rows}

    def _lay_out(self, root: str) -> None:
        stack = [(page, root) for page in reversed(self.children[None])]
        while stack:
            page, folder = stack.pop()
            name = safe_filename(page.title, self.words["untitled"])
            below = self.children.get(page.id, [])
            if page.kind == "database":
                page.table = self.names.take(folder, name, ".csv")
            if page.has_content or page.kind == "page" or (page.kind == "row" and below):
                page.markdown = self.names.take(folder, name, ".md")
            path = page.markdown or page.table or f"{folder}{name}"
            inner = path.removesuffix(".md").removesuffix(".csv") + "/"
            stack += [(child, inner) for child in reversed(below)]

    def is_single(self) -> bool:
        """Whether the result is one file, so that there is no need for an archive."""
        count = sum(bool(page.markdown) + bool(page.table) for page in self.pages.values())
        if count != 1:
            return False
        self._find_files(self.db.scalars(select(Page).where(Page.id.in_(self.pages))).all())
        return not self.files

    def entries(self) -> Iterator[tuple[str, Iterable[bytes]]]:
        """Files of the export as (path, chunks), attachments last."""
        for page in self.pages.values():
            if page.table:
                yield page.table, self._csv(page)
        written = [page.id for page in self.pages.values() if page.markdown]
        for ids in batched(written, 50):
            pages = self.db.scalars(select(Page).where(Page.id.in_(ids))).all()
            self._find_files(pages)
            for page in pages:
                yield self.pages[page.id].markdown, [self._markdown(page).encode()]
            self.db.expunge_all()
        for path, file in self.files.values():
            yield path, read_chunks(file)

    # -- one file ------------------------------------------------------------------------------------------

    def _csv(self, entry: _Entry) -> Iterator[bytes]:
        page = self.db.get_one(Page, entry.id)
        rows = self.db.execute(service.rows_of(page).with_only_columns(Page.title, Page.properties))
        return databases.write_csv(databases.load_schema(page.schema), rows.tuples(), self.style)

    def _markdown(self, page: Page) -> str:
        entry = self.pages[page.id]
        here = posixpath.dirname(entry.markdown)
        # Icons are either emoji or names from the icon set of the interface; only the former mean anything here.
        icon = f"{page.icon} " if page.icon and not page.icon.isascii() else ""
        parts = [f"# {icon}{page.title or self.words['untitled']}\n"]
        if page.kind == "row":
            parts.append(self._properties(page))
        mentioned = set(page.links)
        parts.append(blocks_to_markdown(self._localise(page.content, here)))
        rest = [c for c in self.children.get(page.id, []) if c.id not in mentioned and c.kind != "row"]
        if rest:
            links = [
                make_block("bulletListItem", [_link(c.title or self.words["untitled"], self._to(c, here))])
                for c in rest
            ]
            parts.append(blocks_to_markdown([make_block("heading", self.words["inside"], level=2), *links]))
        return "\n".join(part for part in parts if part)

    def _properties(self, page: Page) -> str:
        database = self.db.get(Page, page.parent_id) if page.parent_id else None
        schema = databases.load_schema(database.schema if database else {})
        lines = [
            make_block("bulletListItem", [{"type": "text", "text": f"{prop.name}:", "styles": {"bold": True}},
                                          {"type": "text", "text": f" {text}", "styles": {}}])
            for prop in schema.properties
            if (text := databases.display(prop, page.properties.get(prop.id), self.style))
        ]  # fmt: skip
        return blocks_to_markdown(lines)

    # -- links ---------------------------------------------------------------------------------------------

    def _find_files(self, pages: Sequence[Page]) -> None:
        wanted = {id_ for page in pages for id_ in linked_files(page.content)} - set(self.files)
        self._attach(self.db.scalars(select(File).where(File.id.in_(wanted), File.user_id == self.user_id)))

    def attach_all_files(self) -> None:
        """Include every file of the user, not only those that pages show."""
        self._attach(
            self.db.scalars(
                select(File).where(File.user_id == self.user_id).order_by(File.created_at, File.id)
            )
        )

    def _attach(self, files: Iterable[File]) -> None:
        for file in files:
            stem, suffix = posixpath.splitext(file.name)
            if file_path(file).is_file():
                self.files[file.id] = (self.names.take("files/", safe_filename(stem, "file"), suffix), file)

    def _to(self, target: _Entry, here: str) -> str:
        return posixpath.relpath(target.markdown or target.table or self._table_of(target), here or ".")

    def _table_of(self, row: _Entry) -> str:
        parent = self.pages.get(row.parent_id) if row.parent_id else None
        return parent.table if parent else ""

    def _address(self, href: str, here: str) -> str:
        if m := PAGE_HREF.match(href):
            page = self.pages.get(uuid.UUID(m[1]))
            if page and (page.markdown or self._table_of(page) or page.table):
                return self._to(page, here)
            return f"{settings().public_url}/p/{m[1]}"
        if (m := FILE_HREF.match(href)) and (found := self.files.get(uuid.UUID(m[1]))):
            return posixpath.relpath(found[0], here or ".")
        return f"{settings().public_url}{href}" if href.startswith("/") else href

    def _localise(self, value: Any, here: str) -> Any:
        if isinstance(value, list):
            out = []
            for item in value:
                blocks = self._special(item, here) if isinstance(item, dict) else None
                out += blocks if blocks is not None else [self._localise(item, here)]
            return out
        if isinstance(value, dict):
            changed = {k: self._localise(v, here) for k, v in value.items()}
            for key in ("href", "url"):
                if isinstance(value.get(key), str):
                    changed[key] = self._address(value[key], here)
            return changed
        return value

    def _special(self, block: dict[str, Any], here: str) -> list[Block] | None:
        """Live blocks turn into what they show at the moment of the export."""
        props = block.get("props")
        if not isinstance(props, dict):
            return None
        if block.get("type") == "pageLink":
            href = f"/p/{props.get('pageId')}"
            m = PAGE_HREF.match(href)
            page = self.pages.get(uuid.UUID(m[1])) if m else None
            title = (page.title if page else None) or props.get("title") or self.words["untitled"]
            return [make_block("paragraph", [_link(str(title), self._address(href, here))])]
        if block.get("type") == "taskView":
            return self._tasks(props)
        return None

    def _tasks(self, props: dict[str, Any]) -> list[Block]:
        stmt = live(Task, self.user_id).order_by(Task.due_date.nulls_last(), Task.position).limit(200)
        scope = props.get("scope")
        if scope in ("course", "project"):
            try:
                scope_id = uuid.UUID(str(props.get("scopeId")))
            except ValueError:
                return []
            stmt = stmt.where((Task.course_id if scope == "course" else Task.project_id) == scope_id)
        elif scope == "today":
            stmt = stmt.where(Task.due_date == clock.today(self.prefs.timezone))
        if props.get("filter") != "all":
            stmt = stmt.where(Task.status.in_(("todo", "doing")))
        out = []
        for task in self.db.scalars(stmt):
            due = (
                f" ({self.words['due']} {templates.fill('{day}', task.due_date, self.prefs.locale)})"
                if task.due_date
                else ""
            )
            out.append(make_block("checkListItem", task.title + due, checked=task.status == "done"))
        return out


def _link(title: str, href: str) -> dict[str, Any]:
    return {"type": "link", "href": href, "content": [{"type": "text", "text": title, "styles": {}}]}


def read_chunks(file: File) -> Iterator[bytes]:
    with file_path(file).open("rb") as fh:
        while chunk := fh.read(CHUNK):
            yield chunk
