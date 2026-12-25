"""Where a series goes when one of its days is moved."""

from __future__ import annotations

from datetime import datetime, timedelta
from itertools import islice

import pytest

from orbit.core.rrules import (
    _local_until,
    _series,
    anchored,
    as_elsewhere,
    comes_apart,
    dated,
    moved,
    parted,
    same_rhythm,
)

TZ = "Asia/Almaty"


def at(text: str) -> datetime:
    return datetime.fromisoformat(f"2027-{text}" if len(text) < 14 else text)


def dates(rule: str, start: datetime, n: int = 6) -> list[str]:
    return [f"{t:%m-%d %H:%M}" for t in islice(_series(_local_until(rule, TZ), start), n)]


@pytest.mark.parametrize(
    ("rule", "start", "old", "new", "expected"),
    [
        # one day a week goes to another day and time
        ("FREQ=WEEKLY;BYDAY=MO", "01-18T10:00", "02-01T10:00", "02-02T12:00", ["01-19 12:00", "01-26 12:00", "02-02 12:00"]),
        ("FREQ=WEEKLY", "01-18T10:00", "01-25T10:00", "01-24T10:00", ["01-17 10:00", "01-24 10:00"]),
        # of two days only the one that was moved changes, the hour is common to both
        ("FREQ=WEEKLY;BYDAY=MO,WE", "01-18T10:00", "01-20T10:00", "01-21T10:00", ["01-18 10:00", "01-21 10:00", "01-25 10:00", "01-28 10:00"]),
        ("FREQ=WEEKLY;BYDAY=MO,WE", "01-18T10:00", "01-25T10:00", "01-25T15:00", ["01-18 15:00", "01-20 15:00", "01-25 15:00"]),
        ("FREQ=WEEKLY;BYDAY=WE,FR", "01-20T10:00", "01-22T10:00", "01-18T10:00", ["01-18 10:00", "01-20 10:00", "01-25 10:00"]),
        # every second week keeps its weeks, also over the end of one
        ("FREQ=WEEKLY;INTERVAL=2;BYDAY=MO", "01-18T10:00", "02-01T10:00", "01-31T10:00", ["01-17 10:00", "01-31 10:00", "02-14 10:00"]),
        ("FREQ=WEEKLY;INTERVAL=2;BYDAY=WE,FR", "01-20T10:00", "01-22T10:00", "01-25T10:00", ["01-23 10:00", "01-25 10:00", "02-06 10:00", "02-08 10:00"]),
        # where the others could not stay, all go along
        ("FREQ=WEEKLY;BYDAY=MO,WE", "01-18T10:00", "01-25T10:00", "01-27T12:00", ["01-20 12:00", "01-22 12:00", "01-27 12:00", "01-29 12:00"]),
        # days of a month
        ("FREQ=MONTHLY;BYMONTHDAY=25", "01-25T18:00", "01-25T18:00", "01-26T18:00", ["01-26 18:00", "02-26 18:00", "03-26 18:00"]),
        ("FREQ=MONTHLY", "01-25T18:00", "03-25T18:00", "03-26T17:00", ["01-26 17:00", "02-26 17:00", "03-26 17:00"]),
        ("FREQ=MONTHLY;BYMONTHDAY=25", "01-25T18:00", "02-25T18:00", "03-03T18:00", ["02-03 18:00", "03-03 18:00", "04-03 18:00"]),
        ("FREQ=MONTHLY;BYMONTHDAY=3", "01-03T18:00", "03-03T18:00", "02-25T18:00", ["12-25 18:00", "01-25 18:00", "02-25 18:00"]),
        ("FREQ=MONTHLY;BYMONTHDAY=1,15", "01-01T18:00", "01-15T18:00", "01-16T18:00", ["01-01 18:00", "01-16 18:00", "02-01 18:00", "02-16 18:00"]),
        ("FREQ=MONTHLY;BYMONTHDAY=-1", "01-31T18:00", "02-28T18:00", "02-27T18:00", ["01-30 18:00", "02-27 18:00", "03-30 18:00"]),
        ("FREQ=MONTHLY;BYMONTHDAY=-1", "01-31T18:00", "03-31T18:00", "04-01T18:00", ["02-01 18:00", "03-01 18:00", "04-01 18:00", "05-01 18:00"]),
        ("FREQ=MONTHLY;BYMONTHDAY=1", "02-01T18:00", "04-01T18:00", "03-31T18:00", ["01-31 18:00", "02-28 18:00", "03-31 18:00", "04-30 18:00"]),
        ("FREQ=MONTHLY;BYMONTHDAY=1,15", "01-15T18:00", "02-15T18:00", "02-16T18:00", ["01-16 18:00", "02-01 18:00", "02-16 18:00", "03-01 18:00"]),
        # numbered weekdays
        ("FREQ=MONTHLY;BYDAY=3MO", "01-18T18:00", "02-15T18:00", "02-16T18:00", ["01-19 18:00", "02-16 18:00", "03-16 18:00", "04-20 18:00"]),
        ("FREQ=MONTHLY;BYDAY=-1FR", "01-29T18:00", "01-29T18:00", "01-28T18:00", ["01-28 18:00", "02-25 18:00", "03-25 18:00"]),
        ("FREQ=MONTHLY;BYDAY=-1FR", "01-29T18:00", "02-26T18:00", "03-01T18:00", ["02-01 18:00", "03-01 18:00", "04-05 18:00"]),
        ("FREQ=MONTHLY;BYDAY=4MO", "01-25T18:00", "03-22T18:00", "03-29T18:00", ["01-25 18:00", "02-22 18:00", "03-29 18:00", "04-26 18:00"]),
        # said in a way that cannot follow
        ("FREQ=MONTHLY;BYDAY=MO,TU,WE,TH,FR;BYSETPOS=-1", "01-29T18:00", "02-26T18:00", "02-20T18:00", ["01-20 18:00", "02-20 18:00", "03-20 18:00"]),
        # years
        ("FREQ=YEARLY", "2025-05-05T18:00", "05-05T18:00", "06-07T18:00", ["06-07 18:00", "06-07 18:00", "06-07 18:00"]),
        ("FREQ=YEARLY;BYMONTH=5;BYMONTHDAY=5", "2025-05-05T18:00", "05-05T18:00", "05-06T18:00", ["05-06 18:00", "05-06 18:00"]),
    ],
)  # fmt: skip
def test_the_rhythm_follows_the_day_that_was_moved(rule, start, old, new, expected):
    text, first, place = moved(rule, at(start), at(old), at(new), TZ)
    assert dates(text, first, len(expected)) == expected, text
    assert place(at(old)) == at(new)
    assert at(new) in set(islice(_series(text, first), 60)), "what was placed is there"


def test_every_other_day_is_found_again():
    """Changed and cancelled days belong to an occurrence, so each has to know where its own has gone."""
    for rule, start, old, new in [
        ("FREQ=WEEKLY;BYDAY=MO,WE,FR", "01-18T10:00", "01-20T10:00", "01-21T10:00"),
        ("FREQ=WEEKLY;INTERVAL=2;BYDAY=WE,FR", "01-20T10:00", "02-05T10:00", "02-08T10:00"),
        ("FREQ=WEEKLY;INTERVAL=2;BYDAY=WE,FR", "01-20T10:00", "02-05T10:00", "02-06T10:00"),
        ("FREQ=MONTHLY;BYDAY=3MO", "01-18T18:00", "02-15T18:00", "02-16T18:00"),
        ("FREQ=MONTHLY;BYMONTHDAY=25", "01-25T18:00", "02-25T18:00", "03-03T18:00"),
        ("FREQ=DAILY", "01-18T08:00", "01-30T08:00", "01-30T08:30"),
    ]:
        text, first, place = moved(rule, at(start), at(old), at(new), TZ)
        before = list(islice(_series(rule, at(start)), 30))
        assert [place(t) for t in before] == list(islice(_series(text, first), 30)), rule


def test_the_last_days_of_a_month_exist_in_every_month():
    """The rent is due on the 31st, also in February."""
    assert dates("FREQ=MONTHLY", at("01-31T18:00"), 4) == ["01-31 18:00", "02-28 18:00", "03-31 18:00", "04-30 18:00"]
    assert dates("FREQ=MONTHLY;INTERVAL=2;BYMONTHDAY=30;COUNT=3", at("2027-12-30T18:00"), 5) == ["12-30 18:00", "02-29 18:00", "04-30 18:00"]
    assert dates("FREQ=YEARLY", at("2028-02-29T18:00"), 3) == ["02-29 18:00", "02-28 18:00", "02-28 18:00"]
    # Other programs leave such months out, and what comes from them looks as it does there.
    assert dates(as_elsewhere("FREQ=MONTHLY", at("01-31T18:00")), at("01-31T18:00"), 3) == ["01-31 18:00", "03-31 18:00", "05-31 18:00"]
    assert as_elsewhere("FREQ=MONTHLY;BYMONTHDAY=15", at("01-15T18:00")) == "FREQ=MONTHLY;BYMONTHDAY=15"
    # A task takes its date from the one before it, so the rule has to remember the 31st.
    assert dated("FREQ=MONTHLY", at("01-31T18:00")) == "FREQ=MONTHLY;BYMONTHDAY=31" and dated("FREQ=MONTHLY", at("01-15T18:00")) == "FREQ=MONTHLY"
    text, first, place = moved("FREQ=MONTHLY", at("01-27T18:00"), at("03-27T18:00"), at("03-31T18:00"), TZ)
    assert dates(text, first, 3) == ["01-31 18:00", "02-28 18:00", "03-31 18:00"] and place(at("04-27T18:00")) == at("04-30T18:00")


def test_a_number_of_times_still_reaches_the_day_that_was_moved():
    rule = "FREQ=WEEKLY;BYDAY=WE,TH,FR;COUNT=4"  # 21, 22, 27 and 28 January
    text, first, _ = moved(rule, at("01-21T10:00"), at("01-28T10:00"), at("01-30T10:00"), TZ)
    assert at("01-30T10:00") in set(_series(text, first)) and text.startswith("FREQ=WEEKLY;BYDAY=WE,FR,SA;COUNT=")
    same = moved("FREQ=WEEKLY;BYDAY=TU,TH;COUNT=8", at("01-19T10:00"), at("01-21T10:00"), at("01-22T10:00"), TZ)
    assert same[0] == "FREQ=WEEKLY;BYDAY=TU,FR;COUNT=8" and len(dates(same[0], same[1], 20)) == 8


def test_moving_loses_no_day_at_the_end():
    # The end of many series is the very moment of the last occurrence.
    exact = "FREQ=WEEKLY;BYDAY=MO;UNTIL=20270201T050000Z"
    text, first, _ = moved(exact, at("01-18T10:00"), at("01-25T10:00"), at("01-25T14:00"), TZ)
    assert dates(text, first) == ["01-18 14:00", "01-25 14:00", "02-01 14:00"]
    text, first, _ = moved("FREQ=WEEKLY;BYDAY=FR;UNTIL=20270205T185959Z", at("01-22T10:00"), at("02-05T10:00"), at("02-06T10:00"), TZ)
    assert dates(text, first) == ["01-23 10:00", "01-30 10:00", "02-06 10:00"]
    # Where nothing would be lost, the end stays as it was written.
    term = "FREQ=WEEKLY;BYDAY=MO;UNTIL=20270430T185959Z"
    assert moved(term, at("01-18T10:00"), at("01-25T10:00"), at("01-27T10:00"), TZ)[0] == term.replace("MO", "WE")


def test_when_a_weekday_leaves_its_series():
    rule, start, monday = "FREQ=WEEKLY;BYDAY=MO,WE", at("01-18T10:00"), at("01-25T10:00")
    assert not comes_apart(rule, start, monday, at("01-26T10:00")), "Tuesday instead of Monday is the same series"
    assert not comes_apart(rule, start, monday, at("01-25T14:00")), "another hour is meant for both days"
    assert comes_apart(rule, start, monday, at("01-26T14:00")), "Wednesday keeps its hour"
    assert comes_apart(rule, start, monday, at("01-27T10:00")), "there is a class on Wednesday already"
    assert comes_apart("FREQ=WEEKLY;INTERVAL=2;BYDAY=MO,WE", start, at("02-01T10:00"), at("01-31T10:00")), "into a week that is left out"
    assert not comes_apart("FREQ=WEEKLY;BYDAY=MO", start, monday, at("01-26T14:00"))

    mine, others = parted(f"{rule};COUNT=5", start, 0, TZ)
    assert mine == ("FREQ=WEEKLY;BYDAY=MO;COUNT=3", start) and others == ("FREQ=WEEKLY;BYDAY=WE;COUNT=2", at("01-20T10:00"))
    mine, others = parted("FREQ=WEEKLY;INTERVAL=2;BYDAY=MO,WE,FR;UNTIL=20270430T185959Z", at("01-20T10:00"), 0, TZ)
    assert mine == ("FREQ=WEEKLY;INTERVAL=2;BYDAY=MO;UNTIL=20270430T185959Z", at("02-01T10:00"))
    assert dates(*others, 4) == ["01-20 10:00", "01-22 10:00", "02-03 10:00", "02-05 10:00"]
    assert parted("FREQ=WEEKLY;BYDAY=MO", start, 0, TZ) is None


def test_a_new_rhythm_includes_the_day_it_was_chosen_on():
    start = at("01-18T10:00")
    second = anchored("FREQ=WEEKLY;INTERVAL=2;BYDAY=MO", start, at("01-25T10:00"))
    assert second == at("01-25T10:00")
    assert anchored("FREQ=WEEKLY;INTERVAL=2;BYDAY=MO", start, at("02-15T10:00")) == start
    assert anchored("FREQ=WEEKLY;INTERVAL=2;BYDAY=MO", start, at("02-22T10:00")) == at("01-25T10:00")
    assert anchored("FREQ=MONTHLY", start, at("03-01T10:00")) == at("02-01T10:00")
    assert anchored("FREQ=MONTHLY", start, at("05-31T10:00")) == at("01-31T10:00")
    assert anchored("FREQ=WEEKLY;BYDAY=TU,TH", start, at("01-25T10:00")) == start, "Monday is not one of its days any more"


def test_rules_that_differ_only_in_their_end():
    assert same_rhythm("FREQ=WEEKLY;BYDAY=MO,WE;UNTIL=20270430T185959Z", "FREQ=WEEKLY;INTERVAL=1;BYDAY=WE,MO;COUNT=4")
    assert not same_rhythm("FREQ=WEEKLY;BYDAY=MO", "FREQ=WEEKLY;INTERVAL=2;BYDAY=MO")


def test_no_rule_makes_it_fail():
    """Rules come from other calendars too, and some of them say strange things."""
    odd = ["FREQ=WEEKLY;BYDAY=1MO", "FREQ=YEARLY;BYWEEKNO=3;BYDAY=MO", "FREQ=YEARLY;BYYEARDAY=18", "FREQ=MONTHLY;BYDAY=MO;BYMONTHDAY=18,25",
           "FREQ=DAILY;INTERVAL=2;BYDAY=MO,TU", "FREQ=MONTHLY;INTERVAL=3;BYMONTHDAY=18;COUNT=4", "FREQ=YEARLY;BYDAY=3MO;BYMONTH=1"]  # fmt: skip
    for rule in odd:
        start = next(iter(_series(rule, at("01-18T10:00"))))
        for days in (1, -3, 7, 40):
            text, first, place = moved(rule, start, start, start + timedelta(days=days), TZ)
            assert place(start) == start + timedelta(days=days) and start + timedelta(days=days) in set(islice(_series(text, first), 60)), (rule, days, text)
