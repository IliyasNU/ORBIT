"""The assistant without a language model: a fixed set of requests in Russian and English.

It is honest about being simple. Every request ends up in the same tools, previews and approvals that a model uses, and
what is not understood gets a few examples that fit the current screen instead of a guess.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, time, timedelta
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select

from orbit.core.db import live
from orbit.core.errors import OrbitError
from orbit.modules.areas.models import Area
from orbit.modules.notifications.language import capital
from orbit.modules.planner.models import PlanBlock
from orbit.modules.study.models import Course
from orbit.modules.study.service import with_short_names
from orbit.modules.work.models import Project, Task
from orbit.nlp.quick_add import QuickAdd, parse_quick_add
from orbit.nlp.text import squash

from .models import Action
from .schemas import ViewIn
from .tools import REGISTRY, Ctx, ToolError, resolve
from .tools.base import Args


@dataclass(slots=True)
class Reply:
    text: str
    calls: list[tuple[str, Args]] = field(default_factory=list)
    understood: bool = True
    certain: bool = True  # False when the request was guessed: then even harmless changes ask first


def _i(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE)


ADDING = ("Вот что добавится:", "This would be added:")
CHANGING = ("Вот что изменится:", "This would change:")


# --- the requests ----------------------------------------------------------------------------------

_HELP = _i(r"^(?:помощь|справка|помоги\w*|команды|что\s+(?:ты\s+)?(?:умеешь|можешь)|привет|здравствуй\w*|добрый\s+\w+|help|hi|hello|hey|what\s+can\s+you\s+do)\b")
_UNDO = _i(r"^(?:отмени(?:ть)?|верни(?:\s+как\s+было)?|undo)(?:\s+(?:последнее(?:\s+\w+)?|это|назад|that|it|the\s+last\s+\w+|last))?$")
_PLAN = _i(
    r"^(?:пожалуйста,?\s+)?(?:(?P<verb>собери|собрать|составь|построй|сделай|распланируй|спланируй|запланируй|обнови|подправь|исправь|почини|перестрой|пересобери|перепланируй)\s+"
    r"(?:мне\s+|мой\s+|новый\s+|заново\s+)*(?:план|день|недел\w+|расписание|задачи)|(?P<en>build|make|create|repair|fix|update|rebuild|redo)\s+(?:me\s+)?(?:my\s+|a\s+|the\s+|new\s+)*(?:plan|schedule)"
    r"|(?P<my>plan)\s+(?:my|the|this|next)\s+(?:day|week|month|tasks))\b"
)
_AGAIN = _i(r"заново|с\s+нуля|перестрой|пересобери|перепланируй|rebuild|redo|from\s+scratch")
_REMIND = _i(r"^(?:напомни(?:ть)?(?:\s+мне)?|поставь\s+напоминание|remind\s+me|set\s+a\s+reminder)\s*:?\s+(?:to\s+|about\s+|о\s+|об\s+|про\s+|что\s+)?(?P<x>.+)$")
_BEFORE = _i(r"(?:^|\s)(?:за\s+(?P<n>\d+|полчаса|полтора)?\s*(?P<unit>час\w*|мин\w*|день|дн\w+|недел\w+)?(?:\s+до(?=\s|$))?|(?P<n2>\d+|an?|half\s+an)\s*(?P<unit2>hours?|minutes?|mins?|days?|weeks?)\s+before)(?=\s|$)")
_DONE = (
    _i(r"^(?:отметь|пометь|mark|set)\s+(?P<x>.+?)(?:\s+(?:как\s+|as\s+)?(?:готов\w*|сделан\w*|выполнен\w*|заверш[её]н\w*|done|completed?|finished))?$"),
    _i(r"^(?:я\s+|уже\s+)*(?:сделал|закончил|завершил|выполнил|сдал|дописал|дочитал|доделал|прош[её]л)[аи]?\s*:?\s+(?P<x>.+)$"),
    _i(r"^(?:готово|done|finished|completed?)\s*[:—–-]?\s*(?:with\s+)?(?P<x>.*)$"),
    _i(r"^i(?:'ve|\s+have)?\s+(?:just\s+)?(?:did|done|finished|completed)\s+(?P<x>.+)$"),
    _i(r"^(?P<x>.+?)\s*[—–:-]?\s+(?:готов[оаы]?|сделан[оаы]?|выполнен[оаы]?|(?:is|are)\s+(?:done|finished|completed?))$"),
)
_MOVE = _i(r"^(?:перенеси|перенести|сдвинь|сдвинуть|передвинь|отложи|отложить|переставь|move|reschedule|postpone|shift|push)\s+(?P<rest>.+)$")
_SPLIT = _i(r"\s+(?=(?:на|до|к|со?|to|by|until|till|on|for)\s)")
_SHIFT = _i(r"^(?:на|by|for)\s+(?P<n>\d+|один|одну|два|две|три|a|an|one|two|three)?\s*(?P<unit>день|дн\w+|недел\w+|час\w*|days?|weeks?|hours?)$")
_DELETE = _i(r"^(?:удали|удалить|убери|отмени|отменить|delete|remove|cancel)\s+(?P<x>.+)$")
_FREE = _i(r"\bсвобод\w*|\bокн[оа]\b|\bокошк\w+|найди\s+время|\bfree\b|\bavailable\b|\bopen\s+slots?\b")
_FOR_LONG = _i(r"\bна\s+(?:(?P<n>\d+(?:[.,]\d+)?\s*)(?=(?:ч|час\w*|мин\w*)\b)|(?=час\b))")
_GRADE_WORDS = _i(r"\bоценк\w*|\bбалл\w*|\bgrades?\b|\bgpa\b|\bmarks\b")
_NEED = _i(r"(?:что|сколько|какой|как)\b.*\b(?:нужн\w+|надо|набрать|получить)\b|\bwhat\b.*\bneed\b|\bhow\s+much\b.*\bneed\b")
_GRADE = _i(r"(?<![\w.])(?:(?P<n>\d{2,3}(?:[.,]\d+)?)\s*(?:%|процент\w*|балл\w*|percent|points)?|(?P<letter>[ABCDАВС][+-]?)|(?P<word>отлично|хорошо|удовлетворительно|пят[её]рк\w*|четв[её]рк\w*|тройк\w*))(?![\w%])")
_TIME = _i(r"сколько\s+(?:времени|часов|я\s+(?:уже\s+)?(?:занимал|работал|учил|потратил|заним)\w*)|(?:how\s+much\s+time|how\s+many\s+hours|time\s+spent|how\s+long\s+did\s+i)")
_FIND = _i(r"^(?:найди|найти|поищи|ищи|поиск|где|find|search(?:\s+for)?|look\s+for|where(?:'s|\s+is|\s+are))\s*:?\s+(?P<x>.+)$")
_ADD = _i(
    r"^(?:добавь|добавить|создай|создать|запиши|записать|запланируй|внеси|новая|новое|add|create|new|schedule|put)\s*:?\s+(?:мне\s+|an?\s+|new\s+|новую\s+|новое\s+)*"
    r"(?:(?P<what>задач[ау]|дело|событие|task|to-?do|event)\s*:?\s+)?(?P<x>.+)$"
)
_DUE = _i(r"\bдедлайн\w*|\bсрок(?:и|ов|ам)?\b|что\s+(?:мне\s+)?(?:нужно\s+|надо\s+)?сда(?:ть|вать)|\bdeadlines?\b|what(?:'s|\s+is)?\s+due|\bdue\s+(?:this|next|soon|today|tomorrow)")
_ASKS = _i(r"^(?:а\s+)?(?:что|чего|какие|какой|какое|какая|как|покажи|расскажи|есть\s+ли|мо[йёи]|расписание|распорядок|планы?|дела|сегодня|завтра|послезавтра|what|what's|whats|show|do\s+i|my|agenda|schedule|today|tomorrow)\b")
_WEEK = _i(r"недел\w*|\bweek\b")
_THIS = _i(r"^(?:эт[ауои]\w*|её|его|это|this|it|that)(?:\s+(?:задач\w+|событи\w+|task|event))?$")
_ABBREVIATED = _i(r"^(?:дз|лр|кр|срсп?|сроп?|идз|ргр|hw)(?!\w)")
_MARKDOWN = re.compile(r"([\\`*_\[\]<>])")

_NUMBERS = {"один": 1, "одну": 1, "a": 1, "an": 1, "one": 1, "два": 2, "две": 2, "two": 2, "три": 3, "three": 3}
# The common 100-point scale; the answer says which threshold was used.
_LETTERS = {"A": 95, "A-": 90, "B+": 85, "B": 80, "B-": 75, "C+": 70, "C": 65, "C-": 60, "D+": 55, "D": 50}
_WORDS = (("отлич", 90), ("пят", 90), ("хорош", 75), ("четв", 75), ("удовл", 50), ("трой", 50))


def respond(ctx: Ctx, text: str, view: ViewIn, conversation_id: uuid.UUID) -> Reply:
    request = squash(text).strip(" .!?…")
    session = _Session(ctx, view, conversation_id)
    for handler in _HANDLERS:
        try:
            # Trying something out must leave no traces; the action itself is prepared by the caller.
            with ctx.db.begin_nested() as trial:
                reply = handler(session, request)
                trial.rollback()
        except ToolError as exc:
            return Reply(_problem(ctx, exc))
        except OrbitError as exc:
            return Reply(_refusal(ctx, exc.code))
        except ValidationError:
            return Reply(ctx.pick("Не получилось разобрать детали. Попробуйте сказать иначе.", "The details are unclear. Please try other words."))
        if reply is not None:
            return reply
    head = ctx.pick("Не получилось понять запрос. Без подключённой модели доступны простые команды, например:", "That was not understood. Without a connected model simple commands work, for example:")
    return Reply(f"{head}\n{examples(ctx, view)}", understood=False)


class _Session:
    """Helpers that the handlers share."""

    def __init__(self, ctx: Ctx, view: ViewIn, conversation_id: uuid.UUID):
        self.ctx, self.view, self.conversation_id = ctx, view, conversation_id
        self.pick, self.text = ctx.pick, ctx.text

    def quick(self, text: str) -> QuickAdd:
        ctx = self.ctx
        courses = ctx.db.execute(live(Course, ctx.user.id).where(Course.archived.is_(False)).with_only_columns(Course.id, Course.title, Course.code, Course.short_name))
        projects = ctx.db.execute(live(Project, ctx.user.id).where(Project.status == "active").with_only_columns(Project.id, Project.title))
        areas = ctx.db.execute(select(Area.id, Area.name).where(Area.user_id == ctx.user.id))
        return parse_quick_add(
            text, now=ctx.now, tz=ctx.tz, locale=ctx.text.locale,
            courses=with_short_names(courses), projects=[tuple(p) for p in projects], areas=[tuple(a) for a in areas],
        )  # fmt: skip

    def look(self, name: str, **args: Any) -> dict[str, Any]:
        tool = REGISTRY[name]
        return tool.read(self.ctx, tool.args(**args))  # type: ignore[misc]

    def change(self, intro: tuple[str, str], name: str, *, certain: bool = True, **args: Any) -> Reply:
        """Check that a change is possible and hand it over for approval."""
        tool = REGISTRY[name]
        call = tool.args(**args)
        tool.preview(self.ctx, call)  # type: ignore[misc]
        return Reply(self.pick(*intro), [(name, call)], certain=certain)

    def period(self, text: str) -> tuple[date, int]:
        """Days a phrase talks about: `завтра`, `в пятницу`, `на этой неделе`, `15 февраля`; today when none is named."""
        q = self.quick(text)
        last = q.start.date() if q.start else q.due_date
        if last is None:
            return self.ctx.today, 7 if _WEEK.search(text) else 1
        first = q.start_date or (self.ctx.today if _WEEK.search(text) else last)
        return first, max(1, min(31, (last - first).days + 1))

    def course_in(self, text: str) -> str | None:
        """A course mentioned anywhere in the text, else the one on the screen."""
        named = self.named_course(text)
        return named or (str(self.view.course_id) if self.view.course_id else None)

    def named_course(self, text: str) -> str | None:
        """The course somebody mentions: usually after "по", else any longer word that names one."""
        stmt = live(Course, self.ctx.user.id).where(Course.archived.is_(False))
        rows = self.ctx.db.execute(stmt.with_only_columns(Course.id, Course.title, Course.code, Course.short_name)).all()
        words = re.findall(r"[\w+-]+", text)
        tail = [i + 1 for i, w in enumerate(words) if w.lower() in ("по", "for", "in", "on")]
        phrases = [" ".join(words[i : i + size]) for i in reversed(tail) for size in (3, 2, 1)]
        phrases += [w for w in words if len(w) >= 4]
        for phrase in filter(None, phrases):
            if len(found := resolve.courses_named(phrase, rows)) == 1:
                return str(found[0].id)
        return None

    def target(self, name: str, day: date | None = None) -> tuple[str, Any]:
        """The task or event somebody means: ("task", Task) or ("event", EventOut)."""
        if _THIS.match(name) or not name:
            if self.view.task_id:
                return "task", resolve.task(self.ctx, str(self.view.task_id))
            raise ToolError("not_found", "Nothing is open on the screen.", query="")
        found: list[tuple[str, Any]] = []
        problems: list[ToolError] = []
        for kind, find in (("task", lambda: resolve.task(self.ctx, name)), ("event", lambda: resolve.event(self.ctx, name, day))):
            try:
                found.append((kind, find()))
            except ToolError as exc:
                problems.append(exc)
        # An exam appears on the calendar but is a task.
        found = [f for f in found if not (f[0] == "event" and f[1].task_id)]
        if not found:
            raise next((p for p in problems if p.code == "ambiguous"), problems[0])
        return max(found, key=lambda f: resolve.similarity(name, f[1].title, self.ctx.group(f[1])))


# --- handlers, in the order in which they are tried ------------------------------------------------


def _help(s: _Session, text: str) -> Reply | None:
    if not _HELP.match(text) or len(text.split()) > 8:
        return None
    head = s.pick(
        "Модель сейчас не подключена, поэтому понимаются простые запросы о расписании, задачах, плане и оценках. Любое изменение сначала показывается. Например:",
        "No model is connected, so simple requests about the schedule, tasks, the plan and grades work. Every change is shown first. For example:",
    )
    return Reply(f"{head}\n{examples(s.ctx, s.view)}")


def _undo(s: _Session, text: str) -> Reply | None:
    if not _UNDO.match(text):
        return None
    stmt = select(Action).where(Action.conversation_id == s.conversation_id, Action.status == "applied")
    last = s.ctx.db.scalar(stmt.order_by(Action.decided_at.desc()).limit(1))
    if last is None:
        return Reply(s.pick("В этом разговоре пока нечего отменять.", "There is nothing to undo in this conversation yet."))
    return Reply(s.pick("Отменить можно кнопкой на карточке: ", "Use the undo button on its card: ") + f"**{_safe(last.preview['title'])}**.")


def _plan(s: _Session, text: str) -> Reply | None:
    if not _PLAN.match(text):
        return None
    first, days = s.period(text)
    until = (first - s.ctx.today).days + days
    if days == 1 and first == s.ctx.today and not re.search(r"сегодня|\bдень\b|\bday\b|today", text, re.IGNORECASE):
        until = 7 if _WEEK.search(text) else 0
    pace = "light" if re.search(r"спокойн|полегче|light|gentle", text, re.IGNORECASE) else "normal"
    try:
        return s.change(
            ("Вот что получается:", "This is what it would look like:"), "build_plan",
            days=min(28, until) or None, rebuild=bool(_AGAIN.search(text)), intensity=pace,
        )  # fmt: skip
    except ToolError as exc:
        if exc.code != "plan_is_fine":
            raise
        return Reply(s.pick("План в порядке, менять нечего.", "The plan is in order; nothing needs to change."))


def _remind(s: _Session, text: str) -> Reply | None:
    m = _REMIND.match(text)
    if not m:
        return None
    wanted, intro = m["x"], ADDING
    if (b := _BEFORE.search(wanted)) and (minutes := _minutes_before(b)):
        kind, row = s.target(re.sub(r"^(?:о|об|про|about|the)\s+", "", (wanted[: b.start()] + " " + wanted[b.end() :]).strip(), flags=re.IGNORECASE))
        return s.change(intro, "add_reminder", **{kind: str(row.id)}, before_min=minutes)
    q = s.quick(wanted)
    day, at = (q.start.date(), q.start.time()) if q.start else (q.due_date, q.due_time)
    if day is None and at is None:
        return Reply(s.pick("Когда напомнить? Например: «напомни позвонить врачу завтра в 10:00».", "When? For example: “remind me to call the doctor tomorrow at 10:00”."))
    return s.change(intro, "add_reminder", text=capital(q.title), date=day, time=at or _USUAL[q.window])


_USUAL = {"any": time(9), "morning": time(9), "day": time(13), "evening": time(19)}


def _minutes_before(m: re.Match[str]) -> int | None:
    number, unit = (m["n"] or m["n2"] or "1").lower(), (m["unit"] or m["unit2"] or "").lower()
    if number == "полчаса" or number.startswith("half"):
        return 30
    if not unit:
        return None
    size = 60 if unit.startswith(("час", "hour")) else 1 if unit.startswith(("мин", "min")) else 10080 if unit.startswith(("недел", "week")) else 1440
    return 90 if number == "полтора" else (int(number) if number.isdigit() else 1) * size


def _done(s: _Session, text: str) -> Reply | None:
    m = next((m for p in _DONE if (m := p.match(text))), None)
    if m is None or (not m["x"] and not s.view.task_id):
        return None
    names = re.split(r"\s*,\s*|\s+(?:и|and)\s+", m["x"]) if re.search(r",|\s(?:и|and)\s", m["x"]) else [m["x"]]
    intro = CHANGING
    try:
        rows = [resolve.task(s.ctx, m["x"])] if len(names) > 1 else [s.target(n)[1] for n in names]
    except ToolError as single:
        try:
            if len(names) > 1:
                rows = [resolve.task(s.ctx, n) for n in names]
            else:
                habit = resolve.habit(s.ctx, m["x"])
                return s.change(intro, "log_habit", habit=str(habit.id))
        except ToolError:
            raise single from None
    rows = [r for r in rows if isinstance(r, Task)]
    if not rows:
        return Reply(s.pick("Событие не нужно отмечать: оно просто проходит.", "An event does not need to be marked; it simply passes."))
    return s.change(intro, "update_tasks", changes=[{"task": str(t.id), "status": "done"} for t in rows])


def _move(s: _Session, text: str) -> Reply | None:
    m = _MOVE.match(text)
    if not m:
        return None
    rest, ctx = m["rest"], s.ctx
    for cut in reversed([c for c in _SPLIT.finditer(rest)]):
        name, when = rest[: cut.start()], rest[cut.end() :]
        shift = _SHIFT.match(when)
        q = s.quick(when)
        day, at = (q.start.date(), q.start.time()) if q.start else (q.due_date, q.due_time)
        if shift:  # "на 2 дня" is a distance, although "в 2 дня" is a time
            day = at = None
        if shift or day or at:
            break
    else:
        return Reply(s.pick("Куда перенести? Например: «перенеси ДЗ 3 на пятницу в 15:00».", "Where to? For example: “move HW 3 to Friday 15:00”."))
    # "перенеси завтрашний матан на пятницу": the day it is on now
    on = s.quick(name).due_date if re.search(r"завтрашн|сегодняшн|tomorrow's|today's", name, re.IGNORECASE) is None else ctx.today + timedelta(days="завтр" in name.lower() or "tomorrow" in name.lower())
    name = re.sub(r"\b(?:завтрашн\w+|сегодняшн\w+|tomorrow's|today's|срок|дедлайн|deadline(?:\s+of)?|блок|block|событие|задачу|task|event)\s+", "", name, flags=re.IGNORECASE).strip()
    kind, row = s.target(name, on if re.search(r"завтрашн|сегодняшн|'s", rest, re.IGNORECASE) else None)
    days, minutes = _shift_of(shift) if shift else (0, 0)
    intro = CHANGING
    if kind == "event":
        old = ctx.local(row.start_at) + timedelta(days=days, minutes=minutes)
        return s.change(intro, "update_event", event=str(row.id), on=ctx.local(row.start_at).date(), date=day or old.date(), start_time=at or old.time())
    deadline = re.search(r"срок|дедлайн|deadline", rest, re.IGNORECASE)
    block = _next_block(ctx, row)
    if block and not deadline and (at or minutes or re.search(r"\bблок|\bblock", rest, re.IGNORECASE) or row.due_date is None):
        old = ctx.local(block.start_at) + timedelta(days=days, minutes=minutes)
        return s.change(intro, "edit_plan", changes=[{"action": "move", "item": str(block.id), "date": day or old.date(), "start_time": at or old.time()}])
    due = day or (row.due_date or ctx.today) + timedelta(days=days)
    return s.change(intro, "update_tasks", changes=[{"task": str(row.id), "due_date": due, **({"due_time": at} if at else {})}])


def _shift_of(m: re.Match[str]) -> tuple[int, int]:
    n = int(m["n"]) if (m["n"] or "").isdigit() else _NUMBERS.get((m["n"] or "a").lower(), 1)
    unit = m["unit"].lower()
    if unit.startswith(("час", "hour")):
        return 0, 60 * n
    return n * (7 if unit.startswith(("недел", "week")) else 1), 0


def _next_block(ctx: Ctx, task: Task) -> PlanBlock | None:
    stmt = select(PlanBlock).where(PlanBlock.task_id == task.id, PlanBlock.status == "planned", PlanBlock.end_at > ctx.now)
    return ctx.db.scalar(stmt.order_by(PlanBlock.start_at).limit(1))


def _delete(s: _Session, text: str) -> Reply | None:
    m = _DELETE.match(text)
    if not m:
        return None
    q = s.quick(m["x"])
    day = q.start.date() if q.start else q.due_date
    name = re.sub(r"^(?:задачу|событие|task|event|the)\s+", "", q.title if day else m["x"], flags=re.IGNORECASE)
    kind, row = s.target(name, day)
    if kind == "event":
        return s.change(CHANGING, "delete_event", event=str(row.id), on=s.ctx.local(row.start_at).date())
    return s.change(CHANGING, "delete_tasks", tasks=[str(row.id)])


def _free(s: _Session, text: str) -> Reply | None:
    if not _FREE.search(text) or _ADD.match(text):
        return None
    first, days = s.period(text)
    # "на 2 часа" names a time elsewhere, but here it can only be a length.
    minutes = s.quick(_FOR_LONG.sub(lambda m: m["n"] or "1 ", text)).estimate_min or 30
    out = s.look("find_free_time", date=first, days=min(days, 14), minutes=minutes, hours="waking")
    lines = []
    for d in out["days"]:
        slots = ", ".join(f"{x['start']}–{x['end']}" for x in d["slots"])
        lines.append(f"- **{capital(s.text.day(date.fromisoformat(d['date']), s.ctx.today))}**: {slots or s.pick('свободных окон нет', 'nothing free')}")
    asked = s.pick(f"Окна от {s.text.duration(minutes)}, с учётом событий и плана:", f"Free for {s.text.duration(minutes)} or more, around events and the plan:")
    return Reply("\n".join([asked, *(lines or [s.pick("Этот день уже прошёл.", "That day has passed.")])]))


def _grades(s: _Session, text: str) -> Reply | None:
    grade = _GRADE.search(text)
    if not (_GRADE_WORDS.search(text) or (_NEED.search(text) and grade)):
        return None
    course = s.course_in(text)
    target, assumed = _target(grade) if _NEED.search(text) and grade else (None, "")
    if target and not course:
        return Reply(s.pick("По какому курсу? Например: «что нужно на 90 по физике».", "In which course? For example: “what do I need for 90 in Physics”."))
    rows = s.look("get_grades", course=course, target_percent=target)["courses"]
    if not rows:
        return Reply(s.pick("Курсов пока нет, поэтому и оценок тоже.", "There are no courses yet, so no grades either."))
    pct = s.text.percent
    lines = []
    for r in rows:
        name, now, need = _safe(r["course"]), r["current_average"], r["average_needed_on_the_rest"]
        parts = [s.pick(f"сейчас {pct(now)}", f"now {pct(now)}") if now is not None else s.pick("оценок пока нет", "nothing graded yet")]
        if r["target"] is not None and need is not None:
            goal = pct(r["target"]) + (f" ({assumed})" if assumed else "")
            if need <= 0:
                parts.append(s.pick(f"цель {goal} уже достигнута", f"the target of {goal} is already reached"))
            elif need > 100:
                parts.append(s.pick(f"до {goal} уже не дотянуться, максимум {pct(r['best_possible'])}", f"{goal} is out of reach, the best possible is {pct(r['best_possible'])}"))
            else:
                parts.append(s.pick(f"для {goal} нужно в среднем {pct(need)} за оставшееся", f"{goal} needs {pct(need)} on average for the rest"))
        elif target:
            parts.append(s.pick("в курсе не заданы части оценки, поэтому посчитать нельзя", "the course has no grading scheme, so this cannot be worked out"))
        lines.append(f"- **{name}**: " + ", ".join(parts))
    return Reply("\n".join(lines))


def _target(m: re.Match[str]) -> tuple[float, str]:
    if m["n"]:
        return min(100.0, float(m["n"].replace(",", "."))), ""
    if m["letter"]:
        letter = m["letter"].upper().translate(str.maketrans("АВС", "ABC"))
        return float(_LETTERS.get(letter, 90)), letter
    word = m["word"].lower().replace("ё", "е")
    return float(next(v for stem, v in _WORDS if word.startswith(stem))), word


def _time_spent(s: _Session, text: str) -> Reply | None:
    if not _TIME.search(text):
        return None
    last = re.search(r"прошл|last|previous", text, re.IGNORECASE) is not None
    out = s.look("get_week_review", date=s.ctx.today - timedelta(days=7 * last))
    when = s.pick("На прошлой неделе" if last else "На этой неделе", "Last week" if last else "This week")
    if not out["focus_min"]:
        return Reply(s.pick(f"{when} время пока не записано.", f"{when} no time has been logged."))
    lines = [f"- {_safe(x['title']) if x['title'] != 'other' else s.pick('Остальное', 'Other')}: {s.text.duration(x['minutes'])}" for x in out["time_by_course_or_project"]]
    done = len(out["finished"])
    tail = s.pick(f"Завершено: {s.text.count(done, 'task')}.", f"Finished: {s.text.count(done, 'task')}.") if done else ""
    return Reply("\n".join([f"{when}: **{s.text.duration(out['focus_min'])}**.", *lines, *([f"\n{tail}"] if tail else [])]))


def _find(s: _Session, text: str) -> Reply | None:
    m = _FIND.match(text)
    if not m:
        return None
    wanted = re.sub(r"^(?:задачу|страницу|курс|проект|событие|the|my)\s+", "", m["x"], flags=re.IGNORECASE)
    rows = s.look("search", query=wanted, limit=10)["results"]
    if not rows:
        return Reply(s.pick(f"По запросу «{_safe(wanted)}» ничего не нашлось.", f"Nothing was found for “{_safe(wanted)}”."))
    names = {
        "task": ("задача", "task"), "page": ("страница", "page"), "course": ("курс", "course"), "project": ("проект", "project"),
        "event": ("событие", "event"), "goal": ("цель", "goal"), "habit": ("привычка", "habit"),
    }  # fmt: skip
    return Reply("\n".join([s.pick("Нашлось:", "Found:"), *(f"- {_safe(r['title'])} · {s.pick(*names.get(r['type'], ('', '')))}" for r in rows)]))


def _add(s: _Session, text: str) -> Reply | None:
    m = _ADD.match(text)
    return _create(s, s.quick(m["x"]), event=(m["what"] or "").lower() in ("событие", "event")) if m else None


def _create(s: _Session, q: QuickAdd, *, event: bool = False, certain: bool = True) -> Reply:
    refs = {k: str(v) for k, v in (("course", q.course_id), ("project", q.project_id)) if v}
    title = q.title
    title = _ABBREVIATED.sub(lambda m: m[0].upper(), capital(title))
    if q.type == "event" or event:
        day = q.start.date() if q.start else q.due_date or s.ctx.today
        at = q.start.time() if q.start else q.due_time
        kind = q.kind if q.type == "event" else "event"
        length = {"end_time": q.end.time()} if q.end else {"duration_min": q.estimate_min}
        event_args = {"title": title, "kind": kind, "date": day, "start_time": at, "repeat": q.rrule, **(length if at else {}), **refs}
        return s.change(ADDING, "create_events", certain=certain, events=[event_args])
    task = {
        "title": title, "kind": q.kind, "due_date": q.due_date, "due_time": q.due_time, "start_date": q.start_date, "window": q.window, "tags": q.tags,
        "duration_min": q.duration_min, "estimate_min": max(5, q.estimate_min) if q.estimate_min else None, "repeat": q.rrule,
        "priority": ("none", "low", "medium", "high")[q.priority], **refs,
    }  # fmt: skip
    return s.change(ADDING, "create_tasks", certain=certain, tasks=[task])


def _deadlines(s: _Session, text: str) -> Reply | None:
    if not _DUE.search(text) or not (_ASKS.match(text) or len(text.split()) <= 5):
        return None
    first, days = s.period(text)
    named = days > 1 or first != s.ctx.today or re.search(r"сегодня|today", text, re.IGNORECASE)
    last = first + timedelta(days=days - 1) if named else None
    rows = s.look("list_tasks", due_from=first, due_to=last, limit=10, course=s.named_course(text))["tasks"]
    if not rows:
        return Reply(s.pick("Сроков в этот период нет.", "Nothing is due then."))
    return Reply("\n".join([s.pick("Ближайшие сроки:", "Next deadlines:"), *(f"- {_task_line(s, t)}" for t in rows)]))


def _agenda(s: _Session, text: str) -> Reply | None:
    q = s.quick(text)
    dated = q.due_date or q.start or _WEEK.search(text)
    if not dated or not (_ASKS.match(text) or not re.sub(r"\W|\bна\b|\bв\b|\bon\b|\bfor\b", "", q.title.replace(text, ""), flags=re.IGNORECASE)):
        return None
    first, days = s.period(text)
    out = s.look("get_overview", date=first, days=days)
    blocks = [_day_text(s, d) for d in out["days"] if days == 1 or any(k in d for k in ("events", "plan", "due"))]
    if not blocks:
        blocks = [s.pick("В эти дни ничего не запланировано.", "Nothing is planned for these days.")]
    past = out.get("date_has_passed") or []
    if past and first == s.ctx.today:
        n = len(past)
        blocks.append(s.pick(f"Прошёл срок: {s.text.count(n, 'task')}. Можно перенести или отметить готовым.", f"The date has passed for {s.text.count(n, 'task')}. They can be moved or marked as done."))
    return Reply("\n\n".join(blocks))


def _day_text(s: _Session, d: dict[str, Any]) -> str:
    day = date.fromisoformat(d["date"])
    near = s.text.day(day, s.ctx.today).split(",")[0] if abs((day - s.ctx.today).days) <= 1 else ""
    head = f"**{capital(near + ', ' if near else '')}{s.text.full_date(day, s.ctx.today) if near else capital(s.text.full_date(day, s.ctx.today))}**"
    rows = [(e.get("start", ""), f"{_hours(s, e)}{_safe(e['title'])}" + (f" · {_safe(e['location'])}" if e.get("location") else "")) for e in d.get("events") or []]
    rows += [(b["start"], f"{_hours(s, b)}{_safe(b['title'])} · {s.pick('по плану', 'planned')}") for b in d.get("plan") or []]
    lines = [f"- {line}" for _, line in sorted(rows, key=lambda r: r[0])]
    if due := d.get("due"):
        lines.append(f"- {s.pick('Срок', 'Due')}: " + ", ".join(_safe(t["title"]) for t in due))
    if not lines:
        lines.append(s.pick("Ничего не запланировано.", "Nothing is planned."))
    if d.get("free_focus_min"):
        lines.append("\n" + s.pick(f"Свободно для работы {s.text.duration(d['free_focus_min'])}.", f"{s.text.duration(d['free_focus_min'])} free for work."))
    return "\n".join([head, *lines])


def _hours(s: _Session, row: dict[str, Any]) -> str:
    return f"{row['start']}–{row['end']} " if row.get("start") else s.pick("весь день: ", "all day: ")


def _task_line(s: _Session, t: dict[str, Any]) -> str:
    day, _, at = t["due"].partition(" ")
    when = s.text.day(date.fromisoformat(day), s.ctx.today) + (f", {at}" if at else "")
    return f"**{capital(when)}**: {_safe(t['title'])}" + (f" · {_safe(t['in'])}" if t.get("in") else "")


def _guess(s: _Session, text: str) -> Reply | None:
    """A line such as "Сдать лабу в пт 18:00" is most likely something to write down; it always asks first."""
    q = s.quick(text)
    if _ASKS.match(text) or not (q.due_date or q.start or q.due_time) or len(q.title.split()) < 2:
        return None
    return _create(s, q, certain=False)


_HANDLERS: tuple[Callable[[_Session, str], Reply | None], ...] = (
    _help, _undo, _plan, _remind, _done, _move, _delete, _free, _grades, _time_spent, _find, _add, _deadlines, _agenda, _guess,
)  # fmt: skip


# --- wording ---------------------------------------------------------------------------------------


def _safe(title: str) -> str:
    """Titles are the user's text, not formatting."""
    return _MARKDOWN.sub(r"\\\1", title)


def _problem(ctx: Ctx, exc: ToolError) -> str:
    query = _safe(str(exc.data.get("query") or ""))
    if exc.code == "ambiguous":
        rows = []
        for c in exc.data["candidates"]:
            when = c.get("when") or c.get("due")
            more = " · ".join(_safe(str(x)) for x in (c.get("in"), when, c.get("code")) if x)
            rows.append(f"- {_safe(c['title'])}" + (f" · {more}" if more else ""))
        head = ctx.pick(f"Под «{query}» подходит несколько вариантов. Уточните, какой нужен:", f"Several things match “{query}”. Which one is meant?")
        return "\n".join([head, *rows])
    if exc.code == "not_found":
        if not query:
            return ctx.pick("Уточните, о какой задаче или событии речь.", "Please name the task or event.")
        similar = [f"- {_safe(c['title'])}" for c in exc.data.get("similar") or []]
        text = ctx.pick(f"«{query}» найти не получилось.", f"“{query}” was not found.")
        return "\n".join([text + (ctx.pick(" Возможно, это:", " Perhaps one of these:") if similar else ""), *similar])
    if exc.code == "nothing_to_change":
        return ctx.pick("Так уже и есть, менять нечего.", "That is already the case; nothing to change.")
    return _refusal(ctx, exc.code)


def _refusal(ctx: Ctx, code: str) -> str:
    known = {
        "readonly_event": ("Это событие из внешнего календаря, его можно изменить только там.", "This event comes from another calendar and can only be changed there."),
        "reminder_in_past": ("Это время уже прошло. Назовите момент впереди.", "That time has passed. Please name one ahead."),
        "reminder_needs_deadline": ("У задачи нет срока, поэтому нужно точное время напоминания.", "The task has no deadline, so the reminder needs an exact time."),
    }  # fmt: skip
    return ctx.pick(*known.get(code, ("Это сделать не получилось.", "That did not work.")))


def examples(ctx: Ctx, view: ViewIn) -> str:
    """Three or four phrases that make sense right now."""
    db, user = ctx.db, ctx.user
    task = db.get(Task, view.task_id) if view.task_id else None
    task = task if task and task.user_id == user.id and task.deleted_at is None else None
    course = db.get(Course, view.course_id) if view.course_id else None
    course = course if course and course.user_id == user.id else db.scalar(live(Course, user.id).where(Course.archived.is_(False)).order_by(Course.position).limit(1))
    phrases = []
    if task:
        name = _safe(task.title[:40])
        phrases += [ctx.pick(f"Перенеси {name} на завтра", f"Move {name} to tomorrow"), ctx.pick(f"Отметь {name} готовым", f"Mark {name} as done")]
    if course and (view.course_id or not task):
        phrases.append(ctx.pick(f"Что нужно на 90 по {_safe(course.code or course.title)}", f"What do I need for 90 in {_safe(course.code or course.title)}"))
    phrases += [
        ctx.pick("Что у меня завтра", "What do I have tomorrow"), ctx.pick("Когда я свободен в пятницу", "When am I free on Friday"),
        ctx.pick("Добавь сдать отчёт в пт 18:00 2ч", "Add submit the report Fri 18:00 2h"), ctx.pick("Собери план на неделю", "Build a plan for the week"),
    ]  # fmt: skip
    return "\n".join(f"- {p}" for p in phrases[:4])
