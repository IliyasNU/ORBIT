"""Dates, times, durations, weekdays and teaching weeks in Russian and English text.

Everything here is pure. Every match carries its position, so callers can show where a value came from and
remove exactly what was understood. Incomplete dates ("15 сентября", "15.09") are completed from a `Reference`.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date, time, timedelta
from itertools import pairwise

from .text import DASH

# --- vocabulary ------------------------------------------------------------------------------------

MONTHS_RU = (
    r"январ[ьяе]|янв|феврал[ьяе]|февр?|март[ае]?|мар|апрел[ьяе]|апр|ма[йя]|июн[ьяе]|июн|июл[ьяе]|июл|август[ае]?|авг"
    r"|сентябр[ьяе]|сент?|октябр[ьяе]|окт|ноябр[ьяе]|нояб?|декабр[ьяе]|дек"
    # Kazakh, with the case endings of "5 ақпанда" and "12 сәуірге дейін"
    r"|(?:қаңтар|ақпан|наурыз|сәуір|мамыр|маусым|шілде|тамыз|қыркүйек|қазан|қараша|желтоқсан)(?:[дт][ае]н?|[ғгқк][ае]|[дтн][ыі]ң|ы|і)?"
)
MONTHS_EN = (
    r"january|jan|february|feb|march|mar|april|apr|may|june|jun|july|jul|august|aug|september|sept?|october|oct"
    r"|november|nov|december|dec"
)
_MONTH_KEYS = {
    key: number
    for number, keys in enumerate(
        ("янв jan қаң", "фев feb ақп", "мар mar нау", "апр apr сәу", "май мая may мам", "июн jun мау", "июл jul шіл",
         "авг aug там", "сен sep қыр", "окт oct қаз", "ноя nov қар", "дек dec жел"),
        start=1,
    )
    for key in keys.split()
}  # fmt: skip

_WEEKDAYS_RU = {
    1: r"понедельник(?:а|у|ом|е|и|ам|ов|ах)?|пнд?|дүйсенбі(?:де|ден|ге|сі)?",
    2: r"вторник(?:а|у|ом|е|и|ам|ов|ах)?|втр?|сейсенбі(?:де|ден|ге|сі)?",
    3: r"сред(?:а|у|ы|е|ой|ам|ах)|срд?|сәрсенбі(?:де|ден|ге|сі)?",
    4: r"четверг(?:а|у|ом|е|и|ам|ов|ах)?|чтв?|бейсенбі(?:де|ден|ге|сі)?",
    5: r"пятниц(?:а|у|ы|е|ей|ам|ах)?|птн?|жұма(?:да|дан|ға|сы)?",
    6: r"суббот(?:а|у|ы|е|ой|ам|ах)?|сбт?|сенбі(?:де|ден|ге|сі)?",
    7: r"воскресень(?:е|я|ю|ем|ям|ях)|воскресений|вск?|жексенбі(?:де|ден|ге|сі)?",
}
_WEEKDAYS_EN = {
    1: r"mondays?|mon",
    2: r"tuesdays?|tues|tue",
    3: r"wednesdays?|weds|wed",
    4: r"thursdays?|thurs|thur|thu",
    5: r"fridays?|fri",
    6: r"saturdays?|sat",
    7: r"sundays?|sun",
}
_WEEKDAY = "|".join(
    f"(?P<{prefix}{n}>{names})"
    for prefix, table in (("ru", _WEEKDAYS_RU), ("en", _WEEKDAYS_EN))
    for n, names in table.items()
)
WEEKDAY = re.sub(r"\?P<\w+>", "?:", _WEEKDAY)
_COMPACT_DAYS = {"m": 1, "t": 2, "tu": 2, "w": 3, "th": 4, "r": 4, "f": 5, "sa": 6, "su": 7}

ORDINALS = {
    word: n
    for n, words in enumerate(
        ("перв first бірінш", "втор second екінш", "трет third үшінш", "четверт четвёрт fourth төртінш", "пят fifth", "шест sixth", "седьм seventh",
         "восьм eighth", "девят ninth", "десят tenth", "одиннадцат eleventh", "двенадцат twelfth",
         "тринадцат thirteenth", "четырнадцат fourteenth", "пятнадцат fifteenth", "шестнадцат sixteenth"),
        start=1,
    )
    for word in words.split()
}  # fmt: skip


def _i(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE)


# --- results ---------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Reference:
    """What is known about the calendar around a text; used to complete dates written without a year."""

    start: date | None = None  # term
    end: date | None = None
    today: date | None = None
    month_first: bool = False  # 9/10 is September 10
    upcoming: bool = False  # take the next occurrence after `today` rather than the closest one

    def complete(self, month: int, day: int, weekday: int | None = None) -> date | None:
        anchor = self.start or self.end or self.today
        if anchor is None:
            return None
        options = [d for y in range(anchor.year - 1, anchor.year + 3) if (d := make_date(y, month, day))]
        if not options:
            return None
        if self.start or self.end:
            lo = self.start or (self.end or anchor) - timedelta(days=130)
            hi = self.end or lo + timedelta(days=130)
            return min(options, key=lambda d: max((lo - d).days, (d - hi).days, 0))
        if self.upcoming:
            return next((d for d in options if d >= anchor), options[-1])
        # Documents are read around the start of a term: most of their dates are still ahead.
        centre = anchor + timedelta(days=60)
        if weekday is not None:
            matching = [d for d in options if d.isoweekday() == weekday and abs((d - centre).days) < 400]
            options = matching or options
        return min(options, key=lambda d: abs((d - centre).days))


@dataclass(frozen=True, slots=True)
class DateHit:
    start: int
    end: int
    date: date
    until: date | None = None  # last day when a range was written
    year_given: bool = False
    weak: bool = False  # could just as well be a section number, a fraction or a price
    ambiguous: bool = False  # 03/04/2027: day and month could be swapped

    @property
    def last(self) -> date:
        return self.until or self.date


@dataclass(frozen=True, slots=True)
class TimeHit:
    start: int
    end: int
    time: time
    until: time | None = None


@dataclass(frozen=True, slots=True)
class DurationHit:
    start: int
    end: int
    minutes: int


@dataclass(frozen=True, slots=True)
class WeekdayHit:
    start: int
    end: int
    days: tuple[int, ...]  # ISO weekdays, sorted


@dataclass(frozen=True, slots=True)
class WeekHit:
    start: int
    end: int
    weeks: tuple[int, ...]


def make_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


# --- dates -----------------------------------------------------------------------------------------

_DAY = r"(?:3[01]|[12]\d|0?[1-9])"
_ORD = r"(?:\s?(?:st|nd|rd|th)\b|\s?-?\s?(?:го|ого|е|ое)\b)?"
_JOIN = rf"(?:\s*(?:{DASH}|…|\.\.\.?|,|&)\s*|\s+(?:и|and|to|through|thru|по|до)\s+)"
_YEAR = (
    rf"(?:(?:\s*,?\s*|-)(?P<y>20\d\d)(?!\d|\s*{DASH}\s*20\d\d|/\d)|\s*'(?P<yy>\d\d)(?!\d))?"
    r"(?:\s*(?:г\.|года\b|год\b|г\b|ж\.|жыл\w*))?"
)
_NOT_DAY = r"(?!\d|\s*[:.]\d|\s*%|\s*(?:am|pm|a\.m|p\.m|points?|pts|балл|hours?|hrs?|min|мин|час|pages?|стр)\b)"

_DAY_MONTH = _i(
    rf"(?<![\w.:/])(?P<pre>(?:{_DAY}{_ORD}{_JOIN}){{0,12}})(?P<d>{_DAY}){_ORD}(?:\s*of\s+|\s+|-(?=[a-zа-я])|(?=[а-я]))"
    rf"(?P<m>{MONTHS_RU}|{MONTHS_EN})\b\.?{_YEAR}"
)
_MONTH_DAY = _i(
    rf"\b(?P<m>{MONTHS_EN})\b\.?\s*(?P<d>{_DAY}){_ORD}{_NOT_DAY}(?P<post>(?:{_JOIN}{_DAY}{_ORD}{_NOT_DAY}){{0,12}}){_YEAR}"
)
_ISO = re.compile(r"(?<![\d.\-/])(?P<y>20\d\d)(?P<s>[-./])(?P<m>\d{1,2})(?P=s)(?P<d>\d{1,2})(?!\d)")
_DOTTED = _i(
    rf"(?<![\d.,/:])(?:(?P<pre>{_DAY})(?P<gap>\s?{DASH}\s?))?(?P<d>{_DAY})\.(?P<m>0[1-9]|1[0-2]|[1-9](?=\.20\d\d))"
    r"(?:\.(?P<y>20\d\d|[234]\d)(?!\d))?(?!\d|\.\d|,\d|:\d)(?:\s*(?:г\.|года\b|год\b|г\b))?"
)
_SLASHED = re.compile(
    r"(?<![\d/.,])(?P<a>\d{1,2})/(?P<b>\d{1,2})(?:/(?P<y>20\d\d|[234]\d))?(?![\d/]|\.\d|\s*%)"
)
_DASHED = re.compile(rf"(?<![\d-])(?P<d>{_DAY})-(?P<m>0?[1-9]|1[0-2])-(?P<y>20\d\d)(?!\d)")

_NUMBERS = re.compile(r"\d+")
_CLOCK_AFTER = re.compile(rf"\s*{DASH}\s*(\d{{1,2}})[.:]([0-5]\d)(?!\d|\.\d)")
_CLOCK_BEFORE = re.compile(rf"(?<![\d.])(\d{{1,2}})[.:]([0-5]\d)\s*{DASH}\s*$")
_RANGE_GAP = _i(
    rf"\s*(?:{DASH}|…|\.\.\.?|to|through|thru|until|till|по|до)\s*(?:(?:{WEEKDAY})\b[.,]?\s*)?"
)
_ANY_WEEKDAY = _i(rf"(?<!\w)(?:{_WEEKDAY})(?!\w)")
_LEADING_WEEKDAY = _i(rf"\b(?:{_WEEKDAY})\b\.?\s*[,(]?\s*(?:the\s+)?$")
# "T 1/19", "Th 3/11": American course schedules
_LETTER_WEEKDAY = re.compile(r"(?:^|[\s|(&,])(Tu|Th|TH|Sa|Su|M|T|W|R|F)\.?\s*$")
_TRAILING_WEEKDAY = _i(rf"\s*[,(]?\s*(?:{_WEEKDAY})\b")

# A bare "15.09" is a date after these, and an exercise or section number after those.
_DATE_CUE = _i(
    r"(?:\b(?:до|к|ко|с|со|по|от|на|by|due|on|until|till|before|from|since|срок\w*|дедлайн\w*|deadlines?|сдач\w+|сдать"
    r"|дата|date|датой|позднее|позже)\s*[:—–-]?|[(:—–]|\s-)\s*$"
)
_NUMBER_CUE = _i(
    r"(?:№|§|#|\b(?:п|пп|гл|глав\w*|упр\w*|задач\w*|задани\w+|пример\w*|раздел\w*|рис|табл\w*|формул\w*|ex|exs|exercises?"
    r"|problems?|sections?|secs?|chapters?|ch|v|ver|version|верси\w+|python|java|fig|figure|table|rooms?|rm|ауд\w*"
    r"|каб\w*))\.?\s*(?:[\d.,\s]+(?:и|and|,)\s*)?$"
)
_LABEL_WORD = re.compile(r"(?:[^\W\d_]{2,}|№|#)\.?\s*$")
# "Лаба 3 – 15 сентября" is a numbered lab and its date, "Каникулы 3 – 15 сентября" is a range.
_NUMBERED_NOUN = _i(
    r"(?:№|#|\b(?:лаб\w*|работ\w*|задани\w*|и?дз|кр|рк|лр|кт|аб|ргр|ргз|тр|срсп?|сроп?|со?өж|sis|siw|iws|memos?|тапсырма\w*|бақылау\w*|жұмыс\w*|жоба\w*|тест\w*|квиз\w*|экзамен\w*|контрол\w*|эссе|реферат\w*|проект\w*"
    r"|модул\w*|тем\w*|лекци\w*|семинар\w*|заняти\w*|урок\w*|глав\w*|раздел\w*|част\w*|этап\w*|шаг\w*|упражнени\w*|задач\w*"
    r"|отч[её]т\w*|доклад\w*|недел\w*|нед|hws?|homework\w*|labs?|quiz\w*|tests?|exams?|midterms?|finals?|essays?|assignments?"
    r"|projects?|papers?|reports?|weeks?|wk|modules?|topics?|lectures?|lessons?|units?|chapters?|parts?|sections?|steps?|stages?"
    r"|milestones?|sets?|sheets?|problems?|exercises?|sprints?|спринт\w*))\.?\s*(?:[-–]|№|#)?\s*$"
)
_BEFORE_DATE = _i(
    r"\b(?:с|со|от|до|к|по|на|from|between|on|by|due|until|before|the|dates?|даты?|дней|период\w*|сроки?|сдать|сдача"
    r"|недел\w*|нед|weeks?|wk"
    rf"|{WEEKDAY})\.?,?\s*$"
)


@dataclass(slots=True)
class _Raw:
    start: int
    end: int
    month: int
    day: int
    year: int | None
    weak: bool = False
    ambiguous: bool = False
    until: tuple[int, int, int | None] | None = None  # month, day, year


def _month(token: str) -> int:
    return _MONTH_KEYS[token.casefold()[:3]]


def _year(m: re.Match[str]) -> int | None:
    groups = m.groupdict()
    value = groups.get("y") or groups.get("yy")
    if not value:
        return None
    return int(value) if len(value) == 4 else 2000 + int(value)


def _weekday_of(m: re.Match[str] | None) -> int | None:
    if m is None:
        return None
    return next((int(k[2]) for k, v in m.groupdict().items() if v and k[:2] in ("ru", "en")), None)


def weekdays_in(text: str) -> tuple[int, ...]:
    """ISO weekdays named anywhere in a text that is already known to list weekdays."""
    return tuple(sorted({_weekday_of(m) or 0 for m in _ANY_WEEKDAY.finditer(text)}))


def _numbers(text: str) -> list[int]:
    return [int(n) for n in _NUMBERS.findall(text)]


def _increasing(values: list[int]) -> bool:
    return all(a < b for a, b in pairwise(values))


def _is_span(joins: str) -> bool:
    return bool(re.search(rf"{DASH}|…|\.\.|\b(?:to|through|thru|по|до)\b", joins, re.IGNORECASE))


def _expand(text: str, base: _Raw, listed: str, offset: int, before: bool) -> list[_Raw]:
    """Resolve day lists and ranges that share one month: `5, 12 и 19 февраля`, `March 22–26`."""
    numbers = [(m.start() + offset, m.end() + offset, int(m.group())) for m in _NUMBERS.finditer(listed)]
    if not numbers:
        return [base]
    values = [n for _, _, n in numbers]
    span = _is_span(listed)
    if span and len(numbers) == 1:
        other = values[0]
        lo, hi = (other, base.day) if before else (base.day, other)
        if before:
            # "Лаба 3 – 15 сентября" is a numbered lab and its date, "3–15 сентября" is a range.
            tight = re.search(rf"\d{DASH}", listed)
            if not tight and _NUMBERED_NOUN.search(_before(text, numbers[0][0])):
                return [base]
        if lo >= hi:
            return [base]
        if before:
            return [replace(base, start=numbers[0][0], day=lo, until=(base.month, hi, base.year))]
        return [replace(base, until=(base.month, hi, base.year))]
    if span:
        return [base]
    order = [*values, base.day] if before else [base.day, *values]
    joined = re.search(r"\b(?:и|and)\b|&", listed, re.IGNORECASE) is not None
    if not _increasing(order) or not (joined or len(order) > 2):
        return [base]
    if before:
        head = _before(text, numbers[0][0])
        if _NUMBER_CUE.search(head) or (_LABEL_WORD.search(head) and not _BEFORE_DATE.search(head) and not joined):
            return [base]
    extra = [replace(base, start=s, end=e, day=n) for s, e, n in numbers]
    if not before:
        base, extra[-1] = replace(base, end=offset), replace(extra[-1], end=base.end)
    return sorted([*extra, base], key=lambda r: r.start)


def _before(text: str, end: int) -> str:
    """What stands directly before a position. Cues are short, and a line can hold hundreds of dates."""
    return text[max(0, end - 80) : end]


def _raw_dates(text: str, ref: Reference, loose: bool) -> list[_Raw]:
    found: list[_Raw] = []

    for m in _DAY_MONTH.finditer(text):
        token = m["m"]
        if token.casefold() == "may" and token.islower() and not (loose and _month_like(text, m.end())):
            continue
        # "HW 3 March 5": the number belongs to the homework, the date follows.
        after = re.match(rf"\s+{_DAY}{_ORD}{_NOT_DAY}", text[m.end("m") :], re.IGNORECASE)
        head = _before(text, m.start("d"))
        if after and not m["y"] and _LABEL_WORD.search(head) and not _BEFORE_DATE.search(head):
            continue
        base = _Raw(m.start("d"), m.end(), _month(token), int(m["d"]), _year(m))
        found += _expand(text, base, m["pre"], m.start("pre"), before=True)

    for m in _MONTH_DAY.finditer(text):
        token = m["m"]
        if token.casefold() == "may" and token.islower() and not loose:
            continue
        base = _Raw(m.start(), m.end(), _month(token), int(m["d"]), _year(m))
        found += _expand(text, base, m["post"], m.start("post"), before=False)

    for m in _ISO.finditer(text):
        found.append(_Raw(m.start(), m.end(), int(m["m"]), int(m["d"]), int(m["y"])))
    for m in _DASHED.finditer(text):
        found.append(_Raw(m.start(), m.end(), int(m["m"]), int(m["d"]), int(m["y"])))

    for m in _DOTTED.finditer(text):
        if m["y"] is None and _part_of_time_range(text, m):
            continue
        month, day, year = int(m["m"]), int(m["d"]), _year(m)
        raw = _Raw(m.start("d"), m.end(), month, day, year)
        head = _before(text, m.start())
        labelled = m["gap"] and " " in m["gap"] and _NUMBERED_NOUN.search(head)
        if m["pre"] and int(m["pre"]) < day and not labelled:
            raw = replace(raw, start=m.start("pre"), day=int(m["pre"]), until=(month, day, year))
        found.append(replace(raw, weak=year is None and _doubtful(text, raw, m["m"])))

    for m in _SLASHED.finditer(text):
        raw = _slashed(text, m, ref)
        if raw:
            found.append(raw)
    return found


def _month_like(text: str, end: int) -> bool:
    """`5 may` typed in lower case is a date only when no verb follows ("question 5 may be skipped")."""
    return not re.match(r"\s+(?:be|not|have|also|take|need|use|only|still|or|include|contain|change)\b", text[end:])


def _part_of_time_range(text: str, m: re.Match[str]) -> bool:
    """`10.10` in `10.10-11.25`: the other half cannot be a date, so both are times."""
    after = _CLOCK_AFTER.match(text, m.end())
    before = _CLOCK_BEFORE.search(_before(text, m.start("d")))
    other = after or before
    return other is not None and not (1 <= int(other[2]) <= 12 and 1 <= int(other[1]) <= 31)


def _doubtful(text: str, raw: _Raw, month: str) -> bool:
    head = _before(text, raw.start)
    if _NUMBER_CUE.search(head):
        return True
    if _DATE_CUE.search(head) or _LEADING_WEEKDAY.search(head):
        return False
    if re.match(r"\s*,?\s*(?:в\s+|at\s+)?\d{1,2}:\d\d", text[raw.end :]) or _TRAILING_WEEKDAY.match(text, raw.end):
        return False
    padded = month.startswith("0") or text[raw.start] == "0" or raw.day > 9
    return bool(head.strip()) or not padded


def _slashed(text: str, m: re.Match[str], ref: Reference) -> _Raw | None:
    a, b, year = int(m["a"]), int(m["b"]), _year(m)
    if (a, b) == (24, 7) and year is None:
        return None
    day_first, month_first = 1 <= b <= 12 and 1 <= a <= 31, 1 <= a <= 12 and 1 <= b <= 31
    if not day_first and not month_first:
        return None
    use_month_first = month_first and (ref.month_first or not day_first)
    both = day_first and month_first and a != b
    head = _before(text, m.start())
    letter = _LETTER_WEEKDAY.search(head)
    weekday = (
        _weekday_of(_LEADING_WEEKDAY.search(head))
        or _weekday_of(_TRAILING_WEEKDAY.match(text, m.end()))
        or (_COMPACT_DAYS[letter[1].casefold()] if letter else None)
    )
    if both and weekday and year:
        fits = [make_date(year, b, a), make_date(year, a, b)]
        if fits[0] and fits[1] and (fits[0].isoweekday() == weekday) != (fits[1].isoweekday() == weekday):
            use_month_first, both = fits[1].isoweekday() == weekday, False
    month, day = (a, b) if use_month_first else (b, a)
    weak = year is None and not weekday and not _DATE_CUE.search(head)
    if weak and re.search(r"(?:\d|№|#)\s*$", head):
        return None
    return _Raw(m.start(), m.end(), month, day, year, weak=weak, ambiguous=both and not ref.month_first)


def find_dates(text: str, ref: Reference = Reference(), *, loose: bool = False) -> list[DateHit]:
    """All dates in order of appearance. `loose` accepts lower-case "5 may", as people type it by hand."""
    raws = _without_overlaps(_raw_dates(text, ref, loose))
    hits: list[DateHit] = []
    i = 0
    while i < len(raws):
        raw = raws[i]
        following = raws[i + 1] if i + 1 < len(raws) else None
        if (
            following
            and raw.until is None
            and following.until is None
            and _RANGE_GAP.fullmatch(text, raw.end, following.start)
        ):
            until = (following.month, following.day, following.year)
            merged = replace(
                raw,
                end=following.end,
                until=until,
                ambiguous=raw.ambiguous or following.ambiguous,
            )
            hit = _resolve(text, merged, ref)
            if hit and hit.until:
                hits.append(hit)
                i += 2
                continue
        hit = _resolve(text, raw, ref)
        if hit:
            hits.append(hit)
        i += 1
    return hits


def _without_overlaps(raws: Iterable[_Raw]) -> list[_Raw]:
    out: list[_Raw] = []
    for raw in sorted(raws, key=lambda r: (r.start, -r.end)):
        if out and raw.start < out[-1].end:
            continue
        out.append(raw)
    return out


def _resolve(text: str, raw: _Raw, ref: Reference) -> DateHit | None:
    year, until = raw.year, None
    if year is None and raw.until and raw.until[2]:
        # "18 января – 30 апреля 2027": the year is written once, at the end.
        year = raw.until[2] - ((raw.month, raw.day) > raw.until[:2])
    if year:
        first = make_date(year, raw.month, raw.day)
    else:
        weekday = _weekday_of(_LEADING_WEEKDAY.search(text, max(0, raw.start - 16), raw.start)) or _weekday_of(
            _TRAILING_WEEKDAY.match(text, raw.end)
        )
        first = ref.complete(raw.month, raw.day, weekday)
    if first is None:
        return None
    if raw.until:
        month, day, last_year = raw.until
        until = make_date(last_year or first.year + ((month, day) < (first.month, first.day)), month, day)
        if until is None or until < first or (until - first).days > 370:
            until = None
    return DateHit(
        raw.start, raw.end, first, until, year_given=year is not None, weak=raw.weak, ambiguous=raw.ambiguous
    )


def is_numbered(text: str, position: int) -> bool:
    """The number at `position` belongs to an exercise, section or version ("№ 12.05", "раздел 2.10")."""
    return _NUMBER_CUE.search(text, 0, position) is not None


def looks_month_first(text: str, ref: Reference = Reference()) -> bool:
    """Decide how a document writes 9/10: US-style only when its own dates prove it."""
    us = other = us_inside = other_inside = 0
    for m in _SLASHED.finditer(text):
        a, b, year = int(m["a"]), int(m["b"]), _year(m)
        if year is None and _doubtful_fraction(text, m):
            continue
        if a <= 12 < b <= 31:
            us += 1
        elif b <= 12 < a <= 31:
            other += 1
        elif ref.start and ref.end and 1 <= a <= 12 and 1 <= b <= 12:
            for inside, month, day in ((True, a, b), (False, b, a)):
                d = make_date(year, month, day) if year else ref.complete(month, day)
                if d and ref.start <= d <= ref.end + timedelta(days=21):
                    us_inside += inside
                    other_inside += not inside
    if us or other:
        return us > other
    return us_inside > other_inside


def _doubtful_fraction(text: str, m: re.Match[str]) -> bool:
    head = text[: m.start()]
    named = _LEADING_WEEKDAY.search(head[-24:]) or _LETTER_WEEKDAY.search(head[-8:])
    return not (named or _DATE_CUE.search(head[-24:]) or re.search(r"(?:^|[|\n])\s*$", head[-8:]))


# --- times -----------------------------------------------------------------------------------------

_AMPM = r"(?:\s?([ap])\.?\s?m\b\.?)?"
_CLOCK = rf"(\d{{1,2}})(?:([:.])([0-5]\d))?{_AMPM}"
_TIME_RANGE = _i(
    rf"(?<![\d.:,/])(?<!\d{DASH}){_CLOCK}\s*(?:{DASH}|…|\.\.\.?|\bto\b|\btill\b|\buntil\b|\bдо\b|\bпо\b)\s*{_CLOCK}(?![\d:%]|\.\d)"
)
_TIME = _i(r"(?<![\d.:,/])(\d{1,2}):([0-5]\d)(?::[0-5]\d)?(?:\s?([ap])\.?\s?m\b\.?)?(?!\d|:\d)")
_HOUR_AMPM = _i(r"(?<![\d.:,/])(\d{1,2})(?:\.([0-5]\d))?\s?([ap])\.?\s?m\b\.?")
_DOTTED_TIME = _i(rf"\b(?:в|к|до|с|at|by|from|начало|начала)\s*:?\s+(\d{{1,2}})(?:\.|{DASH})([0-5]\d)(?!\d|\.\d|\s*%)")
_HOUR_RU = _i(
    r"(?:\b(?:в|к|до|с|на)\s+)(\d{1,2})\s*(?:час(?:ов|а)?|ч)\b\.?(?:\s*([0-5]?\d)\s*мин\w*\.?)?(?:\s+(утра|дня|вечера|ночи)\b)?"
)
_HOUR_DAYPART = _i(r"(?<![\d.:,/])(\d{1,2})(?::([0-5]\d))?\s+(утра|дня|вечера|ночи)\b")
_NAMED_TIME = _i(r"\b(noon|midday|midnight|полдень|полудня|полудню|полночь|полуночи)\b")


def _clock(hour: int, minute: int = 0, half: str | None = None) -> time | None:
    """`half` is a|p for am/pm or a Russian part of the day."""
    half = (half or "").casefold()
    if half in ("a", "p"):
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if half == "p" else 0)
    elif (half in ("дня", "вечера") and hour < 12) or (half == "ночи" and 9 <= hour <= 11):
        hour += 12
    elif half == "ночи" and hour == 12:
        hour = 0
    if hour == 24 and minute == 0:
        return time(23, 59)
    return time(hour, minute) if hour <= 23 else None


def _range(m: re.Match[str], *, dotted: bool) -> tuple[time, time] | None:
    h1, sep1, m1, a1, h2, sep2, m2, a2 = m.groups()
    if not (a1 or a2):
        if not (sep1 or sep2):
            return None
        if ":" not in (sep1, sep2) and not dotted and _dates_not_times(h1, m1, h2, m2):
            return None
        if not (sep1 and sep2) and "." in (sep1, sep2):
            return None  # "9-10.5" is a pair of numbers, not a schedule
        if (sep1, sep2) == (".", ":") and not dotted and _dates_not_times(h1, m1, h1, m1):
            return None  # "13.04 до 23:59" is a day and the hour until which it lasts
    elif a1 and not a2 and not (sep1 or sep2):
        return None
    first = _clock(int(h1), int(m1 or 0), a1 or a2)
    last = _clock(int(h2), int(m2 or 0), a2 or a1)
    if first is None or last is None:
        return None
    if not a1 and a2 and first > last:
        # "11:30-12:45 PM" and "10-1 pm" start before noon.
        first = _clock(int(h1), int(m1 or 0), "a" if a2.casefold() == "p" else "p")
    return (first, last) if first and first != last else None


def _dates_not_times(h1: str, m1: str | None, h2: str, m2: str | None) -> bool:
    """`12.05-13.05` may be days in May; `9.00-10.15` cannot be."""
    pairs = ((h1, m1), (h2, m2))
    return all(x and 1 <= int(x) <= 12 and len(x) == 2 and 1 <= int(h) <= 31 for h, x in pairs)


def find_times(text: str, *, dotted: bool = False) -> list[TimeHit]:
    """Clock times and time ranges. `dotted` reads `12.05-13.05` as times: use it where only times are expected."""
    hits: list[TimeHit] = []

    def add(start: int, end: int, first: time | None, last: time | None = None) -> None:
        if first is not None and not any(start < h.end and end > h.start for h in hits):
            hits.append(TimeHit(start, end, first, last))

    for m in _TIME_RANGE.finditer(text):
        if pair := _range(m, dotted=dotted):
            add(m.start(), m.end(), *pair)
    for m in _TIME.finditer(text):
        add(m.start(), m.end(), _clock(int(m[1]), int(m[2]), m[3]))
    for m in _HOUR_AMPM.finditer(text):
        add(m.start(), m.end(), _clock(int(m[1]), int(m[2] or 0), m[3]))
    for m in _HOUR_DAYPART.finditer(text):
        add(m.start(), m.end(), _clock(int(m[1]), int(m[2] or 0), m[3]))
    for m in _HOUR_RU.finditer(text):
        add(m.start(1), m.end(), _clock(int(m[1]), int(m[2] or 0), m[3]))
    for m in _DOTTED_TIME.finditer(text):
        day, month = int(m[1]), int(m[2])
        date_like = 1 <= month <= 12 and 1 <= day <= 31 and not re.match(r"\s*(?:в|at|начал)", m[0], re.IGNORECASE)
        if not date_like:
            add(m.start(1), m.end(), _clock(day, month))
    for m in _NAMED_TIME.finditer(text):
        noon = m[1].casefold().startswith(("noon", "mid", "полд", "полуд")) and m[1].casefold() != "midnight"
        # A deadline "by midnight" is the end of that day, not its beginning.
        add(m.start(), m.end(), time(12) if noon else time(23, 59))
    return sorted(hits, key=lambda h: h.start)


# --- durations -------------------------------------------------------------------------------------

_DURATIONS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        _i(
            r"(?<![\w.,:/-])(?P<h>\d{1,3}(?:[.,]\d{1,2})?)\s*-?\s*(?P<acad>(?:академическ\w+|акад\w*\.?|academic)\s+)?"
            r"(?:час(?:а|ов|овой|овая|овое|овый)?|ч|hours?|hrs?|h)(?![\w])\.?"
            r"(?:\s*(?:и|and)?\s*(?P<m>[0-5]?\d)\s*-?\s*(?:минут\w*|мин|м|minutes?|mins?|m)(?!\w)\.?)?"
        ),
        "hm",
    ),
    (_i(r"(?<![\w.,:/-])(?P<h>\d{1,2})h(?P<m>[0-5]\d)(?:m|min)?(?!\w)"), "hm"),
    (_i(r"(?<![\w.,:/-])(?P<m>\d{1,3})\s*-?\s*(?:минут\w*|мин|minutes?|mins?)(?!\w)\.?"), "m"),
    (_i(r"(?<![\w.,:/-])(?P<m>\d{2,3})m(?!\w)"), "m"),
    (_i(r"\b(?:полтора\s+часа|an?\s+hour\s+and\s+a\s+half|one\s+and\s+a\s+half\s+hours)\b"), "90"),
    (_i(r"\b(?:полчаса|half\s+an\s+hour)\b"), "30"),
    (_i(r"\b(?:один\s+час|an\s+hour|one\s+hour)\b"), "60"),
    (_i(r"\b(?:два\s+часа|two\s+hours)\b"), "120"),
    (_i(r"\b(?:три\s+часа|three\s+hours)\b"), "180"),
)


def find_durations(text: str) -> list[DurationHit]:
    hits: list[DurationHit] = []
    for pattern, shape in _DURATIONS:
        for m in pattern.finditer(text):
            if shape == "hm":
                hour = 50 if m.groupdict().get("acad") else 60
                minutes = round(float(m["h"].replace(",", ".")) * hour) + int(m["m"] or 0)
            elif shape == "m":
                minutes = int(m["m"])
            else:
                minutes = int(shape)
            if minutes <= 0 or any(m.start() < h.end and m.end() > h.start for h in hits):
                continue
            hits.append(DurationHit(m.start(), m.end(), minutes))
    return sorted(hits, key=lambda h: h.start)


# --- weekdays --------------------------------------------------------------------------------------

_WEEKDAY_WORD = _i(rf"(?<!\w)(?:{_WEEKDAY})\b\.?")
_DAY_GAP = _i(r"\s*(?:,|/|&|\+|;|\bи\b|\band\b)\s*(?:в\s+|on\s+)?")
_DAY_SPAN = _i(rf"\s*(?:{DASH}|\bto\b|\bthrough\b|\bthru\b|\bпо\b|\bдо\b)\s*")
_COMPACT = re.compile(
    r"(?<![\w/&])(?:M|Tu|TU|Th|TH|T|W|R|F|Sa|SA|Su|SU)(?:\s?[/,&]?\s?(?:M|Tu|TU|Th|TH|T|W|R|F|Sa|SA|Su|SU))*(?![\w/&])"
)
_COMPACT_TOKEN = re.compile(r"Tu|TU|Th|TH|Sa|SA|Su|SU|M|T|W|R|F")
_TIME_AHEAD = re.compile(r"\s*[,:|(]?\s*(?:at\s+|from\s+)?\d{1,2}(?:[:.]\d\d|\s?[ap]\.?m|\s?[-–])", re.IGNORECASE)
# "Ср. балл", "сб. задач", "среда разработки" are ordinary words.
_NOT_A_DAY = _i(r"\s*(?:балл|знач|арифм|геом|взвеш|задач|статей|науч|трудов|упражн)")


def find_weekdays(text: str) -> list[WeekdayHit]:
    """Weekday names, lists (`вт, чт`, `Mon/Wed`, `MWF`) and ranges (`Пн–Пт`)."""
    singles: list[WeekdayHit] = []
    for m in _WEEKDAY_WORD.finditer(text):
        word = m.group().rstrip(".")
        if len(word) <= 5 and word.isascii() and not word[0].isupper():
            continue  # "sat", "sun", "wed" in lower case are words
        if _NOT_A_DAY.match(text, m.end()):
            continue
        day = _weekday_of(m)
        assert day is not None
        singles.append(WeekdayHit(m.start(), m.end() - (text[m.end() - 1] == "."), (day,)))
    singles = [h for i, h in enumerate(singles) if not _environment(text, singles, i)]
    for m in _COMPACT.finditer(text):
        whole = text.strip() == m.group().strip()
        days = tuple(sorted({_COMPACT_DAYS[t.casefold()] for t in _COMPACT_TOKEN.findall(m.group())}))
        tokens = _COMPACT_TOKEN.findall(m.group())
        if len(days) != len(tokens) or not (whole or _TIME_AHEAD.match(text, m.end())):
            continue
        if not any(m.start() < h.end and m.end() > h.start for h in singles):
            singles.append(WeekdayHit(m.start(), m.end(), days))
    singles.sort(key=lambda h: h.start)
    return _join_weekdays(text, singles)


def _environment(text: str, hits: list[WeekdayHit], i: int) -> bool:
    """«Среда» also means "environment"; trust it as a weekday only next to a time, a date or another weekday."""
    hit = hits[i]
    word = text[hit.start : hit.end].casefold()
    if word not in ("среда", "среды", "среде", "средой"):
        return False
    head, tail = text[: hit.start], text[hit.end :]
    if not head.strip(" (|•-–—") and not tail.strip(" .,:;)|"):
        return False
    if re.search(r"\b(?:до|к|ко|кажд\w+|следующ\w+|эт\w+|ближайш\w+|прошл\w+|по)\s*$", head, re.IGNORECASE):
        return False
    if re.match(r"\s*[,(:|–—-]?\s*(?:в\s+|с\s+)?\d{1,2}(?:[:.]\d\d|\s+[а-я]{3})", tail, re.IGNORECASE):
        return False
    near = [h for j, h in enumerate(hits) if j != i and min(abs(h.start - hit.end), abs(hit.start - h.end)) <= 4]
    return not near


def _join_weekdays(text: str, singles: list[WeekdayHit]) -> list[WeekdayHit]:
    out: list[WeekdayHit] = []
    for hit in singles:
        if out:
            last = out[-1]
            gap_start = last.end + (text[last.end : last.end + 1] == ".")
            if _DAY_SPAN.fullmatch(text, gap_start, hit.start) and len(hit.days) == 1:
                first, final = last.days[-1], hit.days[0]
                span = range(first, final + 1) if first < final else (*range(first, 8), *range(1, final + 1))
                out[-1] = WeekdayHit(last.start, hit.end, tuple(sorted({*last.days, *span})))
                continue
            if _DAY_GAP.fullmatch(text, gap_start, hit.start):
                out[-1] = WeekdayHit(last.start, hit.end, tuple(sorted({*last.days, *hit.days})))
                continue
        out.append(hit)
    return out


# --- teaching weeks --------------------------------------------------------------------------------

_ORDINAL_END = r"-?(?:й|я|ой|ая|ю|ую|ей|го)\b"  # "7-й, 11-й и 14-й недели"
_WEEK_NUMBERS = rf"(\d{{1,2}}(?!\d|[.:]\d)(?:(?:{_ORDINAL_END})?\s*(?:{DASH}|,|&|\band\b|\bto\b|\bи\b|\bпо\b)\s*\d{{1,2}}(?!\d|[.:]\d)){{0,20}})"
_WEEKS = (
    _i(rf"\b(?:teaching\s+)?(?:weeks?|wks?)\.?\s*(?:#|№|no\.?\s)?\s*{_WEEK_NUMBERS}"),
    _i(rf"\b(?:учебн\w+\s+)?(?:недел[яиюеь]\w{{0,2}}|нед)\.?\s*(?:№\s*)?{_WEEK_NUMBERS}"),
    _i(rf"(?<![\w.:/-]){_WEEK_NUMBERS}\s*-?\s*(?:я|й|ая|ой|ю|ую|ей|ые|ых|th|st|nd|rd)\s+(?:учебн\w+\s+|teaching\s+)?(?:недел\w+|нед\b\.?|week)"),
    _i(rf"(?<![\w.:/-]){_WEEK_NUMBERS}\s*-?\s*(?:неделя|неделе|неделю|неделях|неделям|нед\b\.?)(?!\w)"),
    _i(rf"(?<!\w)апта(?:да|ның|сы)?\s*(?:№\s*)?{_WEEK_NUMBERS}"),
    _i(rf"(?<![\w.:/-]){_WEEK_NUMBERS}\s*-?\s*(?:[іы]?н?ш[іы]\s+)?апта\w*"),
    _i(r"\b(?:конц\w*|конец|начал\w*|end\s+of|beginning\s+of)\s+(\d{1,2})\s*(?:недели|нед\b\.?)"),
)  # fmt: skip
_WEEK_WORD = _i(rf"\b(?P<w>{'|'.join(ORDINALS)})(?:\w{{0,3}})\s+(?:учебн\w+\s+|teaching\s+)?(?:недел[яиюе]\w?|week)\b")
# "На 5-й неделе контрольная, на 10-й — коллоквиум": the second number repeats the noun of the first.
_SAME_NOUN = _i(r"\bна\s+(\d{1,2})\s*-?\s*(?:й|ой|ей)\b(?=\s*(?:[—–,.;]|-\s|$|и\s))")
_LABEL_THEN_WEEK = re.compile(rf"\d{{1,2}}\s+{DASH}\s+(?=\d)")
MAX_WEEK = 30


def find_weeks(text: str) -> list[WeekHit]:
    """Numbered teaching weeks. `за 3 недели` (a duration) is not one."""
    hits: list[WeekHit] = []
    for pattern in _WEEKS:
        for m in pattern.finditer(text):
            listed, start = m[1], m.start()
            if start == m.start(1) and (spaced := _LABEL_THEN_WEEK.match(listed)) and _NUMBERED_NOUN.search(_before(text, start)):
                # "Рубежный контроль 1 — 7 неделя": the first number belongs to the exam.
                listed, start = listed[spaced.end() :], start + spaced.end()
            weeks = _week_numbers(listed)
            if weeks and not any(start < h.end and m.end() > h.start for h in hits):
                end = m.end() if text[m.end() - 1 : m.end()] != " " else m.end() - 1
                hits.append(WeekHit(start, end, weeks))
    for m in _SAME_NOUN.finditer(text) if hits else ():
        if 1 <= int(m[1]) <= MAX_WEEK and not any(m.start() < h.end and m.end() > h.start for h in hits):
            hits.append(WeekHit(m.start(), m.end(), (int(m[1]),)))
    for m in _WEEK_WORD.finditer(text):
        if not any(m.start() < h.end and m.end() > h.start for h in hits):
            hits.append(WeekHit(m.start(), m.end(), (ORDINALS[m["w"].casefold()],)))
    return sorted(hits, key=lambda h: h.start)


def _week_numbers(listed: str) -> tuple[int, ...]:
    listed = re.sub(_ORDINAL_END, "", listed)
    values = _numbers(listed)
    if len(values) == 2 and _is_span(listed) and values[0] < values[1]:
        values = list(range(values[0], values[1] + 1))
    if not all(1 <= v <= MAX_WEEK for v in values) or not _increasing(values):
        values = values[:1]
        if not values or not 1 <= values[0] <= MAX_WEEK:
            return ()
    return tuple(values)


def week_of(day: date, start: date) -> int:
    """Number of the teaching week that contains `day`; week 1 contains `start`."""
    monday = start - timedelta(days=start.weekday())
    return (day - monday).days // 7 + 1


def week_monday(start: date, week: int) -> date:
    return start - timedelta(days=start.weekday()) + timedelta(weeks=week - 1)
