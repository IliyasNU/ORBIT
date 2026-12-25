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


def test_a_course_answers_to_its_short_name(api):
    c = api.post_("/api/courses", {"title": "Механика сплошных сред и основы реологии", "code": "MECH 401"})
    assert c["short_hint"] == "Механика сплошных сред"
    api.patch_(f"/api/courses/{c['id']}", {"short_name": "Матмех"})
    said = api.post_("/api/capture/parse", {"text": "экзамен по матмеху 20 мая"})
    assert (said["course_id"], said["title"]) == (c["id"], "экзамен по матмеху")
    assert [h["id"] for h in api.get_("/api/search", params={"q": "матмех"})] == [c["id"]]
    long = api.post_("/api/courses", {"title": "Теория вероятностей и математическая статистика"})
    assert long["short_hint"] == "Теорвер"
    assert api.post_("/api/capture/parse", {"text": "дз по теорверу завтра"})["course_id"] == long["id"]


def test_work_whose_date_has_passed_is_not_the_next_thing(api):
    c = api.post_("/api/courses", {"title": "Физика"})
    api.post_("/api/tasks", {"title": "Лаба 1", "kind": "lab", "course_id": c["id"], "due_date": "2027-01-15"})
    api.post_("/api/tasks", {"title": "Тест", "kind": "quiz", "course_id": c["id"], "due_date": "2027-01-18", "due_time": "09:00", "duration_min": 30})
    api.post_("/api/tasks", {"title": "Лаба 2", "kind": "lab", "course_id": c["id"], "due_date": "2027-01-22"})
    facts = lambda: [(x["next_due_title"], x["passed"]) for x in api.get_("/api/courses")]  # noqa: E731
    assert facts() == [("Тест", 1)]
    api.at("2027-01-18T09:15:00+05:00")
    assert facts() == [("Тест", 1)], "it is still going on"
    api.at("2027-01-18T18:00:00+05:00")
    assert facts() == [("Лаба 2", 2)]


def test_a_course_shows_the_classes_that_are_still_to_come(api):
    c = api.post_("/api/courses", {"title": "Физика"})
    lecture = {"title": "Физика", "kind": "class", "course_id": c["id"], "rrule": "FREQ=WEEKLY;BYDAY=MO,WE;UNTIL=20270228T185959Z",
               "start_at": "2027-01-18T10:00:00+05:00", "end_at": "2027-01-18T11:15:00+05:00"}  # fmt: skip
    e = api.post_("/api/events", lecture)
    api.at("2027-02-03T09:00:00+05:00")
    [k] = api.get_(f"/api/courses/{c['id']}")["classes"]
    assert (k["weekdays"], k["next_at"][:16], k["begins"]) == ([1, 3], "2027-02-03T05:00", None)
    # In the middle of the term the lectures move to the afternoon: until then both times are there, afterwards only the new one.
    api.patch_(f"/api/events/{e['id']}?scope=following&occurrence=2027-02-15T05:00:00Z", {"start_at": "2027-02-15T15:00:00+05:00"})
    rows = api.get_(f"/api/courses/{c['id']}")["classes"]
    assert [(k["start"], k["begins"], k["next_at"][:10]) for k in rows] == [("10:00", None, "2027-02-03"), ("15:00", "2027-02-15", "2027-02-15")]
    api.at("2027-02-16T09:00:00+05:00")
    assert [k["start"] for k in api.get_(f"/api/courses/{c['id']}")["classes"]] == ["15:00"]
    api.at("2027-03-02T09:00:00+05:00")
    assert api.get_(f"/api/courses/{c['id']}")["classes"], "a course that is over still says when it was"
