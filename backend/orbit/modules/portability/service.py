"""Moving a whole workspace: export to an archive and restore from one.

Both directions are driven by the database metadata, so new tables and columns take part by themselves. What must
stay on the server is listed explicitly.
"""

from __future__ import annotations

import json
import math
import uuid
import zipfile
import zlib
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from itertools import batched
from typing import IO, Any, Literal

from pydantic import ValidationError
from sqlalchemy import (
    Column,
    Select,
    Table,
    UniqueConstraint,
    bindparam,
    delete,
    func,
    insert,
    select,
    types,
    update,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import DBAPIError, StatementError
from sqlalchemy.orm import Session

from orbit import __version__
from orbit.core import clock
from orbit.core.db import Base
from orbit.core.errors import OrbitError
from orbit.modules.accounts.models import User
from orbit.modules.accounts.preferences import Preferences
from orbit.modules.accounts.service import prefs as user_prefs
from orbit.modules.files import service as files
from orbit.modules.pages.blocks import clean_json, rewrite_ids
from orbit.modules.pages.export import MarkdownExport

from .tables import Sheets

FORMAT, VERSION = "orbit", 1
DOCUMENT = "orbit.json"

# Tables that are never exported: the account itself, sign-ins and browser subscriptions.
KEPT = frozenset({"users", "login_sessions", "push_subscriptions"})
# Columns that are left out, with the values they get in a restored row. The address of a subscribed calendar is
# a secret that gives access to it, so a restored subscription is switched off until the address is entered again.
WITHHELD: dict[str, dict[str, Any]] = {
    "calendar_sources": {"url": "", "etag": "", "enabled": False, "synced_at": None},
}

MAX_DOCUMENT = 150 * 1024 * 1024
MAX_VALUES = 5_000_000  # an empty list takes two characters in the file and sixty bytes in memory
MAX_ENTRIES = 100_000
MAX_RATIO = 200  # JSON shrinks ten to thirty times; a bomb shrinks a thousand times


def owned_tables(metadata: Any = None) -> list[Table]:
    """Tables with the user's data, referenced ones first."""
    tables: list[Table] = []
    for table in (metadata or Base.metadata).sorted_tables:
        if table.name in KEPT:
            continue
        if "user_id" not in table.c and _owner(table, tables) is None:
            raise RuntimeError(f"Decide how to export the table {table.name}: it does not belong to a user")
        tables.append(table)
    return tables


def _owner(table: Table, known: Iterable[Table]) -> Column[Any] | None:
    """For a table without an owner of its own: the column that leads to one that has it."""
    known = list(known)
    return next(
        (c for c in table.c for fk in c.foreign_keys if fk.column.table in known and not c.nullable), None
    )


def _belongs(table: Table, user_id: uuid.UUID) -> Any:
    if "user_id" in table.c:
        return table.c.user_id == user_id
    column = _owner(table, owned_tables())
    assert column is not None
    parent = next(iter(column.foreign_keys)).column
    return column.in_(select(parent).where(parent.table.c.user_id == user_id))


def _columns(table: Table) -> list[Column[Any]]:
    withheld = WITHHELD.get(table.name, {})
    return [c for c in table.c if c.name != "user_id" and c.computed is None and c.name not in withheld]


# ---------------------------------------------------------------------------------------------------------
# Export


def export_entries(db: Session, user_id: uuid.UUID) -> Iterator[tuple[str, Iterable[bytes]]]:
    """Files of the archive as (path, chunks)."""
    user = db.get_one(User, user_id)
    prefs, name = user_prefs(user), user.name
    pages = MarkdownExport(db, user_id, prefs, folder="pages/")
    pages.attach_all_files()
    head = {
        "format": FORMAT,
        "version": VERSION,
        "app": __version__,
        "exported_at": clock.now().isoformat(),
        "profile": {"name": name, "preferences": prefs.model_dump(mode="json")},
        "files": {str(id_): path for id_, (path, _) in pages.files.items()},
    }
    yield DOCUMENT, _document(db, user_id, head)
    sheets = Sheets(db, user_id, prefs)
    yield "tasks.csv", sheets.tasks()
    yield "events.csv", sheets.events()
    yield "time_entries.csv", sheets.time_entries()
    yield from pages.entries()


def _document(db: Session, user_id: uuid.UUID, head: dict[str, Any]) -> Iterator[bytes]:
    yield (_dump(head)[:-1] + ',"tables":{').encode()
    for number, table in enumerate(owned_tables()):
        yield f"{',' if number else ''}\n{_dump(table.name)}:[".encode()
        for i, row in enumerate(
            db.execute(_rows(table, user_id).execution_options(yield_per=200)).mappings()
        ):
            yield f"{',' if i else ''}\n{_dump({key: _plain(value) for key, value in row.items()})}".encode()
        yield b"]"
    yield b"}}\n"


def _rows(table: Table, user_id: uuid.UUID) -> Select[Any]:
    order = [table.c[name] for name in ("created_at", "id") if name in table.c] or list(table.primary_key)
    return select(*_columns(table)).where(_belongs(table, user_id)).order_by(*order)


def _dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _plain(value: Any) -> Any:
    if isinstance(value, (uuid.UUID, Decimal)):
        return str(value)
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, list):
        return [_plain(v) for v in value]
    return value


# ---------------------------------------------------------------------------------------------------------
# Clearing


def clear_workspace(db: Session, user_id: uuid.UUID) -> None:
    """Delete everything except the account, its settings and sign-ins."""
    files.purge_user_files(db, user_id)
    for table in reversed(owned_tables()):
        if "user_id" in table.c:
            db.execute(delete(table).where(table.c.user_id == user_id))
    db.expire_all()


# ---------------------------------------------------------------------------------------------------------
# Restore: reading


class BadArchive(OrbitError):
    status = 422

    def __init__(self, reason: str, **params: Any) -> None:
        super().__init__("invalid_archive", reason=reason, **params)


@dataclass
class Plan:
    """A checked archive: rows with new ids, ready to be inserted."""

    preferences: Preferences | None
    rows: list[tuple[Table, list[dict[str, Any]]]] = field(default_factory=list)
    file_names: dict[uuid.UUID, str] = field(default_factory=dict)  # new id → name in the archive


def _read(archive: zipfile.ZipFile, name: str, limit: int) -> bytes:
    try:
        info = archive.getinfo(name)
        if info.file_size > limit or info.file_size > MAX_RATIO * max(info.compress_size, 100_000):
            raise BadArchive("too_large", file=name[:200])
        with archive.open(info) as fh:
            data = fh.read(limit + 1)
    except KeyError as exc:
        raise BadArchive("missing_file", file=name[:200]) from exc
    except (zipfile.BadZipFile, zlib.error, RuntimeError, NotImplementedError, EOFError, OSError) as exc:
        raise BadArchive("damaged", file=name[:200]) from exc
    if len(data) > limit:
        raise BadArchive("too_large", file=name[:200])
    return data


def open_archive(source: IO[bytes]) -> zipfile.ZipFile:
    try:
        archive = zipfile.ZipFile(source)
    except (zipfile.BadZipFile, ValueError, OSError, NotImplementedError) as exc:
        raise BadArchive("not_an_archive") from exc
    if len(archive.infolist()) > MAX_ENTRIES:
        raise BadArchive("too_large")
    return archive


def read_plan(archive: zipfile.ZipFile, user_id: uuid.UUID) -> Plan:
    """Check the whole document and give every row a new id, together with all references to it."""
    data = _read(archive, DOCUMENT, MAX_DOCUMENT)
    if sum(map(data.count, (b",", b"[", b"{"))) > MAX_VALUES:
        raise BadArchive("too_large", file=DOCUMENT)
    try:
        document = json.loads(data)
    except (ValueError, RecursionError) as exc:
        raise BadArchive("malformed") from exc
    if not isinstance(document, dict) or document.get("format") != FORMAT:
        raise BadArchive("not_an_archive")
    if document.get("version") != VERSION:
        raise BadArchive("unsupported_version", version=str(document.get("version"))[:20])
    tables, names = document.get("tables"), document.get("files")
    if not isinstance(tables, dict) or not isinstance(names, dict):
        raise BadArchive("malformed")

    ids: dict[str, uuid.UUID] = {}
    raw: dict[str, list[dict[str, Any]]] = {}
    for table in owned_tables():
        rows = tables.get(table.name, [])
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise BadArchive("malformed", table=table.name)
        raw[table.name] = rows
        if "id" in table.c:
            for row in rows:
                old = _checked(table.c.id, row.get("id"))
                if old is None or str(old) in ids:
                    raise BadArchive("malformed", table=table.name, column="id")
                ids[str(old)] = uuid.uuid4()

    reader = _RowReader(user_id, ids)
    try:
        plan = Plan(_preferences(document, reader.names))
        plan.rows = [
            (table, [reader.read(table, row) for row in raw[table.name]]) for table in owned_tables()
        ]
    except RecursionError as exc:
        raise BadArchive("malformed") from exc
    for row in raw["files"]:
        name = names.get(row["id"])
        if not isinstance(name, str):
            raise BadArchive("missing_file", file=str(row.get("name"))[:200])
        plan.file_names[ids[str(uuid.UUID(row["id"]))]] = name
    return plan


def _preferences(document: dict[str, Any], names: dict[str, str]) -> Preferences | None:
    profile = document.get("profile")
    try:
        return Preferences(**rewrite_ids(clean_json(profile["preferences"]), names))  # type: ignore[index]
    except (ValidationError, TypeError, KeyError):
        return None  # settings of another version are not worth refusing the data


class _RowReader:
    """Turns rows of the document into rows of the database."""

    def __init__(self, user_id: uuid.UUID, ids: dict[str, uuid.UUID]) -> None:
        self.user_id, self.ids = user_id, ids
        self.names = {old: str(new) for old, new in ids.items()}
        self.now = clock.now()

    def read(self, table: Table, row: dict[str, Any]) -> dict[str, Any]:
        out: dict[str, Any] = {"user_id": self.user_id} if "user_id" in table.c else {}
        for column in _columns(table):
            value = _checked(column, row[column.name]) if column.name in row else self._default(column)
            if column.name == "id":
                value = self.ids[str(value)]
            elif column.foreign_keys:
                value = self.ids.get(str(value))
            elif isinstance(column.type, ARRAY) and isinstance(column.type.item_type, types.Uuid):
                value = [self.ids[str(v)] for v in value or [] if str(v) in self.ids]
            elif isinstance(value, (str, dict, list)):
                value = rewrite_ids(value, self.names)
            if value is None and not column.nullable:
                raise BadArchive("malformed", table=table.name, column=column.name)
            out[column.name] = value
        return out | WITHHELD.get(table.name, {})

    def _default(self, column: Column[Any]) -> Any:
        """Archives made before a column existed do not have it."""
        if isinstance(column.type, types.DateTime) and column.server_default is not None:
            return self.now
        default = column.default
        if default is None or not hasattr(default, "arg"):
            return None
        return default.arg(None) if callable(default.arg) else default.arg


def _checked(column: Column[Any], value: Any) -> Any:
    """A JSON value in the Python type of its column."""
    if value is None:
        return None
    try:
        return _parse(column.type, value, _container(column))
    except (ValueError, TypeError, AttributeError, InvalidOperation, OverflowError) as exc:
        raise BadArchive("malformed", table=column.table.name, column=column.name) from exc


def _container(column: Column[Any]) -> type | None:
    """Whether a JSON column holds an object or a list."""
    arg = getattr(column.default, "arg", None)
    return type(arg(None)) if callable(arg) else None


def _parse(kind: Any, value: Any, container: type | None = None) -> Any:
    if isinstance(kind, JSONB):
        if container is not None and not isinstance(value, container):
            raise ValueError
        return clean_json(value)
    if isinstance(kind, ARRAY):
        if not isinstance(value, list):
            raise ValueError
        return [_parse(kind.item_type, item) for item in value]
    if isinstance(kind, types.Boolean):
        return _typed(value, bool)
    if isinstance(kind, types.Integer):
        return _typed(value, int)
    if isinstance(kind, types.Float):
        if isinstance(value, bool) or not math.isfinite(value):
            raise ValueError
        return float(value)
    if isinstance(kind, types.Numeric):
        number = Decimal(str(value))
        if not number.is_finite():
            raise ValueError
        return number
    text = _typed(value, str)
    if isinstance(kind, types.Uuid):
        return uuid.UUID(text)
    if isinstance(kind, types.DateTime):
        moment = datetime.fromisoformat(text)
        if moment.tzinfo is None:
            raise ValueError
        return moment
    if isinstance(kind, types.Date):
        return date.fromisoformat(text)
    if isinstance(kind, types.Time):
        return time.fromisoformat(text)
    if isinstance(kind, types.String):
        if kind.length and len(text) > kind.length:
            raise ValueError
        return clean_json(text)
    raise TypeError(f"No rule for {kind!r}")


def _typed(value: Any, expected: type) -> Any:
    if type(value) is not expected:
        raise ValueError
    return value


# ---------------------------------------------------------------------------------------------------------
# Restore: writing


def restore(db: Session, user: User, source: IO[bytes], mode: Literal["merge", "replace"]) -> dict[str, int]:
    """Add the content of an archive to the workspace, or put it in place of the workspace.

    Runs in the caller's transaction: after an error nothing of it may be committed. Gives the number of restored
    rows by table.
    """
    with open_archive(source) as archive:
        plan = read_plan(archive, user.id)
        db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(f"restore:{user.id}", 0))))
        if mode == "replace":
            clear_workspace(db, user.id)
        _store_files(db, archive, plan)
        try:
            counts = _insert(db, plan.rows, user.id)
        except (DBAPIError, StatementError) as exc:
            raise BadArchive("inconsistent") from exc
    db.expire_all()
    if mode == "replace" and plan.preferences:
        user.preferences = plan.preferences.model_dump(mode="json")
    return counts


def _store_files(db: Session, archive: zipfile.ZipFile, plan: Plan) -> None:
    rows = next(rows for table, rows in plan.rows if table.name == "files")
    for row in rows:
        data = _read(archive, plan.file_names[row["id"]], 4 * files.upload_limit())
        if sha256(data).hexdigest() != row["sha256"]:
            raise BadArchive("damaged", file=row["name"])
        row["sha256"], row["size"] = files.store_bytes(db, data), len(data)
        # The type decides whether a browser may show a file, so it is never taken from the archive.
        row["name"] = files.clean_name(row["name"])
        row["mime"] = files.detect_mime(row["name"], data)


def _insert(
    db: Session, rows: list[tuple[Table, list[dict[str, Any]]]], user_id: uuid.UUID
) -> dict[str, int]:
    counts: dict[str, int] = {}
    later: list[tuple[Table, list[str], list[dict[str, Any]]]] = []
    present: set[str] = set()
    for table, items in rows:
        # References to rows that are not there yet are filled in at the end: parents, and courses ↔ pages.
        forward = [
            c.name for c in table.c for fk in c.foreign_keys
            if fk.column.table.name not in present and fk.column.table.name != "users"
        ]  # fmt: skip
        present.add(table.name)
        if waiting := [row for row in items if any(row[name] is not None for name in forward)]:
            later.append(
                (table, forward, [{f"new_{n}": row[n] for n in ("id", *forward)} for row in waiting])
            )
            items = [{**row, **dict.fromkeys(forward)} for row in items]
        # The same reminder or digest may already exist when an archive is merged.
        shared = any(
            isinstance(c, UniqueConstraint) and "user_id" in c.columns.keys()  # noqa: SIM118
            for c in table.constraints
        )
        before = _count(db, table, user_id) if shared else 0
        statement = pg_insert(table).on_conflict_do_nothing() if shared else insert(table)
        for chunk in batched(items, 500):
            db.execute(statement, list(chunk))
        counts[table.name] = _count(db, table, user_id) - before if shared else len(items)
    for table, forward, changes in later:
        values = {name: bindparam(f"new_{name}", type_=table.c[name].type) for name in forward}
        if "updated_at" in table.c:
            values["updated_at"] = table.c.updated_at
        statement = update(table).where(table.c.id == bindparam("new_id")).values(values)
        db.connection().execute(statement, changes)
    return counts


def _count(db: Session, table: Table, user_id: uuid.UUID) -> int:
    return db.scalar(select(func.count()).select_from(table).where(_belongs(table, user_id))) or 0
