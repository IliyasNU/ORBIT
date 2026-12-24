from __future__ import annotations

import io
import uuid
from urllib.parse import unquote

import pytest
from sqlalchemy import select

from orbit.core.config import settings
from orbit.modules.files import service
from orbit.modules.files.models import File
from orbit.modules.study.models import Course, Material

PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 32
PDF = b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n1 0 obj\n<<>>\nendobj\n"


def upload(api, name: str, data: bytes, mime: str = "application/octet-stream"):
    return api.post_("/api/files", files={"file": (name, io.BytesIO(data), mime)})


def stored(digest: str) -> bool:
    return (settings().files_dir / digest[:2] / digest).exists()


def test_upload_metadata_and_download(api):
    f = upload(api, "Лекция 1 — «Графы».pdf", PDF)
    assert f["name"] == "Лекция 1 — «Графы».pdf" and f["mime"] == "application/pdf"
    assert f["size"] == len(PDF) and f["previewable"] is True
    assert api.get_(f"/api/files/{f['id']}") == f

    r = api.get(f["url"])
    assert r.status_code == 200 and r.content == PDF
    disposition = r.headers["content-disposition"]
    assert disposition.startswith("attachment; ")
    assert unquote(disposition.split("filename*=UTF-8''")[1]) == f["name"]
    assert disposition.encode("ascii"), "header values must stay ASCII"
    assert "sandbox" in r.headers["content-security-policy"]
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["cache-control"].startswith("private")
    assert r.headers["content-length"] == str(len(PDF))


def test_browser_cache_revalidation_and_ranges(api):
    f = upload(api, "a.pdf", PDF)
    etag = api.get(f["url"]).headers["etag"]
    cached = api.get(f["url"], headers={"If-None-Match": f'"other", {etag}'})
    assert cached.status_code == 304 and cached.content == b""
    assert api.get(f["url"], headers={"If-None-Match": '"other"'}).status_code == 200
    part = api.get(f["url"], headers={"Range": "bytes=0-3"})
    assert part.status_code == 206 and part.content == b"%PDF"


@pytest.mark.parametrize(
    ("name", "data", "claimed", "mime", "inline"),
    [
        ("photo.png", PNG, "text/html", "image/png", True),
        ("photo.jpg", b"\xff\xd8\xff\xe0 jfif", "image/jpeg", "image/jpeg", True),
        ("anim.gif", b"GIF89a....", "", "image/gif", True),
        ("pic.webp", b"RIFF\x10\0\0\0WEBPVP8 ", "", "image/webp", True),
        ("notes.txt", "Привет".encode(), "text/html", "text/plain", True),
        ("notes.md", b"# Hi", "", "text/markdown", True),
        ("old.txt", "Старый документ".encode("cp1251"), "", "text/plain", True),
        ("fake.png", b"<html><script>alert(1)</script>", "image/png", "text/html", False),
        ("fake.png", b"\0\1\2\3", "image/png", "application/octet-stream", False),
        ("logo.svg", b'<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)"/>', "image/png", "image/svg+xml", False),
        ("page.txt", b"<!DOCTYPE html><script>alert(1)</script>", "text/plain", "text/html", False),
        ("page.html", b"plain words", "text/plain", "text/html", False),
        ("report.docx", b"PK\x03\x04rest", "application/zip",
         "application/vnd.openxmlformats-officedocument.wordprocessingml.document", False),
        ("evil", b"\0\1", "text/html", "application/octet-stream", False),
    ],
)  # fmt: skip
def test_type_comes_from_the_content(api, name, data, claimed, mime, inline):
    f = upload(api, name, data, claimed)
    assert (f["mime"], f["previewable"]) == (mime, inline)
    r = api.get(f["url"] + "?inline=1")
    assert r.content == data
    assert r.headers["content-disposition"].split(";")[0] == ("inline" if inline else "attachment")
    if inline and mime.startswith("text/"):
        assert r.headers["content-type"].startswith("text/plain; charset=")
        assert r.text == data.decode("cp1251" if name == "old.txt" else "utf-8")


@pytest.mark.parametrize(
    ("raw", "clean"),
    [
        ("../../etc/passwd", "passwd"),
        ("C:\\Users\\me\\отчёт.docx", "отчёт.docx"),
        ("a\r\nSet-Cookie: x=1.txt", "a Set-Cookie: x=1.txt"),
        ("evil\u202efdp.exe", "evilfdp.exe"),
        ("..", "file"),
        ("", "file"),
        ("и\u0306.txt", "й.txt"),
        ("я" * 400 + ".pdf", "я" * 296 + ".pdf"),
    ],
)
def test_names_are_sanitised(raw, clean):
    assert service.clean_name(raw) == clean


def test_same_content_is_stored_once(api, stranger):
    a, again = upload(api, "a.txt", b"shared bytes"), upload(api, "a.txt", b"shared bytes")
    assert a["id"] == again["id"]
    renamed, foreign = upload(api, "b.txt", b"shared bytes"), upload(stranger, "a.txt", b"shared bytes")
    assert len({a["id"], renamed["id"], foreign["id"]}) == 3
    usage = api.get_("/api/files/usage")
    assert (usage["files"], usage["bytes"]) == (2, len(b"shared bytes"))
    assert usage["max_upload_bytes"] == settings().max_upload_mb * 1024 * 1024

    digest = api.get(a["url"]).headers["etag"].strip('"')
    for client, file in ((api, a), (api, renamed)):
        client.delete_(f"/api/files/{file['id']}")
        assert stored(digest), "the bytes still belong to another row"
    assert stranger.get(foreign["url"]).content == b"shared bytes"
    stranger.delete_(f"/api/files/{foreign['id']}")
    assert not stored(digest)


def test_bytes_follow_the_transaction(db, api):
    user_id = uuid.UUID(api.get_("/api/me")["id"])
    file = service.store_file(db, user_id, "draft.txt", "", b"never committed")
    digest = file.sha256
    assert stored(digest)
    db.rollback()
    assert not stored(digest), "a rolled back upload leaves nothing on disk"

    file = service.store_file(db, user_id, "kept.txt", "", b"kept")
    db.commit()
    service.delete_file(db, file)
    db.rollback()
    assert service.read_file(db.scalar(select(File))) == b"kept", "a rolled back deletion keeps the bytes"


def test_size_limit(api, monkeypatch):
    monkeypatch.setattr(settings(), "max_upload_mb", 1)
    assert upload(api, "ok.bin", b"\0" * 1024 * 1024)["size"] == 1024 * 1024

    def parts():  # no Content-Length: the limit has to hold while the body is being read
        yield b'--x\r\nContent-Disposition: form-data; name="file"; filename="big.bin"\r\n\r\n'
        for _ in range(64):
            sent.append(1)
            yield b"\0" * 1024 * 1024
        yield b"\r\n--x--\r\n"

    sent: list[int] = []
    headers = {"Content-Type": "multipart/form-data; boundary=x"}
    for body in (parts(), b"".join(parts())):
        r = api.post("/api/files", content=body, headers=headers)
        assert r.status_code == 413 and r.json()["error"] == {"code": "file_too_large", "params": {"max_mb": 1}}
    slightly = api.post("/api/files", files={"file": ("big.bin", b"\0" * (1024 * 1024 + 1))})
    assert slightly.status_code == 413
    assert api.post("/api/files", files={"file": ("empty.txt", b"")}).json()["error"]["code"] == "file_empty"
    assert api.get_("/api/files")["total"] == 1


def test_listing_uses_and_deletion(api, db):
    user_id = uuid.UUID(api.get_("/api/me")["id"])
    small, large = upload(api, "Конспект.txt", b"x"), upload(api, "book.pdf", PDF)
    listed = api.get_("/api/files?sort=size")
    assert [f["name"] for f in listed["items"]] == ["book.pdf", "Конспект.txt"] and listed["total"] == 2
    assert [f["id"] for f in api.get_("/api/files?q=конспект")["items"]] == [small["id"]]

    course = Course(user_id=user_id, title="Algorithms")
    db.add(course)
    db.flush()
    db.add(Material(user_id=user_id, course_id=course.id, file_id=uuid.UUID(large["id"]), title="Book"))
    db.commit()
    assert {f["name"]: f["uses"] for f in api.get_("/api/files")["items"]} == {"book.pdf": 1, "Конспект.txt": 0}
    r = api.delete(f"/api/files/{large['id']}")
    assert r.status_code == 409 and r.json()["error"] == {"code": "file_in_use", "params": {"uses": 1}}
    api.delete_(f"/api/files/{large['id']}?force=true")
    api.delete_(f"/api/files/{small['id']}")
    assert api.get_("/api/files") == {"total": 0, "items": []}


def test_rename(api):
    f = upload(api, "scan.pdf", PDF)
    assert api.patch_(f"/api/files/{f['id']}", {"name": "a/Билеты.pdf"})["name"] == "Билеты.pdf"


def test_files_are_private(api, stranger):
    f = upload(api, "secret.txt", b"secret")
    url = f"/api/files/{f['id']}"
    for method, path, body in (("GET", url, None), ("GET", f["url"], None), ("PATCH", url, {"name": "x"}), ("DELETE", url, None)):
        assert stranger.request(method, path, json=body).status_code == 404
    assert stranger.get(f["url"], headers={"If-None-Match": "*"}).status_code == 404
    assert stranger.get_("/api/files")["total"] == 0
    api.post_("/api/auth/logout")
    assert api.get(f["url"]).status_code == 401


def test_account_deletion_removes_the_bytes(api):
    f = upload(api, "secret.txt", b"only mine")
    digest = api.get(f["url"]).headers["etag"].strip('"')
    api.post_("/api/me/delete", {"password": "correct horse battery"})
    assert not stored(digest)


def test_missing_bytes_are_reported(api):
    f = upload(api, "lost.txt", b"lost bytes")
    digest = api.get(f["url"]).headers["etag"].strip('"')
    (settings().files_dir / digest[:2] / digest).unlink()
    r = api.get(f["url"])
    assert r.status_code == 404 and r.json()["error"]["code"] == "file_missing"
    upload(api, "lost.txt", b"lost bytes")
    assert api.get(f["url"]).content == b"lost bytes", "uploading the file again repairs it"
