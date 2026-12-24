from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated, Literal

from fastapi import APIRouter, File, Query, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from orbit.core import clock
from orbit.core.db import SessionLocal
from orbit.core.deps import Db, Me
from orbit.modules.accounts.service import prefs as user_prefs
from orbit.modules.files.archive import download, stream_zip
from orbit.modules.files.service import UploadRoute, upload_limit

from . import service
from .tables import Sheets


class ArchiveRoute(UploadRoute):
    """An archive holds many files, so it may be much larger than a single upload."""

    def body_limit(self) -> int:
        return 40 * upload_limit()


router = APIRouter(prefix="/api/portability", tags=["portability"], route_class=ArchiveRoute)


class Restored(BaseModel):
    mode: Literal["merge", "replace"]
    counts: dict[str, int] = Field(
        description="Restored rows by table, for example `tasks`, `pages`, `files`"
    )


class WorkspaceDeletion(BaseModel):
    confirm: Literal["delete"]


@router.get("/export", response_class=StreamingResponse)
def export_workspace(user: Me) -> StreamingResponse:
    """Everything as one archive: `orbit.json` with the complete data, original files, pages as Markdown, and
    tasks, events and tracked time as CSV. Passwords, keys and addresses of subscribed calendars stay out."""
    user_id = user.id
    day = clock.today(user_prefs(user).timezone)

    def archive() -> Iterator[bytes]:
        with SessionLocal() as db:
            # One snapshot for the whole archive, however long the download takes.
            db.connection(execution_options={"isolation_level": "REPEATABLE READ"})
            yield from stream_zip(service.export_entries(db, user_id), clock.now())

    return download(archive(), f"orbit-{day}.zip", "application/zip")


@router.post("/restore")
def restore_workspace(
    user: Me,
    db: Db,
    file: Annotated[UploadFile, File()],
    mode: Annotated[Literal["merge", "replace"], Query()] = "merge",
) -> Restored:
    """Restore an archive into this account. `merge` adds to what is there, `replace` clears the workspace first
    and takes over the settings. An archive with any problem changes nothing (422 `invalid_archive`)."""
    counts = service.restore(db, user, file.file, mode)
    db.commit()
    return Restored(mode=mode, counts=counts)


@router.get("/tasks.csv", response_class=StreamingResponse)
def export_tasks_csv(user: Me, db: Db) -> StreamingResponse:
    lines = list(Sheets(db, user.id, user_prefs(user)).tasks())
    return download(lines, "tasks.csv", "text/csv; charset=utf-8")


@router.delete("/workspace", status_code=204)
def delete_workspace(body: WorkspaceDeletion, user: Me, db: Db) -> None:
    """Delete all data but keep the account and its settings. There is no undo."""
    service.clear_workspace(db, user.id)
    db.commit()
