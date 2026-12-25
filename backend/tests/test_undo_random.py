"""Undo returns everything to what it was: tasks, planned time, counted time, reminders and the timer."""

from __future__ import annotations

import os
import random
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

TZ = ZoneInfo("Asia/Almaty")
SPAN = {"start": "2027-01-11T00:00:00+05:00", "end": "2027-02-15T00:00:00+05:00"}


def state(api) -> dict:
    tasks = api.get_("/api/tasks", params={"status": "all"})
    focus = api.get_("/api/focus")
    return {
        "tasks": sorted((t["id"], t["status"], t["due_date"], t["spent_min"], t["completed_at"] is None, t["parent_id"] or "") for t in tasks),
        "blocks": sorted((b["task_id"], b["start_at"], b["end_at"], b["status"], b["pinned"]) for b in api.get_("/api/blocks", params=SPAN)),
        "time": sorted((e["task_id"], e["started_at"], e["minutes"], e["source"]) for t in tasks for e in api.get_(f"/api/tasks/{t['id']}/time")),
        "reminders": sorted((r["task_id"], r["remind_at"], r["before_min"]) for r in api.get_("/api/reminders")),
        "timer": focus["entry"] and (focus["entry"]["task_id"], focus["entry"]["started_at"], focus["entry"]["block_id"]),
    }


@pytest.mark.parametrize("seed", range(int(os.environ.get("ORBIT_SEEDS", "25"))))
def test_undo_returns_everything(api, seed):
    rnd = random.Random(seed)
    now = datetime(2027, 1, 18, 8, tzinfo=TZ)
    api.at(now.isoformat())
    ids = []
    for i in range(3):
        t = api.post_("/api/tasks", {
            "title": f"Дело {i}", "due_date": f"2027-01-{rnd.randrange(16, 24)}", "due_time": rnd.choice((None, "18:00")), "estimate_min": rnd.choice((15, 60, 120)),
            "rrule": rnd.choice((None, None, "FREQ=DAILY", "FREQ=WEEKLY", "FREQ=WEEKLY;COUNT=2")), "status": rnd.choice(("todo", "doing")),
        })  # fmt: skip
        ids.append(t["id"])
        for n in range(rnd.randrange(3)):
            step = api.post_("/api/tasks", {"title": f"Шаг {n}", "parent_id": t["id"]})
            if rnd.random() < 0.4:
                api.post_(f"/api/tasks/{step['id']}/complete")
        for _ in range(rnd.randrange(3)):
            start = now + timedelta(minutes=15 * rnd.randrange(0, 40))
            api.post_("/api/blocks", {"task_id": t["id"], "start_at": start.isoformat(), "end_at": (start + timedelta(minutes=rnd.choice((15, 60, 90)))).isoformat()})
        if t["due_time"] and rnd.random() < 0.5:
            api.post_("/api/reminders", {"task_id": t["id"], "before_min": 30}) if t["due_date"] >= "2027-01-18" else None
    history = []

    for _ in range(4):
        now += timedelta(minutes=rnd.randrange(2, 100))
        api.at(now.isoformat())
        if rnd.random() < 0.4 and api.get_("/api/focus")["entry"] is None:
            free = [t for t in api.get_("/api/tasks") if not t["parent_id"]]
            if free:
                api.post_("/api/focus/start", {"task_id": rnd.choice(free)["id"]})
                now += timedelta(minutes=rnd.choice((0, 5, 45)))
                api.at(now.isoformat())
        open_ = [t for t in api.get_("/api/tasks") if not t["parent_id"]]
        planned = [b for b in api.get_("/api/blocks", params=SPAN) if b["status"] == "planned"]
        timer = api.get_("/api/focus")["entry"]
        choices = [*(["done", "dropped", "ended", "deleted"] if open_ else []), *(["block", "block and task"] if planned else []), *(["timer"] if timer else [])]
        if not choices:
            return
        action = rnd.choice(choices)
        history.append(action)
        note = f"{seed}: {' → '.join(history)}"
        before = state(api)

        # Do it, and take it back with what the answer has brought.
        if action in ("done", "dropped", "ended"):
            t = rnd.choice(open_)["id"]
            body = {"status": "done"} if action == "done" else {"status": "dropped", "repeat": action == "dropped"}
            api.post_(f"/api/tasks/{t}/reopen", api.post_(f"/api/tasks/{t}/complete", body)["undo"])
        elif action == "deleted":
            api.post_("/api/tasks/restore", api.post_("/api/tasks/bulk-delete", {"ids": [rnd.choice(open_)["id"]]}))
        elif action == "timer":
            out = api.post_("/api/focus/stop", {"complete_task": True})
            api.post_(f"/api/tasks/{out['task_id']}/reopen", out["undo"])
        else:
            b = rnd.choice(planned)["id"]
            out = api.post_(f"/api/blocks/{b}/done", {"complete_task": action == "block and task"})
            api.post_(f"/api/blocks/{b}/reopen", {"undo": out["undo"]})

        after = state(api)
        if action == "timer":  # stopped on purpose: the task goes on, and the time that was measured is true
            for x in (before, after):
                x["tasks"] = [t[:3] + t[4:] for t in x["tasks"]]
                for part in ("timer", "time", "blocks"):
                    x.pop(part)
        for part in before:
            assert after[part] == before[part], f"{part} after {note}"
        if open_ and rnd.random() < 0.6:  # and on with another state
            api.post_(f"/api/tasks/{rnd.choice(open_)['id']}/complete")
