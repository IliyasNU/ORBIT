from __future__ import annotations

import uuid

import pytest

from orbit.modules.pages.blocks import blocks_to_markdown, make_block, markdown_to_blocks
from orbit.modules.pages.models import Page


def new(api, title="Страница", **kw):
    return api.post_("/api/pages", {"title": title, **kw})


def write(api, page, md, base=None):
    return api.patch_(f"/api/pages/{page['id']}", {"content": markdown_to_blocks(md), "base_version": base or page["version"]})


def md_of(api, page):
    return blocks_to_markdown(api.get_(f"/api/pages/{page['id']}")["content"])


def titles(api):
    return [n["title"] for n in api.get_("/api/pages/tree")]


def test_create_get_and_tree(api):
    root = new(api, "Учёба", icon="📚")
    a = new(api, "Алгоритмы", parent_id=root["id"])
    new(api, "Графы", parent_id=a["id"], content=markdown_to_blocks("# Поиск в ширину"))
    new(api, "Личное")
    assert root["kind"] == "page" and root["version"] == 1 and root["schema"] is None and root["breadcrumbs"] == []

    tree = api.get_("/api/pages/tree")
    assert [(n["title"], n["has_children"]) for n in tree] == [
        ("Учёба", True), ("Алгоритмы", True), ("Графы", False), ("Личное", False)]  # fmt: skip
    assert not {"content", "text"} & set(tree[0])
    page = api.get_(f"/api/pages/{tree[2]['id']}")
    assert [b["title"] for b in page["breadcrumbs"]] == ["Учёба", "Алгоритмы"]
    assert page["content"][0]["type"] == "heading"


def test_patch_properties_of_a_page(api):
    page = new(api)
    url = f"/api/pages/{page['id']}"
    out = api.patch_(url, {"title": "  Новое \n имя ", "icon": "🧠", "favorite": True, "position": 7.5})
    assert (out["title"], out["icon"], out["favorite"], out["position"]) == ("Новое имя", "🧠", True, 7.5)
    assert out["version"] == 1, "only content and structure are versioned"
    assert "content" not in out
    assert api.patch(url, json={"position": "NaN"}).status_code == 422
    assert api.patch_(url, {"title": None})["title"] == "Новое имя"


def test_content_is_never_silently_overwritten(api):
    page = new(api)
    url = f"/api/pages/{page['id']}"
    first = write(api, page, "Первая вкладка")
    assert first["version"] == 2
    stale = api.patch(url, json={"content": markdown_to_blocks("Вторая вкладка"), "base_version": 1, "title": "Чужое"})
    assert stale.status_code == 409
    error = stale.json()["error"]
    assert error["code"] == "page_conflict" and error["params"]["version"] == 2 and error["params"]["updated_at"]
    now = api.get_(url)
    assert blocks_to_markdown(now["content"]) == "Первая вкладка\n" and now["title"] == "Страница"
    missing = api.patch(url, json={"content": []})
    assert missing.status_code == 422 and missing.json()["error"]["code"] == "base_version_required"
    same = api.patch_(url, {"content": now["content"], "base_version": 2})
    assert same["version"] == 2, "saving the same document again changes nothing"
    assert write(api, page, "Вторая вкладка", base=2)["version"] == 3


def test_content_is_checked(api):
    page = new(api)
    url = f"/api/pages/{page['id']}"
    for bad in (["текст"], [{"props": {}}], [{"type": 5}]):
        assert api.patch(url, json={"content": bad, "base_version": 1}).status_code == 422
    deep: dict = {"type": "paragraph"}
    for _ in range(300):
        deep = {"type": "paragraph", "children": [deep]}
    r = api.patch(url, json={"content": [deep], "base_version": 1})
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_content"
    huge = [make_block("paragraph", "я" * 3_000_000)]
    assert api.patch(url, json={"content": huge, "base_version": 1}).json()["error"]["code"] == "page_too_large"
    odd = [{"type": "paragraph", "content": [{"type": "text", "text": "до\u0000после \ud83d", "styles": {}}]}]
    out = api.request("PATCH", url, content=__import__("json").dumps({"content": odd, "base_version": 1}),
                      headers={"Content-Type": "application/json"})  # fmt: skip
    assert out.status_code == 200, out.text
    assert api.get_(url)["content"][0]["content"][0]["text"] == "допосле "
    future = [{"type": "hologram", "props": {"x": 1}, "content": [], "children": []}]
    api.patch_(url, {"content": future, "base_version": 2})
    assert api.get_(url)["content"] == future, "blocks of a newer editor are stored as they are"


def test_text_and_links_follow_the_content(api, db):
    target, page = new(api, "Цель"), new(api)
    write(api, page, f"Смотри [сюда](/p/{target['id']}) и\n\n[Цель](/p/{target['id']})")
    row = db.get(Page, uuid.UUID(page["id"]))
    assert row.text == "Смотри сюда и\nЦель" and row.links == [uuid.UUID(target["id"])]
    write(api, page, "Пусто", base=2)
    db.expire_all()
    assert (row.text, row.links) == ("Пусто", [])


def test_move_and_cycles(api):
    a, b, c = new(api, "A"), new(api, "B"), new(api, "C")
    child = new(api, "A1", parent_id=a["id"])
    api.post_(f"/api/pages/{c['id']}/move", {"before": a["id"]})
    assert titles(api) == ["C", "A", "A1", "B"]
    api.post_(f"/api/pages/{c['id']}/move", {"after": a["id"]})
    assert titles(api) == ["A", "A1", "C", "B"]
    api.post_(f"/api/pages/{b['id']}/move", {"parent_id": child["id"]})
    assert [x["title"] for x in api.get_(f"/api/pages/{b['id']}")["breadcrumbs"]] == ["A", "A1"]
    for method, url, body in (
        ("POST", f"/api/pages/{a['id']}/move", {"parent_id": b["id"]}),
        ("PATCH", f"/api/pages/{a['id']}", {"parent_id": a["id"]}),
    ):
        r = api.request(method, url, json=body)
        assert r.status_code == 409 and r.json()["error"]["code"] == "page_cycle"
    wrong = {"parent_id": child["id"], "before": c["id"]}
    assert api.post(f"/api/pages/{b['id']}/move", json=wrong).status_code == 404, "not a sibling there"
    api.patch_(f"/api/pages/{b['id']}", {"parent_id": None})
    assert titles(api) == ["A", "A1", "C", "B"]
    api.post_(f"/api/pages/{b['id']}/move", {"before": child["id"]})
    assert titles(api) == ["A", "B", "A1", "C"], "the parent follows from the sibling"


def test_places_do_not_run_out(api):
    pages = [new(api, str(i)) for i in range(3)]
    for i in range(80):  # always between the first two
        api.post_(f"/api/pages/{pages[1 + i % 2]['id']}/move", {"after": pages[0]["id"]})
    assert titles(api) == ["0", "2", "1"]


def test_duplicate_is_deep_and_independent(api):
    root = new(api, "Курс", icon="📘")
    child = new(api, "Лекция", parent_id=root["id"], content=markdown_to_blocks("текст"))
    new(api, "После")
    write(api, root, f"[Лекция](/p/{child['id']})")
    copy = api.post_(f"/api/pages/{root['id']}/duplicate")
    assert copy["title"] == "Курс (копия)" and copy["icon"] == "📘" and copy["version"] == 1
    tree = api.get_("/api/pages/tree")
    assert [n["title"] for n in tree] == ["Курс", "Лекция", "Курс (копия)", "Лекция", "После"]
    inner = tree[3]["id"]
    assert copy["content"][0]["props"]["pageId"] == inner != child["id"], "links lead to the copies"
    original = api.get_(f"/api/pages/{root['id']}")["content"]
    assert original[0]["id"] != copy["content"][0]["id"]
    assert api.post_(f"/api/pages/{root['id']}/duplicate")["title"] == "Курс (копия 2)"
    assert api.post_(f"/api/pages/{copy['id']}/duplicate")["title"] == "Курс (копия 3)"


def test_trash_restores_exactly_what_was_deleted(api):
    root = new(api, "Корень")
    kept = new(api, "Ветка", parent_id=root["id"])
    leaf = new(api, "Лист", parent_id=kept["id"])
    early = new(api, "Удалён раньше", parent_id=kept["id"])
    assert api.delete_(f"/api/pages/{early['id']}") == {"ids": [early["id"]]}
    api.at("2027-01-19T10:00:00+05:00")
    gone = api.delete_(f"/api/pages/{root['id']}")["ids"]
    assert set(gone) == {root["id"], kept["id"], leaf["id"]}
    assert titles(api) == [] and api.get(f"/api/pages/{leaf['id']}").status_code == 404
    assert api.get_(f"/api/pages/{leaf['id']}?deleted=true")["deleted_at"]

    trash = api.get_("/api/pages/trash")
    assert [(t["title"], t["pages"]) for t in trash] == [("Корень", 3), ("Удалён раньше", 1)]
    assert trash[1]["parent"]["title"] == "Ветка"
    assert set(api.post_(f"/api/pages/{root['id']}/restore")["ids"]) == set(gone)
    assert titles(api) == ["Корень", "Ветка", "Лист"]
    assert api.post(f"/api/pages/{root['id']}/restore").json()["error"]["code"] == "not_in_trash"
    api.post_(f"/api/pages/{early['id']}/restore")
    assert titles(api) == ["Корень", "Ветка", "Лист", "Удалён раньше"]


def test_restore_finds_a_place_when_the_parent_is_gone(api):
    root = new(api, "Корень")
    middle = new(api, "Середина", parent_id=root["id"])
    leaf = new(api, "Лист", parent_id=middle["id"])
    api.delete_(f"/api/pages/{leaf['id']}")
    api.at("2027-01-19T10:00:00+05:00").delete_(f"/api/pages/{middle['id']}")
    api.post_(f"/api/pages/{leaf['id']}/restore")
    assert api.get_(f"/api/pages/{leaf['id']}")["parent_id"] == root["id"]


def test_permanent_deletion(api):
    root = new(api, "Корень")
    child = new(api, "Внутри", parent_id=root["id"])
    early = new(api, "Отдельно", parent_id=root["id"])
    refused = api.delete(f"/api/pages/{root['id']}?permanent=true")
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "not_in_trash"
    api.delete_(f"/api/pages/{early['id']}")
    api.at("2027-01-19T10:00:00+05:00").delete_(f"/api/pages/{root['id']}")
    assert set(api.delete_(f"/api/pages/{root['id']}?permanent=true")["ids"]) == {root["id"], child["id"]}
    assert [t["title"] for t in api.get_("/api/pages/trash")] == ["Отдельно"], "it was deleted on its own"
    api.post_(f"/api/pages/{early['id']}/restore")
    api.delete_(f"/api/pages/{early['id']}")
    assert api.delete_("/api/pages/trash") == {"ids": [early["id"]]}
    assert api.get_("/api/pages/trash") == []


def test_history_keeps_sessions_and_large_deletions(api):
    page = new(api)
    url = f"/api/pages/{page['id']}"
    long = "\n\n".join(f"Абзац {i}: " + "важный текст " * 6 for i in range(8))
    v = write(api, page, long)["version"]
    assert api.get_(f"{url}/versions") == [], "nothing was there before the first text"
    for minute in (1, 2, 3):
        api.at(f"2027-01-18T08:0{minute}:00+05:00")
        v = write(api, page, f"{long}\n\nправка {minute}", base=v)["version"]
    assert len(api.get_(f"{url}/versions")) == 1, "one snapshot per ten minutes"
    api.at("2027-01-18T08:04:00+05:00")
    v = write(api, page, "всё стёрто", base=v)["version"]
    versions = api.get_(f"{url}/versions")
    assert len(versions) == 2 and versions[0]["preview"].startswith("Абзац 0") and versions[0]["words"] > 50
    api.at("2027-01-18T08:20:00+05:00")
    v = write(api, page, "новый текст", base=v)["version"]
    assert [x["preview"][:10] for x in api.get_(f"{url}/versions")] == ["всё стёрто", "Абзац 0: в", "Абзац 0: в"]

    preview = api.get_(f"{url}/versions/{versions[0]['id']}")
    assert blocks_to_markdown(preview["content"]).endswith("правка 3\n")
    restored = api.post_(f"{url}/versions/{versions[0]['id']}/restore")
    assert blocks_to_markdown(restored["content"]).endswith("правка 3\n") and restored["version"] == v + 1
    assert api.get_(f"{url}/versions")[0]["preview"] == "новый текст", "the replaced state is kept too"


def test_text_pasted_over_other_text_is_a_deletion_too(api):
    page = new(api)
    v = write(api, page, "Исходный текст. " * 40)["version"]
    v = write(api, page, "Исходный текст. " * 40 + "!", base=v)["version"]
    write(api, page, "Совсем другое. " * 45, base=v)
    assert api.get_(f"/api/pages/{page['id']}/versions")[0]["preview"].startswith("Исходный")


def test_history_is_limited(api):
    page = new(api)
    v = 1
    for i in range(56):
        api.at(f"2027-01-{18 + i // 24:02}T{i % 24:02}:00:00+05:00")
        v = write(api, page, f"Запись {i}", base=v)["version"]
    versions = api.get_(f"/api/pages/{page['id']}/versions")
    assert len(versions) == 50 and versions[0]["preview"] == "Запись 54" and versions[-1]["preview"] == "Запись 5"


def test_backlinks(api):
    target = new(api, "Цель")
    a = new(api, "Со ссылкой в тексте", content=markdown_to_blocks(f"- пункт\n  - см. [цель](/p/{target['id']}) подробнее"))
    b = new(api, "С блоком", content=markdown_to_blocks(f"[Цель](/p/{target['id']})"))
    new(api, "Без ссылок", content=markdown_to_blocks(f"просто {target['id']}"))
    links = api.get_(f"/api/pages/{target['id']}/backlinks")
    assert {x["id"]: x["context"] for x in links} == {a["id"]: "см. цель подробнее", b["id"]: ""}
    api.delete_(f"/api/pages/{a['id']}")
    assert [x["id"] for x in api.get_(f"/api/pages/{target['id']}/backlinks")] == [b["id"]]


def test_built_in_templates(api):
    gallery = api.get_("/api/pages/templates")
    assert {t["ref"] for t in gallery} == {
        "lecture_notes", "weekly_review", "exam_prep", "lab_report", "project_brief", "reading_log", "meeting_notes",
        "applications", "decision_log",
    }  # fmt: skip
    assert all(t["title"] and t["description"] and t["preview"] and t["icon"] for t in gallery)
    week = new(api, None, template="weekly_review")
    assert week["title"] == "Неделя 18–24 января" and week["icon"]
    lecture = new(api, None, template="lecture_notes")
    assert "18 января 2027" in md_of(api, lecture)
    assert new(api, "Моё название", template="lab_report")["title"] == "Моё название"
    board = new(api, None, template="applications")
    assert board["kind"] == "database" and board["views"][0]["type"] == "board"
    assert board["views"][0]["group"] == "stage" and board["schema"]["properties"][0]["options"]

    api.patch_("/api/me/preferences", {"locale": "en"})
    assert next(t for t in api.get_("/api/pages/templates") if t["ref"] == "exam_prep")["title"] == "Exam preparation"
    assert new(api, None, template="weekly_review")["title"] == "Week of January 18–24"
    assert api.post("/api/pages", json={"template": "нет такого"}).status_code == 404


def test_template_task_lists_follow_the_course(api, db):
    from orbit.modules.study.models import Course

    course = Course(user_id=uuid.UUID(api.get_("/api/me")["id"]), title="Алгоритмы")
    db.add(course)
    db.commit()
    page = new(api, None, template="exam_prep", course_id=str(course.id))
    views = [b for b in page["content"] if b["type"] == "taskView"]
    assert page["course_id"] == str(course.id) and [v["props"]["scopeId"] for v in views] == [str(course.id)]
    free = new(api, None, template="exam_prep")
    assert not [b for b in free["content"] if b["type"] == "taskView"]


def test_own_templates(api):
    source = new(api, "Шаблон задачи", icon="🧩")
    new(api, "Приложение", parent_id=source["id"])
    write(api, source, "# План")
    api.patch_(f"/api/pages/{source['id']}", {"is_template": True})
    own = api.get_("/api/pages/templates")[0]
    assert (own["ref"], own["source"], own["title"], own["preview"]) == (source["id"], "own", "Шаблон задачи", "План")
    page = new(api, "Задача 1", template=own["ref"])
    assert page["title"] == "Задача 1" and page["icon"] == "🧩" and page["is_template"] is False
    assert [n["title"] for n in api.get_("/api/pages/tree")][-2:] == ["Задача 1", "Приложение"]


def test_course_and_project_links_are_checked(api, stranger, db):
    from orbit.modules.work.models import Project

    project = Project(user_id=uuid.UUID(stranger.get_("/api/me")["id"]), title="Чужой")
    db.add(project)
    db.commit()
    assert api.post("/api/pages", json={"title": "x", "project_id": str(project.id)}).status_code == 404
    page = new(api)
    assert api.patch(f"/api/pages/{page['id']}", json={"project_id": str(project.id)}).status_code == 404


@pytest.mark.parametrize("owner_deletes", [False, True])
def test_pages_are_private(api, stranger, owner_deletes):
    page = new(api, "Секрет", content=markdown_to_blocks("тайна"))
    write(api, page, "тайна " * 80)
    write(api, page, "другое", base=2)
    version = api.get_(f"/api/pages/{page['id']}/versions")[0]["id"]
    if owner_deletes:
        api.delete_(f"/api/pages/{page['id']}")
    mine = new(stranger, "Моё")
    url = f"/api/pages/{page['id']}"
    attempts = [
        ("GET", url, None), ("GET", f"{url}?deleted=true", None), ("PATCH", url, {"title": "x"}),
        ("PATCH", url, {"content": [], "base_version": 2}), ("POST", f"{url}/move", {}),
        ("POST", f"{url}/duplicate", None), ("DELETE", url, None), ("DELETE", f"{url}?permanent=true", None),
        ("POST", f"{url}/restore", None), ("GET", f"{url}/backlinks", None), ("GET", f"{url}/export", None),
        ("GET", f"{url}/versions", None), ("GET", f"{url}/versions/{version}", None),
        ("POST", f"{url}/versions/{version}/restore", None), ("GET", f"{url}/rows", None),
        ("POST", f"{url}/rows", {"title": "x"}), ("GET", f"{url}/rows.csv", None),
        ("GET", f"/api/pages/{mine['id']}/versions/{version}", None),
        ("POST", "/api/pages", {"parent_id": page["id"]}), ("POST", "/api/pages", {"template": page["id"]}),
        ("PATCH", f"/api/pages/{mine['id']}", {"parent_id": page["id"]}),
        ("POST", f"/api/pages/{mine['id']}/move", {"parent_id": page["id"]}),
        ("POST", f"/api/pages/{mine['id']}/move", {"after": page["id"]}),
    ]  # fmt: skip
    for method, path, body in attempts:
        assert stranger.request(method, path, json=body).status_code == 404, (method, path)
    assert titles(stranger) == ["Моё"] and stranger.get_("/api/pages/trash") == []
