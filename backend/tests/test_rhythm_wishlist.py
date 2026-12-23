from __future__ import annotations


def test_habit_logging_without_streaks(api):
    h = api.post_("/api/habits", {"title": "Английский", "per_week": 5})
    for day in ("2027-01-18", "2027-01-19"):
        out = api.put_(f"/api/habits/{h['id']}/log", {"day": day, "status": "done"})
    assert out["weeks"][-1] == {"week": "2027-01-18", "done": 2, "target": 5}
    out = api.put_(f"/api/habits/{h['id']}/log", {"day": "2027-01-19", "status": None})
    assert out["days"] == {"2027-01-18": "done"}
    today = api.get_("/api/today")["habits"][0]
    assert today["status"] == "done" and today["week_done"] == 1


def test_weekday_habit_is_due_only_on_its_days(api):
    api.post_("/api/habits", {"title": "Бег", "weekdays": [2, 4]})
    assert api.get_("/api/today")["habits"][0]["due"] is False
    assert api.at("2027-01-19T08:00:00+05:00").get_("/api/today")["habits"][0]["due"] is True


def test_goal_progress_comes_from_linked_work(api):
    g = api.post_("/api/goals", {"title": "Стажировка", "why": "Опыт"})
    p = api.post_("/api/projects", {"title": "Портфолио"})
    ids = [api.post_("/api/tasks", {"title": str(i), "project_id": p["id"], "estimate_min": 60})["id"] for i in range(4)]
    h = api.post_("/api/habits", {"title": "LeetCode", "per_week": 3})
    api.post_(f"/api/goals/{g['id']}/links", {"type": "project", "id": p["id"]})
    g = api.post_(f"/api/goals/{g['id']}/links", {"type": "habit", "id": h["id"]})
    assert g["progress"] == 0 and len(g["links"]) == 2
    api.post_(f"/api/tasks/{ids[0]}/complete")
    assert api.get_("/api/goals")[0]["progress"] == 0.25
    g = api.post_(f"/api/goals/{g['id']}/unlink", {"type": "project", "id": p["id"]})
    assert g["progress"] is None
    n = api.post_("/api/goals", {"title": "Книги", "metric": "number", "target_value": 12, "unit": "книг"})
    assert api.patch_(f"/api/goals/{n['id']}", {"current_value": 3})["progress"] == 0.25


def test_wishlist_advice_follows_need_and_budget(api):
    api.patch_("/api/me/preferences", {"budget": {"currency": "KZT", "monthly": 50000, "cool_off_days": 7}})
    c = api.post_("/api/courses", {"title": "Физика"})
    m = api.post_("/api/materials", {"title": "Савельев, Курс физики", "kind": "book", "required": True, "course_id": c["id"]})
    w = api.get_("/api/wishlist")
    assert [n["material_id"] for n in w["needs"]] == [m["id"]] and w["budget"]["left"] == 50000

    api.post_("/api/wishlist", {"title": "Савельев", "need": 3, "price": 12000, "course_id": c["id"], "material_id": m["id"]})
    api.post_("/api/wishlist", {"title": "Наушники", "need": 1, "price": 45000})
    w = api.post_("/api/wishlist", {"title": "Монитор", "need": 2, "price": 160000})
    advice = {i["title"]: i["advice"]["verdict"] for i in w["items"]}
    assert advice == {"Савельев": "buy", "Наушники": "wait", "Монитор": "wait"} and w["needs"] == []

    book = next(i for i in w["items"] if i["title"] == "Савельев")
    w = api.post_(f"/api/wishlist/{book['id']}/buy", {"paid": 11000})
    assert w["budget"]["spent"] == 11000 and w["budget"]["left"] == 39000
    w = api.at("2027-01-26T09:00:00+05:00").get_("/api/wishlist")
    phones = next(i for i in w["items"] if i["title"] == "Наушники")
    assert phones["advice"]["verdict"] == "wait", "cooled off, but still does not fit the month"
    w = api.at("2027-02-02T09:00:00+05:00").get_("/api/wishlist")
    phones = next(i for i in w["items"] if i["title"] == "Наушники")
    assert phones["advice"]["verdict"] == "consider" and w["budget"]["spent"] == 0


def test_suggestions_can_be_switched_off(api):
    api.patch_("/api/me/preferences", {"budget": {"suggestions": False}})
    c = api.post_("/api/courses", {"title": "Физика"})
    api.post_("/api/materials", {"title": "Учебник", "kind": "book", "required": True, "course_id": c["id"]})
    w = api.post_("/api/wishlist", {"title": "Лампа", "price": 100})
    assert w["needs"] == [] and w["items"][0]["advice"]["verdict"] == "none"
