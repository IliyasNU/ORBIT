from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, File, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, computed_field
from sqlalchemy import func, select

from orbit.core.db import owned
from orbit.core.deps import Db, Me
from orbit.core.errors import Conflict, OrbitError

from . import service
from .models import File as StoredFile

router = APIRouter(prefix="/api/files", tags=["files"], route_class=service.UploadRoute)


class FileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    mime: str
    size: int
    created_at: datetime

    @computed_field
    @property
    def url(self) -> str:
        """Address for links and images. Add `?inline=1` to open previewable files in a browser tab."""
        return f"/api/files/{self.id}/download"

    @computed_field
    @property
    def previewable(self) -> bool:
        return self.mime in service.INLINE_TYPES


class FileListItem(FileOut):
    uses: int = Field(description="How many pages, materials and imports refer to the file")


class FileList(BaseModel):
    total: int
    items: list[FileListItem]


class FilePatch(BaseModel):
    name: str = Field(min_length=1, max_length=service.NAME_LIMIT)


class StorageUsage(BaseModel):
    files: int
    bytes: int
    max_upload_bytes: int


@router.post("", status_code=201)
def upload_file(user: Me, db: Db, file: Annotated[UploadFile, File()]) -> FileOut:
    data = file.file.read(service.upload_limit() + 1)
    if len(data) > service.upload_limit():
        raise OrbitError("file_too_large", status=413, max_mb=service.upload_limit() // (1024 * 1024))
    if not data:
        raise OrbitError("file_empty", status=422)
    row = service.store_file(db, user.id, file.filename or "", file.content_type or "", data)
    db.commit()
    return FileOut.model_validate(row)


@router.get("")
def list_files(
    user: Me,
    db: Db,
    q: Annotated[str, Query(max_length=200)] = "",
    sort: Annotated[str, Query(pattern="^(recent|name|size)$")] = "recent",
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> FileList:
    stmt = select(StoredFile).where(StoredFile.user_id == user.id)
    if q.strip():
        stmt = stmt.where(StoredFile.name.icontains(q.strip(), autoescape=True))
    order = {
        "recent": (StoredFile.created_at.desc(),),
        "name": (func.lower(StoredFile.name),),
        "size": (StoredFile.size.desc(),),
    }[sort]
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(*order, StoredFile.id).limit(limit).offset(offset)).all()
    uses = service.count_uses(db, user.id)
    return FileList(
        total=total,
        items=[FileListItem(**FileOut.model_validate(f).model_dump(), uses=uses[f.id]) for f in rows],
    )


@router.get("/usage")
def storage_usage(user: Me, db: Db) -> StorageUsage:
    files, size = service.storage_used(db, user.id)
    return StorageUsage(files=files, bytes=size, max_upload_bytes=service.upload_limit())


@router.get("/{file_id}")
def get_file(file_id: uuid.UUID, user: Me, db: Db) -> FileOut:
    return FileOut.model_validate(owned(db, StoredFile, file_id, user.id))


@router.patch("/{file_id}")
def rename_file(file_id: uuid.UUID, body: FilePatch, user: Me, db: Db) -> FileOut:
    row = owned(db, StoredFile, file_id, user.id)
    row.name = service.clean_name(body.name)
    db.commit()
    return FileOut.model_validate(row)


@router.get(
    "/{file_id}/download",
    response_class=FileResponse,
    responses={200: {"content": {"application/octet-stream": {}}}, 304: {"description": "Not modified"}},
)
def download_file(file_id: uuid.UUID, request: Request, user: Me, db: Db, inline: bool = False) -> Response:
    """The original bytes. Only types that cannot run code are ever shown in the browser."""
    row = owned(db, StoredFile, file_id, user.id)
    inline = inline and row.mime in service.INLINE_TYPES
    headers = {
        "ETag": f'"{row.sha256}"',
        # Kept by the browser, but every use asks the server first, so access ends together with the session.
        "Cache-Control": "private, no-cache",
        "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox",
        "Cross-Origin-Resource-Policy": "same-origin",
    }
    if _matches(request.headers.get("if-none-match", ""), row.sha256):
        return Response(status_code=304, headers=headers)
    path = service.file_path(row)
    if not path.is_file():
        raise OrbitError("file_missing", status=404, name=row.name)
    media_type = row.mime
    if inline and media_type.startswith("text/"):
        with path.open("rb") as fh:
            encoding = service.text_encoding(fh.read(65536), assume_text=True)
        media_type = f"text/plain; charset={encoding}"
    headers["Content-Disposition"] = service.content_disposition(row.name, inline=inline)
    # Marks the bytes as final: compressing them again would cost time and break ranges and the ETag.
    headers["Content-Encoding"] = "identity"
    return FileResponse(path, media_type=media_type, headers=headers)


def _matches(header: str, digest: str) -> bool:
    tags = [tag.strip().removeprefix("W/").strip('"') for tag in header.split(",")]
    return digest in tags or "*" in tags


@router.delete("/{file_id}", status_code=204)
def delete_file(file_id: uuid.UUID, user: Me, db: Db, force: bool = False) -> None:
    """Delete a file. While something still refers to it, `force` is needed: materials made of it go too."""
    row = owned(db, StoredFile, file_id, user.id)
    if not force and (uses := service.count_uses(db, user.id)[row.id]):
        raise Conflict("file_in_use", uses=uses)
    service.delete_file(db, row)
    db.commit()
