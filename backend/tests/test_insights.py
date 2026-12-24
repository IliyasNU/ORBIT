from __future__ import annotations


def finish(api, course, minutes, estimate, when):
    t = api.post_("/api/tasks", {"title": "ДЗ", "kind": "assignment", "course_id": course, "estimate_min": estimate})
    api.at(when)
    api.post_("/api/time", {"task_id": t["id"], "minutes": minutes})
    api.post_(f"/api/tasks/{t['id']}/complete")


def test_empty_workspace_has_no_made_up_insights(api):
    out = api.get_("/api/insights")
    assert out["recommendations"] == [] and out["slices"] == [] and out["total_focus"] == 0
    assert len(out["days"]) == 28 and len(out["weeks"]) == 4


def test_estimates_are_corrected_from_evidence(api):
    c = api.post_("/api/courses", {"title": "Матан"})["id"]
    for i in range(5):
        finish(api, c, 150, 100, f"2027-01-{18 + i}T21:00:00+05:00")
    open_task = api.post_("/api/tasks", {"title": "ДЗ 6", "kind": "assignment", "course_id": c, "estimate_min": 100})
    out = api.get_("/api/insights")
    assert out["slices"][0]["title"] == "Матан" and out["slices"][0]["minutes"] == 750
    assert out["total_finished"] == 5
    assert {(a["scope"], a["ratio"]) for a in out["accuracy"]} == {("kind", 1.5), ("course", 1.5)}
    codes = {r["code"]: r for r in out["recommendations"]}
    assert "estimates_off" in codes and codes["peak_differs"]["params"]["peak"] == "evening"
    assert api.post_("/api/insights/apply", codes["estimates_off"]["action"]) == {"changed": 1}
    assert api.get_(f"/api/tasks/{open_task['id']}")["estimate_min"] == 150
    api.post_("/api/insights/mute", {"key": codes["peak_differs"]["key"]})
    assert "peak_differs" not in {r["code"] for r in api.get_("/api/insights")["recommendations"]}


def test_crunch_week_is_announced_early(api):
    api.post_("/api/terms", {"name": "Весна", "start_date": "2027-01-18", "end_date": "2027-05-14"})
    c = api.post_("/api/courses", {"title": "Физика"})["id"]
    for i in range(4):
        api.post_("/api/tasks", {"title": f"Экзамен {i}", "kind": "exam", "course_id": c, "due_date": "2027-02-24", "estimate_min": 1500})
    [r] = [r for r in api.get_("/api/insights")["recommendations"] if r["code"] == "crunch_week"]
    assert r["params"]["demand"] > r["params"]["capacity"] and r["params"]["group"] == c


def test_unreachable_target_suggests_an_honest_one(api):
    c = api.post_("/api/courses", {"title": "Физика", "target_percent": 95})
    comp = api.put_(f"/api/courses/{c['id']}/components", [{"name": "Коллоквиум", "weight": 40}, {"name": "Экзамен", "weight": 60}])["components"][0]
    api.post_("/api/tasks", {"title": "К1", "kind": "exam", "course_id": c["id"], "component_id": comp["id"], "score": 50, "max_score": 100, "status": "done"})
    [r] = [r for r in api.get_("/api/insights")["recommendations"] if r["code"] == "target_unreachable"]
    assert r["action"]["target"] == 80
    api.post_("/api/insights/apply", r["action"])
    assert api.get_(f"/api/courses/{c['id']}")["course"]["target_percent"] == 80


def test_weekly_review_and_reflection(api):
    api.post_("/api/tasks", {"title": "Не успел", "due_date": "2027-01-19"})
    api.post_("/api/tasks", {"title": "Впереди", "due_date": "2027-01-27", "estimate_min": 120})
    t = api.post_("/api/tasks", {"title": "Сделал"})
    api.post_(f"/api/tasks/{t['id']}/complete")
    api.at("2027-01-24T19:00:00+05:00")
    r = api.get_("/api/review")
    assert [x["title"] for x in r["done"]] == ["Сделал"] and [x["title"] for x in r["carried"]] == ["Не успел"]
    assert [x["title"] for x in r["ahead"]] == ["Впереди"] and r["next_load"] == 120 and r["page_id"] is None
    first = api.post_("/api/review/note", {"week": "2027-01-24", "text": "Хорошая неделя.\n\n- меньше созвонов"})
    again = api.post_("/api/review/note", {"week": "2027-01-20", "text": "Уточнение"})
    assert first == again and api.get_("/api/review")["page_id"] == first["page_id"]


def test_a_pause_says_nothing_about_the_plan(api):
    t = api.post_("/api/tasks", {"title": "Курсовая", "due_date": "2027-02-20", "estimate_min": 600})
    for day in ("18", "19", "20"):
        api.post_("/api/blocks", {"task_id": t["id"], "start_at": f"2027-01-{day}T18:00:00+05:00", "end_at": f"2027-01-{day}T20:00:00+05:00"})
    api.at("2027-01-26T10:00:00+05:00")
    [week] = [w for w in api.get_("/api/insights")["weeks"] if w["week"] == "2027-01-18"]
    assert week["planned"] == 360 and week["away"]
    api.post_("/api/time", {"task_id": t["id"], "minutes": 30, "started_at": "2027-01-19T18:00:00+05:00"})
    [week] = [w for w in api.get_("/api/insights")["weeks"] if w["week"] == "2027-01-18"]
    assert not week["away"]


def test_a_weekly_norm_does_not_make_a_week_dense(api):
    api.post_("/api/projects", {"title": "Бэкенд", "kind": "roadmap", "weekly_min": 1200, "target_date": "2027-05-30"})
    p = api.get_("/api/projects")[0]
    for i in range(12):
        api.post_("/api/tasks", {"title": f"Шаг {i}", "project_id": p["id"], "estimate_min": 600})
    out = api.get_("/api/insights")
    assert not [r for r in out["recommendations"] if r["code"] == "crunch_week"]
    forecast = api.get_("/api/plan/forecast")
    assert forecast["flexible"] == [p["id"]]
    assert all(w["norms"] <= w["demand"] for w in forecast["weeks"]) and any(w["norms"] for w in forecast["weeks"])
