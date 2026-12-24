"""The capture bar: one line of free text becomes a task or an event.

The parser runs on every keystroke and is deliberately conservative: it takes only phrases that are clearly
instructions ("до пятницы", "2ч", "!!", "@матан") and leaves everything else in the title untouched.
"""

from __future__ import annotations

import calendar
import re
from collections.abc import Hashable, Iterable, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime, time, timedelta, tzinfo
from typing import Any, Literal
from zoneinfo import ZoneInfo

from .dates import (
    WEEKDAY,
    DateHit,
    Reference,
    TimeHit,
    find_dates,
    find_durations,
    find_times,
    is_numbered,
    week_monday,
    weekdays_in,
)
from .lexicon import Work, find_work
from .match import course_in_text, mention_score
from .text import fold, squash


@dataclass(frozen=True, slots=True)
class Token:
    """A phrase that was understood. Offsets count UTF-16 units, as JavaScript strings do."""

    start: int
    end: int
    field: str  # name of the QuickAdd attribute the phrase filled
    label: str


@dataclass(slots=True)
class QuickAdd:
    type: Literal["task", "event"] = "task"
    title: str = ""
    kind: str = "task"
    due_date: date | None = None
    due_time: time | None = None
    # "на следующей неделе": not before Monday, due by the end of that week. "Позвонить завтра": on that very day.
    start_date: date | None = None
    window: str = "any"  # morning|day|evening
    start: datetime | None = None
    end: datetime | None = None
    duration_min: int | None = None  # length of an exam or quiz written with a time range
    estimate_min: int | None = None
    priority: int = 0
    tags: list[str] = field(default_factory=list)
    course_id: Any = None
    project_id: Any = None
    area_id: Any = None
    rrule: str | None = None
    tokens: list[Token] = field(default_factory=list)


@dataclass(slots=True)
class _Claim:
    start: int
    end: int
    field: str
    label: str
    keep: str | None = None  # what stays in the title in place of the phrase


def _i(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE)


# --- vocabulary ------------------------------------------------------------------------------------

_PROTECTED = re.compile(r"«[^»]*»|“[^”]*”|„[^“”]*[“”]|\"[^\"]*\"|`[^`]*`|https?://\S+|www\.\S+|[\w.+-]+@[\w-]+\.[\w.-]+")

_PRIORITY = _i(r"(?<!\S)!(?:(?P<marks>!{0,2})|(?P<word>[^\W\d_]+))(?!\S)")
_PRIORITY_WORDS = (
    ("высок high urgent срочн важн max", 3),
    ("средн med norm", 2),
    ("низк low", 1),
)
_TAG = re.compile(r"(?<![^\s(,;])#(?=[\w-]*[^\W\d_])([^\W_][\w-]*)")
_MENTION = re.compile(r"(?<![^\s(,;])@([^\W_][\w+-]*)")

_LEFT = r"(?<!\w)"
_DUE = r"(?:не\s+позднее|не\s+позже|до|ко?|на|во?|due\s+(?:by|on)|due|by|on|until|till|before|for|deadline|дедлайн|срок)\s*:?\s+"
_BLOCKING = _i(r"(?<!\w)(?:за|от|после|про|об?|со?|since|after|from|about|of|than|чем|кроме)\s+$")
_BOOKING = _i(r"(?:билет\w*|брон\w+|забронировать|столик\w*|номер\w*|tickets?|book(?:ing)?|reserv\w+)\s+$")

_NAMED_DAY = _i(
    rf"{_LEFT}(?:{_DUE})?(?P<day>сегодня|today|tonight|послезавтра|(?:the\s+)?day\s+after\s+tomorrow|завтра|tomorrow|tmrw?)(?!\w)"
)
_NUMERALS = {
    "a": 1, "an": 1, "one": 1, "один": 1, "одну": 1, "two": 2, "два": 2, "две": 2, "three": 3, "три": 3, "four": 4,
    "четыре": 4, "five": 5, "пять": 5, "шесть": 6, "six": 6, "семь": 7, "seven": 7, "десять": 10, "ten": 10,
}  # fmt: skip
_COUNT = rf"(?:\d{{1,3}}|{'|'.join(_NUMERALS)})"
_AHEAD = _i(
    rf"{_LEFT}(?:через\s+(?:(?:(?P<n1>{_COUNT})\s*)?(?P<ru>полчаса|час(?:а|ов)?|минут[уы]?|мин|недел[юиь]|месяц(?:а|ев)?)|(?P<n2>{_COUNT})\s*(?P<rud>день|дня|дней))"
    rf"|in\s+(?P<n3>{_COUNT})\s*(?P<en>days?|weeks?|months?|hours?|hrs?|h|minutes?|mins?|min))(?!\w)\.?"
)
_MOD = r"(?:(?P<mod>эт(?:у|от|о|ой|ого|ому)|следующ\w+|ближайш\w+|this|next|coming)\s+)"
_WEEKDAY_RE = _i(rf"{_LEFT}(?P<prep>{_DUE})?{_MOD}?(?P<day>{WEEKDAY})(?!\w)\.?")
_NOT_WEEKDAY = _i(r"(?:black|good|holy|ash|ч[её]рн\w+|страстн\w+|велик\w+|robinson)\s+$")
_WEEK_PHRASE = _i(
    rf"{_LEFT}(?:(?P<end>(?:до|к|в|by|at|before|until)?\s*(?:конц[ауе]|the\s+end\s+of|end\s+of)\s+(?:the\s+)?(?:(?P<endmod>этой|следующей|next|this)\s+)?(?P<endof>недели|месяца|week|month))"
    r"|(?:на\s+|в\s+)?(?P<mod>этой|эту|следующ(?:ей|ую|ем)|next|this)\s+(?P<unit>недел[еюи]|месяце?|week(?:end)?|month)"
    r"|(?P<weekend>(?:на|в)\s+выходн\w+|on\s+the\s+weekend))(?!\w)"
)

_EVERY = r"(?:кажд(?:ый|ую|ое|ые|ая|ого)|every|each)"
_WD_LIST = rf"(?:{WEEKDAY})(?:(?:\s*(?:,|/|&|\+)\s*|\s+(?:и|and)\s+)(?:в\s+|по\s+|on\s+)?(?:{WEEKDAY}))*(?!\w)"
_RECURRENCE: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("workdays", _i(rf"{_LEFT}(?:по\s+будн\w+(?:\s+дням)?|{_EVERY}\s+(?:будн\w+|рабоч\w+)\s+д\w+|{_EVERY}\s+будни|{_EVERY}\s+week\s?days?|on\s+week\s?days|week\s?days)(?!\w)")),
    ("weekends", _i(rf"{_LEFT}(?:по\s+выходн\w+(?:\s+дням)?|{_EVERY}\s+выходн\w+|{_EVERY}\s+weekend|on\s+weekends)(?!\w)")),
    ("weekdays", _i(rf"{_LEFT}{_EVERY}\s+(?:(?P<nth>втор\w+|other|second|2nd|2-?[юй]|нечетн\w+|четн\w+)\s+)?(?P<list>{_WD_LIST})\.?")),
    ("weekdays", _i(rf"{_LEFT}(?:по|on)\s+(?P<list>(?=[^\s,]+(?:ам|ям|ays)\b|(?:пн|вт|ср|чт|пт|сб|вс)\b){_WD_LIST})\.?")),
    ("monthday", _i(rf"{_LEFT}(?:{_EVERY}\s+(?P<d1>\d{{1,2}})(?:-?[а-я]{{1,2}})?\s+числ\w+|(?P<d2>\d{{1,2}})(?:-?[а-я]{{1,2}})?\s+числа\s+каждого\s+месяца|(?:every\s+month\s+on|monthly\s+on)\s+the\s+(?P<d3>\d{{1,2}})(?:st|nd|rd|th)?)(?!\w)")),
    ("interval", _i(rf"{_LEFT}(?:{_EVERY}|раз\s+в|once\s+(?:every|in))\s+(?P<n>\d{{1,2}}|{'|'.join(_NUMERALS)}|other|втор\w+)\s+(?P<unit>день|дн[яей]+|сутки|недел\w+|месяц\w*|год\w*|лет|days?|weeks?|months?|years?)(?!\w)")),
    ("unit", _i(rf"{_LEFT}(?:{_EVERY}|раз\s+в|once\s+a)\s+(?P<unit>день|недел\w+|месяц|год|day|week|month|year)(?!\w)")),
    ("adverb", _i(rf"{_LEFT}(?P<unit>ежедневно|еженедельно|ежемесячно|ежегодно)(?!\w)")),
    # "Daily report" is a name; "standup daily" is an instruction.
    ("adverb", _i(r"(?<=\w\s)(?P<unit>daily|weekly|monthly|yearly|annually)(?=\s*(?:$|[,;.!]|\d|at\b|by\b|from\b|until\b))")),
)  # fmt: skip
_UNITS = (
    ("DAILY", ("ежедн", "день", "дн", "сутки", "dai", "day")),
    ("WEEKLY", ("ежене", "недел", "week")),
    ("MONTHLY", ("ежемес", "месяц", "month")),
    ("YEARLY", ("ежегод", "год", "лет", "year", "annual")),
)
_RRULE_DAYS = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")

_TIME_PREP = _i(r"(?<!\w)(?:во?|ко?|до|со?|на|at|by|from|between|until|till|before|due|начало)\s*:?\s*$")
_BARE_HOUR = _i(
    r"\s*,?\s*(?P<prep>в|at|@)\s*(?P<h>[01]?\d|2[0-3])(?![\w%]|[:.,/]\d|\s*[-–—]\s*\d"
    r"|\s*(?:км|раз|лет|год|класс|шт|чел|этаж|каб|корпус|групп|эпизод|глав|стр|задач|урок|недел|дн|мес|people|km|years|pages))"
)
_LAST_HOUR = _i(r"(?<!\w)(?:в|at)\s+(?P<h>[01]?\d|2[0-3])\s*$")
_HOUR_RANGE = _i(r"\s*,?\s*(?:с\s+|from\s+)?(?P<a>[01]?\d|2[0-3])\s*(?:[-–—]|до|to)\s*(?P<b>[01]?\d|2[0-4])(?![\w%]|[:.,/]\d)")
_CLOCK_AHEAD = _i(r"\s*,?\s*(?:в\s+|at\s+)?(?:\d{1,2}[:.]\d\d|\d{1,2}\s?[ap]m)")
_DAYPART = _i(r"(?<!\w)(?:утром|дн[её]м|вечером|ночью|in\s+the\s+(?:morning|afternoon|evening))\s*,?\s*$")

# "Вечером позвонить маме", "tomorrow morning", but not "в 7 вечера", which is a time.
_WINDOW = _i(
    r"(?<!\w)(?:(?P<morning>с\s+утра|утром|in\s+the\s+morning)|(?P<day>дн[её]м|после\s+обеда|in\s+the\s+afternoon|after\s+lunch)"
    r"|(?P<evening>(?:ближе\s+)?к\s+вечеру|вечером|in\s+the\s+evening|tonight))(?!\w)"
)
_WINDOW_AFTER_DAY = _i(r"\s+(?:(?P<morning>morning)|(?P<day>afternoon)|(?P<evening>evening|night))(?!\w)")
_WINDOWS = {"morning": (time(10), ("утром", "in the morning")), "day": (time(16), ("днём", "in the afternoon")), "evening": (time(22), ("вечером", "in the evening"))}
# "до пятницы", "by Friday": earlier is fine. "В пятницу" is that day, unless it is homework.
_BY = _i(r"\s*(?:не\s+позднее|не\s+позже|до|ко?|на|due|by|until|till|before|for|deadline|дедлайн|срок)(?!\w)")

# "Сдать отчёт в пятницу в 18:00" is a deadline although it says "в"; a blood test is not.
_HAND_IN = _i(
    r"\W*(?:(?:надо|нужно|не\s+забыть|need\s+to|remember\s+to)\s+)?(?:сда(?:ть|м|ю|вать)(?!\s+(?:анализ|кровь|мазок))|отправ\w+|подать|загруз\w+"
    r"|допис\w+|доде\w+|законч\w+|submit|hand\s+in|turn\s+in|finish|send|deliver|upload|complete)(?!\w)"
)

_NOT_ESTIMATE = _i(
    r"(?<!\w)(?:за|через|кажд\w+|после|до|раз\s+в|в|во|по|первы\w+|последни\w+|within|after|every|each|per|in|last|first|next|by|at|under)\s+$"
)
_ESTIMATE_PREP = _i(r"(?:(?<!\w)(?:на|for|около|примерно|about|est\.?|estimate|оценка|займ[её]т)\s*:?\s*|[~≈]\s*)$")
_RATE_AHEAD = _i(r"\s*(?:назад|ago|раз|в\s+(?:день|неделю|месяц)|/|per\b|a\s+(?:day|week)|ежедневно|спустя|до\b|before\b)")
_COMPACT_UNIT = _i(r"(?:\d\s?(?:ч|h|hrs?|м|m|min|мин)\.?)$")

_EVENT_WORDS = (
    ("meeting", _i(r"(?:встреч[аи]|созвон\w*|совещани[ея]|митинг\w*|планёрка|планерка|собеседовани[ея]|консультаци[яию]|meetings?|meet-?up|sync|stand-?up|interview|appointment|1:1)(?!\w)")),
    ("workout", _i(r"(?:тренировк\w+|спортзал|зал|бассейн|пробежк\w+|йог\w+|workout|gym|yoga|training|swimming|run(?:ning)?)(?!\w)")),
    ("class", _i(r"(?:лекци\w+|семинар\w*|пар[аы]|практик\w+|урок\w*|lecture|seminar|class|lesson|tutorial)(?!\w)")),
    ("work", _i(r"(?:смен[аы]|работа|подработк\w+|дежурств\w+|shift|work)(?!\w)")),
)  # fmt: skip
_MEETING_FIRST = _i(r"(?:встреча|созвон|совещание|собеседование|консультация|meeting|meet-?up|appointment|interview)(?!\w)(?!\s+prep)")

# "Подготовиться к экзамену" is not the exam itself.
_ABOUT = _i(
    r"(?<!\w)(?:к|ко|для|перед|после|на|про|о|об|по|за|до|for|to|before|after|about|of|on|from)\s+(?:(?:the|a|my|an|мо\w+|этот|эт\w+)\s+)?(?:[а-яё]+(?:ому|ему|ой|ей|ым|им|ого|его)\s+)?$"
)
_AROUND_EXAM = _i(r"\s*(?:prep(?:aration)?|review|revision|notes?|questions?|registration|tickets?|cheat\s?sheet|materials?|results?)\b")
_QUICK_FAMILIES = frozenset(
    ("exam", "midterm", "final", "quiz", "lab", "homework", "essay", "presentation", "reading", "assignment", "srs", "project")
)
_GENERIC_WORK = _i(r"(?:проект\w*|projects?|задани\w+|assignments?|тест\w*|tests?|drafts?|papers?|кейс\w*)$")

_DANGLING = (
    r"(?:в|во|на|по|к|ко|с|со|для|из|от|до|о|об|за|у|и|а|или|при|про|через|in|on|at|for|to|of|by|with|from|and|or|the|a|an|due|about)"
)

_WORDS: dict[str, dict[str, Any]] = {
    "ru": {
        "days": ("пн", "вт", "ср", "чт", "пт", "сб", "вс"),
        "months": ("янв", "фев", "мар", "апр", "мая", "июн", "июл", "авг", "сен", "окт", "ноя", "дек"),
        "today": "сегодня", "tomorrow": "завтра", "h": "ч", "min": "мин", "from": "с", "to": "до",
        "priority": ("", "низкий", "средний", "высокий"),
        "kinds": {
            "exam": "экзамен", "quiz": "контрольная", "lab": "лабораторная", "assignment": "задание", "reading": "чтение",
            "project": "проект", "presentation": "презентация", "meeting": "встреча", "workout": "тренировка",
            "class": "занятие", "work": "работа",
        },
        "every": {"DAILY": "каждый день", "WEEKLY": "каждую неделю", "MONTHLY": "каждый месяц", "YEARLY": "каждый год"},
        "units": {"DAILY": ("день", "дня", "дней"), "WEEKLY": ("неделю", "недели", "недель"),
                  "MONTHLY": ("месяц", "месяца", "месяцев"), "YEARLY": ("год", "года", "лет")},
        "workdays": "по будням", "weekends": "по выходным", "each": "каждые",
    },
    "en": {
        "days": ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"),
        "months": ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"),
        "today": "today", "tomorrow": "tomorrow", "h": "h", "min": "min", "from": "from", "to": "until",
        "priority": ("", "low", "medium", "high"),
        "kinds": {
            "exam": "exam", "quiz": "quiz", "lab": "lab", "assignment": "assignment", "reading": "reading",
            "project": "project", "presentation": "presentation", "meeting": "meeting", "workout": "workout",
            "class": "class", "work": "work",
        },
        "every": {"DAILY": "every day", "WEEKLY": "every week", "MONTHLY": "every month", "YEARLY": "every year"},
        "units": {"DAILY": ("day", "days", "days"), "WEEKLY": ("week", "weeks", "weeks"),
                  "MONTHLY": ("month", "months", "months"), "YEARLY": ("year", "years", "years")},
        "workdays": "on weekdays", "weekends": "on weekends", "each": "every",
    },
}  # fmt: skip


class _Labels:
    """Short localised captions for the highlighted phrases."""

    def __init__(self, locale: str, today: date):
        self.w = _WORDS["en" if locale == "en" else "ru"]
        self.english = locale == "en"
        self.today = today

    def date(self, d: date) -> str:
        if d == self.today:
            return self.w["today"]
        if d == self.today + timedelta(days=1):
            return self.w["tomorrow"]
        day, month = self.w["days"][d.weekday()], self.w["months"][d.month - 1]
        text = f"{day}, {month} {d.day}" if self.english else f"{day}, {d.day} {month}"
        return text if d.year == self.today.year else f"{text} {d.year}"

    def dates(self, first: date | None, last: date) -> str:
        return self.date(last) if first is None or first == last else f"{self.date(first)} – {self.date(last)}"

    def time(self, a: time, b: time | None = None) -> str:
        return f"{a:%H:%M}" + (f"–{b:%H:%M}" if b else "")

    def minutes(self, n: int) -> str:
        hours, rest = divmod(n, 60)
        parts = [f"{hours} {self.w['h']}"] if hours else []
        return " ".join([*parts, f"{rest} {self.w['min']}"] if rest or not parts else parts)

    def rule(self, rule: dict[str, str]) -> str:
        freq, n = rule["FREQ"], int(rule.get("INTERVAL", 1))
        by = rule.get("BYDAY", "")
        if by == "MO,TU,WE,TH,FR":
            return self.w["workdays"]
        if by == "SA,SU":
            return self.w["weekends"]
        if n == 1:
            base = self.w["every"][freq]
        else:
            one, few, many = self.w["units"][freq]
            tail = n % 10
            form = few if self.english or (2 <= tail <= 4 and not 12 <= n % 100 <= 14) else (one if tail == 1 else many)
            base = f"{self.w['each']} {n} {form}"
        if by:
            names = ", ".join(self.w["days"][_RRULE_DAYS.index(d)] for d in by.split(","))
            return f"{base}: {names}" if n > 1 else f"{'every' if self.english else 'по'} {names}"
        return f"{base}, {rule['BYMONTHDAY']}" if "BYMONTHDAY" in rule else base


# --- parser ----------------------------------------------------------------------------------------


class _Parser:
    def __init__(self, text: str, now: datetime, tz: tzinfo, locale: str, ignore: Iterable[str] = ()):
        self.text = text
        self.tz = tz
        self.now = now.astimezone(tz)
        self.today = self.now.date()
        self.labels = _Labels(locale, self.today)
        self.claims: list[_Claim] = []
        self.protected = [m.span() for m in _PROTECTED.finditer(text)]
        self.protected += [m.span() for phrase in ignore if phrase.strip() for m in re.finditer(re.escape(phrase.strip()), text)]
        self.courses: Sequence[tuple[Any, str, str]] = ()
        self.out = QuickAdd()
        self.rule: dict[str, str] = {}
        self.day: tuple[date | None, date] | None = None  # not before, due
        self.day_claim: _Claim | None = None
        self.explicit_day = False
        self.vague_day = False  # "this week", "by the end of the month"
        self.span: tuple[time, time] | None = None

    # -- bookkeeping --

    def free(self, start: int, end: int) -> bool:
        taken = [(c.start, c.end) for c in self.claims] + self.protected
        return not any(start < e and end > s for s, e in taken)

    def claim(self, start: int, end: int, name: str, label: str, keep: str | None = None) -> _Claim | None:
        while start < end and self.text[start].isspace():
            start += 1
        while end > start and self.text[end - 1].isspace():
            end -= 1
        if start >= end or not self.free(start, end):
            return None
        claim = _Claim(start, end, name, label, keep)
        self.claims.append(claim)
        return claim

    def before(self, pattern: re.Pattern[str], position: int) -> int | None:
        """Where a phrase that ends right before `position` starts."""
        m = pattern.search(self.text, 0, position)
        return m.start() if m else None

    def at_edge(self, start: int, end: int, *, only_end: bool = False) -> bool:
        """Nothing but claimed phrases and punctuation on one side."""
        return (not only_end and not self._rest(0, start)) or not self._rest(end, len(self.text))

    def _rest(self, start: int, end: int) -> str:
        chars = list(self.text[start:end])
        for c in self.claims:
            for i in range(max(c.start, start), min(c.end, end)):
                chars[i - start] = " "
        return "".join(chars).strip(" ,;:.!—–-()")

    # -- recognisers --

    def priority(self) -> None:
        for m in _PRIORITY.finditer(self.text):
            if m["word"]:
                word = fold(m["word"])
                level = next((n for stems, n in _PRIORITY_WORDS if any(word.startswith(s) for s in stems.split())), 0)
            else:
                level = len(m["marks"] or "") + 1
            if level and self.claim(m.start(), m.end(), "priority", self.labels.w["priority"][level]):
                self.out.priority = level
                return

    def tags(self) -> None:
        for m in _TAG.finditer(self.text):
            if self.claim(m.start(), m.end(), "tags", "#" + m[1]) and m[1] not in self.out.tags:
                self.out.tags.append(m[1])

    def mentions(self, groups: Sequence[tuple[str, Sequence[tuple[Any, str, str]]]]) -> None:
        for m in _MENTION.finditer(self.text):
            best: tuple[float, int, str, Any, str] | None = None
            for name, items in groups:
                if getattr(self.out, name) is not None:
                    continue
                for key, title, code in items:
                    end = m.start(1) + _title_prefix(self.text[m.start(1) :], title)
                    score = 1.0 if end > m.end() else mention_score(m[1].rstrip("+-"), title, code)
                    if score and (best is None or (score, end) > (best[0], best[1])):
                        best = (score, max(end, m.end()), name, key, title)
            if best and self.claim(m.start(), best[1], best[2], best[4]):
                setattr(self.out, best[2], best[3])

    def recurrence(self) -> None:
        for name, pattern in _RECURRENCE:
            for m in pattern.finditer(self.text):
                part = _rule_part(name, m)
                if part is None or not self.free(m.start(), m.end()):
                    continue
                if self.rule and not ("BYDAY" in part and "BYDAY" not in self.rule and self.rule["FREQ"] == "WEEKLY"):
                    continue
                merged = {**part, **self.rule} if self.rule else part
                if self.claim(m.start(), m.end(), "rrule", self.labels.rule(merged)):
                    self.rule = merged

    def dates(self) -> None:
        for step in (self._named_days, self._ahead, self._week_phrases, self._calendar_dates, self._weekdays):
            step()

    def _set_day(self, start: int, end: int, first: date | None, due: date, *, explicit: bool = True) -> bool:
        if self.day is not None:
            return False
        if self.before(_BOOKING, start) is not None:
            return False
        claim = self.claim(start, end, "due_date", self.labels.dates(first, due))
        if claim is None:
            return False
        self.day, self.day_claim, self.explicit_day = (first, due), claim, explicit
        return True

    def _blocked(self, position: int) -> bool:
        """"отчёт за сегодня", "письмо от 3 марта", "после пятницы": the date describes the thing, not its deadline."""
        return self.before(_BLOCKING, position) is not None

    def _named_days(self) -> None:
        for m in _NAMED_DAY.finditer(self.text):
            word = fold(m["day"])
            shift = 2 if word.startswith(("после", "the", "day")) else (1 if word.startswith(("завтра", "tom", "tmr")) else 0)
            if not self._blocked(m.start()):
                self._set_day(m.start(), m.end(), None, self.today + timedelta(days=shift))

    def _ahead(self) -> None:
        for m in _AHEAD.finditer(self.text):
            unit = fold(m["ru"] or m["rud"] or m["en"])
            numbers = [v for k, v in m.groupdict().items() if k.startswith("n") and v]
            n = (int(numbers[0]) if numbers[0].isdigit() else _NUMERALS[fold(numbers[0])]) if numbers else 1
            if unit.startswith(("полчаса", "час", "мин", "h", "min")):
                step = 30 if unit == "полчаса" else n * (60 if unit.startswith(("час", "h")) else 1)
                moment = (self.now + timedelta(minutes=step)).replace(second=0, microsecond=0)
                if self._set_day(m.start(), m.end(), None, moment.date()):
                    self.out.due_time = moment.time()
                    if self.day_claim:
                        self.day_claim.label = f"{self.labels.date(moment.date())}, {moment:%H:%M}"
                continue
            if unit.startswith(("недел", "week")):
                due = self.today + timedelta(weeks=n)
            elif unit.startswith(("месяц", "month")):
                due = _add_months(self.today, n)
            else:
                due = self.today + timedelta(days=n)
            self._set_day(m.start(), m.end(), None, due)

    def _week_phrases(self) -> None:
        for m in _WEEK_PHRASE.finditer(self.text):
            if self._blocked(m.start()):
                continue
            self.vague_day = self.vague_day or self.day is None
            monday = week_monday(self.today, 1)
            if m["end"]:
                later = (m["endmod"] or "").casefold() in ("следующей", "next")
                if m["endof"].casefold().startswith(("недел", "week")):
                    self._set_day(m.start(), m.end(), None, monday + timedelta(days=13 if later else 6))
                else:
                    month = _add_months(self.today.replace(day=1), 1 if later else 0)
                    self._set_day(m.start(), m.end(), None, _month_end(month))
                continue
            unit = (m["unit"] or "weekend").casefold()
            later = (m["mod"] or "").casefold().startswith(("след", "next"))
            if unit.startswith("weekend"):
                saturday = monday + timedelta(days=12 if later else 5)
                self._set_day(m.start(), m.end(), max(saturday, self.today), saturday + timedelta(days=1))
            elif unit.startswith(("недел", "week")):
                start = monday + timedelta(weeks=1 if later else 0)
                self._set_day(m.start(), m.end(), start if later else None, start + timedelta(days=6))
            else:
                first = _add_months(self.today.replace(day=1), 1 if later else 0)
                self._set_day(m.start(), m.end(), first if later else None, _month_end(first))

    def _calendar_dates(self) -> None:
        ref = Reference(today=self.today, upcoming=True)
        for hit in find_dates(self.text, ref, loose=True):
            if hit.weak and not self._stands_apart(hit):
                continue
            start = self._with_prep(hit.start)
            bare = start == hit.start
            head = self.text[:start]
            starting = re.search(r"(?<!\w)(?:со?|from|starting(?:\s+from)?|начиная\s+с)\s+$", head, re.IGNORECASE)
            ending = re.search(r"(?:до|until|till|по)\s+$", self.text[: hit.start], re.IGNORECASE)
            if self.rule and ending and hit.until is None:
                if self.claim(ending.start(), hit.end, "rrule", f"{self.labels.w['to']} {self.labels.date(hit.date)}"):
                    last = datetime.combine(hit.date, time(23, 59, 59), self.tz).astimezone(ZoneInfo("UTC"))
                    self.rule["UNTIL"] = f"{last:%Y%m%dT%H%M%SZ}"
                continue
            if starting and (hit.until or self.rule):
                start = starting.start()
            elif bare and self._blocked(start):
                continue
            if "/" in self.text[hit.start : hit.end] and bare and not hit.year_given:
                continue
            first = hit.date if hit.until else None
            self._set_day(start, hit.end, first, hit.last)

    def _stands_apart(self, hit: DateHit) -> bool:
        """"контрольная 15.02" is a date, "Решить № 12.05" and "Python 3.12" are not."""
        padded = re.fullmatch(r"\d\d\.\d\d", self.text[hit.start : hit.end]) is not None
        return padded and self.at_edge(hit.start, hit.end) and not is_numbered(self.text, hit.start)

    def _with_prep(self, position: int) -> int:
        m = re.search(rf"{_LEFT}{_DUE}$", self.text[:position], re.IGNORECASE)
        return m.start() if m else position

    def _weekdays(self) -> None:
        for m in _WEEKDAY_RE.finditer(self.text):
            word, prep, mod = m["day"], (m["prep"] or "").strip(" :").casefold(), (m["mod"] or "").casefold()
            low = fold(word)
            if self.day is not None or self._blocked(m.start()) or self.before(_NOT_WEEKDAY, m.start("day")) is not None:
                continue
            if low in ("среде", "средой", "среда") and (prep in ("в", "во", "на") or not (prep or mod or self._alone(m))):
                continue
            if low.endswith("s") and low.endswith("days"):
                continue
            if not (prep or mod) and not self._alone(m):
                continue
            weekday = weekdays_in(word)[0]
            self._set_day(m.start(), m.end(), None, self._next_weekday(weekday, mod))

    def _alone(self, m: re.Match[str]) -> bool:
        """A weekday without a preposition counts when it stands apart: "лаба пт", "Пятница: уборка", "пт 18:00"."""
        start, end = m.start(), m.end()
        if _CLOCK_AHEAD.match(self.text, end) or re.search(r"\d:\d\d\s*,?\s*$", self.text[:start]):
            return True
        if fold(m["day"]) in ("sat", "sun") or re.search(r"(?:ая|яя|ой|ей)\s+$", self.text[:start]):
            return False  # "cat sat", "окружающая среда"
        if not self._rest(0, start):
            return re.match(r"\s*[,:—–-]\s", self.text[end:]) is not None and bool(self._rest(end, len(self.text)))
        return not self._rest(end, len(self.text))

    def _next_weekday(self, weekday: int, mod: str) -> date:
        if mod.startswith(("след", "next")):
            return week_monday(self.today, 2) + timedelta(days=weekday - 1)
        ahead = (weekday - self.today.isoweekday()) % 7
        return self.today + timedelta(days=ahead or (0 if mod.startswith(("эт", "this")) else 7))

    def times(self) -> None:
        for hit in sorted(find_times(self.text), key=lambda h: h.until is None):
            if self.span or self.out.due_time or not self.free(hit.start, hit.end):
                continue
            self._take_time(hit)
        if self.span or self.out.due_time:
            return
        if self.day_claim:
            self._hours_next_to_date(self.day_claim)
        elif _MEETING_FIRST.match(self.text.strip()) and (m := _LAST_HOUR.search(self.text)):
            self._take_hour(m)

    def _take_time(self, hit: TimeHit) -> None:
        start = self.before(_TIME_PREP, hit.start)
        start = hit.start if start is None else start
        part = self.before(_DAYPART, start)
        start = start if part is None or not self.free(part, start) else part
        if not self.free(start, hit.end):
            start = hit.start
        if self.claim(start, hit.end, "due_time", self.labels.time(hit.time, hit.until)):
            if hit.until:
                self.span = (hit.time, hit.until)
            else:
                self.out.due_time = hit.time

    def _hours_next_to_date(self, claim: _Claim) -> None:
        """"завтра в 10", "пт 14-16": a bare hour is a time only right next to a date."""
        m = _HOUR_RANGE.match(self.text, claim.end)
        if m and self.free(m.start(), m.end()) and int(m["a"]) < int(m["b"]):
            a, b = time(int(m["a"])), time(int(m["b"])) if int(m["b"]) < 24 else time(23, 59)
            if self.claim(m.start(), m.end(), "due_time", self.labels.time(a, b)):
                self.span = (a, b)
                return
        m = _BARE_HOUR.match(self.text, claim.end)
        if m is None:
            m = re.search(r"(?<!\w)(?P<prep>в|at)\s+(?P<h>[01]?\d|2[0-3])\s*,?\s*$", self.text[: claim.start], re.IGNORECASE)
        if m:
            self._take_hour(m)

    def _take_hour(self, m: re.Match[str]) -> None:
        hour = int(m["h"])
        # Nobody plans for five in the morning by typing "в 5".
        moment = time(hour + 12 if 1 <= hour <= 7 else hour)
        if self.claim(m.start(), m.end(), "due_time", self.labels.time(moment)):
            self.out.due_time = moment

    def windows(self) -> None:
        """A part of the day instead of a time."""
        if self.span or self.out.due_time:
            return
        m = _WINDOW_AFTER_DAY.match(self.text, self.day_claim.end) if self.day_claim else None
        if m is None:
            m = next((x for x in _WINDOW.finditer(self.text) if x[0].casefold() == "tonight" or self.free(x.start(), x.end())), None)
        if m is None:
            return
        name = next(k for k in _WINDOWS if m[k])
        if (hour := _BARE_HOUR.match(self.text, m.end())) and self.free(m.start(), hour.end()) and 1 <= int(hour["h"]) <= 12:
            # "вечером в 7" is nineteen o'clock, "утром в 7" is not.
            h = int(hour["h"]) % 12
            moment = time(h if name == "morning" else h + 12 if name == "evening" or h < 7 else h)
            if self.claim(m.start(), hour.end(), "due_time", self.labels.time(moment)):
                self.out.due_time = moment
                return
        tonight = m[0].casefold() == "tonight"  # already claimed as the day
        if tonight or self.claim(m.start(), m.end(), "window", _WINDOWS[name][1][self.labels.english]):
            self.out.window = name
            if self.day is None and not self.rule:
                late = self.now.time() >= _WINDOWS[name][0]
                self.day = (None, self.today + timedelta(days=late))

    def _is_that_day(self) -> bool:
        """Whether the date says when to do it rather than when it has to be ready."""
        if self.out.kind != "task" or self.out.course_id is not None or self.out.project_id is not None or self.vague_day:
            return False
        if _HAND_IN.match(self.out.title):
            return False
        return not any(_BY.match(self.text, c.start) for c in self.claims if c.field in ("due_date", "due_time"))

    def durations(self) -> None:
        for hit in find_durations(self.text):
            if not self.free(hit.start, hit.end) or hit.minutes > 24 * 60:
                continue
            phrase = self.text[hit.start : hit.end]
            prep = self.before(_ESTIMATE_PREP, hit.start)
            if prep is None and self.before(_NOT_ESTIMATE, hit.start) is not None:
                continue
            if _RATE_AHEAD.match(self.text, hit.end):
                continue
            compact = _COMPACT_UNIT.search(phrase) is not None
            if not (compact or prep is not None or self.at_edge(hit.start, hit.end, only_end=True)):
                continue  # "10 минут тишины" reads as a title
            start = hit.start if prep is None else prep
            if self.claim(start, hit.end, "estimate_min", self.labels.minutes(hit.minutes)):
                self.out.estimate_min = hit.minutes
                return

    # -- result --

    def kinds(self) -> list[_Claim]:
        """Kind words stay in the title; they are only highlighted."""
        for work in find_work(self.text):
            if work.family not in _QUICK_FAMILIES or not self.free(work.start, work.end):
                continue
            if self._incidental(work):
                continue
            self.out.kind = work.kind
            return [_Claim(work.start, work.end, "kind", self.labels.w["kinds"][work.kind])]
        return []

    def implied_course(self) -> list[_Claim]:
        """"Лаба 6 по физике": the course is clear without "@". The words stay in the title as well."""
        out = self.out
        if out.course_id is not None or out.project_id is not None:
            return []
        rest = list(self.text)
        for start, end in [(c.start, c.end) for c in self.claims] + self.protected:
            rest[start:end] = " " * (end - start)
        hit = course_in_text("".join(rest), self.courses, study=out.kind != "task")
        if hit is None:
            return []
        out.course_id = hit[0]
        return [_Claim(hit[1], hit[2], "course_id", next(title for key, title, _ in self.courses if key == hit[0]))]

    def _incidental(self, work: Work) -> bool:
        phrase = work.text.strip()
        if _GENERIC_WORK.match(phrase) and not work.numbers:
            return not (work.kind == "quiz" and re.match(r"\s+по\s", self.text[work.end :]))
        about = self.before(_ABOUT, work.start) is not None
        if work.kind in ("exam", "quiz", "presentation", "project", "reading"):
            return about or _AROUND_EXAM.match(self.text, work.end) is not None
        return False

    def title(self) -> str:
        parts: list[str] = []
        position = 0
        for c in sorted(self.claims, key=lambda c: c.start):
            parts.append(self.text[position : c.start])
            parts.append(_GAP if c.keep is None else c.keep)
            position = c.end
        parts.append(self.text[position:])
        return _tidy("".join(parts)) or squash(self.text)

    def inline_tags(self) -> None:
        """"Исправить #баг в логине" must still read as a sentence, so a tag inside it keeps its word."""
        for c in self.claims:
            if c.field != "tags":
                continue
            word = self.text[c.start + 1 : c.end]
            dangling = re.search(rf"(?<!\w){_DANGLING}\s+$", self.text[: c.start], re.IGNORECASE)
            if dangling or not (self.at_edge(c.start, c.end)):
                c.keep = word

    def finish(self) -> QuickAdd:
        out = self.out
        hints = self.kinds()
        hints += self.implied_course()
        self.inline_tags()
        out.title = self.title()
        if self.text[:1].isupper() and out.title[:1].islower() and not self.text.startswith(out.title[:1]):
            out.title = out.title[:1].upper() + out.title[1:]  # "Завтра позвонить маме"
        if self.rule:
            order = ("FREQ", "INTERVAL", "BYDAY", "BYMONTHDAY", "UNTIL")
            out.rrule = ";".join(f"{k}={self.rule[k]}" for k in order if k in self.rule)
        moment = self.span[0] if self.span else out.due_time
        first, due = self.day or (None, None)
        if due is None and (moment or self.rule):
            due = self._first_day(moment)
        elif due and self.rule and "BYDAY" in self.rule:
            due = self._first_day(moment, due)
        meeting = _MEETING_FIRST.match(out.title) is not None and out.kind == "task"
        if self.span and out.kind not in ("exam", "quiz"):
            self._event(due or self.today, *self.span)
        elif self.span:
            out.due_date, out.due_time = due, self.span[0]
            out.duration_min = _minutes_between(*self.span)
        elif meeting and out.due_time and due:
            end = datetime.combine(due, out.due_time) + timedelta(minutes=out.estimate_min or 60)
            self._event(due, out.due_time, end.time())
            out.estimate_min = None
        else:
            out.due_date, out.start_date = due, first or (due if self._is_that_day() else None)
        renamed = {"due_date": "start", "due_time": "start", "estimate_min": "end"} if out.type == "event" else {}
        claims = [replace(c, field=renamed.get(c.field, c.field)) for c in self.claims] + hints
        out.tokens = _tokens(self.text, claims)
        return out

    def _event(self, day: date, first: time, last: time) -> None:
        out = self.out
        out.type = "event"
        out.start = datetime.combine(day, first, self.tz)
        out.end = datetime.combine(day + timedelta(days=last <= first), last, self.tz)
        out.due_date = out.due_time = out.start_date = None
        words = out.title
        out.kind = next((kind for kind, pattern in _EVENT_WORDS if pattern.search(words)), "event")

    def _first_day(self, moment: time | None, base: date | None = None) -> date:
        """First day a rule or a bare time can still happen."""
        day = base or self.today
        if day == self.today and moment and moment <= self.now.time():
            day += timedelta(days=1)
        if by := self.rule.get("BYDAY"):
            wanted = {_RRULE_DAYS.index(d) for d in by.split(",")}
            while day.weekday() not in wanted:
                day += timedelta(days=1)
        elif number := self.rule.get("BYMONTHDAY"):
            while day.day != int(number):
                day += timedelta(days=1)
        return day


_GAP = "\x00"


def _tidy(text: str) -> str:
    """Close the gaps left by removed phrases so that the title reads naturally."""
    if _GAP not in text:
        return squash(text)
    text = re.sub(rf"[(\[]\s*(?:{_GAP}[\s,;]*)+[)\]]", _GAP, text)
    text = re.sub(rf"{_GAP}(?:[\s,;]*{_GAP})+", _GAP, text)
    text = re.sub(rf"(?<!\w){_DANGLING}\s*(?={_GAP}\s*(?:$|[,;.)]))", "", text, flags=re.IGNORECASE)
    text = re.sub(rf"{_GAP}\s*(?:{_DANGLING}\s*)?$", _GAP, text, flags=re.IGNORECASE)
    text = re.sub(rf"^[\s,;:.|/—–-]*{_GAP}[\s,;:.|/—–-]*", "", text)
    text = re.sub(rf"[\s,;:|/—–-]*{_GAP}[\s,;:|/—–-]*$", "", text)
    text = re.sub(rf"[\s,;]*{_GAP}\s*(?=[,;:.!?)])", "", text)
    text = re.sub(rf"\s*{_GAP}\s*", " ", text)
    return squash(text)


def _tokens(text: str, claims: Iterable[_Claim]) -> list[Token]:
    wide = any(ord(ch) > 0xFFFF for ch in text)

    def offset(i: int) -> int:
        return i + sum(ord(ch) > 0xFFFF for ch in text[:i]) if wide else i

    return [Token(offset(c.start), offset(c.end), c.field, c.label) for c in sorted(claims, key=lambda c: c.start)]


def _title_prefix(text: str, title: str) -> int:
    """Length of a multi-word mention such as "Data Structures" at the beginning of `text`."""
    words = [m for m in re.finditer(r"\w+", text)][:6]
    names = re.findall(r"\w+", fold(title))
    end = matched = 0
    for word, name in zip(words, names, strict=False):
        if fold(word.group()) != name or (matched and text[end : word.start()].strip(" &-")):
            break
        end, matched = word.end(), matched + 1
    return end if matched > 1 else 0


def _rule_part(name: str, m: re.Match[str]) -> dict[str, str] | None:
    groups = m.groupdict()
    if name == "workdays":
        return {"FREQ": "WEEKLY", "BYDAY": ",".join(_RRULE_DAYS[:5])}
    if name == "weekends":
        return {"FREQ": "WEEKLY", "BYDAY": "SA,SU"}
    if name == "weekdays":
        days = ",".join(_RRULE_DAYS[d - 1] for d in weekdays_in(groups["list"]))
        rule = {"FREQ": "WEEKLY", "BYDAY": days}
        return {**rule, "INTERVAL": "2"} if groups.get("nth") else rule
    if name == "monthday":
        day = int(groups["d1"] or groups["d2"] or groups["d3"])
        return {"FREQ": "MONTHLY", "BYMONTHDAY": str(day)} if 1 <= day <= 31 else None
    unit = fold(groups["unit"])
    freq = next((f for f, stems in _UNITS if unit.startswith(stems)), None)
    if freq is None:
        return None
    if name != "interval":
        return {"FREQ": freq}
    n = fold(groups["n"])
    count = int(n) if n.isdigit() else _NUMERALS.get(n, 2)
    return {"FREQ": freq, "INTERVAL": str(count)} if count > 1 else {"FREQ": freq}


def _add_months(day: date, months: int) -> date:
    index = day.month - 1 + months
    year, month = day.year + index // 12, index % 12 + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def _month_end(day: date) -> date:
    return day.replace(day=calendar.monthrange(day.year, day.month)[1])


def _minutes_between(a: time, b: time) -> int:
    return (b.hour * 60 + b.minute - a.hour * 60 - a.minute) % (24 * 60)


def parse_quick_add(
    text: str,
    *,
    now: datetime,
    tz: tzinfo | str,
    courses: Sequence[tuple[Hashable, str, str]] = (),
    projects: Sequence[tuple[Hashable, str]] = (),
    areas: Sequence[tuple[Hashable, str]] = (),
    locale: str = "ru",
    ignore: Iterable[str] = (),
) -> QuickAdd:
    """Understand one line typed by a person. Courses are (id, title, code), projects and areas (id, title).

    Phrases in `ignore` are plain text: the person has said that they mean nothing special.
    """
    parser = _Parser(text, now, ZoneInfo(tz) if isinstance(tz, str) else tz, locale, ignore)
    parser.courses = courses
    if not text.strip():
        return parser.out
    parser.priority()
    parser.tags()
    parser.mentions(
        (
            ("course_id", courses),
            ("project_id", [(key, title, "") for key, title in projects]),
            ("area_id", [(key, title, "") for key, title in areas]),
        )
    )
    parser.recurrence()
    parser.dates()
    parser.times()
    parser.windows()
    parser.durations()
    return parser.finish()
