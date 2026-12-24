from __future__ import annotations

import csv
import io
import json
import re
import uuid
import zipfile
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import (
    CheckConstraint,
    Column,
    ForeignKey,
    Integer,
    MetaData,
    Table,
    func,
    insert,
    select,
    types,
    update,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB

from orbit.core.config import settings
from orbit.core.db import Base
from orbit.modules.portability import service

UUID = re.compile(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}")
PNG = b"\x89PNG\r\n\x1a\nimage"


def user_id(api) -> uuid.UUID:
    return uuid.UUID(api.get_("/api/me")["id"])


def fill(api, db) -> dict[str, list[uuid.UUID]]:
    """Two rows in every table of the workspace, every column set, references wherever they can occur.

    Works from the metadata, so tables and columns added later are filled, exported and compared as well.
    """
    owner = user_id(api)
    uploads = [api.post_("/api/files", files={"file": (f"Файл {n}.png", PNG + uuid.uuid4().bytes, "image/png")}) for n in (0, 1)]
    ids = {t.name: [uuid.uuid4(), uuid.uuid4()] for t in service.owned_tables() if "id" in t.c}
    ids["files"] = [uuid.UUID(f["id"]) for f in uploads]
    start = datetime(2027, 1, 4, 9, 0, tzinfo=UTC)

    def value(column, n: int):
        kind, name = column.type, column.name
        page, task, course = (str(ids[t][n]) for t in ("pages", "tasks", "courses"))
        moment = start + timedelta(days=n, hours=2 if "end" in name or "until" in name else 0)
        checked = {str(c.sqltext).split()[0] for c in column.table.constraints if isinstance(c, CheckConstraint)}
        if name == "id":
            return ids[column.table.name][n]
        if name == "user_id":
            return owner
        if column.foreign_keys:
            target = next(iter(column.foreign_keys)).column.table.name
            return ids[target][1 - n if name == "depends_on_id" else n]
        if name in {*checked, "kind"} and column.default is not None:
            return column.default.arg
        if isinstance(kind, JSONB):
            if name == "content" and column.table.name.startswith("page"):
                return [{"id": f"b{n}", "type": "pageLink", "props": {"pageId": page, "title": "Связь"}, "children": []},
                        {"id": f"c{n}", "type": "image", "props": {"url": uploads[n]["url"], "name": "x"}, "children": []},
                        {"id": f"d{n}", "type": "taskView", "props": {"scope": "course", "scopeId": course}, "children": []}]  # fmt: skip
            item = {"task_id": task, "links": [f"/p/{page}?x=1", course], task: "ключ", "n": 1.5, "нет": None}
            return [item] if isinstance(column.default.arg(None), list) else item
        if isinstance(kind, ARRAY):
            if isinstance(kind.item_type, types.Uuid):
                return [uuid.UUID(page)]
            return [n + 1] if isinstance(kind.item_type, types.Integer) else [f"метка{n}"]
        if isinstance(kind, types.Boolean):
            return n == 0
        if isinstance(kind, types.Integer):
            return n + 1
        if isinstance(kind, types.Float):
            return n + 0.25
        if isinstance(kind, types.Numeric):
            return Decimal("1234.50") + n
        if isinstance(kind, types.DateTime):
            return moment
        if isinstance(kind, types.Date):
            return moment.date()
        if isinstance(kind, types.Time):
            return time(9, 30 + n)
        text = f"{name} {n} /tasks/{task}"
        return text if not getattr(kind, "length", None) or len(text) <= kind.length else f"{name[:8]}{n}"[: kind.length]

    present: set[str] = set()
    later = []
    for table in service.owned_tables():
        if table.name != "files":
            columns = [c for c in table.c if c.computed is None]
            forward = {c.name for c in columns for fk in c.foreign_keys if fk.column.table.name not in {*present, "users"}}
            for n in (0, 1):
                db.execute(insert(table).values({c.name: None if c.name in forward else value(c, n) for c in columns}))
                if forward:
                    # Every second row stays at the top level, the first one is its child.
                    later.append(update(table).where(table.c.id == ids[table.name][n]).values(
                        {f: value(table.c[f], n) if table.c[f].foreign_keys and next(iter(table.c[f].foreign_keys)).column.table is not table
                         else (ids[table.name][1] if n == 0 else None) for f in forward}))  # fmt: skip
        present.add(table.name)
    for statement in later:
        db.execute(statement)
    db.commit()
    return ids


def export(api) -> dict[str, bytes]:
    r = api.get("/api/portability/export")
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    assert r.headers["content-disposition"].startswith("attachment") and "orbit-2027-01-18.zip" in r.headers["content-disposition"]
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        assert z.testzip() is None
        return {name: z.read(name) for name in z.namelist()}


def pack(files: dict[str, bytes | str]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return out.getvalue()


def restore(api, files, mode="merge"):
    data = files if isinstance(files, bytes) else pack(files)
    return api.post(f"/api/portability/restore?mode={mode}", files={"file": ("orbit.zip", data, "application/zip")})


def canonical(document: dict) -> dict:
    """Tables with every id replaced by its place, so that two copies of a workspace compare equal."""
    names = {row["id"]: f"{table}#{i}" for table, rows in document["tables"].items() for i, row in enumerate(rows) if "id" in row}
    text = UUID.sub(lambda m: names.get(m[0], f"UNKNOWN {m[0]}"), json.dumps(document["tables"], ensure_ascii=False))
    return {t: sorted(rows, key=lambda r: json.dumps(r, sort_keys=True)) for t, rows in json.loads(text).items()}


def rows_in_database(db, owner: uuid.UUID) -> dict[str, int]:
    db.rollback()
    return {t.name: service._count(db, t, owner) for t in service.owned_tables()}


def stored_bytes() -> set[str]:
    return {p.name for p in settings().files_dir.rglob("*") if p.is_file()}


def test_every_table_is_covered():
    handled = {t.name for t in service.owned_tables()} | service.KEPT
    assert handled == set(Base.metadata.tables), "a new table needs an owner, or a place in KEPT"
    for table in service.owned_tables():
        assert set(service.WITHHELD.get(table.name, {})) <= set(table.c.keys())

    other = MetaData()
    Table("users", other, Column("id", Integer, primary_key=True))
    Table("things", other, Column("id", Integer, primary_key=True), Column("user_id", ForeignKey("users.id")))
    Table("thing_parts", other, Column("thing_id", ForeignKey("things.id"), primary_key=True))
    assert [t.name for t in service.owned_tables(other)] == ["things", "thing_parts"]
    Table("exchange_rates", other, Column("id", Integer, primary_key=True))
    with pytest.raises(RuntimeError, match="exchange_rates"):
        service.owned_tables(other)


def test_round_trip_into_another_account(api, stranger, db):
    ids = fill(api, db)
    api.patch_("/api/me/preferences", {"theme": "dark", "planning": {"max_focus_min": 200}})
    first = export(api)
    out = restore(stranger, first, mode="replace")
    assert out.status_code == 200, out.text
    assert set(out.json()["counts"].values()) == {2} and set(out.json()["counts"]) == {t.name for t in service.owned_tables()}

    second = export(stranger)
    before, after = json.loads(first["orbit.json"]), json.loads(second["orbit.json"])
    a, b = canonical(before), canonical(after)
    assert "UNKNOWN" not in json.dumps([a, b]), "every reference points into the same workspace"
    for table in a:
        assert a[table] == b[table], table
    old = {str(i) for pair in ids.values() for i in pair}
    assert not old & set(UUID.findall(second["orbit.json"].decode())), "no id of the first workspace is left"
    assert after["profile"]["preferences"]["theme"] == "dark"
    assert sorted(n for n in first if not n.endswith(".json")) == sorted(n for n in second if not n.endswith(".json"))
    assert stranger.get_("/api/me")["email"] == "other@example.com"

    # The copy works: pages open, links lead to its own pages and files.
    page = next(p for p in after["tables"]["pages"] if p["parent_id"])
    opened = stranger.get_(f"/api/pages/{page['id']}?deleted=true")
    assert stranger.get(opened["content"][1]["props"]["url"]).content.startswith(PNG)
    assert rows_in_database(db, user_id(api)) == rows_in_database(db, user_id(stranger))


def test_secrets_stay_on_the_server(api, stranger, db):
    fill(api, db)
    api.patch_("/api/me", {"llm_api_key": "sk-secret"})
    token = api.post_("/api/me/calendar-token")["url"].split("/")[-1].removesuffix(".ics")
    sources = Base.metadata.tables["calendar_sources"]
    db.execute(update(sources).values(url="https://calendar.example/private-key-123/basic.ics", enabled=True))
    db.commit()
    files = export(api)
    everything = b"\n".join(files.values()).decode("utf-8", "replace")
    for secret in ("private-key-123", token, "sk-secret", "password", "argon2", "token_hash", "p256dh", "aidana@example.com"):
        assert secret not in everything, secret
    assert restore(stranger, files).status_code == 200
    copy = db.execute(select(sources).where(sources.c.user_id == user_id(stranger))).mappings().all()
    assert [(row["url"], row["enabled"]) for row in copy] == [("", False)] * 2


def test_archive_is_readable_without_the_app(api, db):
    course = api.post_("/api/pages", {"title": "Курс"})
    png = api.post_("/api/files", files={"file": ("схема.png", PNG, "image/png")})
    api.post_("/api/files", files={"file": ("ничей.txt", b"text", "text/plain")})
    from orbit.modules.pages.blocks import markdown_to_blocks
    from orbit.modules.work.models import Task

    api.post_("/api/pages", {"title": "Лекция", "parent_id": course["id"], "content": markdown_to_blocks(f"![схема]({png['url']})")})
    db.add(Task(user_id=user_id(api), title="Эссе; черновик", kind="assignment", priority=2, due_date=date(2027, 2, 1), due_time=time(23, 59), tags=["a", "b"]))
    db.commit()
    files = export(api)
    assert set(files) == {"orbit.json", "tasks.csv", "events.csv", "time_entries.csv", "pages/Курс.md", "pages/Курс/Лекция.md",
                          "files/схема.png", "files/ничей.txt"}  # fmt: skip
    assert files["pages/Курс/Лекция.md"].decode() == "# Лекция\n\n![схема](../../files/схема.png)\n"
    rows = list(csv.DictReader(io.StringIO(files["tasks.csv"].decode("utf-8-sig")), delimiter=";"))
    assert rows[0]["Задача"] == "Эссе; черновик" and rows[0]["Тип"] == "задание" and rows[0]["Приоритет"] == "средний"
    assert rows[0]["Срок"] == "2027-02-01" and rows[0]["Время"] == "23:59" and rows[0]["Метки"] == "a, b"
    r = api.get("/api/portability/tasks.csv")
    assert r.content == files["tasks.csv"] and r.headers["content-type"].startswith("text/csv")
    api.patch_("/api/me/preferences", {"locale": "en"})
    assert api.get("/api/portability/tasks.csv").text.startswith("\ufeffTask,Kind,Status")


def test_merge_and_replace(api, db):
    fill(api, db)
    files = export(api)
    api.post_("/api/pages", {"title": "Новая"})
    merged = restore(api, files).json()
    assert merged["counts"]["tasks"] == 2 and merged["counts"]["notifications"] <= 2
    counts = rows_in_database(db, user_id(api))
    assert counts["tasks"] == 4 and counts["pages"] == 5 and counts["files"] == 4
    replaced = restore(api, files, mode="replace").json()
    assert set(replaced["counts"].values()) == {2}
    assert set(rows_in_database(db, user_id(api)).values()) == {2}


def test_bad_archives_change_nothing(api, db):
    fill(api, db)
    good = export(api)
    document = json.loads(good["orbit.json"])
    owner = user_id(api)
    before = rows_in_database(db, owner)

    def changed(edit) -> dict[str, bytes | str]:
        copy = json.loads(json.dumps(document))
        edit(copy)
        return {**good, "orbit.json": json.dumps(copy)}

    path = next(iter(document["files"].values()))
    bad = {
        "not a zip": b"hello",
        "no document": {"readme.txt": "x"},
        "not json": {"orbit.json": "{"},
        "other json": {"orbit.json": "[]"},
        "deep json": {"orbit.json": "[" * 200_000},
        "newer version": changed(lambda d: d.update(version=99)),
        "tables": changed(lambda d: d.update(tables=[])),
        "rows": changed(lambda d: d["tables"].update(tasks={"a": 1})),
        "row": changed(lambda d: d["tables"].update(tasks=["x"])),
        "no id": changed(lambda d: d["tables"]["tasks"][0].pop("id")),
        "same id": changed(lambda d: d["tables"]["tasks"][1].update(id=d["tables"]["tasks"][0]["id"])),
        "type": changed(lambda d: d["tables"]["tasks"][0].update(title=5)),
        "long": changed(lambda d: d["tables"]["tasks"][0].update(title="x" * 600)),
        "date": changed(lambda d: d["tables"]["tasks"][0].update(due_date="вчера")),
        "naive time": changed(lambda d: d["tables"]["events"][0].update(start_at="2027-01-01T00:00:00")),
        "number": changed(lambda d: d["tables"]["goals"][0].update(start_value="NaN")),
        "json shape": changed(lambda d: d["tables"]["pages"][0].update(content={"a": 1})),
        "required": changed(lambda d: d["tables"]["milestones"][0].update(project_id=None)),
        "lost parent": changed(lambda d: d["tables"]["milestones"][0].update(project_id=str(uuid.uuid4()))),
        "wrong parent": changed(lambda d: d["tables"]["milestones"][0].update(project_id=d["tables"]["tasks"][0]["id"])),
        "check": changed(lambda d: d["tables"]["tasks"][0].update(status="unknown")),
        "file bytes": {**good, path: b"other bytes"},
        "file missing": {k: v for k, v in good.items() if k != path},
        "file not listed": changed(lambda d: d["files"].clear()),
        "path traversal": changed(lambda d: d["files"].update({k: "../../etc/passwd" for k in d["files"]})),
        "bomb": {**good, "orbit.json": b" " * 60_000_000 + good["orbit.json"]},
    }
    stored = stored_bytes()
    for name, archive in bad.items():
        for mode in ("merge", "replace"):
            r = restore(api, archive, mode)
            assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_archive", (name, r.text[:300])
            assert r.json()["error"]["params"]["reason"], name
        assert rows_in_database(db, owner) == before, name
    assert stored_bytes() == stored, "no bytes are left behind"


def test_older_archives_and_unknown_parts(api, stranger, db):
    fill(api, db)
    files = export(api)
    document = json.loads(files["orbit.json"])
    for row in document["tables"]["tasks"]:
        del row["auto_plan"], row["tags"], row["notes"], row["created_at"]
        row["removed_long_ago"] = 1
    del document["tables"]["wish_items"]
    document["tables"]["from_the_future"] = [{"id": 1}]
    document["profile"] = {"preferences": {"theme": "neon"}}
    out = restore(stranger, {**files, "orbit.json": json.dumps(document)}, "replace")
    assert out.status_code == 200, out.text
    assert out.json()["counts"]["tasks"] == 2 and out.json()["counts"]["wish_items"] == 0
    assert stranger.get_("/api/me")["preferences"]["theme"] == "system"


def test_types_of_restored_files_are_checked_again(api, stranger):
    api.post_("/api/files", files={"file": ("a.html", b"<html><script>alert(1)</script>", "text/html")})
    files = export(api)
    document = json.loads(files["orbit.json"])
    document["tables"]["files"][0].update(mime="image/png", name="../a.png")
    assert restore(stranger, {**files, "orbit.json": json.dumps(document)}).status_code == 200
    copy = stranger.get_("/api/files")["items"][0]
    assert (copy["name"], copy["mime"], copy["previewable"]) == ("a.png", "text/html", False)


def test_clearing_the_workspace(api, stranger, db):
    bytes_before = stored_bytes()
    fill(api, db)
    assert len(stored_bytes() - bytes_before) == 2
    assert api.request("DELETE", "/api/portability/workspace", json={"confirm": "yes"}).status_code == 422
    assert api.request("DELETE", "/api/portability/workspace").status_code == 422
    foreign = stranger.post_("/api/pages", {"title": "Чужая"})
    assert set(rows_in_database(db, user_id(api)).values()) == {2}
    api.request("DELETE", "/api/portability/workspace", json={"confirm": "delete"}).raise_for_status()
    assert set(rows_in_database(db, user_id(api)).values()) == {0}
    assert stored_bytes() == bytes_before
    assert api.get_("/api/me")["name"] == "Айдана" and stranger.get_(f"/api/pages/{foreign['id']}")
    assert db.scalar(select(func.count()).select_from(Base.metadata.tables["login_sessions"])) == 2


def test_portability_requires_an_account(api):
    api.post_("/api/auth/logout")
    for method, path in (("GET", "export"), ("GET", "tasks.csv"), ("POST", "restore"), ("DELETE", "workspace")):
        assert api.request(method, f"/api/portability/{path}").status_code == 401, path
