"""Behavioural tests of the scheduling engine: what a person would consider a sane plan."""

from __future__ import annotations

import itertools
import random
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from orbit.planning.engine import (
    Existing,
    Routine,
    Rules,
    Span,
    Work,
    forecast,
    plan,
    split_minutes,
)

TZ = ZoneInfo("Asia/Almaty")
MON = datetime(2027, 1, 18, 8, 0, tzinfo=TZ)  # a Monday


def rules(**kw) -> Rules:
    windows = {d: [(time(9), time(13)), (time(14), time(20))] for d in range(1, 6)}
    windows[6] = [(time(11), time(17))]
    windows[7] = []
    return Rules(**{"tz": TZ, "windows": windows, **kw})


def at(day: int, h: int, m: int = 0) -> datetime:
    return (MON + timedelta(days=day)).replace(hour=h, minute=m)


def run(work, *, now=MON, days=14, busy=(), routines=(), existing=(), **kw):
    return plan(now=now, days=days, rules=rules(**kw), work=list(work), busy=list(busy), routines=list(routines), existing=list(existing))


def total(p, item):
    return sum((b.end - b.start).total_seconds() / 60 for b in p.blocks if b.item == item)


def assert_valid(p, r: Rules, busy=()):
    """Invariants that must hold for every plan whatever the input."""
    spans = sorted((b.start, b.end) for b in p.blocks)
    for (_, e1), (s2, _) in itertools.pairwise(spans):
        assert e1 <= s2, "blocks overlap"
    for b in p.blocks:
        for s in busy:
            assert b.end <= s.start or b.start >= s.end, f"{b.title} overlaps a commitment"
        if b.kind == "task":
            local = b.start.astimezone(TZ)
            windows = r.windows[local.isoweekday()]
            end = b.end.astimezone(TZ)
            assert any(a <= local.time() and end.time() <= z for a, z in windows), "outside focus windows"


# --- splitting -------------------------------------------------------------------------------------


@pytest.mark.parametrize("total_min", [5, 20, 45, 60, 75, 100, 125, 150, 240, 480, 615])
def test_split_keeps_total_and_limits(total_min):
    sizes = split_minutes(total_min, 60, 90, 25)
    assert sum(sizes) == 5 * -(-total_min // 5)
    assert max(sizes) <= 90
    if total_min >= 50:
        assert min(sizes) >= 25


# --- deadlines -------------------------------------------------------------------------------------


def test_assignment_finishes_before_deadline_with_margin():
    p = run([Work("a", "Homework", 180, due=at(5, 23, 59), deep=True)])
    assert total(p, "a") == 180
    assert not p.unplaced
    assert max(b.end for b in p.blocks) <= at(4, 23, 59)
    assert_valid(p, rules())


def test_exam_preparation_is_spread_over_days():
    p = run([Work("e", "Midterm", 480, due=at(12, 10), spread=True, deep=True)])
    days = [b.start.astimezone(TZ).date() for b in p.blocks]
    assert total(p, "e") == 480
    assert len(set(days)) >= 7, "preparation should return to the subject on many days"
    assert max(days.count(d) for d in set(days)) <= 2


def test_earlier_deadline_wins_when_time_is_scarce():
    busy = [Span(at(d, 9), at(d, 18)) for d in range(0, 5)]
    p = run(
        [Work("late", "Later", 240, due=at(9, 23)), Work("soon", "Sooner", 240, due=at(2, 23))],
        busy=busy, max_focus=120,
    )  # fmt: skip
    assert total(p, "soon") == 240
    assert max(b.end for b in p.blocks if b.item == "soon") <= at(2, 23)
    assert_valid(p, rules(), busy)


def test_sessions_grow_into_free_time_before_giving_up():
    # Three evenings with 90 free minutes each: 240 minutes only fit as three longer sessions.
    busy = [Span(at(d, 9), at(d, 18, 20)) for d in range(0, 5)]
    p = run([Work("a", "A", 240, due=at(2, 23))], busy=busy)
    assert total(p, "a") == 240 and not p.unplaced
    assert_valid(p, rules(), busy)


def test_there_is_a_review_the_day_before_an_exam():
    p = run([Work("e", "Exam", 480, due=at(11, 10), spread=True)])
    assert any(b.start.astimezone(TZ).date() == at(10, 9).date() for b in p.blocks)


def test_impossible_work_is_reported_not_crammed():
    p = run([Work("x", "Huge", 1200, due=at(1, 12))])
    missing = [u for u in p.unplaced if u.item == "x"]
    assert missing and missing[0].reason == "no_time_before_due"
    assert missing[0].minutes + total(p, "x") == 1200
    for d in p.days:
        assert d.focus <= max(d.capacity * 1.25, 1) + 1


def test_overdue_work_is_offered_soon():
    p = run([Work("o", "Late essay", 120, due=MON - timedelta(days=3))])
    assert total(p, "o") == 120
    assert max(b.end for b in p.blocks) <= MON + timedelta(days=4)
    assert p.blocks[0].reasons[0]["code"] == "overdue"


def test_overdue_work_waits_for_a_free_slot_instead_of_forcing_a_rebuild():
    busy = [Span(at(d, 0), at(d, 23, 59)) for d in range(5)]
    p = run([Work("o", "Late essay", 60, due=MON - timedelta(days=3))], busy=busy)
    assert total(p, "o") == 60 and not p.unplaced


def test_due_later_today_uses_the_time_that_is_left():
    p = run([Work("t", "Quiz prep", 60, due=at(0, 12))])
    assert total(p, "t") == 60
    assert p.blocks[0].end <= at(0, 12)


def test_nothing_is_planned_in_the_past_or_before_start_date():
    now = at(0, 15, 7)
    p = run([Work("a", "A", 120, not_before=at(2, 0)), Work("b", "B", 60)], now=now)
    assert all(b.start >= now for b in p.blocks)
    assert min(b.start for b in p.blocks if b.item == "a") >= at(2, 0)


# --- load ------------------------------------------------------------------------------------------


def test_daily_cap_is_respected_for_undated_work():
    p = run([Work(f"t{i}", f"Task {i}", 90) for i in range(30)], max_focus=180)
    assert all(d.focus <= 180 for d in p.days)


def test_undated_work_does_not_displace_deadlines():
    due = Work("due", "Due", 180, due=at(3, 20))
    p = run([due, *[Work(f"u{i}", "Someday", 90, priority=0) for i in range(20)]], max_focus=180)
    assert total(p, "due") == 180


def test_lighter_capacity_after_a_break():
    days = {(MON + timedelta(days=i)).date(): 0.5 for i in range(3)}
    p = run([Work(f"t{i}", "T", 60) for i in range(20)], capacity=days, max_focus=240)
    for d in p.days[:3]:
        assert d.focus <= 120


def test_day_without_windows_stays_free():
    p = run([Work(f"t{i}", "T", 60) for i in range(40)])
    assert not any(b.start.astimezone(TZ).isoweekday() == 7 for b in p.blocks)


# --- dependencies ----------------------------------------------------------------------------------


def test_dependencies_are_ordered_and_inherit_deadlines():
    p = run([
        Work("c", "Deploy", 60, due=at(9, 20), depends_on=("b",)),
        Work("b", "Build", 180, depends_on=("a",)),
        Work("a", "Design", 120),
    ])  # fmt: skip
    end = {k: max(b.end for b in p.blocks if b.item == k) for k in "abc"}
    start = {k: min(b.start for b in p.blocks if b.item == k) for k in "abc"}
    assert end["a"] <= start["b"] and end["b"] <= start["c"]
    assert end["c"] <= at(9, 20)


def test_dependency_cycle_does_not_hang():
    p = run([Work("a", "A", 60, depends_on=("b",)), Work("b", "B", 60, depends_on=("a",)), Work("c", "C", 60)])
    assert {u.item for u in p.unplaced if u.reason == "blocked"} == {"a", "b"}
    assert total(p, "c") == 60


# --- weekly protected time -------------------------------------------------------------------------


def test_weekly_budget_is_protected_under_deadline_pressure():
    steps = [Work(f"s{i}", f"Step {i}", 90, order=i, weekly="camp") for i in range(12)]
    homework = [Work(f"h{i}", "HW", 150, due=at(4 + i, 23)) for i in range(5)]
    p = run([*homework, *steps], weekly_budgets={"camp": 240}, max_focus=300)
    camp = [b for b in p.blocks if b.item.startswith("s")]
    first_week = sum((b.end - b.start).seconds / 60 for b in camp if b.start < at(7, 0))
    assert 180 <= first_week <= 300
    order = [b.item for b in sorted(camp, key=lambda b: b.start)]
    assert order == sorted(order, key=lambda s: int(s[1:]))
    assert not any(u.item.startswith("h") for u in p.unplaced)


def test_roadmap_steps_never_overtake_each_other():
    steps = [Work(f"s{i}", f"Step {i}", 90, order=i, weekly="camp") for i in range(8)]
    busy = [Span(at(d, 9), at(d, 12)) for d in range(14)]
    p = run([*steps, Work("x", "Essay", 300, due=at(5, 23))], weekly_budgets={"camp": 300}, busy=busy)
    seq = [int(b.item[1:]) for b in p.blocks if b.item.startswith("s")]
    assert seq == sorted(seq)


# --- habits ----------------------------------------------------------------------------------------


def test_habit_is_spaced_and_stays_out_of_focus_time():
    p = run([], routines=[Routine("gym", "Gym", 60, per_week=3, window="evening")], days=7)
    days = sorted(b.start.astimezone(TZ).date() for b in p.blocks)
    assert len(days) == 3
    assert all((b - a).days >= 2 for a, b in itertools.pairwise(days))
    assert all(b.start.astimezone(TZ).hour >= 17 for b in p.blocks)


def test_habit_on_fixed_weekdays_and_time():
    p = run([], routines=[Routine("run", "Run", 30, per_week=2, weekdays=(2, 4), fixed=time(8, 0))], days=7)
    assert [b.start.astimezone(TZ).isoweekday() for b in p.blocks] == [2, 4]
    assert all(b.start.astimezone(TZ).time() == time(8, 0) for b in p.blocks)


def test_partial_week_does_not_pile_up_habits():
    friday = at(4, 8)
    p = run([], now=friday, days=3, routines=[Routine("gym", "Gym", 60, per_week=5)])
    assert len(p.blocks) <= 3


# --- stability -------------------------------------------------------------------------------------


def existing_from(p):
    return [Existing(f"id{i}", b.item, b.start, b.end) for i, b in enumerate(p.blocks)]


def sample_work():
    return [
        Work("a", "Essay", 240, due=at(6, 23), group="lit"),
        Work("b", "Lab", 150, due=at(3, 23), group="phys", deep=True),
        Work("c", "Exam", 480, due=at(12, 10), spread=True, group="math", deep=True),
        Work("d", "Read", 60, group="lit", deep=False),
    ]


def test_replanning_without_changes_changes_nothing():
    first = run(sample_work())
    second = run(sample_work(), existing=existing_from(first))
    assert [(b.item, b.start, b.end) for b in first.blocks] == [(b.item, b.start, b.end) for b in second.blocks]
    assert all(b.existing_id for b in second.blocks)


@pytest.mark.parametrize("index", range(8))
def test_new_event_moves_only_what_it_hits(index):
    first = run(sample_work())
    victim = first.blocks[index]
    busy = [Span(victim.start, victim.end)]
    second = plan(now=MON, days=14, rules=rules(), work=sample_work(), busy=busy, existing=existing_from(first), keep=True)
    before = {(b.item, b.start) for b in first.blocks}
    after = {(b.item, b.start) for b in second.blocks}
    assert before - after == {(victim.item, victim.start)}, "one new meeting must not reshuffle the plan"
    assert_valid(second, rules(), busy)


def test_new_urgent_task_is_added_without_touching_the_rest():
    first = run(sample_work())
    work = [*sample_work(), Work("new", "Surprise quiz", 90, due=at(3, 9))]
    second = plan(now=MON, days=14, rules=rules(), work=work, existing=existing_from(first), keep=True)
    assert {(b.item, b.start) for b in first.blocks} <= {(b.item, b.start) for b in second.blocks}
    assert total(second, "new") == 90
    assert_valid(second, rules())


def test_plan_is_reconsidered_when_keeping_it_would_miss_a_deadline():
    r = rules(max_focus=120)
    easy = [Work(f"e{i}", "Easy", 60, due=at(12, 23)) for i in range(8)]
    first = plan(now=MON, days=14, rules=r, work=easy)
    busy = [Span(at(d, 0), at(d, 23, 59)) for d in (2, 3)]
    hard = Work("h", "Urgent", 240, due=at(1, 23))
    second = plan(now=MON, days=14, rules=r, work=[*easy, hard], busy=busy, existing=existing_from(first), keep=True)
    assert total(second, "h") >= 230


def test_only_blocks_in_the_way_of_a_deadline_give_way():
    r = rules(max_focus=120)
    easy = [Work(f"e{i}", "Easy", 60, due=at(13, 23)) for i in range(16)]
    first = plan(now=MON, days=14, rules=r, work=easy)
    hard = Work("h", "Urgent", 240, due=at(2, 23))
    second = plan(now=MON, days=14, rules=r, work=[*easy, hard], existing=existing_from(first), keep=True)
    assert total(second, "h") == 240
    kept = {(b.item, b.start) for b in second.blocks}
    assert all((b.item, b.start) in kept for b in first.blocks if b.start > at(2, 23)), "later days stay untouched"


def test_shrunk_estimate_releases_the_last_sessions():
    first = run([Work("a", "Essay", 240, due=at(8, 23))])
    second = plan(now=MON, days=14, rules=rules(), work=[Work("a", "Essay", 120, due=at(8, 23))], existing=existing_from(first), keep=True)
    assert total(second, "a") == 120
    assert {b.start for b in second.blocks} <= {b.start for b in first.blocks}


def test_displaced_roadmap_step_keeps_the_order_of_steps():
    steps = [Work(f"s{i}", f"Step {i}", 60, order=i, weekly="camp") for i in range(8)]
    kw = {"now": MON, "days": 14, "rules": rules(weekly_budgets={"camp": 240})}
    first = plan(**kw, work=steps)
    busy = [Span(first.blocks[1].start, first.blocks[1].end)]
    second = plan(**kw, work=steps, busy=busy, existing=existing_from(first), keep=True)
    seq = [b.item for b in second.blocks]
    assert seq == sorted(seq)


# --- robustness ------------------------------------------------------------------------------------


def test_daylight_saving_change_keeps_wall_clock_windows():
    tz = ZoneInfo("Europe/Berlin")
    start = datetime(2027, 3, 26, 8, 0, tzinfo=tz)
    r = Rules(tz=tz, windows={d: [(time(9), time(12))] for d in range(1, 8)})
    p = plan(now=start, days=5, rules=r, work=[Work(f"t{i}", "T", 60) for i in range(12)])
    assert p.blocks
    for b in p.blocks:
        assert time(9) <= b.start.astimezone(tz).time() < time(12)


@pytest.mark.parametrize("seed", range(25))
def test_random_inputs_hold_invariants(seed):
    rnd = random.Random(seed)
    work = []
    for i in range(rnd.randint(1, 40)):
        due = at(rnd.randint(-3, 20), rnd.randint(0, 23), rnd.randint(0, 59)) if rnd.random() < 0.7 else None
        deps = tuple(f"w{rnd.randint(0, i - 1)}" for _ in range(rnd.randint(0, 2))) if i and rnd.random() < 0.2 else ()
        work.append(Work(f"w{i}", f"W{i}", rnd.choice([15, 30, 45, 60, 95, 180, 400]), due=due,
                         priority=rnd.randint(0, 3), spread=rnd.random() < 0.2, deep=rnd.choice([True, False, None]),
                         group=rnd.choice(["g1", "g2", None]), depends_on=deps, order=i))  # fmt: skip
    busy = []
    for _ in range(rnd.randint(0, 25)):
        s = at(rnd.randint(0, 13), rnd.randint(6, 22), rnd.choice([0, 20, 45]))
        busy.append(Span(s, s + timedelta(minutes=rnd.choice([30, 75, 180, 600]))))
    routines = [Routine(f"r{i}", "R", rnd.choice([15, 45, 60]), per_week=rnd.randint(1, 7),
                        window=rnd.choice(["any", "morning", "evening"])) for i in range(rnd.randint(0, 3))]  # fmt: skip
    p = run(work, busy=busy, routines=routines)
    assert_valid(p, rules(), busy)
    for w in work:
        lost = sum(u.minutes for u in p.unplaced if u.item == w.id)
        planned = total(p, w.id)
        assert planned + lost >= w.minutes, "work silently disappeared"
        if w.due and w.due > MON:
            assert all(b.end <= w.due for b in p.blocks if b.item == w.id), "planned after its deadline"


def test_large_workspace_is_fast():
    import time as clock

    work = [Work(f"w{i}", "W", 120, due=at(2 + i % 26, 20), group=f"g{i % 6}") for i in range(90)]
    t = clock.perf_counter()
    run(work, days=28)
    assert clock.perf_counter() - t < 2.5


def test_forecast_highlights_busy_weeks():
    work = [Work(f"e{i}", "Exam", 600, due=at(40, 10), spread=True, group="math") for i in range(3)]
    weeks = forecast(now=MON, until=(MON + timedelta(days=60)).date(), rules=rules(), work=work, busy=[])
    peak = max(weeks, key=lambda w: w.demand)
    assert at(14, 0).date() <= peak.week <= at(40, 0).date()
    assert sum(w.demand for w in weeks) == 1800
