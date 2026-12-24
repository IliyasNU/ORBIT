"""Nobody reaches the workspace of somebody else, whatever address is added later.

The test reads the list of addresses from the application itself. Each one that takes an identifier is called by a second
account with the identifiers of the first one and with a body that passes validation, so that nothing but the ownership
check can refuse it.
"""

from __future__ import annotations

import hashlib
import re
import uuid
from typing import Any

import pytest
from conftest import NOW, SAMPLES, Api
from sqlalchemy import select, text

from orbit.core.db import Base, SessionLocal
from orbit.main import app
from orbit.modules.accounts.models import LoginSession, User
from orbit.modules.areas.models import Area
from orbit.modules.assistant.models import Action, Conversation
from orbit.modules.calendar.models import CalendarSource, Event
from orbit.modules.files.models import File
from orbit.modules.imports.models import Import
from orbit.modules.notifications.models import Notification, Reminder
from orbit.modules.pages.models import Page, PageVersion
from orbit.modules.planner.models import PlanBlock, Proposal, TimeEntry
from orbit.modules.rhythm.models import Goal, Habit
from orbit.modules.study.models import Course, Material, Term
from orbit.modules.wishlist.models import WishItem
from orbit.modules.work.models import Milestone, Project, Task

OWNED = {
    "session_id": LoginSession, "area_id": Area, "conversation_id": Conversation, "action_id": Action, "event_id": Event,
    "source_id": CalendarSource, "file_id": File, "import_id": Import, "notification_id": Notification, "reminder_id": Reminder,
    "page_id": Page, "version_id": PageVersion, "row_id": Page, "proposal_id": Proposal, "task_id": Task, "block_id": PlanBlock,
    "entry_id": TimeEntry, "goal_id": Goal, "habit_id": Habit, "term_id": Term, "course_id": Course, "material_id": Material,
    "item_id": WishItem, "project_id": Project, "milestone_id": Milestone,
}  # fmt: skip
PUBLIC = {"/api/health", "/api/setup", "/api/auth/register", "/api/auth/login", "/api/auth/logout", "/api/feed/{token}.ics"}
SPEC = app.openapi()
OPERATIONS = [(m.upper(), path, op) for path, methods in SPEC["paths"].items() for m, op in methods.items()]


def example(schema: dict[str, Any], ids: dict[str, str], name: str = "") -> Any:
    """The smallest value that a schema accepts; references to other rows point at the owner's."""
    if "$ref" in schema:
        return example(SPEC["components"]["schemas"][schema["$ref"].rsplit("/", 1)[-1]], ids, name)
    for key in ("anyOf", "oneOf", "allOf"):
        if key in schema:
            return example(next(s for s in schema[key] if s.get("type") != "null"), ids, name)
    if "const" in schema or "enum" in schema:
        return schema.get("const", (schema.get("enum") or [None])[0])
    kind = schema.get("type")
    if kind == "object" or "properties" in schema:
        wanted = schema.get("required") or list(schema.get("properties", {}))[:1]
        return {k: example(schema["properties"][k], ids, k) for k in wanted if k in schema.get("properties", {})}
    if kind == "array":
        return [example(schema["items"], ids, name) for _ in range(schema.get("minItems", 0))]
    if kind in ("integer", "number"):
        return max(1, schema.get("minimum", 1))
    if kind == "boolean":
        return True
    known = {"uuid": ids.get(name, ids["task_id"]), "date": "2027-02-01", "date-time": "2027-02-01T10:00:00+05:00", "time": "10:00"}
    return known.get(schema.get("format", ""), "x" * max(1, schema.get("minLength", 1)))


def fill(api: Api) -> dict[str, str]:
    """A workspace in which every kind of thing exists."""
    api.post_("/api/imports/sample")
    task = api.get_("/api/tasks", params={"status": "open", "limit": 1})
    task = (task["items"] if isinstance(task, dict) else task)[0]
    api.post_("/api/terms", {"name": "Лето", "start_date": "2027-06-01", "end_date": "2027-07-01"})
    api.post_("/api/reminders", {"title": "Позвонить", "remind_at": "2027-01-19T10:00:00+05:00"})
    api.post_("/api/wishlist", {"title": "Лампа"})
    api.post_("/api/time", {"task_id": task["id"], "started_at": "2027-01-17T10:00:00+05:00", "minutes": 25})
    api.post_("/api/plan/propose", {"trigger": "manual"})
    page = api.post_("/api/pages", {"title": "Секрет"})
    for version, words in enumerate(("раз", "два"), start=page["version"]):
        content = [{"type": "paragraph", "content": [{"type": "text", "text": words, "styles": {}}]}]
        api.patch_(f"/api/pages/{page['id']}", {"content": content, "base_version": version})
    api.post("/api/files", files={"file": ("a.pdf", (SAMPLES / "syllabus-physics.pdf").read_bytes(), "application/pdf")})
    talk = api.post_("/api/assistant/conversations")
    with SessionLocal() as db:
        user = db.scalar(select(User).order_by(User.created_at))
        db.add(CalendarSource(user_id=user.id, name="Личный", url="https://calendar.example.org/a.ics"))
        db.add(Notification(user_id=user.id, kind="event", title="Лекция", deliver_at=user.created_at, dedupe_key="x"))
        db.add(Action(user_id=user.id, conversation_id=uuid.UUID(talk["id"]), tool="create_tasks", args={"tasks": [{"title": "Х"}]}, preview={"title": "Х"}))
        if not db.scalar(select(PageVersion.id)):
            db.add(PageVersion(user_id=user.id, page_id=uuid.UUID(page["id"]), title="Секрет", content=[]))
        db.commit()
        ids = {}
        for name, model in OWNED.items():
            row = db.scalar(select(model.id).where(model.user_id == user.id) if hasattr(model, "user_id") else select(model.id))
            assert row is not None, f"the workspace has no {name}"
            ids[name] = str(row)
        ids["version_id"] = str(db.scalar(select(PageVersion.id)))
        return ids


def fingerprint(user: str) -> dict[str, str]:
    """Everything the owner has, so that a change of any kind is noticed."""
    out = {}
    with SessionLocal() as db:
        for table in Base.metadata.sorted_tables:
            if "user_id" in table.c and table.name != "login_sessions":
                rows = db.execute(text(f'select t::text from "{table.name}" t where user_id = :u order by 1'), {"u": user}).scalars()
                out[table.name] = hashlib.sha256("\n".join(rows).encode()).hexdigest()
    return out


def test_every_address_checks_the_owner(api, stranger):
    ids = fill(api)
    owner = api.get_("/api/me")["id"]
    before = fingerprint(owner)
    named = {name for _, path, _ in OPERATIONS for name in re.findall(r"\{(\w+)\}", path)} - {"key", "token"}
    assert named <= set(OWNED), "a new identifier has to be added to this test"
    unproven = []
    for method, path, op in OPERATIONS:
        if not re.search(r"\{\w+_id\}", path):
            continue
        url = re.sub(r"\{(\w+)\}", lambda m: ids.get(m[1], "1"), path)
        body = op.get("requestBody", {}).get("content", {})
        params = {p["name"]: example(p["schema"], ids, p["name"]) for p in op.get("parameters", []) if p["in"] == "query" and p.get("required")}
        kw: dict[str, Any] = {"params": params}
        if "application/json" in body:
            kw["json"] = example(body["application/json"]["schema"], ids)
        elif body:
            kw["files"] = {"file": ("a.csv", b"a,b\n1,2\n", "text/csv")}
        r = stranger.request(method, url, **kw)
        assert r.status_code in (404, 422), f"{method} {path} answered a stranger with {r.status_code}: {r.text[:200]}"
        if r.status_code == 422:
            unproven.append(f"{method} {path}: {r.text[:160]}")
    assert unproven == [], "these refused the body before looking at the owner"
    assert fingerprint(owner) == before


def test_references_to_things_of_others_are_refused(api, stranger):
    """An identifier inside a body is as good as one in an address."""
    ids = fill(api)
    owner = api.get_("/api/me")["id"]
    before = fingerprint(owner)
    for method, path, op in OPERATIONS:
        schema = op.get("requestBody", {}).get("content", {}).get("application/json", {}).get("schema", {})
        if re.search(r"\{\w+\}", path) or not schema:
            continue
        target = SPEC["components"]["schemas"].get(schema.get("$ref", "").rsplit("/", 1)[-1], {})
        for field, spec in target.get("properties", {}).items():
            if field not in ids or "uuid" not in str(spec):
                continue
            body = {**example(schema, ids), field: ids[field]}
            r = stranger.request(method, path, json=body)
            assert r.status_code >= 400, f"{method} {path} accepted somebody else's {field}"
            assert r.status_code < 500, f"{method} {path} with {field}: {r.text[:200]}"
    assert fingerprint(owner) == before


@pytest.mark.parametrize("cookie", [None, "nonsense"])
def test_without_a_session_there_is_nothing(cookie):
    visitor = Api(app).at(NOW)
    if cookie:
        visitor.cookies.set("orbit_session", cookie)
    for method, path, _ in OPERATIONS:
        if path in PUBLIC:
            continue
        r = visitor.request(method, re.sub(r"\{\w+\}", str(uuid.uuid4()), path))
        assert r.status_code == 401, f"{method} {path} answered a visitor with {r.status_code}"
