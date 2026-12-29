"""File storage. Bytes are content-addressed on disk; rows say who owns them and under which name."""

from __future__ import annotations

import codecs
import hashlib
import logging
import mimetypes
import os
import re
import tempfile
import unicodedata
import uuid
from collections import Counter
from collections.abc import Awaitable, Callable, Iterable
from itertools import batched
from pathlib import Path, PurePosixPath
from typing import Any, ClassVar
from urllib.parse import quote

from fastapi import Request, Response
from fastapi.routing import APIRoute
from sqlalchemy import ARRAY, Text, cast, delete, event, func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, SessionTransaction
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException

from orbit.core.config import settings
from orbit.core.db import Base, SessionLocal
from orbit.core.deps import COOKIE
from orbit.core.errors import OrbitError
from orbit.modules.accounts.service import resolve_session
from orbit.modules.pages.blocks import UUID_RE
from orbit.modules.pages.models import Page

from .models import File

log = logging.getLogger("orbit.files")

NAME_LIMIT = 300
# Types a browser may show in place. Everything else, SVG and HTML above all, is only ever downloaded.
INLINE_TYPES = frozenset(
    {
        "image/png",
        "image/jpeg",
        "image/gif",
        "image/webp",
        "application/pdf",
        "text/plain",
        "text/markdown",
        "text/csv",
    }
)

_LOCK_SPACE = 0x4F_52_42_46
_TOUCHED = "orbit_file_digests"


# ---------------------------------------------------------------------------------------------------------
# Storage


def file_path(file: File) -> Path:
    return _path(file.sha256)


def _path(digest: str) -> Path:
    return settings().files_dir / digest[:2] / digest


def store_file(db: Session, user_id: uuid.UUID, name: str, mime: str, data: bytes) -> File:
    """Save bytes and return their row. The caller commits.

    The same content under the same name gives the existing row; under another name it gives a new row that
    shares the bytes. `mime` is only a hint: the stored type comes from the content and the extension.
    """
    name = clean_name(name)
    digest = store_bytes(db, data)
    file = db.scalar(
        select(File).where(File.user_id == user_id, File.sha256 == digest, File.name == name).limit(1)
    )
    if file is None:
        file = File(
            user_id=user_id, name=name, mime=detect_mime(name, data, mime), size=len(data), sha256=digest
        )
        db.add(file)
        db.flush()
    return file


def store_bytes(db: Session, data: bytes) -> str:
    """Save content without a row; it is removed again unless this transaction adds a row that refers to it."""
    digest = hashlib.sha256(data).hexdigest()
    # Holds off the clean-up of the same bytes until this transaction ends, see `_remove_unreferenced`.
    db.execute(select(func.pg_advisory_xact_lock_shared(_LOCK_SPACE, int(digest[:2], 16))))
    _touch(db, [digest])
    _write(digest, data)
    return digest


def read_file(file: File) -> bytes:
    try:
        return file_path(file).read_bytes()
    except FileNotFoundError as exc:
        raise OrbitError("file_missing", status=404, name=file.name) from exc


def delete_file(db: Session, file: File) -> None:
    """Delete a row; the bytes follow once the transaction is committed, unless another row uses them."""
    _touch(db, [file.sha256])
    db.delete(file)
    db.flush()


def purge_user_files(db: Session, user_id: uuid.UUID) -> None:
    """Delete all files of a user. Used when an account is deleted or its workspace is cleared."""
    _touch(db, db.scalars(select(File.sha256).where(File.user_id == user_id).distinct()))
    db.execute(delete(File).where(File.user_id == user_id))


def storage_used(db: Session, user_id: uuid.UUID) -> tuple[int, int]:
    """Number of files and bytes they take; copies of the same content count once."""
    count = db.scalar(select(func.count()).select_from(File).where(File.user_id == user_id)) or 0
    distinct = (
        select(File.sha256, func.max(File.size).label("size"))
        .where(File.user_id == user_id)
        .group_by(File.sha256)
        .subquery()
    )
    return count, int(db.scalar(select(func.coalesce(func.sum(distinct.c.size), 0))) or 0)


def count_uses(db: Session, user_id: uuid.UUID) -> Counter[uuid.UUID]:
    """How many places refer to each file: rows that point to it and pages that show or link to it."""
    uses: Counter[uuid.UUID] = Counter()
    for table in Base.metadata.sorted_tables:
        for column in table.columns:
            if "user_id" in table.columns and any(
                fk.column.table is File.__table__ for fk in column.foreign_keys
            ):
                rows = db.execute(
                    select(column, func.count())
                    .where(table.c.user_id == user_id, column.is_not(None))
                    .group_by(column)
                )
                uses.update(dict(rows.tuples().all()))
    found = func.regexp_matches(cast(Page.content, Text), rf"/api/files/({UUID_RE})", "g", type_=ARRAY(Text))
    linked = select(Page.id, found[1].label("file_id")).where(Page.user_id == user_id).distinct().subquery()
    for file_id, count in db.execute(select(linked.c.file_id, func.count()).group_by(linked.c.file_id)):
        uses[uuid.UUID(file_id)] += count
    return uses


def _write(digest: str, data: bytes) -> None:
    """Write through a temporary file, so that a crash never leaves a partial file under a valid name."""
    target = _path(digest)
    try:
        if target.stat().st_size == len(data):
            return
    except FileNotFoundError:
        target.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=target.parent, prefix=".upload-")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(temporary, target)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
    if os.name == "nt":
        return  # Windows has no such thing for a folder, and refuses to open one
    directory = os.open(target.parent, os.O_RDONLY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def _touch(db: Session, digests: Iterable[str]) -> None:
    db.info.setdefault(_TOUCHED, set()).update(digests)


@event.listens_for(Session, "after_transaction_end")
def _settle(session: Session, transaction: SessionTransaction) -> None:
    """Bytes are removed only after the outcome is known: a rollback must not lose the bytes of a row that
    survives, nor keep the bytes of a row that was never saved."""
    if transaction.parent is None and (digests := session.info.pop(_TOUCHED, None)):
        try:
            _remove_unreferenced(digests)
        except (SQLAlchemyError, OSError):
            log.warning("Some unused files could not be removed", exc_info=True)


def _remove_unreferenced(digests: set[str]) -> None:
    with SessionLocal() as db:
        orphans: list[str] = []
        for chunk in batched(sorted(digests), 1000):
            used = set(db.scalars(select(File.sha256).where(File.sha256.in_(chunk)).distinct()))
            orphans += [d for d in chunk if d not in used]
        db.rollback()
        for digest in orphans:
            db.execute(text("set local lock_timeout = '5s'"))
            # Waits for transactions that are storing the same content right now, then looks again.
            db.execute(select(func.pg_advisory_xact_lock(_LOCK_SPACE, int(digest[:2], 16))))
            if db.scalar(select(File.id).where(File.sha256 == digest).limit(1)) is None:
                _path(digest).unlink(missing_ok=True)
            db.rollback()


# ---------------------------------------------------------------------------------------------------------
# Names and types


def clean_name(name: str) -> str:
    """A display name without paths, control and direction-changing characters. Letters are kept as they are."""
    name = unicodedata.normalize("NFC", name).replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
    name = "".join(
        " " if ch.isspace() else ch for ch in name if ch.isspace() or unicodedata.category(ch)[0] != "C"
    )
    name = " ".join(name.split()).strip(" .")
    if len(name) > NAME_LIMIT:
        suffix = PurePosixPath(name).suffix
        suffix = suffix if len(suffix) <= 20 else ""
        name = name[: NAME_LIMIT - len(suffix)].rstrip(" .") + suffix
    return name or "file"


def content_disposition(name: str, *, inline: bool = False) -> str:
    """Header value with the exact name for current browsers and an ASCII fallback for everything else."""
    name = clean_name(name)
    suffix = PurePosixPath(name).suffix
    plain = unicodedata.normalize("NFKD", name.removesuffix(suffix)).encode("ascii", "ignore").decode()
    plain = re.sub(r"[^\w.() -]+", "", plain).strip(" .-_()") or "file"
    suffix = suffix if re.fullmatch(r"\.[A-Za-z0-9]{1,10}", suffix) else ""
    kind = "inline" if inline else "attachment"
    return f"{kind}; filename=\"{plain}{suffix}\"; filename*=UTF-8''{quote(name, safe='')}"


_SIGNATURES: tuple[tuple[bytes, str], ...] = (
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"GIF87a", "image/gif"),
    (b"GIF89a", "image/gif"),
    (b"%PDF-", "application/pdf"),
    (b"II*\x00", "image/tiff"),
    (b"MM\x00*", "image/tiff"),
    (b"PK\x03\x04", "application/zip"),
    (b"PK\x05\x06", "application/zip"),
    (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", "application/x-ole-storage"),
    (b"{\\rtf", "application/rtf"),
    (b"\x1f\x8b", "application/gzip"),
    (b"7z\xbc\xaf\x27\x1c", "application/x-7z-compressed"),
    (b"Rar!\x1a\x07", "application/vnd.rar"),
    (b"ID3", "audio/mpeg"),
    (b"fLaC", "audio/flac"),
    (b"OggS", "audio/ogg"),
    (b"\x1aE\xdf\xa3", "video/webm"),
)
_RIFF = {b"WEBP": "image/webp", b"WAVE": "audio/wav", b"AVI ": "video/x-msvideo"}
_FTYP = {b"avif": "image/avif", b"heic": "image/heic", b"heix": "image/heic", b"mif1": "image/heif",
         b"M4A ": "audio/mp4", b"qt  ": "video/quicktime"}  # fmt: skip
_OFFICE = "application/vnd.openxmlformats-officedocument."
_CONTAINERS = {
    "application/zip": {
        ".docx": _OFFICE + "wordprocessingml.document",
        ".xlsx": _OFFICE + "spreadsheetml.sheet",
        ".pptx": _OFFICE + "presentationml.presentation",
        ".odt": "application/vnd.oasis.opendocument.text",
        ".ods": "application/vnd.oasis.opendocument.spreadsheet",
        ".odp": "application/vnd.oasis.opendocument.presentation",
        ".epub": "application/epub+zip",
    },
    "application/x-ole-storage": {
        ".doc": "application/msword",
        ".xls": "application/vnd.ms-excel",
        ".ppt": "application/vnd.ms-powerpoint",
    },
}
_TEXT_TYPES = {
    ".txt": "text/plain", ".text": "text/plain", ".log": "text/plain", ".md": "text/markdown",
    ".markdown": "text/markdown", ".csv": "text/csv", ".tsv": "text/tab-separated-values",
    ".ics": "text/calendar", ".vcf": "text/vcard", ".json": "application/json", ".ipynb": "application/json",
    ".yaml": "application/yaml", ".yml": "application/yaml", ".tex": "text/x-tex", ".bib": "text/x-bibtex",
    ".srt": "text/plain", ".vtt": "text/vtt",
}  # fmt: skip
_HTML_START = (b"<!doctype html", b"<html", b"<head", b"<body", b"<script", b"<iframe")


def detect_mime(name: str, data: bytes, claimed: str = "") -> str:
    """Type of a file from its content, then its extension. What the client claims is only a last resort."""
    ext = PurePosixPath(name).suffix.lower()
    head = data[:4096]
    for signature, mime in _SIGNATURES:
        if head.startswith(signature):
            return _CONTAINERS.get(mime, {}).get(ext, mime)
    if head.startswith(b"RIFF"):
        return _RIFF.get(head[8:12], "application/octet-stream")
    if head[4:8] == b"ftyp":
        return _FTYP.get(head[8:12], "video/mp4")
    if ext == ".pdf" and b"%PDF-" in head[:1024]:
        return "application/pdf"
    if text_encoding(data, assume_text=ext in _TEXT_TYPES):
        start = head.lstrip(b"\xef\xbb\xbf\xff\xfe \t\r\n").replace(b"\0", b"").lower()
        if ext == ".svg" or b"<svg" in start:
            return "image/svg+xml"
        if ext in (".html", ".htm", ".xhtml") or start.startswith(_HTML_START):
            return "text/html"
        if ext == ".xml" or start.startswith(b"<?xml"):
            return "application/xml"
        return _TEXT_TYPES.get(ext, "text/plain")
    # Types with a signature or readable text would have been recognised above, so claiming one is false.
    refuted = INLINE_TYPES | {"application/zip", "application/gzip"}
    for guess in (mimetypes.guess_type(f"x{ext}")[0], claimed.split(";")[0].strip().lower()):
        if (
            guess
            and guess not in refuted
            and re.fullmatch(r"(?:application|audio|video|font|model)/[\w.+-]{1,90}", guess)
            and not guess.endswith(("html", "xml", "javascript"))
        ):
            return guess
    return "application/octet-stream"


def text_encoding(data: bytes, *, assume_text: bool = False) -> str | None:
    """Encoding of a text file, or None for binary data. Older Russian documents are often in cp1251."""
    head = data[:65536]
    if head.startswith((b"\xff\xfe", b"\xfe\xff")):
        return "utf-16"
    if b"\0" in head:
        return None
    try:
        codecs.getincrementaldecoder("utf-8")().decode(head, final=len(head) == len(data))
        return "utf-8"
    except UnicodeDecodeError:
        return "windows-1251" if assume_text else None


# ---------------------------------------------------------------------------------------------------------
# Receiving uploads


def upload_limit() -> int:
    return settings().max_upload_mb * 1024 * 1024


def _signed_in(token: str | None) -> bool:
    """The framework checks this as well, but only after it has received the file."""
    if not token:
        return False
    with SessionLocal() as db:
        return resolve_session(db, token) is not None


class UploadRoute(APIRoute):
    """Route for multipart uploads: stops reading as soon as the body is larger than allowed.

    The framework buffers a multipart body before the endpoint runs, so checking there would be too late.
    """

    _all: ClassVar[list[UploadRoute]] = []

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._all.append(self)

    @classmethod
    def serves(cls, path: str) -> bool:
        return any(r.path_regex.match(path) for r in cls._all)

    def body_limit(self) -> int:
        return upload_limit()

    def get_route_handler(self) -> Callable[[Request], Awaitable[Response]]:
        handler = super().get_route_handler()

        async def limited(request: Request) -> Response:
            if not request.headers.get("content-type", "").startswith("multipart/form-data"):
                return await handler(request)
            if not await run_in_threadpool(_signed_in, request.cookies.get(COOKIE)):
                raise OrbitError("unauthenticated", status=401)
            limit = self.body_limit()
            allowed = limit + 64 * 1024  # room for part headers
            received = 0

            def too_large() -> OrbitError:
                return OrbitError("file_too_large", status=413, max_mb=limit // (1024 * 1024))

            declared = request.headers.get("content-length", "")
            if declared.isdigit() and int(declared) > allowed:
                raise too_large()

            async def receive():
                nonlocal received
                message = await request.receive()
                received += len(message.get("body", b""))
                if received > allowed:
                    raise too_large()
                return message

            try:
                return await handler(Request(request.scope, receive))
            except HTTPException as exc:
                # Errors raised while the body is parsed arrive wrapped.
                if isinstance(exc.__cause__, OrbitError):
                    raise exc.__cause__ from None
                if exc.status_code == 400:
                    raise OrbitError("bad_upload", status=400) from exc
                raise

        return limited
