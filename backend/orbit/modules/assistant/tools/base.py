"""What a tool is, and the surroundings it runs in. The same tools serve the language model and the built-in mode."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from functools import cached_property
from typing import Any, Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, model_validator
from sqlalchemy.orm import Session

from orbit.core import clock
from orbit.modules.accounts.models import User
from orbit.modules.accounts.service import prefs as user_prefs
from orbit.modules.notifications.language import Lang, lang
from orbit.modules.study.models import Course
from orbit.modules.work.models import Project

from ..providers.base import ToolSpec, json_schema

# Arguments are often called `date` and `time`, which hides the types of the same name inside a model.
Day = date
Clock = time


class Args(BaseModel):
    """Arguments of a tool. Unknown names are errors, so that a misspelt field is noticed instead of ignored.

    All dates and times are wall-clock values in the user's timezone.
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @model_validator(mode="after")
    def _wall_clock(self):
        for name in self.model_fields_set:
            if isinstance(value := getattr(self, name), time) and value.tzinfo:
                setattr(self, name, value.replace(tzinfo=None))
        return self

    def given(self, *names: str) -> dict[str, Any]:
        """Fields that carry a value. Models often fill optional fields with null, which means "not mentioned" here."""
        return {k: v for k in names or type(self).model_fields if (v := getattr(self, k)) is not None and k in self.model_fields_set}


class ToolError(Exception):
    """A problem the caller can solve: the model by correcting its call, the user by being more precise."""

    def __init__(self, code: str, message: str, **data: Any):
        super().__init__(code)
        self.code, self.message, self.data = code, message, data

    def as_dict(self) -> dict[str, Any]:
        return {"error": self.code, "message": self.message, **self.data}


@dataclass(slots=True)
class Preview:
    """What an action is going to do, in the user's language."""

    title: str
    lines: list[str] = field(default_factory=list)
    danger: bool = False
    # Only adds something: may be applied without asking when the user prefers that.
    additive: bool = False

    def out(self) -> dict[str, Any]:
        return {"title": self.title[:300], "lines": [line[:500] for line in self.lines[:60]], "danger": self.danger}


@dataclass(slots=True)
class Outcome:
    """What an action has done. `undo` is set by tools that know better than the row-by-row record."""

    items: list[dict[str, str]] = field(default_factory=list)
    facts: dict[str, Any] = field(default_factory=dict)
    undo: list[dict[str, Any]] | None = None

    def out(self) -> dict[str, Any]:
        return {"items": self.items, **self.facts}


class Ctx:
    """The user, their settings and the moment, in the forms that tools need."""

    def __init__(self, db: Session, user: User):
        self.db, self.user = db, user
        self.prefs = user_prefs(user)
        self.tz: ZoneInfo = clock.zone(self.prefs.timezone)
        self.now: datetime = clock.now().astimezone(self.tz)
        self.today: date = self.now.date()
        self.text: Lang = lang(self.prefs.locale)

    def pick(self, ru: str, en: str) -> str:
        return self.text.pick(ru, en)

    def at(self, day: date, t: time) -> datetime:
        return clock.at(day, t.replace(tzinfo=None), self.tz)

    def local(self, moment: datetime) -> datetime:
        return moment.astimezone(self.tz)

    def bounds(self, first: date, days: int = 1) -> tuple[datetime, datetime]:
        return self.at(first, time.min), self.at(first + timedelta(days=days), time.min)

    @cached_property
    def groups(self) -> dict[uuid.UUID, str]:
        """Names of courses and projects by id."""
        rows = self.db.query(Course.id, Course.title).filter(Course.user_id == self.user.id).all()
        rows += self.db.query(Project.id, Project.title).filter(Project.user_id == self.user.id).all()
        return {id_: title for id_, title in rows}

    def group(self, row: Any) -> str:
        """The course or project something belongs to."""
        return self.groups.get(row.course_id) or self.groups.get(row.project_id) or ""

    def when(self, start: datetime, end: datetime, all_day: bool = False) -> str:
        """`ср, 20 января, 15:00–16:00`"""
        a, b = self.local(start), self.local(end)
        day = self.text.day(a.date(), self.today)
        return day if all_day else f"{day}, {self.text.span(a, b)}"


class Unit:
    """The session as endpoint functions see it when a tool reuses them: an action is one transaction, so a commit
    inside of it is only a flush."""

    def __init__(self, db: Session):
        self._db = db

    def commit(self) -> None:
        self._db.flush()

    def __getattr__(self, name: str) -> Any:
        return getattr(self._db, name)


@dataclass(frozen=True, slots=True)
class Tool:
    name: str
    kind: Literal["read", "write"]
    description: str
    args: type[Args]
    label: tuple[str, str]  # shown while it runs, in Russian and English
    read: Callable[[Ctx, Any], dict[str, Any]] | None = None
    # Checks the arguments, replaces references by ids and describes the change without making it.
    preview: Callable[[Ctx, Any], Preview] | None = None
    run: Callable[[Ctx, Any], Outcome] | None = None

    def spec(self) -> ToolSpec:
        return ToolSpec(self.name, " ".join(self.description.split()), json_schema(self.args))


REGISTRY: dict[str, Tool] = {}


def reads(name: str, args: type[Args], label: tuple[str, str], description: str):
    def register(fn: Callable[[Ctx, Any], dict[str, Any]]):
        REGISTRY[name] = Tool(name, "read", description, args, label, read=fn)
        return fn

    return register


def writes(name: str, args: type[Args], label: tuple[str, str], description: str):
    """Registers a pair of functions, given as a class with `preview` and `run`."""

    def register(cls: Any):
        REGISTRY[name] = Tool(name, "write", description, args, label, preview=cls.preview, run=cls.run)
        return cls

    return register


# --- small formatting helpers shared by tools ------------------------------------------------------


def short(id_: uuid.UUID) -> str:
    """Enough of an id to be unique within a workspace; long ones cost tokens and invite typing errors."""
    return str(id_)[:8]


def made(kind: str, row: Any) -> dict[str, str]:
    return {"type": kind, "id": str(row.id), "title": row.title}


def headline(ctx: Ctx, ru: str, en: str, names: list[str]) -> str:
    """`Новые задачи: Черновик, Чистовик и ещё 2`. A decided action is shown by its title alone, so it has to say what it
    was about."""
    shown = ", ".join(names[:2])
    more = len(names) - 2
    return f"{ctx.pick(ru, en)}: {shown}" + (ctx.pick(f" и ещё {more}", f" and {more} more") if more > 0 else "")


def quoted(title: str) -> str:
    return f"«{title}»"


def dots(*parts: str | None) -> str:
    return " · ".join(p for p in parts if p)


def compact(value: Any) -> Any:
    """Drop empty fields from what the model reads."""
    if isinstance(value, dict):
        return {k: c for k, v in value.items() if (c := compact(v)) not in (None, "", [], {})}
    if isinstance(value, list):
        return [compact(v) for v in value]
    return value
