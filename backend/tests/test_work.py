from __future__ import annotations


def task(api, title="Задача", **kw):
    return api.post_("/api/tasks", {"title": title, **kw})


def test_task_lifecycle(api):
    t = task(api, "Сдать отчёт", due_date="2027-01-20", priority=2)
    assert t["expected_min"] == 15 and t["estimate_min"] is None
    t = api.patch_(f"/api/tasks/{t['id']}", {"estimate_min": 90, "notes": "черновик"})
    assert (t["expected_min"], t["priority"], t["due_date"]) == (90, 2, "2027-01-20")
    done = api.post_(f"/api/tasks/{t['id']}/complete")
    assert done["task"]["status"] == "done" and done["task"]["completed_at"]
    assert api.get_("/api/tasks") == []
    assert api.post_(f"/api/tasks/{t['id']}/reopen", {})["status"] == "todo"
    assert api.delete_(f"/api/tasks/{t['id']}")["ids"] == [t["id"]]
    assert api.get(f"/api/tasks/{t['id']}").status_code == 404
    assert api.post_("/api/tasks/restore", {"ids": [t["id"]]})[0]["title"] == "Сдать отчёт"


def test_empty_title_is_rejected(api):
    assert api.post("/api/tasks", json={"title": "   "}).status_code == 422
    t = task(api)
    assert api.patch(f"/api/tasks/{t['id']}", json={"title": ""}).status_code == 422


def test_recurring_task_creates_exactly_one_next(api):
    t = task(api, "Полить цветы", due_date="2027-01-18", rrule="FREQ=WEEKLY;BYDAY=MO")
    out = api.post_(f"/api/tasks/{t['id']}/complete")
    assert out["next_task"]["due_date"] == "2027-01-25"
    api.post_(f"/api/tasks/{t['id']}/reopen", {"remove_task_id": out["next_task"]["id"]})
    assert len(api.get_("/api/tasks")) == 1
    api.post_(f"/api/tasks/{t['id']}/complete")
    assert len(api.get_("/api/tasks")) == 1


def test_the_next_occurrence_has_the_same_checklist_and_reminders(api):
    t = task(api, "Уборка", due_date="2027-01-20", due_time="18:00", rrule="FREQ=WEEKLY;COUNT=3")
    step = task(api, "Кухня", parent_id=t["id"])
    task(api, "Окна", parent_id=t["id"])
    api.post_(f"/api/tasks/{step['id']}/complete")
    api.post_("/api/reminders", {"task_id": t["id"], "before_min": 60})
    api.post_("/api/reminders", {"task_id": t["id"], "title": "Купить средство", "remind_at": "2027-01-19T12:00:00+05:00"})
    out = api.post_(f"/api/tasks/{t['id']}/complete")
    after = out["next_task"]["id"]
    assert out["next_task"]["due_date"] == "2027-01-27" and len(out["closed"]) == 1
    steps = api.get_("/api/tasks", params={"parent_id": after})
    assert [(s["title"], s["status"]) for s in steps] == [("Кухня", "todo"), ("Окна", "todo")]
    pending = [r for r in api.get_("/api/reminders") if r["task_id"] == after]
    assert sorted(r["remind_at"][:16] for r in pending) == ["2027-01-26T07:00", "2027-01-27T12:00"]
    # Undoing brings back exactly what was there, including the step that had still been open.
    api.post_(f"/api/tasks/{t['id']}/reopen", {"remove_task_id": after, "subtasks": out["closed"]})
    assert [(s["title"], s["status"]) for s in api.get_("/api/tasks", params={"parent_id": t["id"], "status": "all"})] == [("Кухня", "done"), ("Окна", "todo")]
    for due in ("2027-01-27", "2027-02-03", None):
        follow = api.post_(f"/api/tasks/{t['id']}/complete")["next_task"]
        assert (follow and follow["due_date"]) == due, "three times and not one more"
        t = follow


def test_long_overdue_recurring_task_skips_missed_dates(api):
    t = task(api, "Отчёт", due_date="2026-12-07", rrule="FREQ=WEEKLY;BYDAY=MO")
    assert api.post_(f"/api/tasks/{t['id']}/complete")["next_task"]["due_date"] == "2027-01-18"


def test_subtasks_follow_their_parent(api):
    p = task(api, "Доклад")
    a = task(api, "План", parent_id=p["id"])
    task(api, "Слайды", parent_id=p["id"])
    assert a["auto_plan"] is False
    api.post_(f"/api/tasks/{a['id']}/complete")
    p = api.get_(f"/api/tasks/{p['id']}")
    assert (p["subtasks_done"], p["subtasks_total"]) == (1, 2)
    api.post_(f"/api/tasks/{p['id']}/complete")
    assert api.get_("/api/tasks") == []
    assert len(api.delete_(f"/api/tasks/{p['id']}")["ids"]) == 3


def test_dependencies_block_and_release(api):
    a, b, c = (task(api, x) for x in "ABC")
    b = api.patch_(f"/api/tasks/{b['id']}", {"depends_on": [a["id"]]})
    api.patch_(f"/api/tasks/{c['id']}", {"depends_on": [b["id"]]})
    assert b["blocked"] is True
    r = api.patch(f"/api/tasks/{a['id']}", json={"depends_on": [c["id"]]})
    assert r.status_code == 400 and r.json()["error"]["code"] == "dependency_cycle"
    assert api.post_(f"/api/tasks/{a['id']}/complete")["unblocked"] == [b["id"]]


def test_board_columns_and_status_stay_in_sync(api):
    p = api.post_("/api/projects", {"title": "Приложение"})
    assert [c["name"] for c in p["columns"]] == ["К работе", "В работе", "Готово"]
    t = task(api, project_id=p["id"])
    assert t["column_id"] == "todo"
    assert api.patch_(f"/api/tasks/{t['id']}", {"column_id": "doing"})["status"] == "doing"
    assert api.patch_(f"/api/tasks/{t['id']}", {"status": "done"})["column_id"] == "done"
    cols = [*p["columns"][:2], {"id": "review", "name": "Проверка", "status": "doing"}, p["columns"][2]]
    api.patch_(f"/api/projects/{p['id']}", {"columns": cols})
    assert api.patch_(f"/api/tasks/{t['id']}", {"column_id": "review"})["status"] == "doing"
    api.patch_(f"/api/projects/{p['id']}", {"columns": p["columns"]})
    assert api.get_(f"/api/tasks/{t['id']}")["column_id"] == "doing", "tasks move to a matching column"
    bad = api.patch(f"/api/projects/{p['id']}", json={"columns": cols[:1]})
    assert bad.status_code == 422


def test_reorder_is_stable(api):
    p = api.post_("/api/projects", {"title": "P"})["id"]
    ids = [task(api, str(i), project_id=p)["id"] for i in range(4)]
    api.post_("/api/tasks/reorder", {"id": ids[3], "after": ids[0], "before": ids[1]})
    order = [t["title"] for t in api.get_(f"/api/projects/{p}")["tasks"]]
    assert order == ["0", "3", "1", "2"]
    for _ in range(60):  # forces positions to be respaced
        api.post_("/api/tasks/reorder", {"id": ids[2], "after": ids[0], "before": ids[3]})
        api.post_("/api/tasks/reorder", {"id": ids[3], "after": ids[0], "before": ids[2]})
    assert [t["title"] for t in api.get_(f"/api/projects/{p}")["tasks"]] == ["0", "3", "2", "1"]


def test_project_progress_milestones_and_trash(api):
    p = api.post_("/api/projects", {"title": "Go", "kind": "roadmap", "weekly_min": 300})
    assert p["view"] == "map"
    m = api.post_(f"/api/projects/{p['id']}/milestones", {"title": "Основы"})
    a = task(api, "Синтаксис", kind="step", project_id=p["id"], milestone_id=m["id"], estimate_min=60)
    task(api, "Горутины", kind="step", project_id=p["id"], milestone_id=m["id"], estimate_min=180, depends_on=[a["id"]])
    assert api.get_("/api/projects")[0]["next_task"] == "Синтаксис"
    api.post_(f"/api/tasks/{a['id']}/complete")
    out = api.get_("/api/projects")[0]
    assert (out["tasks_done"], out["tasks_total"], out["minutes_done"], out["minutes_total"]) == (1, 2, 60, 240)
    assert out["next_task"] == "Горутины"
    api.delete_(f"/api/projects/{p['id']}")
    assert api.get_("/api/projects") == [] and api.get_("/api/tasks") == []
    api.post_(f"/api/projects/{p['id']}/restore")
    assert len(api.get_(f"/api/projects/{p['id']}")["tasks"]) == 2


def test_bulk_edit(api):
    ids = [task(api, str(i))["id"] for i in range(3)]
    out = api.patch_("/api/tasks/bulk", {"ids": ids, "patch": {"due_date": "2027-02-01", "status": "done"}})
    assert {t["due_date"] for t in out} == {"2027-02-01"} and {t["status"] for t in out} == {"done"}


def test_other_users_data_is_invisible(api, stranger):
    t = task(api)
    p = api.post_("/api/projects", {"title": "Секрет"})
    for method, url, body in [
        ("GET", f"/api/tasks/{t['id']}", None),
        ("PATCH", f"/api/tasks/{t['id']}", {"title": "x"}),
        ("DELETE", f"/api/tasks/{t['id']}", None),
        ("POST", f"/api/tasks/{t['id']}/complete", None),
        ("GET", f"/api/projects/{p['id']}", None),
        ("DELETE", f"/api/projects/{p['id']}", None),
    ]:
        assert stranger.request(method, url, json=body).status_code == 404, f"{method} {url}"
    assert stranger.post("/api/tasks", json={"title": "x", "project_id": p["id"]}).status_code == 404
    mine = task(stranger)
    assert stranger.patch(f"/api/tasks/{mine['id']}", json={"depends_on": [t["id"]]}).status_code == 404
    assert stranger.patch_("/api/tasks/bulk", {"ids": [t["id"]], "patch": {"title": "x"}}) == []
