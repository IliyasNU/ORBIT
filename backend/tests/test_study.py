from __future__ import annotations


def test_course_grades_and_needed_average(api):
    c = api.post_("/api/courses", {"title": "Математический анализ", "code": "MATH 162", "target_percent": 85})
    c = api.put_(f"/api/courses/{c['id']}/components", [
        {"name": "Домашние работы", "weight": 20, "drop_lowest": 1},
        {"name": "Коллоквиум", "weight": 30},
        {"name": "Экзамен", "weight": 50},
    ])  # fmt: skip
    hw, mid, _ = c["components"]
    for i, score in enumerate([90, 50, 100, None]):
        api.post_("/api/tasks", {"title": f"ДЗ {i + 1}", "kind": "assignment", "course_id": c["id"], "component_id": hw["id"], "score": score, "max_score": 100})
    api.post_("/api/tasks", {"title": "Коллоквиум", "kind": "exam", "course_id": c["id"], "component_id": mid["id"], "score": 24, "max_score": 30})
    out = api.get_(f"/api/courses/{c['id']}")["course"]
    hw = out["components"][0]
    assert hw["percent"] == 95 and (hw["graded"], hw["total"]) == (3, 4)
    g = out["grade"]
    # Two of three counted homeworks (12.67 of 20) and the midterm (24 of 30).
    assert g["secured"] == 36.7 and g["current"] == 84.6
    assert g["needed"] == 85.3 and g["ceiling"] == 93.3


def test_saving_the_scheme_keeps_graded_work_attached(api):
    c = api.post_("/api/courses", {"title": "Физика"})
    c = api.put_(f"/api/courses/{c['id']}/components", [{"name": "Лабы", "weight": 40}])
    comp = c["components"][0]
    t = api.post_("/api/tasks", {"title": "Лаба 1", "course_id": c["id"], "component_id": comp["id"]})
    api.put_(f"/api/courses/{c['id']}/components", [{"name": "Экзамен", "weight": 60}, {**comp, "weight": 35}])
    assert api.get_(f"/api/tasks/{t['id']}")["component_id"] == comp["id"]
    api.put_(f"/api/courses/{c['id']}/components", [{"name": "Экзамен", "weight": 100}])
    assert api.get_(f"/api/tasks/{t['id']}")["component_id"] is None


def test_course_trash_takes_classes_and_tasks_along(api):
    c = api.post_("/api/courses", {"title": "История"})
    api.post_("/api/tasks", {"title": "Эссе", "course_id": c["id"]})
    api.post_("/api/events", {"title": "Лекция", "kind": "class", "course_id": c["id"], "start_at": "2027-01-18T10:00:00+05:00", "end_at": "2027-01-18T11:00:00+05:00", "rrule": "FREQ=WEEKLY;BYDAY=MO"})
    q = {"params": {"start": "2027-01-18T00:00:00+05:00", "end": "2027-01-25T00:00:00+05:00"}}
    api.delete_(f"/api/courses/{c['id']}")
    assert api.get_("/api/tasks") == [] and api.get_("/api/events", **q) == []
    api.post_(f"/api/courses/{c['id']}/restore")
    assert len(api.get_("/api/tasks")) == 1 and len(api.get_("/api/events", **q)) == 1


def test_new_courses_join_the_current_term_with_distinct_colours(api):
    term = api.post_("/api/terms", {"name": "Весна 2027", "start_date": "2027-01-18", "end_date": "2027-05-14"})
    courses = [api.post_("/api/courses", {"title": f"C{i}"}) for i in range(5)]
    assert {c["term_id"] for c in courses} == {term["id"]}
    assert len({c["color"] for c in courses}) == 5


def test_materials(api, stranger):
    c = api.post_("/api/courses", {"title": "Физика"})
    m = api.post_("/api/materials", {"title": "Савельев", "kind": "book", "required": True, "course_id": c["id"], "url": "example.com/book"})
    assert m["url"] == "https://example.com/book"
    assert api.patch_(f"/api/materials/{m['id']}", {"done": True})["done"] is True
    assert stranger.patch(f"/api/materials/{m['id']}", json={"done": True}).status_code == 404
    assert api.post("/api/materials", json={"title": "x", "url": "javascript:alert(1)", "course_id": c["id"]}).json()["url"].startswith("https://")
