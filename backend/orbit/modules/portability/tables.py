"""CSV files of an export, for people and spreadsheets. The complete data is in `orbit.json`."""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Iterator
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from orbit.core import clock
from orbit.core.db import live
from orbit.modules.accounts.preferences import Preferences
from orbit.modules.calendar.models import Event
from orbit.modules.pages.databases import STYLES, csv_line
from orbit.modules.planner.models import TimeEntry
from orbit.modules.rhythm.models import Habit
from orbit.modules.study.models import Course
from orbit.modules.work.models import Milestone, Project, Task

_HEADERS = {
    "tasks": {
        "ru": "Задача|Тип|Статус|Приоритет|Срок|Время|Курс|Проект|Этап|Оценка, мин|Потрачено, мин|Метки|Завершено|Заметки",
        "en": "Task|Kind|Status|Priority|Due|Time|Course|Project|Milestone|Estimate, min|Spent, min|Tags|Completed|Notes",
    },
    "events": {
        "ru": "Событие|Тип|Начало|Окончание|Весь день|Повтор|Место|Курс|Проект|Заметки",
        "en": "Event|Kind|Start|End|All day|Repeats|Location|Course|Project|Notes",
    },
    "time_entries": {
        "ru": "Начало|Окончание|Минуты|Задача|Привычка|Курс|Проект",
        "en": "Start|End|Minutes|Task|Habit|Course|Project",
    },
}
_WORDS = {
    "todo": "к выполнению", "doing": "в работе", "done": "готово", "dropped": "снято", "task": "задача",
    "assignment": "задание", "lab": "лабораторная", "reading": "чтение", "quiz": "тест", "exam": "экзамен",
    "project": "проект", "presentation": "презентация", "step": "шаг", "class": "занятие", "event": "событие",
    "work": "работа", "meeting": "встреча", "personal": "личное", "workout": "тренировка",
}  # fmt: skip
_PRIORITIES = {"ru": ("", "низкий", "средний", "высокий"), "en": ("", "low", "medium", "high")}


class Sheets:
    def __init__(self, db: Session, user_id: uuid.UUID, prefs: Preferences) -> None:
        self.db, self.user_id, self.locale = db, user_id, prefs.locale
        self.style, self.zone = STYLES[prefs.locale], clock.zone(prefs.timezone)

    def _lines(self, name: str, rows: Iterable[Iterable[Any]]) -> Iterator[bytes]:
        yield "\ufeff".encode()
        yield csv_line(_HEADERS[name][self.locale].split("|"), self.style.delimiter)
        for row in rows:
            yield csv_line((self._cell(value) for value in row), self.style.delimiter)

    def _cell(self, value: Any) -> str:
        if value is None:
            return ""
        if isinstance(value, bool):
            return self.style.yes if value else self.style.no
        if isinstance(value, datetime):
            return value.astimezone(self.zone).strftime("%Y-%m-%d %H:%M")
        return str(value)

    def _word(self, code: str) -> str:
        return _WORDS.get(code, code) if self.locale == "ru" else code

    def tasks(self) -> Iterator[bytes]:
        stmt = (
            live(Task, self.user_id)
            .add_columns(Course.title, Project.title, Milestone.title)
            .join(Course, Course.id == Task.course_id, isouter=True)
            .join(Project, Project.id == Task.project_id, isouter=True)
            .join(Milestone, Milestone.id == Task.milestone_id, isouter=True)
            .order_by(Task.due_date.nulls_last(), Task.due_time.nulls_last(), Task.created_at, Task.id)
        )
        return self._lines("tasks", (
            (t.title, self._word(t.kind), self._word(t.status), _PRIORITIES[self.locale][t.priority], t.due_date,
             t.due_time.strftime("%H:%M") if t.due_time else None, course, project, milestone, t.estimate_min,
             t.spent_min, ", ".join(t.tags or []), t.completed_at, t.notes)
            for t, course, project, milestone in self.db.execute(stmt)
        ))  # fmt: skip

    def events(self) -> Iterator[bytes]:
        stmt = (
            live(Event, self.user_id)
            .add_columns(Course.title, Project.title)
            .join(Course, Course.id == Event.course_id, isouter=True)
            .join(Project, Project.id == Event.project_id, isouter=True)
            .order_by(Event.start_at, Event.id)
        )
        return self._lines("events", (
            (e.title, self._word(e.kind), e.start_at, e.end_at, e.all_day, e.rrule, e.location, course, project, e.notes)
            for e, course, project in self.db.execute(stmt)
        ))  # fmt: skip

    def time_entries(self) -> Iterator[bytes]:
        stmt = (
            select(TimeEntry.started_at, TimeEntry.ended_at, TimeEntry.minutes, Task.title, Habit.title, Course.title,
                   Project.title)
            .where(TimeEntry.user_id == self.user_id)
            .join(Task, Task.id == TimeEntry.task_id, isouter=True)
            .join(Habit, Habit.id == TimeEntry.habit_id, isouter=True)
            .join(Course, Course.id == Task.course_id, isouter=True)
            .join(Project, Project.id == Task.project_id, isouter=True)
            .order_by(TimeEntry.started_at, TimeEntry.id)
        )  # fmt: skip
        return self._lines("time_entries", self.db.execute(stmt).tuples())
