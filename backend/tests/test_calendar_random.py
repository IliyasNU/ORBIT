"""Random series, random changes, and what has to be true after each of them."""

from __future__ import annotations

import os
import random
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

TZ = ZoneInfo("Asia/Almaty")
START = datetime(2027, 1, 4, tzinfo=TZ)
WINDOW = {"start": "2026-10-01T00:00:00+05:00", "end": "2027-10-01T00:00:00+05:00"}
DAYS = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")


def random_series(rnd: random.Random, zone: ZoneInfo) -> dict:
    begin = START.replace(tzinfo=zone) + timedelta(days=rnd.randrange(28), hours=rnd.randrange(8, 20), minutes=rnd.choice((0, 30)))
    kind = rnd.choice(("daily", "weekly", "weekly", "weekly", "monthly", "date", "nth"))
    if kind == "daily":
        rule = f"FREQ=DAILY;INTERVAL={rnd.choice((1, 2, 3))}"
    elif kind == "weekly":
        days = sorted({begin.weekday(), *rnd.sample(range(7), rnd.randrange(3))})
        rule = f"FREQ=WEEKLY;INTERVAL={rnd.choice((1, 1, 2))};BYDAY=" + ",".join(DAYS[d] for d in days)
    elif kind == "monthly":
        rule = "FREQ=MONTHLY"
    elif kind == "date":
        rule = f"FREQ=MONTHLY;BYMONTHDAY={begin.day}"
    else:
        rule = f"FREQ=MONTHLY;BYDAY={(begin.day + 6) // 7}{DAYS[begin.weekday()]}"
    rule += rnd.choice(("", f";COUNT={rnd.randrange(4, 9)}", ";UNTIL=20270521T185959Z"))
    return {"title": "Серия", "start_at": begin.isoformat(), "end_at": (begin + timedelta(minutes=rnd.choice((45, 90, 600)))).isoformat(),
            "rrule": rule, "location": "101"}  # fmt: skip


@pytest.mark.parametrize("seed", range(int(os.environ.get("ORBIT_SEEDS", "30"))))
def test_random_changes_keep_the_rest(api, seed):
    rnd = random.Random(seed)
    zone = rnd.choice(("Asia/Almaty", "Europe/Berlin", "America/New_York"))  # with and without a change of the clocks
    api.patch_("/api/me/preferences", {"timezone": zone})
    e = api.post_("/api/events", random_series(rnd, ZoneInfo(zone)))
    seen = lambda rows: [(r["start_at"], r["end_at"], r["title"], r["location"], r["notes"]) for r in rows]  # noqa: E731
    events = lambda: api.get_("/api/events", params=WINDOW)  # noqa: E731
    history = [f"{zone} {e['rrule']}"]

    for step in range(4):
        before = events()
        if not before:
            return
        day = rnd.choice(before)
        url = f"/api/events/{day['id']}"
        action = rnd.choice(("words this", "words all", "words following", "time this", "time all", "time following", "cancel"))
        scope = action.split()[-1]
        at = {"occurrence": day["occurrence"], "scope": scope}
        others = [r for r in before if r is not day]
        history.append(f"{action} on {day['start_at']}")
        note = f"{seed}: " + " → ".join(history)

        if action == "cancel":
            api.delete_(url, params={**at, "scope": "this"})
            assert seen(events()) == seen(others), note
            api.post_(f"{url}/restore", params={"occurrence": day["occurrence"]})
            assert seen(events()) == seen(before), note
        elif action.startswith("words"):
            api.patch_(url, {"location": f"зал {step}"}, params=at)
            after = events()
            assert [(r["start_at"], r["end_at"]) for r in after] == [(r["start_at"], r["end_at"]) for r in before], note
            place = {r["occurrence"]: r["location"] for r in before if r["id"] == day["id"]}
            changed = {r["occurrence"] for r in after if r["occurrence"] in place and r["location"] == f"зал {step}"}
            earlier = {x for x in place if x < day["occurrence"]}
            assert day["occurrence"] in changed, note
            assert scope != "this" or sum(r["location"] == f"зал {step}" for r in after) == 1, note
            assert scope != "following" or not changed & earlier, note
        else:
            by = timedelta(days=rnd.randrange(-2, 3), hours=rnd.randrange(-3, 4))
            start = datetime.fromisoformat(day["start_at"]) + by
            end = datetime.fromisoformat(day["end_at"]) + by
            out = api.patch_(url, {"start_at": start.isoformat(), "end_at": end.isoformat()}, params=at)
            after = events()
            placed = (out["start_at"], out["end_at"])
            assert datetime.fromisoformat(placed[0]) == start and datetime.fromisoformat(placed[1]) == end, note
            assert placed in {(r["start_at"], r["end_at"]) for r in after}, f"what was placed is there: {note}"
            if scope == "this":
                assert sorted(seen(r for r in after if r["occurrence"] != day["occurrence"] or r["id"] != day["id"])) == sorted(seen(others)), note
            if scope == "following":
                earlier = [r for r in before if r["id"] == day["id"] and r["occurrence"] < day["occurrence"]]
                assert {x for x in seen(earlier)} <= {x for x in seen(after)}, note
            if "MONTHLY" not in day["rrule"]:  # not every month has a 31st
                beyond = 0 if "COUNT" in day["rrule"] or "UNTIL" in day["rrule"] else 3  # may have left the window
                assert len(after) >= len(before) - beyond, f"nothing disappears: {note}"
