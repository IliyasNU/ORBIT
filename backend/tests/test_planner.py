from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Almaty")


def t(value: str) -> datetime:
    return datetime.fromisoformat(value).astimezone(TZ)


def workspace(api):
    api.post_("/api/terms", {"name": "Весна 2027", "start_date": "2027-01-18", "end_date": "2027-05-14"})
    c = api.post_("/api/courses", {"title": "Математический анализ", "code": "MATH 162"})
    api.post_("/api/events", {"title": "Матан", "kind": "class", "course_id": c["id"], "start_at": "2027-01-18T10:00:00+05:00",
                              "end_at": "2027-01-18T11:15:00+05:00", "rrule": "FREQ=WEEKLY;BYDAY=MO,WE,FR"})  # fmt: skip
    ids = {
        "hw": api.post_("/api/tasks", {"title": "ДЗ 1", "kind": "assignment", "course_id": c["id"], "due_date": "2027-01-22", "estimate_min": 150})["id"],
        "exam": api.post_("/api/tasks", {"title": "Коллоквиум", "kind": "exam", "course_id": c["id"], "due_date": "2027-01-29", "due_time": "14:00", "duration_min": 90, "estimate_min": 360})["id"],
    }
    p = api.post_("/api/projects", {"title": "Go backend", "kind": "roadmap", "weekly_min": 240})
    for i in range(6):
        ids[f"s{i}"] = api.post_("/api/tasks", {"title": f"Шаг {i}", "kind": "step", "project_id": p["id"], "estimate_min": 90})["id"]
    return c, p, ids


def planned(rows, task_id):
    return sum((t(b["end_at"]) - t(b["start_at"])).seconds // 60 for b in rows if b["task_id"] == task_id)


def all_blocks(api, start="2027-01-18", end="2027-03-01"):
    return api.get_("/api/blocks", params={"start": f"{start}T00:00:00+05:00", "end": f"{end}T00:00:00+05:00"})


def test_propose_apply_undo(api):
    _, _, ids = workspace(api)
    p = api.post_("/api/plan/propose", {})
    assert p["status"] == "draft" and all_blocks(api) == [], "a proposal changes nothing"
    assert planned(p["blocks"], ids["hw"]) == 150 and planned(p["blocks"], ids["exam"]) == 360
    assert all(b["reasons"] for b in p["blocks"])
    weekly = [b for b in p["blocks"] if b["reasons"][0]["code"] == "weekly"]
    assert weekly and weekly[0]["reasons"][0]["name"] == "Go backend"
    events = api.get_("/api/events", params={"start": "2027-01-18T00:00:00+05:00", "end": "2027-02-01T00:00:00+05:00"})
    for b in p["blocks"]:
        assert all(t(b["end_at"]) <= t(e["start_at"]) or t(b["start_at"]) >= t(e["end_at"]) for e in events)

    out = api.post_(f"/api/plan/proposals/{p['id']}/apply")
    assert out["summary"]["applied"] == len(p["blocks"]) and len(all_blocks(api)) == len(p["blocks"])
    assert api.post(f"/api/plan/proposals/{p['id']}/apply").status_code == 409
    api.post_(f"/api/plan/proposals/{p['id']}/undo")
    assert all_blocks(api) == []


def test_replanning_is_stable_and_respects_pins(api):
    workspace(api)
    p = api.post_("/api/plan/propose", {})
    api.post_(f"/api/plan/proposals/{p['id']}/apply")
    again = api.post_("/api/plan/propose", {})
    assert again["summary"]["moved"] == 0 and again["summary"]["new"] == 0 and again["summary"]["removed"] == []

    b = next(b for b in all_blocks(api) if t(b["start_at"]).date().isoformat() == "2027-01-21")
    moved = api.patch_(f"/api/blocks/{b['id']}", {"start_at": "2027-01-21T21:00:00+05:00"})
    assert moved["pinned"] is True
    p2 = api.post_("/api/plan/propose", {})
    api.post_(f"/api/plan/proposals/{p2['id']}/apply")
    same = next(x for x in all_blocks(api) if x["id"] == b["id"])
    assert t(same["start_at"]).hour == 21, "a block moved by hand stays where the user put it"


def test_draft_can_be_edited_before_applying(api):
    workspace(api)
    p = api.post_("/api/plan/propose", {})
    first, second = p["blocks"][0], p["blocks"][1]
    p = api.patch_(f"/api/plan/proposals/{p['id']}/blocks/{first['key']}", {"remove": True})
    p = api.patch_(f"/api/plan/proposals/{p['id']}/blocks/{second['key']}", {"start_at": "2027-01-23T20:00:00+05:00"})
    out = api.post_(f"/api/plan/proposals/{p['id']}/apply")
    rows = all_blocks(api)
    assert len(rows) == out["summary"]["applied"] == len(p["blocks"])
    hand = [b for b in rows if t(b["start_at"]).isoformat().startswith("2027-01-23T20:00")]
    assert hand and hand[0]["pinned"]


def test_applying_skips_what_became_impossible(api):
    _, _, ids = workspace(api)
    p = api.post_("/api/plan/propose", {})
    api.post_(f"/api/tasks/{ids['hw']}/complete")
    b = next(b for b in p["blocks"] if b["task_id"] == ids["exam"])
    api.post_("/api/events", {"title": "Врач", "start_at": b["start_at"], "end_at": b["end_at"]})
    out = api.post_(f"/api/plan/proposals/{p['id']}/apply")
    assert out["summary"]["skipped"] >= 2
    assert not any(x["task_id"] == ids["hw"] for x in all_blocks(api))


def test_completion_frees_time_and_can_be_undone(api):
    _, _, ids = workspace(api)
    api.post_(f"/api/plan/proposals/{api.post_('/api/plan/propose', {})['id']}/apply")
    before = len(all_blocks(api))
    out = api.post_(f"/api/tasks/{ids['exam']}/complete")
    assert out["released_min"] == 360
    api.post_(f"/api/tasks/{ids['exam']}/reopen", out["undo"])
    assert len(all_blocks(api)) == before


def test_block_done_logs_time_and_moves_progress(api):
    _, _, ids = workspace(api)
    api.post_(f"/api/plan/proposals/{api.post_('/api/plan/propose', {})['id']}/apply")
    b = next(b for b in all_blocks(api) if b["task_id"] == ids["hw"])
    api.at(b["end_at"])
    api.post_(f"/api/blocks/{b['id']}/done", {"minutes": 50})
    task = api.get_(f"/api/tasks/{ids['hw']}")
    assert task["spent_min"] == 50 and task["status"] == "doing"
    api.post_(f"/api/blocks/{b['id']}/reopen")
    assert api.get_(f"/api/tasks/{ids['hw']}")["spent_min"] == 0


def test_a_small_thing_finished_by_its_block_comes_back_with_it(api):
    t = api.post_("/api/tasks", {"title": "Позвонить врачу", "due_date": "2027-01-18", "rrule": "FREQ=WEEKLY;BYDAY=MO", "estimate_min": 15})
    b = api.post_("/api/blocks", {"task_id": t["id"], "start_at": "2027-01-18T08:00:00+05:00", "end_at": "2027-01-18T08:15:00+05:00"})
    api.at("2027-01-18T08:20:00+05:00")
    out = api.post_(f"/api/blocks/{b['id']}/done", {})
    assert out["minutes"] == 15 and api.get_(f"/api/tasks/{t['id']}")["status"] == "done"
    back = api.post_(f"/api/blocks/{b['id']}/reopen", {"undo": out["undo"]})
    task = api.get_(f"/api/tasks/{t['id']}")
    assert (back["status"], task["status"], task["spent_min"]) == ("planned", "todo", 0)
    assert [x["due_date"] for x in api.get_("/api/tasks")] == ["2027-01-18"], "and no second one for next week"


def test_a_timer_and_a_block_count_the_same_hour_once(api):
    t = api.post_("/api/tasks", {"title": "Написать письмо", "due_date": "2027-01-18", "estimate_min": 30})
    b = api.post_("/api/blocks", {"task_id": t["id"], "start_at": "2027-01-18T10:00:00+05:00", "end_at": "2027-01-18T11:00:00+05:00"})
    api.post_("/api/focus/start", {"task_id": t["id"]})  # two hours before the block, so it is not attached to it
    api.at("2027-01-18T10:30:00+05:00")
    out = api.post_(f"/api/blocks/{b['id']}/done", {"complete_task": True})
    assert out["minutes"] == 150 and api.get_(f"/api/tasks/{t['id']}")["spent_min"] == 150 and api.get_("/api/focus")["entry"] is None
    api.post_(f"/api/blocks/{b['id']}/reopen", {"undo": out["undo"]})
    assert api.get_(f"/api/tasks/{t['id']}")["spent_min"] == 0 and api.get_("/api/focus")["entry"]["started_at"].startswith("2027-01-18T03:00")
    # Half of the hour was written down by hand: the block adds the other half.
    api.post_("/api/focus/stop", {"minutes": 1})
    api.at("2027-01-18T10:30:00+05:00")
    other = api.post_("/api/tasks", {"title": "Отчёт", "due_date": "2027-01-20"})
    c = api.post_("/api/blocks", {"task_id": other["id"], "start_at": "2027-01-18T09:30:00+05:00", "end_at": "2027-01-18T10:30:00+05:00"})
    api.post_("/api/time", {"task_id": other["id"], "started_at": "2027-01-18T09:30:00+05:00", "minutes": 30})
    assert api.post_(f"/api/blocks/{c['id']}/done", {})["minutes"] == 30 and api.get_(f"/api/tasks/{other['id']}")["spent_min"] == 60


def test_stop_and_finish(api):
    _, _, ids = workspace(api)
    api.post_("/api/focus/start", {"task_id": ids["hw"]})
    out = api.post_("/api/focus/stop", {"complete_task": True})
    assert out["entry"] is None and api.get_(f"/api/tasks/{ids['hw']}")["status"] == "done", "finished at once is finished too"
    api.post_(f"/api/tasks/{ids['hw']}/reopen", out["undo"])
    assert api.get_(f"/api/tasks/{ids['hw']}")["status"] == "doing"


def test_focus_session(api):
    _, _, ids = workspace(api)
    f = api.post_("/api/focus/start", {"task_id": ids["hw"]})
    assert f["task"]["status"] == "doing"
    api.at("2027-01-18T08:47:00+05:00")
    assert api.get_("/api/focus")["entry"]["ended_at"] is None
    e = api.post_("/api/focus/stop", {})["entry"]
    assert e["minutes"] == 47 and api.get_(f"/api/tasks/{ids['hw']}")["spent_min"] == 47
    assert api.get_("/api/focus")["entry"] is None
    api.post_("/api/focus/start", {"task_id": ids["hw"]})
    api.at("2027-01-19T08:00:00+05:00")
    assert api.post_("/api/focus/stop", {})["entry"]["minutes"] <= 240, "a forgotten timer is capped"


def test_status_reports_drift_quietly(api):
    _, _, ids = workspace(api)
    assert api.get_("/api/plan/status")["suggestion"] == "first"
    api.post_(f"/api/plan/proposals/{api.post_('/api/plan/propose', {})['id']}/apply")
    s = api.get_("/api/plan/status")
    assert s["suggestion"] == "none" and s["issues"] == []
    b = next(b for b in all_blocks(api) if t(b["start_at"]).date().isoformat() == "2027-01-21")
    api.post_("/api/events", {"title": "Созвон", "start_at": b["start_at"], "end_at": b["end_at"]})
    s = api.get_("/api/plan/status")
    assert s["suggestion"] == "repair" and [i["code"] for i in s["issues"]] == ["conflict"]
    p = api.post_("/api/plan/propose", {"trigger": "repair"})
    assert p["summary"]["moved"] + p["summary"]["new"] == 1, "only the block that was hit moves"
    api.post_(f"/api/plan/proposals/{p['id']}/apply")
    assert api.get_("/api/plan/status")["suggestion"] == "none"

    api.at("2027-01-20T08:00:00+05:00")
    assert {i["code"] for i in api.get_("/api/plan/status")["issues"]} == {"missed"}
    api.patch_("/api/me/preferences", {"planning": {"autopilot": "off"}})
    assert api.get_("/api/plan/status")["suggestion"] == "none"
    assert ids


def test_paused_projects_are_not_planned(api):
    _, p, ids = workspace(api)
    api.patch_(f"/api/projects/{p['id']}", {"status": "paused"})
    rows = api.post_("/api/plan/propose", {})["blocks"]
    assert not any(b["project_id"] == p["id"] for b in rows) and any(b["task_id"] == ids["hw"] for b in rows)


def test_project_deadline_paces_its_tasks(api):
    p = api.post_("/api/projects", {"title": "Приложение", "due_date": "2027-01-31"})
    for i in range(8):
        api.post_("/api/tasks", {"title": f"T{i}", "project_id": p["id"], "estimate_min": 60})
    rows = api.post_("/api/plan/propose", {})["blocks"]
    days = {t(b["start_at"]).date() for b in rows}
    assert len(rows) == 8 and len(days) >= 6, "work is spread, not piled up before the deadline"
    assert [b["title"] for b in rows] == [f"T{i}" for i in range(8)]


def test_someday_tasks_do_not_fill_the_calendar(api):
    for i in range(60):
        api.post_("/api/tasks", {"title": f"Когда-нибудь {i}", "estimate_min": 90})
    p = api.post_("/api/plan/propose", {})
    assert p["summary"]["focus_min"] <= 240 * 14 * 0.36
    assert p["unplaced"] == []


def test_habits_reach_the_plan(api):
    h = api.post_("/api/habits", {"title": "Зал", "per_week": 3, "duration_min": 60, "window": "evening", "in_plan": True})
    p = api.post_("/api/plan/propose", {"days": 7})
    mine = [b for b in p["blocks"] if b["habit_id"] == h["id"]]
    assert len(mine) == 3
    api.post_(f"/api/plan/proposals/{p['id']}/apply")
    b = min((b for b in all_blocks(api) if b["habit_id"] == h["id"]), key=lambda b: b["start_at"])
    day = t(b["start_at"]).date().isoformat()
    api.at(b["end_at"])
    api.put_(f"/api/habits/{h['id']}/log", {"day": day, "status": "done"})
    assert next(x for x in all_blocks(api) if x["id"] == b["id"])["status"] == "done"


def test_today_view(api):
    _, _, ids = workspace(api)
    api.post_(f"/api/plan/proposals/{api.post_('/api/plan/propose', {})['id']}/apply")
    d = api.get_("/api/today")
    assert d["day"] == "2027-01-18" and len(d["events"]) == 1 and d["blocks"]
    assert 0 < d["free_min"] < 600 and d["focus_planned"] > 0
    api.at("2027-01-23T08:00:00+05:00")
    assert [x["id"] for x in api.get_("/api/today")["decide"]] == [ids["hw"]]


def test_today_asks_only_what_is_still_open(api):
    quiz = api.post_("/api/tasks", {"title": "Quiz 1", "kind": "quiz", "due_date": "2027-01-18", "due_time": "09:00"})["id"]
    reading = api.post_("/api/tasks", {"title": "Глава 4", "kind": "reading", "due_date": "2027-01-17", "estimate_min": 60})["id"]
    ids = lambda name: [x["id"] for x in api.get_("/api/today")[name]]  # noqa: E731
    assert ids("due") == [quiz] and ids("decide") == [reading]
    api.at("2027-01-18T10:40:00+05:00")
    assert ids("due") == [] and ids("decide") == [quiz, reading], "the quiz is over: nothing to do, but maybe a result to note"
    api.post_("/api/blocks", {"task_id": reading, "start_at": "2027-01-18T12:00:00+05:00", "end_at": "2027-01-18T13:00:00+05:00"})
    assert ids("decide") == [quiz], "what has its time today has been decided"


def test_forecast_shows_the_term(api):
    workspace(api)
    f = api.get_("/api/plan/forecast")
    assert f["until"] == "2027-05-14" and len(f["weeks"]) == 17
    assert f["weeks"][1]["demand"] > f["weeks"][5]["demand"] > 0
    assert len(f["tasks"]) == 2


def test_two_weeks_away(api):
    c, _, ids = workspace(api)
    late = api.post_("/api/tasks", {"title": "ДЗ 2", "kind": "assignment", "course_id": c["id"], "due_date": "2027-02-01", "estimate_min": 120})["id"]
    own = api.post_("/api/tasks", {"title": "Обновить резюме", "due_date": "2027-01-25"})["id"]
    ahead = api.post_("/api/tasks", {"title": "ДЗ 3", "kind": "assignment", "course_id": c["id"], "due_date": "2027-02-08", "estimate_min": 180})["id"]
    api.post_(f"/api/plan/proposals/{api.post_('/api/plan/propose', {})['id']}/apply")
    api.post_("/api/open")
    api.at("2027-02-02T09:00:00+05:00")
    api.post_("/api/open")

    r = api.get_("/api/return")
    assert r["active"] and r["days"] == 15 and r["missed_blocks"] > 5
    hint = {i["task"]["id"]: i["suggestion"] for i in r["items"]}
    assert hint == {ids["hw"]: "drop", ids["exam"]: "done", late: "keep", own: "keep"}
    assert ahead in [x["id"] for x in r["upcoming"]]

    plan = api.post_("/api/return/resolve", {"decisions": [
        {"task_id": i["task"]["id"], "action": i["suggestion"], "due_date": i["suggested_due"]} for i in r["items"]
    ]})  # fmt: skip
    assert plan["trigger"] == "return" and plan["status"] == "draft"
    assert planned(plan["blocks"], ahead) == 180 and planned(plan["blocks"], late) == 120 and planned(plan["blocks"], own) > 0
    assert plan["days"][0]["focus"] <= 120, "the first day back is light"
    assert not [b for b in plan["blocks"] if t(b["start_at"]) < datetime(2027, 2, 2, 9, tzinfo=TZ)]
    api.post_(f"/api/plan/proposals/{plan['id']}/apply")
    assert api.get_("/api/return")["active"] is False
    s = api.get_("/api/plan/status")
    assert s["suggestion"] == "none" and s["issues"] == []
    assert api.get_("/api/today")["decide"] == []


def test_what_repeats_goes_on_after_a_break(api):
    flowers = api.post_("/api/tasks", {"title": "Полить цветы", "due_date": "2027-01-18", "rrule": "FREQ=WEEKLY;BYDAY=MO"})
    api.post_("/api/tasks", {"title": "Лейка", "parent_id": flowers["id"]})
    api.post_("/api/open")
    api.at("2027-02-03T09:00:00+05:00")
    api.post_("/api/open")
    [item] = api.get_("/api/return")["items"]
    assert (item["suggestion"], item["suggested_due"]) == ("keep", "2027-02-08")
    api.post_("/api/return/resolve", {"decisions": [{"task_id": flowers["id"], "action": "done"}]})
    open_ = api.get_("/api/tasks")
    assert sorted((t["title"], t["due_date"]) for t in open_) == [("Лейка", None), ("Полить цветы", "2027-02-08")], "one next time, not three"


def test_what_was_done_during_a_break_is_not_work_of_today(api):
    essay = api.post_("/api/tasks", {"title": "Старое эссе", "due_date": "2027-01-20", "estimate_min": 120})
    api.post_("/api/blocks", {"task_id": essay["id"], "start_at": "2027-02-03T09:00:00+05:00", "end_at": "2027-02-03T11:00:00+05:00"})
    api.post_("/api/open")
    api.at("2027-02-03T12:00:00+05:00")
    api.post_("/api/open")
    api.post_("/api/return/resolve", {"decisions": [{"task_id": essay["id"], "action": "done"}]})
    task = api.get_(f"/api/tasks/{essay['id']}")
    assert (task["status"], task["spent_min"]) == ("done", 0)


def test_only_the_latest_plan_can_be_taken_back(api):
    workspace(api)
    first = api.post_(f"/api/plan/proposals/{api.post_('/api/plan/propose', {})['id']}/apply")
    before = all_blocks(api)
    api.at("2027-01-18T08:05:00+05:00")
    second = api.post_(f"/api/plan/proposals/{api.post_('/api/plan/propose', {'intensity': 'light'})['id']}/apply")
    assert api.post(f"/api/plan/proposals/{first['id']}/undo").status_code == 409
    api.post_(f"/api/plan/proposals/{second['id']}/undo")
    assert [(b["id"], b["start_at"]) for b in all_blocks(api)] == [(b["id"], b["start_at"]) for b in before]
    api.post_(f"/api/plan/proposals/{first['id']}/undo")
    assert all_blocks(api) == []


def test_short_breaks_do_not_trigger_the_return_flow(api):
    api.post_("/api/open")
    api.at((datetime(2027, 1, 18, 8, tzinfo=TZ) + timedelta(days=3)).isoformat())
    api.post_("/api/open")
    assert api.get_("/api/return")["active"] is False


def test_isolation(api, stranger):
    _, _, ids = workspace(api)
    p = api.post_("/api/plan/propose", {})
    api.post_(f"/api/plan/proposals/{p['id']}/apply")
    b = all_blocks(api)[0]
    assert all_blocks(stranger) == []
    for method, url, body in [
        ("GET", f"/api/plan/proposals/{p['id']}", None),
        ("POST", f"/api/plan/proposals/{p['id']}/undo", None),
        ("PATCH", f"/api/blocks/{b['id']}", {"pinned": True}),
        ("DELETE", f"/api/blocks/{b['id']}", None),
        ("POST", f"/api/blocks/{b['id']}/done", {}),
        ("POST", "/api/focus/start", {"task_id": ids["hw"]}),
        ("POST", "/api/blocks", {"task_id": ids["hw"], "start_at": b["start_at"], "end_at": b["end_at"]}),
    ]:
        assert stranger.request(method, url, json=body).status_code == 404, url


# --- errands -----------------------------------------------------------------------------------------


def capture(api, text):
    """What the capture bar does with a line of text."""
    p = api.post_("/api/capture/parse", {"text": text})
    keep = ("title", "kind", "due_date", "due_time", "start_date", "window", "estimate_min", "rrule", "course_id")
    return api.post_("/api/tasks", {k: p[k] for k in keep})


def test_an_errand_stays_on_its_day(api):
    call, plants, book = capture(api, "позвонить маме завтра вечером"), capture(api, "каждую среду полить цветы"), capture(api, "купить тетрадь в четверг")
    assert (call["expected_min"], call["on_day"]) == (15, True)
    p = api.post_("/api/plan/propose", {})
    at = {b["task_id"]: (t(b["start_at"]), t(b["end_at"]), b["reasons"][0]["code"]) for b in p["blocks"]}
    start, end, why = at[call["id"]]
    assert start.date().isoformat() == "2027-01-19" and 17 <= start.hour < 23 and (end - start).seconds == 15 * 60 and why == "on_day"
    assert at[plants["id"]][0].date().isoformat() == "2027-01-20"
    assert at[book["id"]][0].date().isoformat() == "2027-01-21" and 10 <= at[book["id"]][0].hour < 20
    api.post_(f"/api/plan/proposals/{p['id']}/apply")
    again = api.post_("/api/plan/propose", {})["summary"]
    assert (again["new"], again["moved"], again["removed"]) == (0, 0, [])


def test_an_errand_with_a_time_stands_on_the_calendar(api):
    test = capture(api, "послезавтра в 9 утра сдать анализы")
    homework = api.post_("/api/tasks", {"title": "Отчёт", "due_date": "2027-01-20", "due_time": "18:00", "estimate_min": 240})
    rows = api.get_("/api/events", params={"start": "2027-01-18T00:00:00+05:00", "end": "2027-01-25T00:00:00+05:00"})
    assert [(r["title"], r["kind"], r["task_id"], t(r["start_at"]).strftime("%d %H:%M")) for r in rows] == [("сдать анализы", "task", test["id"], "20 09:00")]
    p = api.post_("/api/plan/propose", {})
    assert {b["task_id"] for b in p["blocks"]} == {homework["id"]}, "it needs no second place in the plan"
    assert all(t(b["end_at"]) <= t(rows[0]["start_at"]) or t(b["start_at"]) >= t(rows[0]["end_at"]) for b in p["blocks"])
    assert "BEGIN:VEVENT" in api.get(api.post_("/api/me/calendar-token")["url"].split("8000")[-1]).text


def test_an_errand_moves_as_a_whole(api):
    task = capture(api, "каждый понедельник в 19:00 полить цветы")
    moved = api.patch_(f"/api/tasks/{task['id']}", {"due_date": "2027-01-20"})
    assert (moved["start_date"], moved["on_day"]) == ("2027-01-20", True)
    following = api.post_(f"/api/tasks/{task['id']}/complete")["next_task"]
    assert (following["due_date"], following["start_date"], following["due_time"], following["on_day"]) == ("2027-01-25", "2027-01-25", "19:00:00", True)
    done = api.patch_(f"/api/tasks/{following['id']}", {"due_date": None})
    assert (done["start_date"], done["on_day"]) == (None, False)


def test_a_part_of_the_day_counts_for_longer_work_too(api):
    task = api.post_("/api/tasks", {"title": "Разобрать конспект", "due_date": "2027-01-22", "estimate_min": 60, "window": "evening"})
    p = api.post_("/api/plan/propose", {})
    starts = [t(b["start_at"]).hour for b in p["blocks"] if b["task_id"] == task["id"]]
    assert starts and all(h >= 17 for h in starts)


def test_a_finished_errand_needs_no_second_tick(api):
    task = capture(api, "позвонить маме сегодня вечером")
    api.post_("/api/tasks", {"title": "ДЗ", "kind": "assignment", "due_date": "2027-01-20", "estimate_min": 120})
    p = api.post_("/api/plan/propose", {})
    api.post_(f"/api/plan/proposals/{p['id']}/apply")
    for b in all_blocks(api):
        api.post_(f"/api/blocks/{b['id']}/done", {})
    assert api.get_(f"/api/tasks/{task['id']}")["status"] == "done"
    assert [x["title"] for x in api.get_("/api/tasks")] == ["ДЗ"], "homework is finished when it is handed in"


def test_today_names_everything_once(api):
    capture(api, "сдать анализы сегодня в 9 утра")
    capture(api, "купить тетрадь сегодня")
    view = api.get_("/api/today")
    assert [e["title"] for e in view["events"]] == ["сдать анализы"] and [x["title"] for x in view["due"]] == ["купить тетрадь"]
    api.patch_(f"/api/tasks/{view['events'][0]['task_id']}", {"status": "done"})
    assert api.get_("/api/today")["events"][0]["done"] is True


def test_the_text_is_read_before_the_answer_to_it(api):
    c = api.post_("/api/courses", {"title": "Academic Writing"})
    answer = api.post_("/api/tasks", {"title": "Reading response 1", "kind": "assignment", "course_id": c["id"], "due_date": "2027-01-26"})
    text = api.post_("/api/tasks", {"title": "Reading: Valikhanov", "kind": "reading", "course_id": c["id"], "due_date": "2027-01-26"})
    api.post_("/api/tasks", {"title": "Essay", "kind": "assignment", "course_id": c["id"], "due_date": "2027-02-02"})
    assert answer["expected_min"] == 60, "a page about a text is not an essay"
    blocks = api.post_("/api/plan/propose", {})["blocks"]
    ends = [t(b["end_at"]) for b in blocks if b["task_id"] == text["id"]]
    starts = [t(b["start_at"]) for b in blocks if b["task_id"] == answer["id"]]
    assert ends and starts and max(ends) <= min(starts)
    assert {b["due_date"] for b in blocks if b["task_id"] == text["id"]} == {"2027-01-26"}


def test_nobody_prepares_for_a_quiz_that_is_over(api):
    quiz = api.post_("/api/tasks", {"title": "Quiz 1", "kind": "quiz", "due_date": "2027-01-18", "due_time": "09:00"})
    api.at("2027-01-18T10:00:00+05:00")
    assert quiz["id"] not in {b["task_id"] for b in api.post_("/api/plan/propose", {})["blocks"]}
