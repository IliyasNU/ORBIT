"""Building downloads: archives that are sent while they are written, and names that work on any system."""

from __future__ import annotations

import io
import re
import unicodedata
import zipfile
from collections.abc import Iterable, Iterator
from datetime import datetime

from fastapi.responses import StreamingResponse

from .service import content_disposition

CHUNK = 256 * 1024
_RESERVED = re.compile(r"^(?:con|prn|aux|nul|com\d|lpt\d)(?:\.|$)", re.I)


def safe_filename(name: str, fallback: str, limit: int = 80) -> str:
    """A title as a file or folder name on any operating system. Letters of all alphabets are kept."""
    name = unicodedata.normalize("NFC", name)
    name = "".join(ch if unicodedata.category(ch)[0] != "C" else " " for ch in name)
    name = " ".join(re.sub(r'[<>:"/\\|?*]', " ", name).split())[:limit].strip(" .")
    return f"_{name}" if _RESERVED.match(name) else name or fallback


class Names:
    """Hands out names that are unique in their folder, also where letter case does not matter."""

    def __init__(self) -> None:
        self._used: set[str] = set()

    def take(self, folder: str, name: str, suffix: str = "") -> str:
        candidate, number = f"{folder}{name}{suffix}", 1
        while candidate.casefold() in self._used:
            number += 1
            candidate = f"{folder}{name} ({number}){suffix}"
        self._used.add(candidate.casefold())
        return candidate


class _Sink(io.RawIOBase):
    """Collects what the archive writer produces until it is sent on."""

    def __init__(self) -> None:
        self._parts: list[bytes] = []
        self.size = 0

    def writable(self) -> bool:
        return True

    def write(self, data) -> int:  # type: ignore[override]
        self._parts.append(bytes(data))
        self.size += len(self._parts[-1])
        return len(self._parts[-1])

    def drain(self) -> bytes:
        data = b"".join(self._parts)
        self._parts.clear()
        self.size = 0
        return data


def stream_zip(entries: Iterable[tuple[str, Iterable[bytes]]], now: datetime) -> Iterator[bytes]:
    """Zip `(path, chunks)` entries on the fly; no entry is ever held in memory as a whole."""
    sink = _Sink()
    with zipfile.ZipFile(sink, "w", zipfile.ZIP_DEFLATED) as archive:
        for path, chunks in entries:
            info = zipfile.ZipInfo(path, now.timetuple()[:6])
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            with archive.open(info, "w") as target:
                for chunk in chunks:
                    target.write(chunk)
                    if sink.size >= CHUNK:
                        yield sink.drain()
    yield sink.drain()


def download(chunks: Iterable[bytes], name: str, media_type: str) -> StreamingResponse:
    return StreamingResponse(
        chunks, media_type=media_type, headers={"Content-Disposition": content_disposition(name)}
    )
