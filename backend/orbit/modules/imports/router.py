from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, File, Form, UploadFile
from sqlalchemy import select

from orbit.core.db import owned
from orbit.core.deps import Db, Me
from orbit.core.errors import Conflict, OrbitError
from orbit.core.security import Slots
from orbit.modules.files.service import UploadRoute, upload_limit

from . import ai, samples, service
from .models import Import
from .schemas import ApplyAll, ImportKind, ImportOut, ImportPatch

MAX_FILES = 20
_reading = Slots(2)
MAX_TEXT = 400_000


class BatchUploadRoute(UploadRoute):
    """Several documents may arrive in one request; each of them still has the usual limit."""

    def body_limit(self) -> int:
        return upload_limit() * 4


router = APIRouter(prefix="/api/imports", tags=["imports"], route_class=BatchUploadRoute)


@router.post("/parse")
def parse_documents(
    user: Me,
    db: Db,
    files: Annotated[list[UploadFile] | None, File()] = None,
    text: Annotated[str, Form(max_length=MAX_TEXT)] = "",
    kind: Annotated[ImportKind | None, Form()] = None,
) -> list[ImportOut]:
    """Turn documents or pasted text into drafts. A file that cannot be read comes back as `failed`."""
    files = [f for f in files or [] if f.filename or f.size]
    if not files and not text.strip():
        raise OrbitError("nothing_to_import", status=422)
    if len(files) > MAX_FILES:
        raise OrbitError("too_many_files", status=422, max=MAX_FILES)
    rows = []
    for file in files:
        data = file.file.read(upload_limit() + 1)
        name = file.filename or ""
        if len(data) > upload_limit():
            rows.append(service.reject(db, user, name, "file_too_large", kind))
            continue
        rows.append(service.parse_file(db, user, name=name, data=data, mime=file.content_type or "", kind=kind))
    if text.strip():
        rows.append(service.parse_text(db, user, text, kind))
    db.commit()  # what the rules found is safe before a model is asked, which may take a while
    service.ask_model(db, user, rows)
    db.commit()
    return [service.import_out(row) for row in rows]


@router.get("")
def list_imports(user: Me, db: Db, limit: int = 50) -> list[ImportOut]:
    """Recent imports without their drafts."""
    rows = db.scalars(
        select(Import)
        .where(Import.user_id == user.id, Import.status != "discarded", Import.method != samples.MARK)
        .order_by(Import.created_at.desc(), Import.id)
        .limit(max(1, min(limit, 200)))
    )
    return [service.import_out(row, draft=False) for row in rows]


@router.post("/apply-all")
def apply_all_imports(body: ApplyAll, user: Me, db: Db) -> list[ImportOut]:
    """Apply several drafts as one change: either all of them or none."""
    rows = service.apply_all(db, user, body.ids)
    db.commit()
    return [service.import_out(row) for row in rows]


# --- sample workspace ------------------------------------------------------------------------------


@router.post("/sample", status_code=201)
def create_sample(user: Me, db: Db) -> samples.SampleOut:
    """Fill the workspace with a demonstration semester that began three weeks ago."""
    out = samples.create(db, user)
    db.commit()
    return out


@router.get("/sample")
def sample_state(user: Me, db: Db) -> samples.SampleState:
    return samples.SampleState(active=samples.marker(db, user) is not None)


@router.delete("/sample", status_code=204)
def remove_sample(user: Me, db: Db) -> None:
    samples.remove(db, user)
    db.commit()


# --- one import ------------------------------------------------------------------------------------


@router.get("/{import_id}")
def get_import(import_id: uuid.UUID, user: Me, db: Db) -> ImportOut:
    return service.import_out(owned(db, Import, import_id, user.id))


@router.patch("/{import_id}")
def update_import(import_id: uuid.UUID, body: ImportPatch, user: Me, db: Db) -> ImportOut:
    row = service.locked(db, user, import_id)
    if row.status == "applied":
        raise Conflict("import_applied")
    if body.draft is not None:
        row.draft = service.dump_draft(body.draft)
        row.kind = body.draft.kind
        if row.status == "failed":
            row.status, row.result = "draft", {}
    elif body.kind is not None:
        service.reparse(db, user, row, body.kind)
    db.commit()
    return service.import_out(row)


@router.post("/{import_id}/improve")
def improve_import(import_id: uuid.UUID, user: Me, db: Db) -> ImportOut:
    """Read the document again with the user's language model."""
    row = service.locked(db, user, import_id)
    if not ai.available(user):
        raise OrbitError("ai_key_missing", status=422)
    if row.status != "draft":
        raise Conflict("import_not_applicable", state=row.status)
    with _reading.take(str(user.id)) as free:
        if not free:
            raise Conflict("assistant_busy")
        service.ask_model(db, user, [row], strict=True)
    db.commit()
    return service.import_out(row)


@router.post("/{import_id}/apply")
def apply_import(import_id: uuid.UUID, user: Me, db: Db) -> ImportOut:
    row = service.apply_import(db, user, service.locked(db, user, import_id))
    db.commit()
    return service.import_out(row)


@router.post("/{import_id}/undo")
def undo_import(import_id: uuid.UUID, user: Me, db: Db) -> ImportOut:
    """Remove what the import created. The draft stays, so it can be corrected and applied again."""
    row = service.undo_import(db, user, service.locked(db, user, import_id))
    db.commit()
    return service.import_out(row)


@router.delete("/{import_id}", status_code=204)
def discard_import(import_id: uuid.UUID, user: Me, db: Db) -> None:
    service.discard(db, user, service.locked(db, user, import_id))
    db.commit()
