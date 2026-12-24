"""Tools that change the calendar, the plan and reminders."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta
from typing import Any, Literal

from pydantic import Field, model_validator
from pydantic.json_schema import SkipJsonSchema

from orbit.core.errors import Conflict
from orbit.modules.calendar import router as calendar
from orbit.modules.calendar.schemas import EventIn, EventKind, EventOut, EventPatch, Scope
from orbit.modules.calendar.service import calendar_events
from orbit.modules.notifications import reminders
from orbit.modules.notifications.language import capital
from orbit.modules.planner import router as blocks
from orbit.modules.planner import service as planner
from orbit.modules.planner.models import Proposal
from orbit.modules.planner.schemas import BlockIn, BlockPatch, Intensity, ProposeIn

from . import resolve
from .base import Args, Clock, Ctx, Day, Outcome, Preview, ToolError, Unit, dots, headline, made, writes
from .tasks import Repeating

_SCOPES = {"this": ("Только в этот день", "Only on this day"), "following": ("С этого дня и дальше", "From this day on"), "all": ("Вся серия", "The whole series")}


def _overlaps(ctx: Ctx, start: datetime, end: datetime, besides: uuid.UUID | None = None) -> list[str]:
    """Other commitments at the same time, as a remark for the preview."""
    found = [e for e in calendar_events(ctx.db, ctx.user, start, end) if e.busy and not e.all_day and besides not in (e.id, e.task_id)]
    return [f"{ctx.pick('Пересекается', 'Overlaps')}: {e.title}, {ctx.text.span(ctx.local(e.start_at), ctx.local(e.end_at))}" for e in found[:3]]


# --- events ----------------------------------------------------------------------------------------


class NewEvent(Repeating):
    title: str = Field(min_length=1, max_length=300)
    kind: EventKind = "event"
    date: Day
    start_time: Clock | None = Field(None, description="Omit for an all-day event.")
    end_time: Clock | None = None
    duration_min: int | None = Field(None, ge=5, le=1440, description="Instead of end_time. One hour when both are missing.")
    location: str = Field("", max_length=300)
    notes: str = Field("", max_length=10_000)
    course: str | None = None
    project: str | None = None

    def span(self, ctx: Ctx) -> tuple[datetime, datetime]:
        if self.start_time is None:
            return ctx.bounds(self.date)
        start = ctx.at(self.date, self.start_time)
        if self.end_time is None:
            return start, start + timedelta(minutes=self.duration_min or 60)
        return start, ctx.at(self.date + timedelta(days=self.end_time <= self.start_time), self.end_time)


class CreateEventsArgs(Args):
    events: list[NewEvent] = Field(min_length=1, max_length=40)


@writes(
    "create_events", CreateEventsArgs, ("Готовлю события", "Preparing events"),
    """Adds commitments to the calendar: classes, meetings, shifts, appointments, also repeating ones. Exams and deadlines are tasks
    (create_tasks), working time for a task is a plan block (edit_plan).""",
)  # fmt: skip
class CreateEvents:
    @staticmethod
    def preview(ctx: Ctx, args: CreateEventsArgs) -> Preview:
        lines = []
        for e in args.events:
            group = ""
            if e.course:
                course = resolve.course(ctx, e.course)
                e.course, group = str(course.id), course.title
            if e.project:
                project = resolve.project(ctx, e.project)
                e.project, group = str(project.id), project.title
            start, end = e.span(ctx)
            rule = e.rule(ctx)
            name = e.title if len(args.events) > 1 else None
            line = dots(name, group, ctx.when(start, end, e.start_time is None), ctx.text.rule(rule) if rule else None, e.location)
            lines.append(line if name else capital(line))
            if e.start_time:
                lines += _overlaps(ctx, start, end)
        many = len(args.events) > 1
        title = headline(ctx, "Новые события" if many else "Новое событие", "New events" if many else "New event", [e.title for e in args.events])
        return Preview(title, lines, additive=True)

    @staticmethod
    def run(ctx: Ctx, args: CreateEventsArgs) -> Outcome:
        items = []
        for e in args.events:
            start, end = e.span(ctx)
            body = EventIn(
                title=e.title, kind=e.kind, start_at=start, end_at=end, all_day=e.start_time is None, busy=e.start_time is not None,
                rrule=e.rule(ctx), location=e.location, notes=e.notes,
                course_id=uuid.UUID(e.course) if e.course else None, project_id=uuid.UUID(e.project) if e.project else None,
            )  # fmt: skip
            items.append(made("event", calendar.create_event(body, ctx.user, Unit(ctx.db))))  # type: ignore[arg-type]
        return Outcome(items)


class EventRef(Args):
    event: str = Field(description="Id or title.")
    on: Day | None = Field(None, description="Day of the occurrence. The next one when omitted.")
    scope: Scope | None = Field(None, description="For a repeating event: this occurrence (default), it and the following ones, or all.")


class UpdateEventArgs(EventRef):
    title: str | None = Field(None, min_length=1, max_length=300)
    date: Day | None = Field(None, description="New day.")
    start_time: Clock | None = None
    end_time: Clock | None = None
    duration_min: int | None = Field(None, ge=5, le=1440)
    location: str | None = Field(None, max_length=300)
    notes: str | None = Field(None, max_length=10_000)
    kind: EventKind | None = None


def _editable(ctx: Ctx, args: EventRef) -> EventOut:
    """The occurrence that is meant; the arguments then name it exactly, so that approval hits the same one."""
    e = resolve.event(ctx, args.event, args.on)
    if e.task_id:
        raise ToolError("is_a_task", "Exams are tasks: use update_tasks or delete_tasks with this id.", task=str(e.task_id))
    if e.readonly:
        raise ToolError("readonly_event", "This event comes from a subscribed calendar and can only be changed there.", event=e.title)
    args.event, args.on = str(e.id), ctx.local(e.start_at).date()
    args.scope = (args.scope or "this") if e.recurring else "all"
    return e


def _moved(ctx: Ctx, e: EventOut, args: UpdateEventArgs) -> tuple[datetime, datetime]:
    start, end = ctx.local(e.start_at), ctx.local(e.end_at)
    if not (args.date or args.start_time or args.end_time or args.duration_min):
        return start, end
    if e.all_day and args.start_time is None and (args.end_time or args.duration_min):
        raise ToolError("invalid", "This is an all-day event: give a start_time to turn it into one with hours.", event=e.title)
    begin = ctx.at(args.date or start.date(), args.start_time or start.time())
    if args.end_time:
        finish = ctx.at(begin.date(), args.end_time)
        return begin, finish if finish > begin else finish + timedelta(days=1)
    usual = timedelta(hours=1) if _gets_hours(e, args) else end - start
    return begin, begin + (timedelta(minutes=args.duration_min) if args.duration_min else usual)


def _gets_hours(e: EventOut, args: UpdateEventArgs) -> bool:
    return e.all_day and args.start_time is not None


@writes(
    "update_event", UpdateEventArgs, ("Готовлю изменение события", "Preparing a change to an event"),
    """Moves or edits a calendar event, or one occurrence of a repeating one. Mention only what changes.""",
)  # fmt: skip
class UpdateEvent:
    @staticmethod
    def preview(ctx: Ctx, args: UpdateEventArgs) -> Preview:
        e = _editable(ctx, args)
        timed = _gets_hours(e, args)
        if args.scope == "this" and (timed or args.kind not in (None, e.kind)):
            raise ToolError("invalid", "One day of a series can have its own time, title, place and notes. Use scope 'following' or 'all' for this.")
        start, end = _moved(ctx, e, args)
        lines = []
        if (start, end) != (e.start_at, e.end_at):
            lines.append(f"{ctx.when(e.start_at, e.end_at, e.all_day)} → {ctx.when(start, end, e.all_day and not timed)}")
            lines += _overlaps(ctx, start, end, besides=e.id)
        for name, ru, en in (("title", "Название", "Title"), ("location", "Место", "Place"), ("notes", "Заметки", "Notes")):
            value = getattr(args, name)
            if value is not None and value != getattr(e, name):
                lines.append(f"{ctx.pick(ru, en)}: {value or ctx.pick('нет', 'none')}")
        if args.kind and args.kind != e.kind:
            lines.append(f"{ctx.pick('Тип', 'Kind')}: {args.kind}")
        if not lines:
            raise ToolError("nothing_to_change", f"'{e.title}' already is as requested.")
        if e.recurring:
            lines.append(ctx.pick(*_SCOPES[args.scope or "this"]))
        return Preview(headline(ctx, "Изменить событие", "Change the event", [e.title]), lines)

    @staticmethod
    def run(ctx: Ctx, args: UpdateEventArgs) -> Outcome:
        e = resolve.event(ctx, args.event, args.on)
        start, end = _moved(ctx, e, args)
        values = args.given("title", "location", "notes", "kind")
        if (start, end) != (e.start_at, e.end_at):
            values |= {"start_at": start, "end_at": end}
        if _gets_hours(e, args):
            values |= {"all_day": False, "busy": True}
        body = EventPatch(**values)
        out = calendar.update_event(e.id, body, ctx.user, Unit(ctx.db), args.scope or "all", e.occurrence)  # type: ignore[arg-type]
        return Outcome([made("event", out)])


@writes(
    "delete_event", EventRef, ("Готовлю отмену события", "Preparing to cancel an event"),
    """Cancels a calendar event, or one occurrence of a repeating event.""",
)  # fmt: skip
class DeleteEvent:
    @staticmethod
    def preview(ctx: Ctx, args: EventRef) -> Preview:
        e = _editable(ctx, args)
        lines = [ctx.when(e.start_at, e.end_at, e.all_day)]
        if e.recurring:
            lines.append(ctx.pick(*_SCOPES[args.scope or "this"]))
        return Preview(headline(ctx, "Отменить событие", "Cancel the event", [e.title]), lines, danger=True)

    @staticmethod
    def run(ctx: Ctx, args: EventRef) -> Outcome:
        e = resolve.event(ctx, args.event, args.on)
        calendar.delete_event(e.id, ctx.user, Unit(ctx.db), args.scope or "all", e.occurrence)  # type: ignore[arg-type]
        return Outcome([made("event", e)])


# --- plan blocks -----------------------------------------------------------------------------------


class PlanChange(Args):
    action: Literal["add", "move", "remove"]
    item: str = Field(description="Title or id of the task (or habit); to move or remove, also the id of the block itself.")
    on: Day | None = Field(None, description="move, remove: the day the block is on now. The next block when omitted.")
    date: Day | None = Field(None, description="add, move: the new day.")
    start_time: Clock | None = Field(None, description="add, move: the new time.")
    duration_min: int | None = Field(None, ge=10, le=720)

    @model_validator(mode="after")
    def _complete(self):
        if self.action == "add" and (self.date is None or self.start_time is None):
            raise ValueError("add needs date and start_time")
        if self.action == "move" and self.date is None and self.start_time is None and self.duration_min is None:
            raise ValueError("move needs a new date, start_time or duration_min")
        return self


class EditPlanArgs(Args):
    changes: list[PlanChange] = Field(min_length=1, max_length=30)


@writes(
    "edit_plan", EditPlanArgs, ("Готовлю изменения плана", "Preparing changes to the plan"),
    """Adds, moves or removes single blocks of working time in the plan. Such blocks stay where they are put. To plan more than a few
    tasks use build_plan, which considers everything at once.""",
)  # fmt: skip
class EditPlan:
    @staticmethod
    def preview(ctx: Ctx, args: EditPlanArgs) -> Preview:
        lines: list[str] = []
        names: list[str] = []

        def note(name: str, what: str) -> None:
            names.append(name)
            lines.append(f"{name}: {what}" if len(args.changes) > 1 else capital(what))

        for c in args.changes:
            if c.action == "add":
                target = _plannable(ctx, c.item)
                c.item = str(target.id)
                start, end = _new_span(ctx, c, target)
                note(target.title, ctx.when(start, end))
                lines += _overlaps(ctx, start, end)
                continue
            row, out = resolve.block(ctx, c.item, c.on)
            c.item, c.on = str(row.id), ctx.local(row.start_at).date()
            before = ctx.when(row.start_at, row.end_at)
            if c.action == "remove":
                note(out.title, before if len(args.changes) == 1 else f"{ctx.pick('убрать', 'remove')} {before}")
                continue
            start, end = _moved_block(ctx, c, row)
            note(out.title, f"{before} → {ctx.when(start, end)}")
            lines += _overlaps(ctx, start, end)
        kinds = {c.action for c in args.changes}
        titles = {
            "add": ("Добавить в план", "Add to the plan"), "move": ("Перенести в плане", "Move in the plan"),
            "remove": ("Убрать из плана", "Remove from the plan"),
        }  # fmt: skip
        label = titles[kinds.pop()] if len(kinds) == 1 else ("Изменить план", "Change the plan")
        return Preview(headline(ctx, *label, list(dict.fromkeys(names))), lines, additive=all(c.action == "add" for c in args.changes))

    @staticmethod
    def run(ctx: Ctx, args: EditPlanArgs) -> Outcome:
        unit: Any = Unit(ctx.db)
        items = []
        for c in args.changes:
            if c.action == "add":
                target = _plannable(ctx, c.item)
                start, end = _new_span(ctx, c, target)
                field = "habit_id" if hasattr(target, "per_week") else "task_id"
                out = blocks.create_block(BlockIn(**{field: target.id, "start_at": start, "end_at": end}), ctx.user, unit)
            else:
                row, out = resolve.block(ctx, c.item, c.on)
                if c.action == "remove":
                    blocks.delete_block(row.id, ctx.user, unit)
                else:
                    start, end = _moved_block(ctx, c, row)
                    out = blocks.update_block(row.id, BlockPatch(start_at=start, end_at=end), ctx.user, unit)
            items.append(made("block", out))
        return Outcome(items)


def _plannable(ctx: Ctx, ref: str) -> Any:
    try:
        return resolve.task(ctx, ref)
    except ToolError as exc:
        if exc.code != "not_found":
            raise
        try:
            return resolve.habit(ctx, ref)
        except ToolError:
            raise exc from None


def _new_span(ctx: Ctx, c: PlanChange, target: Any) -> tuple[datetime, datetime]:
    start = ctx.at(c.date, c.start_time)  # type: ignore[arg-type]
    usual = getattr(target, "duration_min", None) if hasattr(target, "per_week") else ctx.prefs.planning.block_min
    return start, start + timedelta(minutes=c.duration_min or usual or 60)


def _moved_block(ctx: Ctx, c: PlanChange, row: Any) -> tuple[datetime, datetime]:
    old = ctx.local(row.start_at)
    start = ctx.at(c.date or old.date(), c.start_time or old.time())
    return start, start + (timedelta(minutes=c.duration_min) if c.duration_min else row.end_at - row.start_at)


# --- whole plan ------------------------------------------------------------------------------------


class BuildPlanArgs(Args):
    days: int | None = Field(None, ge=1, le=28, description="How far ahead. The user's usual horizon when omitted.")
    intensity: Intensity = Field("normal", description="light or intense only when the user asks for it.")
    rebuild: bool = Field(False, description="Reconsider every movable block instead of keeping what still works.")
    skip: list[str] = Field(default_factory=list, max_length=50, description="Tasks to leave out.")
    proposal: SkipJsonSchema[str | None] = None


@writes(
    "build_plan", BuildPlanArgs, ("Собираю план", "Building the plan"),
    """Distributes open tasks over the free time of the coming days, or repairs the plan after changes: valid blocks stay where they are.
    The planner respects deadlines, focus windows, events and pinned blocks, so prefer it over placing blocks by hand.""",
)  # fmt: skip
class BuildPlan:
    @staticmethod
    def preview(ctx: Ctx, args: BuildPlanArgs) -> Preview:
        skipped = resolve.tasks(ctx, args.skip)
        args.skip = [str(t.id) for t in skipped]
        body = ProposeIn(
            days=args.days, intensity=args.intensity, trigger="assistant", rebuild=args.rebuild, skip_task_ids=[t.id for t in skipped]
        )
        p = planner.propose(ctx.db, ctx.user, body)
        args.proposal = str(p.id)
        s, text = p.summary, ctx.text
        if not (s["new"] or s["moved"] or s["removed"]) and not p.unplaced:
            raise ToolError("plan_is_fine", "The current plan already covers everything; nothing needs to change.")
        counts = (("new", s["new"], "новых", "new"), ("moved", s["moved"], "перенесено", "moved"), ("removed", len(s["removed"]), "убрано", "removed"))
        lines = [dots(
            f"{text.duration(s['focus_min'])} {ctx.pick('работы', 'of work')}", text.count(s["tasks"], "task"),
            *(f"{ctx.pick(ru, en)}: {n}" for _, n, ru, en in counts if n),
        )]  # fmt: skip
        per_day: dict[date, list[str]] = {}
        for b in p.blocks:
            if b["change"] != "kept":
                start, end = (ctx.local(datetime.fromisoformat(b[k])) for k in ("start_at", "end_at"))
                per_day.setdefault(start.date(), []).append(f"{text.span(start, end)} {b['title']}")
        lines += [f"{text.day(day, ctx.today)}: {'; '.join(rows)}" for day, rows in list(per_day.items())[:7]]
        for u in p.unplaced[:5]:
            lines.append(ctx.pick(f"Не хватает {text.duration(u['minutes'])}: {u['title']}", f"{text.duration(u['minutes'])} short: {u['title']}"))
        title = ctx.pick("Принять план", "Accept the plan") if s["kept"] == 0 else ctx.pick("Обновить план", "Update the plan")
        return Preview(title, lines, additive=bool(s["new"]) and not (s["moved"] or s["removed"]))

    @staticmethod
    def run(ctx: Ctx, args: BuildPlanArgs) -> Outcome:
        p = ctx.db.get(Proposal, uuid.UUID(args.proposal)) if args.proposal else None
        if p is None or p.user_id != ctx.user.id or p.status not in ("draft", "applied"):
            raise Conflict("proposal_closed")
        if p.status == "draft":  # otherwise it was accepted on the plan screen meanwhile
            planner.apply(ctx.db, ctx.user, p)
        facts = {"proposal_id": str(p.id), "applied": p.summary.get("applied", 0), "skipped": p.summary.get("skipped", 0)}
        return Outcome([], facts, undo=[{"op": "plan", "id": str(p.id)}])


# --- reminders -------------------------------------------------------------------------------------


class AddReminderArgs(Args):
    text: str = Field("", max_length=300, description="What to remind of. May be omitted with a task or event.")
    task: str | None = Field(None, description="Remind of this task.")
    event: str | None = Field(None, description="Remind of this calendar event.")
    date: Day | None = None
    time: Clock | None = None
    before_min: int | None = Field(None, ge=0, le=60 * 24 * 60, description="Instead of a moment: this long before the deadline or event. Follows it when it moves.")

    @model_validator(mode="after")
    def _one_moment(self):
        if self.before_min is None and self.time is None:
            raise ValueError("give a time (and date), or before_min together with a task or event")
        if self.before_min is not None and not (self.task or self.event):
            raise ValueError("before_min needs a task or an event")
        if not (self.text or self.task or self.event):
            raise ValueError("give a text, a task or an event")
        return self


@writes(
    "add_reminder", AddReminderArgs, ("Готовлю напоминание", "Preparing a reminder"),
    """Sets a reminder: at a moment, or some time before a deadline or event.""",
)  # fmt: skip
class AddReminder:
    @staticmethod
    def preview(ctx: Ctx, args: AddReminderArgs) -> Preview:
        subject = args.text
        if args.task:
            task = resolve.task(ctx, args.task)
            args.task, subject = str(task.id), subject or task.title
        elif args.event:
            e = resolve.event(ctx, args.event, args.date if args.before_min is not None else None)
            if e.task_id:
                args.task, args.event = str(e.task_id), None
            else:
                args.event = str(e.id)
            subject = subject or e.title
        if args.time and args.date is None:
            args.date = ctx.today + timedelta(days=ctx.at(ctx.today, args.time) <= ctx.now)
        with ctx.db.begin_nested() as trial:  # finds out the moment and whether it is still ahead
            row = _save_reminder(ctx, args)
            at = ctx.local(row.remind_at)
            trial.rollback()
        when = f"{ctx.text.day(at.date(), ctx.today)}, {ctx.text.time(at)}"
        return Preview(headline(ctx, "Напомнить", "Remind", [subject]), [capital(when)], additive=True)

    @staticmethod
    def run(ctx: Ctx, args: AddReminderArgs) -> Outcome:
        row = _save_reminder(ctx, args)
        name = reminders.subjects(ctx.db, [row])[row.id]
        return Outcome([{"type": "reminder", "id": str(row.id), "title": name}], {"at": f"{ctx.local(row.remind_at):%Y-%m-%d %H:%M}"})


def _save_reminder(ctx: Ctx, args: AddReminderArgs) -> Any:
    return reminders.create(
        ctx.db, ctx.user,
        task_id=uuid.UUID(args.task) if args.task else None, event_id=uuid.UUID(args.event) if args.event else None, title=args.text,
        remind_at=ctx.at(args.date or ctx.today, args.time) if args.before_min is None and args.time else None, before_min=args.before_min,
    )  # fmt: skip
