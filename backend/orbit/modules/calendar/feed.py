"""ICS feed of the plan: classes, events, exams, deadlines and focus blocks."""

from __future__ import annotations

from datetime import timedelta

from icalendar import Calendar
from icalendar import Event as IcsEvent
from sqlalchemy import select
from sqlalchemy.orm import Session

from orbit.core import clock
from orbit.core.db import live
from orbit.modules.accounts.models import User
from orbit.modules.accounts.service import prefs as user_prefs
from orbit.modules.planner.models import PlanBlock
from orbit.modules.rhythm.models import Habit
from orbit.modules.study.models import Course
from orbit.modules.work.models import Task

from . import service


def build(db: Session, user: User) -> bytes:
    prefs = user_prefs(user)
    now = clock.now()
    lo, hi = now - timedelta(days=30), now + timedelta(days=180)
    cal = Calendar()
    cal.add("prodid", "-//ORBIT//Plan//RU")
    cal.add("version", "2.0")
    cal.add("x-wr-calname", "ORBIT")
    cal.add("x-wr-timezone", prefs.timezone)
    cal.add("refresh-interval;value=duration", "PT1H")
    courses = {c.id: c.code or c.title for c in db.scalars(live(Course, user.id))}

    def add(uid: str, title: str, start, end, *, location: str = "", busy: bool = True) -> None:
        e = IcsEvent()
        e.add("uid", f"{uid}@orbit")
        e.add("dtstamp", now)
        e.add("summary", title)
        e.add("dtstart", start)
        e.add("dtend", end)
        if location:
            e.add("location", location)
        e.add("transp", "OPAQUE" if busy else "TRANSPARENT")
        cal.add_component(e)

    events = service.calendar_events(db, user, lo, hi)
    for e in events:
        if e.source_id:
            continue  # do not echo other calendars back
        uid = f"event-{e.id}-{e.occurrence:%Y%m%dT%H%M}"
        if e.all_day:
            first = e.start_at.astimezone(clock.zone(prefs.timezone)).date()
            # In whole days: the day of a clock change has 23 or 25 hours.
            days = max(1, round((e.end_at - e.start_at) / timedelta(days=1)))
            add(uid, e.title, first, first + timedelta(days=days), location=e.location, busy=e.busy)
        else:
            add(uid, e.title, e.start_at, e.end_at, location=e.location, busy=e.busy)

    rows = db.execute(
        select(PlanBlock, Task.title, Habit.title)
        .outerjoin(Task, Task.id == PlanBlock.task_id)
        .outerjoin(Habit, Habit.id == PlanBlock.habit_id)
        .where(
            PlanBlock.user_id == user.id, PlanBlock.status.in_(("planned", "done")),
            PlanBlock.end_at > lo, PlanBlock.start_at < hi,
        )
    )  # fmt: skip
    for block, task, habit in rows:
        add(f"block-{block.id}", task or habit or block.title, block.start_at, block.end_at)

    shown = {e.task_id for e in events}
    due = db.scalars(live(Task, user.id).where(Task.status.in_(("todo", "doing")), Task.due_date >= lo.date(), Task.due_date <= hi.date()))
    mark = "Срок" if prefs.locale == "ru" else "Due"
    for t in due:
        if t.id in shown:
            continue
        context = f" · {courses[t.course_id]}" if t.course_id in courses else ""
        add(f"due-{t.id}", f"{mark}: {t.title}{context}", t.due_date, t.due_date + timedelta(days=1), busy=False)
    return cal.to_ical()
