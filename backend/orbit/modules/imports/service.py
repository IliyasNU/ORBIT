"""Parsing uploads into drafts, applying drafts and taking them back."""

from __future__ import annotations

import datetime as dt
import logging
import re
import uuid
from collections.abc import Sequence
from typing import Any

from pydantic import TypeAdapter
from sqlalchemy import select
from sqlalchemy.orm import Session

from orbit.core import clock
from orbit.core.errors import Conflict, NotFound, OrbitError
from orbit.modules.accounts.models import User
from orbit.modules.accounts.service import prefs as user_prefs
from orbit.modules.study.models import Course, Term
from orbit.nlp.match import find_course
from orbit.nlp.text import clip, squash

from . import ai
from .ai import AnyDraft
from .apply import Applier, undo
from .classify import classify
from .document import Extracted
from .extract import extract, read_source
from .models import Import
from .notes import parse_notes
from .outline import parse_outline
from .schemas import (
    Draft,
    DraftWarning,
    ImportKind,
    ImportOut,
    ImportResult,
    NotesDraft,
    OutlineDraft,
    SyllabusDraft,
    TimetableDraft,
)
from .syllabus import parse_syllabus
from .timetable import parse_timetable

log = logging.getLogger("orbit.imports")

_draft = TypeAdapter(Draft)
# Syllabi know the full names and codes, so timetables applied after them find their courses.
ORDER = {"syllabus": 0, "timetable": 1, "roadmap": 2, "project": 3, "notes": 4}


def load_draft(row: Import) -> AnyDraft | None:
    return _draft.validate_python(row.draft) if row.draft else None


def dump_draft(draft: AnyDraft) -> dict[str, Any]:
    return draft.model_dump(mode="json")


# --- parsing ---------------------------------------------------------------------------------------


def parse_file(
    db: Session, user: User, *, name: str, data: bytes, mime: str = "", kind: ImportKind | None = None
) -> Import:
    """Read one upload into a draft. Problems with the file end up on the row, they never raise."""
    row = Import(user_id=user.id, kind=kind or "notes", name=clip(squash(name) or "file", 300), status="draft")
    try:
        doc = extract(name, data)
        row.source_text = doc.text
        _fill(db, user, row, doc, kind)
    except OrbitError as exc:
        _fail(row, exc)
    except Exception:
        log.exception("import failed")
        _fail(row, OrbitError("parse_failed", status=422))
    else:
        row.file_id = _store(db, user, name, mime, data)
    db.add(row)
    db.flush()
    return row


def parse_text(db: Session, user: User, text: str, kind: ImportKind | None = None) -> Import:
    row = Import(user_id=user.id, kind=kind or "notes", name="", status="draft", source_text=text)
    try:
        doc = read_source(text)
        _fill(db, user, row, doc, kind)
        first = next((line.text for line in doc.lines), "")
        row.name = clip(_title_of(load_draft(row)) or first, 300)
    except OrbitError as exc:
        _fail(row, exc)
    except Exception:
        log.exception("import failed")
        _fail(row, OrbitError("parse_failed", status=422))
    db.add(row)
    db.flush()
    return row


def reparse(db: Session, user: User, row: Import, kind: ImportKind) -> None:
    """Read the stored document again as another kind."""
    if not row.source_text.strip():
        raise OrbitError("nothing_to_parse", status=422)
    _fill(db, user, row, _document(db, row), kind)
    row.status = "draft"
    row.result = {}
    db.flush()


def _document(db: Session, row: Import) -> Extracted:
    """The document as it was read at first. Its text alone has lost the tables, and the formulas of a lecture."""
    from orbit.modules.files.models import File
    from orbit.modules.files.service import read_file

    file = db.get(File, row.file_id) if row.file_id else None
    try:
        return extract(file.name, read_file(file)) if file else read_source(row.source_text)
    except OrbitError:  # the file is gone, the text is still here
        return read_source(row.source_text)


def reject(db: Session, user: User, name: str, code: str, kind: ImportKind | None) -> Import:
    """A row for a file that was refused before it was read, so the others can go on."""
    row = Import(user_id=user.id, kind=kind or "notes", name=clip(squash(name) or "file", 300))
    _fail(row, OrbitError(code))
    db.add(row)
    db.flush()
    return row


def _fail(row: Import, exc: OrbitError) -> None:
    row.status = "failed"
    row.draft = {}
    row.result = {"error": exc.code, "params": exc.params}


def _store(db: Session, user: User, name: str, mime: str, data: bytes) -> uuid.UUID:
    from orbit.modules.files.service import store_file

    return store_file(db, user.id, name or "file", mime, data).id


def _fill(db: Session, user: User, row: Import, doc: Extracted, kind: ImportKind | None) -> None:
    draft = build_draft(db, user, doc, kind or classify(doc, row.name)[0], row.name)
    row.method = "rules"
    link_courses(db, user, draft)
    row.kind = draft.kind
    row.draft = dump_draft(draft)


def ask_model(db: Session, user: User, rows: Sequence[Import], *, strict: bool = False) -> None:
    """Let the user's model read documents again. By itself this happens only where the rules were unsure."""
    prefs = user_prefs(user)
    if not strict and not (prefs.assistant.enabled and prefs.assistant.use_for_imports):
        return
    drafts = [(row, draft) for row in rows if row.status == "draft" and row.source_text.strip() and (draft := load_draft(row))]
    drafts = [(row, draft) for row, draft in drafts if strict or ai.needs_help(draft)]
    better = ai.improve([(draft, row.source_text) for row, draft in drafts], user, clock.today(prefs.timezone), strict=strict)
    for (row, _), draft in zip(drafts, better, strict=True):
        if draft is None:
            continue
        leave_out_past(draft, clock.today(prefs.timezone))
        link_courses(db, user, draft)
        row.draft, row.method = dump_draft(draft), "ai"
    db.flush()


def leave_out_past(draft: AnyDraft, today: dt.date) -> None:
    """A course that is already running should not begin with a pile of old deadlines."""
    if not isinstance(draft, SyllabusDraft):
        return
    past = [i for i in draft.items if i.include and i.due_date and i.due_date < today]
    for item in past:
        item.include = False
    draft.warnings = [w for w in draft.warnings if w.code != "past_items"]
    if past:
        draft.warnings.append(DraftWarning(code="past_items", params={"count": len(past)}))


def build_draft(db: Session, user: User, doc: Extracted, kind: ImportKind, name: str) -> AnyDraft:
    prefs = user_prefs(user)
    today = clock.today(prefs.timezone)
    if kind == "syllabus":
        terms = [(t.name, t.start_date, t.end_date) for t in db.scalars(select(Term).where(Term.user_id == user.id))]
        draft = parse_syllabus(doc, name=name, today=today, terms=terms)
        leave_out_past(draft, today)
        return draft
    if kind == "timetable":
        return parse_timetable(doc, name=name, today=today, tz=clock.zone(prefs.timezone))
    if kind in ("roadmap", "project"):
        return parse_outline(doc, kind, name=name, today=today)
    return parse_notes(doc, name=name)


def link_courses(db: Session, user: User, draft: AnyDraft) -> None:
    """Point the draft at courses that already exist."""
    rows = db.execute(
        select(Course.id, Course.title, Course.code).where(
            Course.user_id == user.id, Course.deleted_at.is_(None), Course.archived.is_(False)
        )
    ).all()
    courses = [(r.id, r.title, r.code) for r in rows]
    if isinstance(draft, SyllabusDraft):
        draft.match_course_id = find_course(draft.course.title, draft.course.code, courses)
    elif isinstance(draft, TimetableDraft):
        for entry in draft.entries:
            if entry.create_course and (found := find_course(entry.title, entry.code, courses)):
                entry.match_course_id, entry.create_course = found, False
    elif isinstance(draft, NotesDraft):
        named = [(k, t, c) for k, t, c in courses if t and re.search(rf"(?<!\w){re.escape(t)}(?!\w)", draft.title, re.IGNORECASE)]
        draft.match_course_id = named[0][0] if len(named) == 1 else find_course(draft.title, "", courses)


def _title_of(draft: AnyDraft | None) -> str:
    if isinstance(draft, SyllabusDraft):
        return " ".join(x for x in (draft.course.code, draft.course.title) if x)
    return draft.title if isinstance(draft, OutlineDraft | NotesDraft) else ""


# --- applying --------------------------------------------------------------------------------------


def locked(db: Session, user: User, import_id: uuid.UUID) -> Import:
    """Load an import for a change of state; a double click waits here instead of applying twice."""
    row = db.scalar(select(Import).where(Import.id == import_id, Import.user_id == user.id).with_for_update())
    if row is None:
        raise NotFound("imports")
    return row


def apply_import(db: Session, user: User, row: Import, *, within: set[str] | None = None) -> Import:
    if row.status not in ("draft", "undone") or not row.draft:
        raise Conflict("import_not_applicable", state=row.status)
    draft = load_draft(row)
    applier = Applier(db, user, row, within=within)
    if isinstance(draft, SyllabusDraft):
        applier.syllabus(draft)
    elif isinstance(draft, TimetableDraft):
        applier.timetable(draft)
    elif isinstance(draft, OutlineDraft):
        applier.outline(draft)
    elif isinstance(draft, NotesDraft):
        applier.notes(draft)
    row.result = applier.result()
    row.status = "applied"
    row.applied_at = clock.now()
    db.flush()
    return row


def apply_all(db: Session, user: User, ids: Sequence[uuid.UUID]) -> list[Import]:
    """Apply several drafts as one change; the result keeps the order in which they were asked for."""
    rows = {i: locked(db, user, i) for i in sorted(set(ids))}
    for row in sorted(rows.values(), key=lambda r: (ORDER.get(r.kind, 9), r.created_at)):
        apply_import(db, user, row)
    return [rows[i] for i in dict.fromkeys(ids)]


def undo_import(db: Session, user: User, row: Import, *, everything: bool = False) -> Import:
    if row.status != "applied":
        raise Conflict("import_not_applied", state=row.status)
    kept, shared = undo(db, user, row, everything=everything)
    row.status = "undone"
    row.result = {"kept": kept, "shared": shared}
    row.applied_at = None
    db.flush()
    return row


def discard(db: Session, user: User, row: Import) -> None:
    if row.status == "applied":
        raise Conflict("import_applied")
    row.status = "discarded"
    file_id, row.file_id, row.source_text, row.draft = row.file_id, None, "", {}
    db.flush()
    if file_id:
        drop_file(db, user, file_id)


def drop_file(db: Session, user: User, file_id: uuid.UUID) -> None:
    from orbit.modules.files.models import File
    from orbit.modules.files.service import count_uses, delete_file

    file = db.get(File, file_id)
    if file is not None and file.user_id == user.id and not count_uses(db, user.id)[file_id]:
        delete_file(db, file)


# --- output ----------------------------------------------------------------------------------------


def counts(row: Import) -> dict[str, int]:
    d = row.draft or {}
    if row.kind == "syllabus":
        numbers = {name: len(d.get(name) or []) for name in ("items", "components", "classes", "outline", "materials")}
        numbers["items"] = sum(bool(i.get("include", True)) for i in d.get("items") or [])
        return numbers
    if row.kind == "timetable":
        entries = [e for e in d.get("entries") or [] if e.get("include", True)]
        new = {(e.get("code") or e.get("title", "")).casefold() for e in entries if e.get("create_course")}
        return {"entries": len(entries), "courses": len(new)}
    if row.kind in ("roadmap", "project"):
        steps = [s for stage in d.get("stages") or [] for s in stage.get("steps") or []]
        return {"stages": len(d.get("stages") or []), "steps": len(steps), "resources": sum(len(s.get("resources") or []) for s in steps)}
    return {"words": len((d.get("markdown") or "").split())}


def _result_out(row: Import) -> ImportResult | None:
    result = row.result or {}
    if row.status not in ("applied", "undone") or not result:
        return None
    return ImportResult(
        created={table: len(ids) for table, ids in (result.get("created") or {}).items() if ids},
        updated=len({(c["table"], c["id"]) for c in result.get("changes") or []}),
        skipped=result.get("skipped", 0),
        kept=result.get("kept") or {},
        course_ids=result.get("course_ids") or [],
        project_id=result.get("project_id"),
        page_id=result.get("page_id"),
        term_id=result.get("term_id"),
        warnings=result.get("warnings") or [],
    )


def import_out(row: Import, *, draft: bool = True) -> ImportOut:
    return ImportOut(
        id=row.id, kind=row.kind, status=row.status, name=row.name, method=row.method, draft=load_draft(row) if draft else None,
        result=_result_out(row), error=(row.result or {}).get("error") if row.status == "failed" else None, created_at=row.created_at,
        counts=counts(row) if row.status != "failed" else {},
    )  # fmt: skip
