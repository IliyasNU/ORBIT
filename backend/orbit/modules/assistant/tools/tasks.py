"""Tools that change tasks, projects and grades."""

from __future__ import annotations

import uuid
from datetime import date, time, timedelta
from typing import Any, Literal

from pydantic import Field, field_validator
from sqlalchemy import select

from orbit.core.db import live
from orbit.core.rrules import valid_rrule, with_until
from orbit.modules.notifications.language import capital
from orbit.modules.planner.models import PlanBlock
from orbit.modules.study.models import Material
from orbit.modules.study.schemas import MaterialKind
from orbit.modules.work import service as work
from orbit.modules.work.models import Milestone, Task
from orbit.modules.work.schemas import TaskKind
from orbit.nlp.text import fold

from . import resolve
from .base import (
    Args,
    Clock,
    Ctx,
    Day,
    Outcome,
    Preview,
    ToolError,
    dots,
    headline,
    made,
    quoted,
    short,
    writes,
)

Priority = Literal["none", "low", "medium", "high"]
_PRIORITIES = ("none", "low", "medium", "high")
_PRIORITY_NAMES = (("без приоритета", "no priority"), ("низкий", "low"), ("средний", "medium"), ("высокий", "high"))
_STATUS_NAMES = {"todo": ("к работе", "to do"), "doing": ("в работе", "in progress"), "done": ("готово", "done"), "dropped": ("больше не нужно", "not needed any more"),
                 "skipped": ("пропустить этот раз", "skip this time")}  # fmt: skip

_WINDOWS = {"any": ("любое", "any"), "morning": ("утро", "morning"), "day": ("день", "afternoon"), "evening": ("вечер", "evening")}

REPEAT = Field(None, max_length=300, description="RFC 5545 rule, e.g. FREQ=WEEKLY;BYDAY=MO,WE")
MINUTES = Field(None, ge=5, le=10_000)


class Repeating(Args):
    repeat: str | None = REPEAT
    repeat_until: Day | None = Field(None, description="Last day of the repetition.")

    @field_validator("repeat")
    @classmethod
    def _valid(cls, v: str | None) -> str | None:
        return valid_rrule(v)

    def rule(self, ctx: Ctx) -> str | None:
        if self.repeat and self.repeat_until:
            return with_until(self.repeat, ctx.at(self.repeat_until, time(23, 59, 59)))
        return self.repeat


# --- creating --------------------------------------------------------------------------------------


class NewTask(Repeating):
    title: str = Field(min_length=1, max_length=500, description="Short, without the date, course or duration.")
    kind: TaskKind = "task"
    due_date: Day | None = Field(None, description="Deadline; for exams and quizzes the day of the exam itself.")
    due_time: Clock | None = None
    duration_min: int | None = Field(None, ge=5, le=1440, description="Only exams and quizzes: how long the exam lasts.")
    estimate_min: int | None = Field(None, ge=5, le=10_000, description="Work it needs; for exams the preparation.")
    start_date: Day | None = Field(
        None, description="Do not plan it before this day. For an errand that belongs to one certain day ('call mum on Wednesday') the same as due_date.",
    )  # fmt: skip
    window: Literal["any", "morning", "day", "evening"] = Field("any", description="Part of the day the user has asked for.")
    priority: Priority = "none"
    notes: str = Field("", max_length=20_000)
    location: str = Field("", max_length=200)
    tags: list[str] = Field(default_factory=list, max_length=10)
    course: str | None = Field(None, description="Title, code or id of an existing course.")
    project: str | None = Field(None, description="Title or id of an existing project or roadmap.")
    parent: str | None = Field(None, description="Make it a subtask of this existing task.")
    after: list[str] = Field(default_factory=list, max_length=20, description="Tasks that have to be finished first: existing ones, or titles from this call.")
    subtasks: list[str] = Field(default_factory=list, max_length=50, description="Titles of small steps inside the task.")


class CreateTasksArgs(Args):
    tasks: list[NewTask] = Field(min_length=1, max_length=50)


def task_line(
    ctx: Ctx, title: str, *, due: date | None, at: time | None, estimate: int | None, group: str = "", rule: str | None = None, on_day: bool = False
) -> str:  # fmt: skip
    when = ("" if on_day else ctx.pick("срок ", "due ")) + ctx.text.due(due, at, ctx.today) if due else None
    return dots(title, group, when, ctx.text.duration(estimate) if estimate else None, ctx.text.rule(rule) if rule else None)


@writes(
    "create_tasks", CreateTasksArgs, ("Готовлю задачи", "Preparing tasks"),
    """Creates tasks, assignments, exams or steps, with subtasks and dependencies. Put everything that belongs together into one
    call. Use create_events for things that merely happen at a time, and create_project for a new project or roadmap.""",
)  # fmt: skip
class CreateTasks:
    @staticmethod
    def preview(ctx: Ctx, args: CreateTasksArgs) -> Preview:
        existing = dict(ctx.db.execute(live(Task, ctx.user.id).where(Task.status.in_(work.OPEN)).with_only_columns(Task.title, Task.due_date)).tuples().all())
        known = {fold(t): due for t, due in existing.items()}
        titles = {fold(t.title) for t in args.tasks}
        lines = []
        for t in args.tasks:
            group = _resolve_places(ctx, t)
            t.after = [a if fold(a) in titles - {fold(t.title)} else str(resolve.task(ctx, a).id) for a in t.after]
            name = t.title if len(args.tasks) > 1 else ""
            if line := task_line(ctx, name, due=t.due_date, at=t.due_time, estimate=t.estimate_min, group=group, rule=t.rule(ctx), on_day=t.kind == "task" and t.due_date == t.start_date):
                lines.append(line if name else capital(line))
            t.subtasks = [s for s in t.subtasks if s]
            lines += [f"– {s}" for s in t.subtasks]
            if fold(t.title) in known and known[fold(t.title)] == t.due_date:
                lines.append(ctx.pick("Такая задача уже есть", "There is such a task already"))
        many = len(args.tasks) > 1
        title = headline(ctx, "Новые задачи" if many else "Новая задача", "New tasks" if many else "New task", [t.title for t in args.tasks])
        return Preview(title, lines, additive=True)

    @staticmethod
    def run(ctx: Ctx, args: CreateTasksArgs) -> Outcome:
        made_here: dict[str, Task] = {}
        rows = []
        for t in args.tasks:
            row = work.create_task(ctx.db, ctx.user, _task_values(ctx, t))
            made_here[fold(t.title)] = row
            rows.append(row)
            for s in t.subtasks:
                work.create_task(ctx.db, ctx.user, {"title": s[:500], "parent_id": row.id, "kind": "task"})
        for t, row in zip(args.tasks, rows, strict=True):
            if t.after:
                wanted = [made_here[fold(a)].id if fold(a) in made_here else resolve.task(ctx, a).id for a in t.after]
                work.set_dependencies(ctx.db, ctx.user, row, wanted)
        return Outcome([made("task", r) for r in rows])


def _resolve_places(ctx: Ctx, t: NewTask) -> str:
    """Replace names of the course, project and parent by ids; returns the name to show."""
    names = []
    if t.course:
        course = resolve.course(ctx, t.course)
        t.course = str(course.id)
        names.append(course.title)
    if t.project:
        project = resolve.project(ctx, t.project)
        t.project = str(project.id)
        names.append(project.title)
    if t.parent:
        parent = resolve.task(ctx, t.parent)
        t.parent = str(parent.id)
        names.append(ctx.pick("подзадача: ", "subtask of ") + quoted(parent.title))
    return " · ".join(names)


def _task_values(ctx: Ctx, t: NewTask) -> dict[str, Any]:
    values = t.model_dump(include={"title", "kind", "due_date", "due_time", "duration_min", "estimate_min", "start_date", "window", "notes", "location"})
    refs = {"course_id": t.course, "project_id": t.project, "parent_id": t.parent}
    return {
        **values,
        **{k: uuid.UUID(v) for k, v in refs.items() if v},
        "tags": [tag.lstrip("#")[:60] for tag in t.tags if tag.strip("# ")],
        "priority": _PRIORITIES.index(t.priority),
        "rrule": t.rule(ctx),
    }


# --- changing --------------------------------------------------------------------------------------


class TaskChange(Repeating):
    task: str = Field(description="Id or title.")
    status: Literal["todo", "doing", "done", "dropped", "skipped"] | None = Field(
        None, description="done finishes it, dropped lets it go for good, skipped lets go of this time only of a repeating task, todo reopens it."
    )
    title: str | None = Field(None, min_length=1, max_length=500)
    due_date: Day | None = None
    due_time: Clock | None = None
    estimate_min: int | None = MINUTES
    start_date: Day | None = None
    window: Literal["any", "morning", "day", "evening"] | None = Field(None, description="Part of the day the user has asked for.")
    priority: Priority | None = None
    notes: str | None = Field(None, max_length=20_000, description="Replaces the notes; use add_notes to keep them.")
    add_notes: str | None = Field(None, max_length=20_000)
    course: str | None = None
    project: str | None = None
    tags: list[str] | None = Field(None, max_length=20)
    after: list[str] | None = Field(None, max_length=20, description="Replaces the tasks that have to be finished first.")
    spent_min: int | None = Field(None, ge=1, le=1440, description="Also log this much time as just spent on it.")
    clear: list[Literal["due_date", "due_time", "estimate_min", "start_date", "course", "project", "repeat"]] = Field(
        default_factory=list, description="Fields to empty."
    )


class UpdateTasksArgs(Args):
    changes: list[TaskChange] = Field(min_length=1, max_length=50)


_COLUMNS = {"course": "course_id", "project": "project_id", "repeat": "rrule"}


@writes(
    "update_tasks", UpdateTasksArgs, ("Готовлю изменения задач", "Preparing changes to tasks"),
    """Changes existing tasks: marks them as done, moves deadlines, edits any field. Several tasks go into one call. Mention only
    what changes. To move planned working time rather than a deadline use edit_plan.""",
)  # fmt: skip
class UpdateTasks:
    @staticmethod
    def preview(ctx: Ctx, args: UpdateTasksArgs) -> Preview:
        lines, names, freed = [], [], 0
        done = all(c.status == "done" and not c.given("title", "due_date", "due_time", "estimate_min", "priority", "notes") for c in args.changes)
        for c in args.changes:
            task = resolve.task(ctx, c.task)
            c.task = str(task.id)
            facts = _describe_change(ctx, task, c)
            if not facts:
                raise ToolError("nothing_to_change", f"'{task.title}' already is as requested.", task=short(task.id))
            names.append(task.title)
            if done:
                lines.append(dots(task.title if len(args.changes) > 1 else None, ctx.group(task)))
            elif len(args.changes) > 1:
                lines.append(f"{task.title}: {', '.join(facts)}")
            else:
                lines += [capital(f) for f in facts]
            if c.status in ("done", "dropped", "skipped"):
                freed += _planned_ahead(ctx, task)
        if freed:
            lines.append(ctx.pick(f"В плане освободится {ctx.text.duration(freed)}", f"Frees {ctx.text.duration(freed)} in the plan"))
        many = len(names) > 1
        if done:
            title = headline(ctx, "Отметить готовым", "Mark as done", names)
        else:
            title = headline(ctx, "Изменить задачи" if many else "Изменить задачу", "Change tasks" if many else "Change the task", names)
        return Preview(title, [line for line in lines if line])

    @staticmethod
    def run(ctx: Ctx, args: UpdateTasksArgs) -> Outcome:
        rows, facts = [], {}
        for c in args.changes:
            task = resolve.task(ctx, c.task)
            if c.spent_min:
                work.log_time(ctx.db, ctx.user, task_id=task.id, start=ctx.now - timedelta(minutes=c.spent_min), end=ctx.now, source="manual")
            values = _changed_values(ctx, task, c)
            status = values.pop("status", None)
            if values:
                work.update_task(ctx.db, ctx.user, task, values)
            if status in ("done", "skipped"):
                out = work.complete(ctx.db, ctx.user, task, "done" if status == "done" else "dropped")
                if out.next_task:
                    facts["next_due"] = str(out.next_task.due_date)
            elif status:
                work.update_task(ctx.db, ctx.user, task, {"status": status})
            rows.append(task)
        return Outcome([made("task", t) for t in rows], facts)


def _changed_values(ctx: Ctx, task: Task, c: TaskChange) -> dict[str, Any]:
    values = c.given("status", "title", "due_date", "due_time", "estimate_min", "start_date", "window", "notes", "tags")
    if c.priority is not None:
        values["priority"] = _PRIORITIES.index(c.priority)
    if c.add_notes:
        values["notes"] = "\n\n".join(filter(None, (task.notes, c.add_notes)))
    if c.course:
        values["course_id"] = resolve.course(ctx, c.course).id
    if c.project:
        values["project_id"] = resolve.project(ctx, c.project).id
    if c.repeat:
        values["rrule"] = c.rule(ctx)
    if c.after is not None:
        values["depends_on"] = [resolve.task(ctx, a).id for a in c.after]
    for name in c.clear:
        values[_COLUMNS.get(name, name)] = None
        if name == "due_date":
            values["due_time"] = None
    return values


def _describe_change(ctx: Ctx, task: Task, c: TaskChange) -> list[str]:
    """`срок: 22 января → 25 января`, one phrase per change; also turns names into ids."""
    if c.course:
        c.course = str(resolve.course(ctx, c.course).id)
    if c.project:
        c.project = str(resolve.project(ctx, c.project).id)
    if c.after is not None:
        c.after = [str(resolve.task(ctx, a).id) for a in c.after]
    values, text = _changed_values(ctx, task, c), ctx.text
    out = []

    def fact(name: str, ru: str, en: str, old: str, new: str) -> None:
        if name in values and old != new:
            out.append(f"{ctx.pick(ru, en)}: {old} → {new}" if old else f"{ctx.pick(ru, en)}: {new}")

    empty = ctx.pick("нет", "none")
    if "status" in values and values["status"] != task.status:
        out.append(ctx.pick(*_STATUS_NAMES[values["status"]]))
    fact("title", "название", "title", quoted(task.title), quoted(values.get("title", "")))
    if "due_date" in values or "due_time" in values:
        day, at = values.get("due_date", task.due_date), values.get("due_time", task.due_time)
        values["due"] = day
        old = text.due(task.due_date, task.due_time, ctx.today) if task.due_date else ""
        fact("due", "срок", "due", old, text.due(day, at, ctx.today))
    for name, ru, en in (("estimate_min", "оценка", "estimate"),):
        old, new = getattr(task, name), values.get(name)
        fact(name, ru, en, text.duration(old) if old else "", text.duration(new) if new else empty)
    new_priority = ctx.pick(*_PRIORITY_NAMES[values["priority"]]) if "priority" in values else ""
    fact("priority", "приоритет", "priority", ctx.pick(*_PRIORITY_NAMES[task.priority]) if task.priority else "", new_priority)
    fact("start_date", "не раньше", "not before", text.date(task.start_date, ctx.today) if task.start_date else "",
         text.date(values["start_date"], ctx.today) if values.get("start_date") else empty)  # fmt: skip
    if values.get("window") == task.window:
        del values["window"]
    fact("window", "время дня", "time of day", ctx.pick(*_WINDOWS[task.window]) if task.window != "any" else "", ctx.pick(*_WINDOWS[values.get("window", "any")]))
    for column, ru, en in (("course_id", "курс", "course"), ("project_id", "проект", "project")):
        fact(column, ru, en, ctx.groups.get(getattr(task, column), ""), ctx.groups.get(values.get(column), empty))
    fact("rrule", "повтор", "repeats", text.rule(task.rrule) if task.rrule else "", text.rule(values["rrule"]) if values.get("rrule") else empty)
    fact("tags", "метки", "tags", ", ".join(task.tags), ", ".join(values.get("tags") or []) or empty)
    if "notes" in values and values["notes"] != task.notes:
        out.append(ctx.pick("дополнить заметки" if c.add_notes else "новые заметки", "add to the notes" if c.add_notes else "new notes"))
    if "depends_on" in values:
        names = [quoted(ctx.db.get_one(Task, i).title) for i in values["depends_on"]]
        out.append(ctx.pick("после: ", "after: ") + (", ".join(names) or empty))
    if c.spent_min:
        out.append(ctx.pick(f"записать {text.duration(c.spent_min)}", f"log {text.duration(c.spent_min)}"))
    return out


def _planned_ahead(ctx: Ctx, task: Task) -> int:
    rows = ctx.db.scalars(select(PlanBlock).where(PlanBlock.task_id == task.id, PlanBlock.status == "planned", PlanBlock.start_at > ctx.now))
    return sum(int((b.end_at - b.start_at).total_seconds() // 60) for b in rows)


class DeleteTasksArgs(Args):
    tasks: list[str] = Field(min_length=1, max_length=50, description="Ids or titles.")


@writes(
    "delete_tasks", DeleteTasksArgs, ("Готовлю удаление", "Preparing a deletion"),
    """Moves tasks with their subtasks to the trash. Only on an explicit request to delete; finished work is marked as done instead,
    and work that is no longer needed is dropped, both with update_tasks.""",
)  # fmt: skip
class DeleteTasks:
    @staticmethod
    def preview(ctx: Ctx, args: DeleteTasksArgs) -> Preview:
        rows = resolve.tasks(ctx, args.tasks)
        args.tasks = [str(t.id) for t in rows]
        many = len(rows) > 1
        lines = [task_line(ctx, t.title if many else "", due=t.due_date, at=t.due_time, estimate=None, group=ctx.group(t)) for t in rows]
        inside = ctx.db.scalars(live(Task, ctx.user.id).where(Task.parent_id.in_([t.id for t in rows]))).all()
        if inside:
            lines.append(ctx.pick("Вместе с ними: ", "Together with ") + ctx.text.count(len(inside), "subtask"))
        title = headline(ctx, "Удалить задачи" if many else "Удалить задачу", "Delete tasks" if many else "Delete the task", [t.title for t in rows])
        return Preview(title, [line for line in lines if line], danger=True)

    @staticmethod
    def run(ctx: Ctx, args: DeleteTasksArgs) -> Outcome:
        rows = resolve.tasks(ctx, args.tasks)
        items = [made("task", t) for t in rows]
        work.delete_tasks(ctx.db, ctx.user, rows)
        return Outcome(items)


# --- projects and roadmaps -------------------------------------------------------------------------


class NewResource(Args):
    title: str = Field(min_length=1, max_length=300)
    url: str = Field("", max_length=2000, description="Only an address you are sure about.")
    kind: MaterialKind = "link"


class NewStep(Args):
    title: str = Field(min_length=1, max_length=500)
    notes: str = Field("", max_length=10_000, description="What to learn or do, and how to tell that it is finished.")
    estimate_min: int | None = MINUTES
    due_date: Day | None = None
    after: list[str] = Field(default_factory=list, max_length=20, description="Titles of steps in this call that come first. Not needed for simple order.")
    subtasks: list[str] = Field(default_factory=list, max_length=30)
    resources: list[NewResource] = Field(default_factory=list, max_length=15)


class NewMilestone(Args):
    title: str = Field(min_length=1, max_length=200)
    summary: str = Field("", max_length=2000)
    due_date: Day | None = None
    steps: list[NewStep] = Field(default_factory=list, max_length=60)


class CreateProjectArgs(Args):
    kind: Literal["project", "roadmap"] = Field("project", description="roadmap for learning something step by step.")
    title: str = Field(min_length=1, max_length=200)
    summary: str = Field("", max_length=5000)
    start_date: Day | None = None
    due_date: Day | None = None
    weekly_min: int | None = Field(None, ge=0, le=6000, description="Protected time per week, so that urgent work does not push it out.")
    course: str | None = Field(None, description="Existing course it belongs to.")
    goal: str | None = Field(None, description="Existing goal it serves.")
    milestones: list[NewMilestone] = Field(default_factory=list, max_length=30)
    steps: list[NewStep] = Field(default_factory=list, max_length=60, description="Steps outside of milestones.")
    resources: list[NewResource] = Field(default_factory=list, max_length=30)


@writes(
    "create_project", CreateProjectArgs, ("Составляю структуру проекта", "Putting the project together"),
    """Creates a project or a learning roadmap in one go: milestones, steps with estimates, dependencies and learning resources. Steps
    become ordinary tasks that the planner can schedule. Keep steps small enough to finish in one to three sittings.""",
)  # fmt: skip
class CreateProject:
    @staticmethod
    def preview(ctx: Ctx, args: CreateProjectArgs) -> Preview:
        names = []
        if args.course:
            course = resolve.course(ctx, args.course)
            args.course = str(course.id)
            names.append(course.title)
        if args.goal:
            goal = resolve.goal(ctx, args.goal)
            args.goal = str(goal.id)
            names.append(goal.title)
        steps = _all_steps(args)
        titles = {fold(s.title) for s in steps}
        for s in steps:
            for a in s.after:
                if fold(a) not in titles:
                    raise ToolError("not_found", f"Step '{s.title}' comes after '{a}', which is not a step in this call.", query=a)
        text = ctx.text
        total = sum(s.estimate_min or 0 for s in steps)
        resources = len(args.resources) + sum(len(s.resources) for s in steps)
        head = dots(
            *names,
            text.count(len(steps), "step") if steps else None,
            text.duration(total) if total else None,
            text.count(resources, "material") if resources else None,
            ctx.pick("до ", "until ") + text.date(args.due_date, ctx.today) if args.due_date else None,
            ctx.pick(f"{text.duration(args.weekly_min)} в неделю", f"{text.duration(args.weekly_min)} a week") if args.weekly_min else None,
        )
        lines = [head] if head else []
        for i, m in enumerate(args.milestones, 1):
            until = ctx.pick("до ", "until ") + text.date(m.due_date, ctx.today) if m.due_date else None
            lines.append(dots(f"{i}. {m.title}", text.count(len(m.steps), "step") if m.steps else None, until))
            lines += [f"– {s.title}" for s in m.steps]
        lines += [f"– {s.title}" for s in args.steps]
        what = ctx.pick("роадмап" if args.kind == "roadmap" else "проект", args.kind)
        return Preview(headline(ctx, f"Новый {what}", f"New {what}", [args.title]), lines, additive=True)

    @staticmethod
    def run(ctx: Ctx, args: CreateProjectArgs) -> Outcome:
        data = args.model_dump(include={"kind", "title", "summary", "start_date", "due_date", "weekly_min"})
        data |= {"course_id": uuid.UUID(args.course) if args.course else None, "goal_id": uuid.UUID(args.goal) if args.goal else None}
        project = work.create_project(ctx.db, ctx.user, data)
        rows: dict[str, Task] = {}
        for i, m in enumerate(args.milestones):
            stage = Milestone(user_id=ctx.user.id, project_id=project.id, title=m.title, summary=m.summary, due_date=m.due_date, position=float(i + 1))
            ctx.db.add(stage)
            ctx.db.flush()
            for s in m.steps:
                rows[fold(s.title)] = _create_step(ctx, project, s, stage.id)
        for s in args.steps:
            rows[fold(s.title)] = _create_step(ctx, project, s, None)
        for s in _all_steps(args):
            if s.after:
                work.set_dependencies(ctx.db, ctx.user, rows[fold(s.title)], [rows[fold(a)].id for a in s.after])
        _add_resources(ctx, args.resources, project_id=project.id)
        return Outcome([made(project.kind, project)], {"steps": len(rows)})


def _all_steps(args: CreateProjectArgs) -> list[NewStep]:
    return [s for m in args.milestones for s in m.steps] + args.steps


def _create_step(ctx: Ctx, project: Any, s: NewStep, milestone_id: uuid.UUID | None) -> Task:
    values = s.model_dump(include={"title", "notes", "estimate_min", "due_date"})
    kind = "step" if project.kind == "roadmap" else "task"
    row = work.create_task(ctx.db, ctx.user, {**values, "kind": kind, "project_id": project.id, "milestone_id": milestone_id})
    for title in filter(None, s.subtasks):
        work.create_task(ctx.db, ctx.user, {"title": title[:500], "parent_id": row.id, "kind": "task"})
    _add_resources(ctx, s.resources, project_id=project.id, task_id=row.id)
    return row


def _add_resources(ctx: Ctx, resources: list[NewResource], **owner: uuid.UUID) -> None:
    for i, r in enumerate(resources):
        url = r.url if not r.url or r.url.lower().startswith(("http://", "https://")) else f"https://{r.url.lstrip('/')}"
        ctx.db.add(Material(user_id=ctx.user.id, title=r.title, url=url, kind=r.kind, position=float(i + 1), **owner))
    ctx.db.flush()


# --- grades ----------------------------------------------------------------------------------------


class Score(Args):
    item: str = Field(description="A graded task of the course, or a part of the final grade such as participation.")
    score: float = Field(ge=0)
    max_score: float = Field(100, gt=0)


class SetScoresArgs(Args):
    course: str = Field(description="Title, code or id.")
    scores: list[Score] = Field(default_factory=list, max_length=50)
    target_percent: float | None = Field(None, ge=0, le=100, description="New target for the final result.")


@writes(
    "set_scores", SetScoresArgs, ("Готовлю оценки", "Preparing grades"),
    """Records results in a course: scores of assignments and exams, or the result of a part of the grade that has no tasks. Graded work
    is also marked as done.""",
)  # fmt: skip
class SetScores:
    @staticmethod
    def preview(ctx: Ctx, args: SetScoresArgs) -> Preview:
        course = resolve.course(ctx, args.course)
        args.course = str(course.id)
        lines = []
        for s in args.scores:
            row = _graded_item(ctx, course, s.item)
            s.item = str(row.id)
            percent = 100 * s.score / s.max_score
            points = f"{ctx.text.number(s.score, 2)} {ctx.pick('из', 'of')} {ctx.text.number(s.max_score, 2)}"
            name = row.title if isinstance(row, Task) else row.name
            lines.append(f"{name}: {ctx.text.percent(percent)}" + (f" ({points})" if s.max_score != 100 else ""))
        if args.target_percent is not None:
            lines.append(f"{ctx.pick('Цель', 'Target')}: {ctx.text.percent(args.target_percent)}")
        if not lines:
            raise ToolError("nothing_to_change", "Give at least one score or a target.")
        return Preview(ctx.pick(f"Записать результаты: {course.title}", f"Record results: {course.title}"), lines)

    @staticmethod
    def run(ctx: Ctx, args: SetScoresArgs) -> Outcome:
        course = resolve.course(ctx, args.course)
        for s in args.scores:
            row = _graded_item(ctx, course, s.item)
            if isinstance(row, Task):
                work.update_task(ctx.db, ctx.user, row, {"score": s.score, "max_score": s.max_score})
                if row.status in work.OPEN:
                    work.complete(ctx.db, ctx.user, row)
            else:
                row.score_percent = round(100 * s.score / s.max_score, 2)
        if args.target_percent is not None:
            course.target_percent = args.target_percent
        return Outcome([made("course", course)])


def _graded_item(ctx: Ctx, course: Any, ref: str) -> Any:
    parts = {str(c.id): c for c in course.components}
    if ref in parts:
        return parts[ref]
    scored = sorted(((resolve.similarity(ref, c.name), c) for c in course.components), key=lambda s: -s[0])
    tracked = {t.component_id for t in ctx.db.scalars(live(Task, ctx.user.id).where(Task.course_id == course.id))}
    if scored and scored[0][0] >= resolve.ENOUGH and scored[0][1].id not in tracked:
        return scored[0][1]
    return resolve.task(ctx, ref, within=course.id)


