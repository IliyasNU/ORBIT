"""Tools that change pages, habits and goals."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from pydantic import Field

from orbit.modules.notifications.language import capital
from orbit.modules.pages import service as pages
from orbit.modules.pages.blocks import markdown_to_blocks
from orbit.modules.rhythm import router as rhythm
from orbit.modules.rhythm.schemas import GoalIn, HabitIn, HabitLogIn, HabitWindow, LinkIn

from . import resolve
from .base import (
    Args,
    Clock,
    Ctx,
    Day,
    Outcome,
    Preview,
    ToolError,
    Unit,
    dots,
    headline,
    made,
    writes,
)


class WritePageArgs(Args):
    markdown: str = Field("", max_length=60_000, description="Content in Markdown.")
    append_to: str | None = Field(None, description="Id or title of an existing page to add the content to. Otherwise a new page is created.")
    title: str = Field("", max_length=300, description="Title of the new page.")
    parent: str | None = Field(None, description="Existing page to put the new one into.")
    course: str | None = None
    project: str | None = None


@writes(
    "write_page", WritePageArgs, ("Пишу страницу", "Writing a page"),
    """Creates a page (notes, summaries, study material) or adds text to the end of an existing one. Existing text is never changed.""",
)  # fmt: skip
class WritePage:
    @staticmethod
    def preview(ctx: Ctx, args: WritePageArgs) -> Preview:
        excerpt = [line for line in args.markdown.splitlines() if line.strip()]
        lines = excerpt[:8] + ([ctx.pick(f"… и ещё строк: {len(excerpt) - 8}", f"… and {len(excerpt) - 8} more lines")] if len(excerpt) > 8 else [])
        if args.append_to:
            page = resolve.page(ctx, args.append_to)
            if page.kind == "database":
                raise ToolError("invalid", "A database has no text of its own.", page=page.title)
            if not excerpt:
                raise ToolError("invalid", "There is nothing to add.")
            args.append_to = str(page.id)
            return Preview(headline(ctx, "Дополнить страницу", "Add to the page", [page.title]), lines, additive=True)
        if not args.title:
            raise ToolError("invalid", "A new page needs a title.")
        for name, find in (("parent", resolve.page), ("course", resolve.course), ("project", resolve.project)):
            if ref := getattr(args, name):
                row = find(ctx, ref)
                setattr(args, name, str(row.id))
                lines.insert(0, ctx.pick("Где: ", "In: ") + row.title)
        return Preview(headline(ctx, "Новая страница", "New page", [args.title]), lines, additive=True)

    @staticmethod
    def run(ctx: Ctx, args: WritePageArgs) -> Outcome:
        blocks = markdown_to_blocks(args.markdown)
        if args.append_to:
            page = resolve.page(ctx, args.append_to)
            pages.save_content(ctx.db, page, [*page.content, *blocks])
            undo = {"op": "page_extended", "id": str(page.id), "blocks": [b["id"] for b in blocks]}
        else:
            ids = {f"{k}_id": uuid.UUID(v) for k in ("parent", "course", "project") if (v := getattr(args, k))}
            page = pages.create_page(ctx.db, ctx.user.id, title=args.title, content=blocks, locale=ctx.text.locale, **ids)
            undo = {"op": "page_created", "id": str(page.id)}
        return Outcome([made("page", page)], undo=[undo])


# --- habits ----------------------------------------------------------------------------------------


class LogHabitArgs(Args):
    habit: str = Field(description="Id or title.")
    date: Day | None = Field(None, description="Today when omitted.")
    status: Literal["done", "skipped", "clear"] = "done"


@writes(
    "log_habit", LogHabitArgs, ("Отмечаю привычку", "Noting a habit"),
    """Notes that a habit was done or deliberately skipped on a day, or clears that note.""",
)  # fmt: skip
class LogHabit:
    @staticmethod
    def preview(ctx: Ctx, args: LogHabitArgs) -> Preview:
        habit = resolve.habit(ctx, args.habit)
        args.habit, args.date = str(habit.id), args.date or ctx.today
        words = {"done": ("сделано", "done"), "skipped": ("пропуск", "skipped"), "clear": ("без отметки", "no note")}
        line = dots(capital(ctx.text.day(args.date, ctx.today)), ctx.pick(*words[args.status]))
        return Preview(headline(ctx, "Отметить привычку", "Note the habit", [habit.title]), [line])

    @staticmethod
    def run(ctx: Ctx, args: LogHabitArgs) -> Outcome:
        habit = resolve.habit(ctx, args.habit)
        body = HabitLogIn(day=args.date or ctx.today, status=None if args.status == "clear" else args.status)
        rhythm.log_habit(habit.id, body, ctx.user, Unit(ctx.db))  # type: ignore[arg-type]
        return Outcome([made("habit", habit)])


class CreateHabitArgs(Args):
    title: str = Field(min_length=1, max_length=160)
    per_week: int = Field(7, ge=1, le=7, description="How many times a week, on any days.")
    weekdays: list[int] = Field(default_factory=list, max_length=7, description="Or fixed days: 1 is Monday, 7 is Sunday.")
    duration_min: int = Field(30, ge=5, le=480)
    window: HabitWindow = "any"
    fixed_time: Clock | None = None
    in_plan: bool = Field(False, description="Reserve calendar time for it.")
    goal: str | None = Field(None, description="Existing goal it serves.")


@writes(
    "create_habit", CreateHabitArgs, ("Готовлю привычку", "Preparing a habit"),
    """Creates a habit: something regular without a deadline. A modest frequency is easier to keep.""",
)  # fmt: skip
class CreateHabit:
    @staticmethod
    def preview(ctx: Ctx, args: CreateHabitArgs) -> Preview:
        goal = ""
        if args.goal:
            row = resolve.goal(ctx, args.goal)
            args.goal, goal = str(row.id), row.title
        codes = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")
        often = (
            ctx.text.rule("FREQ=WEEKLY;BYDAY=" + ",".join(codes[d - 1] for d in sorted(set(args.weekdays)) if 1 <= d <= 7))
            if args.weekdays
            else ctx.pick(f"{ctx.text.count(args.per_week, 'time')} в неделю", f"{ctx.text.count(args.per_week, 'time')} a week")
        )
        at = ctx.text.time(args.fixed_time) if args.fixed_time else None
        line = dots(capital(often), at, ctx.text.duration(args.duration_min), goal, ctx.pick("со временем в плане", "with time in the plan") if args.in_plan else None)
        return Preview(headline(ctx, "Новая привычка", "New habit", [args.title]), [line], additive=True)

    @staticmethod
    def run(ctx: Ctx, args: CreateHabitArgs) -> Outcome:
        body = HabitIn(**args.model_dump(exclude={"goal"}), goal_id=uuid.UUID(args.goal) if args.goal else None)
        return Outcome([made("habit", rhythm.create_habit(body, ctx.user, Unit(ctx.db)))])  # type: ignore[arg-type]


# --- goals -----------------------------------------------------------------------------------------


class CreateGoalArgs(Args):
    title: str = Field(min_length=1, max_length=200)
    why: str = Field("", max_length=5000, description="Why it matters, in the user's words.")
    target_date: Day | None = None
    target_value: float | None = Field(None, description="For goals measured by a number, e.g. 12 books.")
    unit: str = Field("", max_length=30)
    links: list[str] = Field(default_factory=list, max_length=10, description="Existing projects or roadmaps that lead there; progress is taken from them.")


@writes(
    "create_goal", CreateGoalArgs, ("Готовлю цель", "Preparing a goal"),
    """Creates a long-term goal, measured by linked projects or by a number.""",
)  # fmt: skip
class CreateGoal:
    @staticmethod
    def preview(ctx: Ctx, args: CreateGoalArgs) -> Preview:
        rows = [resolve.project(ctx, ref) for ref in args.links]
        args.links = [str(r.id) for r in rows]
        until = ctx.pick("до ", "until ") + ctx.text.date(args.target_date, ctx.today) if args.target_date else None
        amount = f"{ctx.text.number(args.target_value, 2)} {args.unit}".strip() if args.target_value else None
        lines = [line for line in (capital(dots(amount, until)), args.why, *(f"– {r.title}" for r in rows)) if line]
        return Preview(headline(ctx, "Новая цель", "New goal", [args.title]), lines, additive=not rows)

    @staticmethod
    def run(ctx: Ctx, args: CreateGoalArgs) -> Outcome:
        unit: Any = Unit(ctx.db)
        metric = "number" if args.target_value else "linked"
        goal = rhythm.create_goal(GoalIn(**args.model_dump(exclude={"links"}), metric=metric), ctx.user, unit)
        for ref in args.links:
            project = resolve.project(ctx, ref)
            rhythm.link_to_goal(goal.id, LinkIn(type=project.kind, id=project.id), ctx.user, unit)  # type: ignore[arg-type]
        return Outcome([made("goal", goal)])
