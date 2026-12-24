from __future__ import annotations

import io
import uuid
import zipfile
from datetime import date

from orbit.modules.files.archive import Names, safe_filename
from orbit.modules.pages.blocks import markdown_to_blocks
from orbit.modules.work.models import Project, Task


def new(api, title, md="", **kw):
    return api.post_("/api/pages", {"title": title, "content": markdown_to_blocks(md), **kw})


def archive(response) -> dict[str, str]:
    assert response.headers["content-type"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(response.content)) as z:
        assert z.testzip() is None
        return {n: z.read(n).decode("utf-8", "replace") for n in z.namelist()}


def test_single_page_is_one_file(api):
    page = new(api, "Лекция 1: графы?", "## Обход\n\n- [ ] BFS\n- [x] DFS", icon="📝")
    r = api.get(f"/api/pages/{page['id']}/export")
    assert r.headers["content-type"].startswith("text/markdown")
    assert "filename*=UTF-8''%D0%9B" in r.headers["content-disposition"] and r.headers["content-disposition"].endswith(".md")
    assert r.text == "# 📝 Лекция 1: графы?\n\n## Обход\n\n- [ ] BFS\n- [x] DFS\n"


def test_tree_becomes_folders_with_working_links(api):
    png = api.post_("/api/files", files={"file": ("схема.png", b"\x89PNG\r\n\x1a\n1", "image/png")})
    outside = new(api, "Снаружи")
    root = new(api, "Курс")
    lecture = new(api, "Лекция", f"[вернуться](/p/{root['id']}) и [дальше](/p/{outside['id']})\n\n![схема]({png['url']})", parent_id=root["id"])
    new(api, "Лекция", parent_id=root["id"])
    deep = new(api, "Вопросы/ответы", f"[Лекция](/p/{lecture['id']})", parent_id=lecture["id"])
    content = markdown_to_blocks(f"[старое имя](/p/{lecture['id']})\n\nСм. [файл]({png['url']})")
    api.patch_(f"/api/pages/{root['id']}", {"content": content, "base_version": 1})

    files = archive(api.get(f"/api/pages/{root['id']}/export"))
    assert set(files) == {
        "Курс.md", "Курс/Лекция.md", "Курс/Лекция (2).md", "Курс/Лекция/Вопросы ответы.md", "files/схема.png",
    }  # fmt: skip
    assert files["Курс.md"] == (
        "# Курс\n\n[Лекция](Курс/Лекция.md)\n\nСм. [файл](files/схема.png)\n\n"
        "## Внутри\n\n- [Лекция](<Курс/Лекция%20(2).md>)\n"
    )
    assert "[вернуться](../Курс.md)" in files["Курс/Лекция.md"]
    assert "![схема](../files/схема.png)" in files["Курс/Лекция.md"]
    assert f"/p/{outside['id']})" in files["Курс/Лекция.md"] and "http" in files["Курс/Лекция.md"]
    assert "[Лекция](../Лекция.md)" in files["Курс/Лекция/Вопросы ответы.md"] and deep


def test_database_becomes_a_table_and_pages(api):
    schema = {"properties": [{"id": "s", "name": "Статус", "type": "select", "options": [{"id": "a", "name": "Читаю"}]}]}
    table = api.post_("/api/pages", {"kind": "database", "title": "Чтение", "schema": schema})
    url = f"/api/pages/{table['id']}"
    api.post_(f"{url}/rows", {"title": "Короткая", "properties": {"s": "a"}})
    r = api.get(f"{url}/export")
    assert r.headers["content-type"].startswith("text/csv") and "Короткая;Читаю" in r.text

    row = api.post_(f"{url}/rows", {"title": "С заметками", "properties": {"s": "a"}})
    api.patch_(f"/api/pages/{row['id']}", {"content": markdown_to_blocks("Главная мысль"), "base_version": 1})
    files = archive(api.get(f"{url}/export"))
    assert set(files) == {"Чтение.csv", "Чтение/С заметками.md"}
    assert files["Чтение/С заметками.md"] == "# С заметками\n\n- **Статус:** Читаю\n\nГлавная мысль\n"


def test_live_task_lists_become_plain_ones(api, db):
    user_id = uuid.UUID(api.get_("/api/me")["id"])
    project = Project(user_id=user_id, title="Проект")
    db.add(project)
    db.flush()
    db.add_all([
        Task(user_id=user_id, title="Сделать макет", project_id=project.id, due_date=date(2027, 2, 5)),
        Task(user_id=user_id, title="Готово", project_id=project.id, status="done"),
        Task(user_id=user_id, title="Чужая тема"),
    ])  # fmt: skip
    db.commit()
    page = new(api, "План", f'<!-- orbit:taskView {{"scope": "project", "scopeId": "{project.id}", "filter": "open"}} -->')
    text = api.get(f"/api/pages/{page['id']}/export").text
    assert text == "# План\n\n- [ ] Сделать макет (до 5 февраля)\n"


def test_file_names_are_portable():
    assert safe_filename(' a/b\\c: "d"? ', "x") == "a b c d"
    assert safe_filename("...", "x") == "x" and safe_filename("CON", "x") == "_CON" and safe_filename("nul.txt", "x") == "_nul.txt"
    assert len(safe_filename("я" * 300, "x")) == 80
    names = Names()
    assert [names.take("d/", n, ".md") for n in ("A", "a", "A")] == ["d/A.md", "d/a (2).md", "d/A (3).md"]
