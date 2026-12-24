"""Phrases for the few texts that are written on the server: notifications, previews and built-in answers.

The interface translates everything else itself. Wording follows docs/design.md: short, factual, neutral about the past.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from functools import lru_cache

_DAYS_RU = ("понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье")
_DAYS_RU_SHORT = ("пн", "вт", "ср", "чт", "пт", "сб", "вс")
_DAYS_EN = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
_DAYS_EN_SHORT = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_MONTHS_RU = (
    "января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря",
)  # fmt: skip
_MONTHS_EN = (
    "January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December",
)  # fmt: skip

# noun → (one, few, many) in Russian, (one, many) in English
_NOUNS: dict[str, tuple[tuple[str, str, str], tuple[str, str]]] = {
    "task": (("задача", "задачи", "задач"), ("task", "tasks")),
    "task_acc": (("задачу", "задачи", "задач"), ("task", "tasks")),
    "event": (("событие", "события", "событий"), ("event", "events")),
    "class": (("занятие", "занятия", "занятий"), ("class", "classes")),
    "exam": (("экзамен", "экзамена", "экзаменов"), ("exam", "exams")),
    "block": (("блок", "блока", "блоков"), ("block", "blocks")),
    "step": (("шаг", "шага", "шагов"), ("step", "steps")),
    "milestone": (("этап", "этапа", "этапов"), ("milestone", "milestones")),
    "material": (("материал", "материала", "материалов"), ("resource", "resources")),
    "subtask": (("подзадача", "подзадачи", "подзадач"), ("subtask", "subtasks")),
    "deadline": (("срок", "срока", "сроков"), ("deadline", "deadlines")),
    "day": (("день", "дня", "дней"), ("day", "days")),
    "week": (("неделя", "недели", "недель"), ("week", "weeks")),
    "week_acc": (("неделю", "недели", "недель"), ("week", "weeks")),
    "time": (("раз", "раза", "раз"), ("time", "times")),
    "point": (("балл", "балла", "баллов"), ("point", "points")),
    "change": (("изменение", "изменения", "изменений"), ("change", "changes")),
}


def russian_form(n: int, one: str, few: str, many: str) -> str:
    """1 задача, 2 задачи, 5 задач, 11 задач, 21 задача."""
    tens, units = abs(n) % 100, abs(n) % 10
    if 10 < tens < 20:
        return many
    if units == 1:
        return one
    return few if 2 <= units <= 4 else many


class Lang:
    """Locale-aware formatting of numbers, dates and recurrence rules."""

    def __init__(self, locale: str):
        self.locale = "en" if locale == "en" else "ru"
        self.ru = self.locale == "ru"

    def pick(self, ru: str, en: str) -> str:
        return ru if self.ru else en

    def count(self, n: int, noun: str) -> str:
        return f"{n} {self.noun(n, noun)}"

    def noun(self, n: int, noun: str) -> str:
        ru, en = _NOUNS[noun]
        return russian_form(n, *ru) if self.ru else en[n != 1]

    def duration(self, minutes: float) -> str:
        """1 ч 30 мин / 1 h 30 min, with non-breaking spaces between numbers and units."""
        hours, rest = divmod(max(0, round(minutes)), 60)
        parts = [f"{hours}\u00a0{self.pick('ч', 'h')}"] if hours else []
        if rest or not hours:
            parts.append(f"{rest}\u00a0{self.pick('мин', 'min')}")
        return "\u00a0".join(parts)

    def number(self, value: float, digits: int = 1) -> str:
        text = f"{round(value, digits):.{digits}f}".rstrip("0").rstrip(".") if digits else str(round(value))
        return text.replace(".", ",") if self.ru else text

    def percent(self, value: float) -> str:
        return f"{self.number(value)}{chr(0xA0) if self.ru else ''}%"

    def join(self, items: list[str]) -> str:
        """a, b и c / a, b and c"""
        if len(items) < 2:
            return "".join(items)
        return f"{', '.join(items[:-1])} {self.pick('и', 'and')} {items[-1]}"

    # --- dates and times ---------------------------------------------------------------------------

    def weekday(self, day: date) -> str:
        return (_DAYS_RU if self.ru else _DAYS_EN)[day.weekday()]

    def weekday_short(self, day: date) -> str:
        return (_DAYS_RU_SHORT if self.ru else _DAYS_EN_SHORT)[day.weekday()]

    def date(self, day: date, today: date) -> str:
        """18 января; the year only when it is not the current one."""
        text = f"{day.day} {(_MONTHS_RU if self.ru else _MONTHS_EN)[day.month - 1]}"
        return text if day.year == today.year else f"{text} {day.year}"

    def full_date(self, day: date, today: date) -> str:
        """понедельник, 18 января"""
        return f"{self.weekday(day)}, {self.date(day, today)}"

    def day(self, day: date, today: date) -> str:
        """сегодня, завтра, пт, 22 января"""
        near = {0: ("сегодня", "today"), 1: ("завтра", "tomorrow"), -1: ("вчера", "yesterday")}
        if pair := near.get((day - today).days):
            return self.pick(*pair)
        return f"{self.weekday_short(day)}, {self.date(day, today)}"

    def in_days(self, days: int) -> str:
        if days <= 1:
            return self.pick("сегодня", "today") if days <= 0 else self.pick("завтра", "tomorrow")
        return self.pick(f"через {self.count(days, 'day')}", f"in {self.count(days, 'day')}")

    def time(self, t: time | datetime) -> str:
        return f"{t:%H:%M}"

    def span(self, start: time | datetime, end: time | datetime) -> str:
        return f"{start:%H:%M}–{end:%H:%M}"

    def due(self, day: date | None, at: time | None, today: date) -> str:
        if day is None:
            return self.pick("без срока", "no date")
        return f"{self.day(day, today)}, {self.time(at)}" if at else self.day(day, today)

    # --- recurrence --------------------------------------------------------------------------------

    def rule(self, rule: str) -> str:
        """каждую неделю: пн, ср / every week: Mon, Wed"""
        parts = dict(p.split("=", 1) for p in rule.split(";") if "=" in p)
        freq, n = parts.get("FREQ", ""), int(parts.get("INTERVAL", "1") or 1)
        days = [d[-2:] for d in parts.get("BYDAY", "").split(",") if d]
        if days == ["MO", "TU", "WE", "TH", "FR"] and n == 1:
            text = self.pick("по будням", "on weekdays")
        else:
            text = self._frequency(freq, n)
            names = [self._rule_day(d) for d in days]
            if any(names):
                text += ": " + ", ".join(filter(None, names))
        if until := parts.get("UNTIL"):
            last = date(int(until[:4]), int(until[4:6]), int(until[6:8]))
            text += self.pick(" до ", " until ") + f"{last:%d.%m.%Y}"
        elif count := parts.get("COUNT"):
            text += ", " + self.count(int(count), "time")
        return text

    def _frequency(self, freq: str, n: int) -> str:
        once = {
            "DAILY": ("каждый день", "every day"), "WEEKLY": ("каждую неделю", "every week"),
            "MONTHLY": ("каждый месяц", "every month"), "YEARLY": ("каждый год", "every year"),
        }  # fmt: skip
        units = {
            "DAILY": (("день", "дня", "дней"), "days"), "WEEKLY": (("неделю", "недели", "недель"), "weeks"),
            "MONTHLY": (("месяц", "месяца", "месяцев"), "months"), "YEARLY": (("год", "года", "лет"), "years"),
        }  # fmt: skip
        if freq not in once:
            return self.pick("повторяется", "repeats")
        if n == 1:
            return self.pick(*once[freq])
        ru, en = units[freq]
        return self.pick(f"раз в {n} {russian_form(n, *ru)}", f"every {n} {en}")

    def _rule_day(self, code: str) -> str:
        order = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")
        return (_DAYS_RU_SHORT if self.ru else _DAYS_EN_SHORT)[order.index(code)] if code in order else ""


@lru_cache(maxsize=2)
def lang(locale: str) -> Lang:
    return Lang(locale)


def capital(text: str) -> str:
    return text[:1].upper() + text[1:]


def days_between(first: date, last: date) -> list[date]:
    return [first + timedelta(days=i) for i in range((last - first).days + 1)]
