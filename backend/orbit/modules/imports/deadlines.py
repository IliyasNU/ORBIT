"""Coursework with dates: assignments, labs, quizzes, exams and presentations.

Candidates are read from three places: tables with one piece of work per row, weekly schedules with a column of things
that are due, and free text. The same exam is usually mentioned in several of them, so candidates are merged at the end
and the most precise source wins. Every candidate keeps its original line and a confidence.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, time, timedelta
from itertools import pairwise

from orbit.nlp.dates import (
    ORDINALS,
    DateHit,
    Reference,
    TimeHit,
    find_dates,
    find_durations,
    find_times,
    find_weekdays,
    find_weeks,
    is_numbered,
)
from orbit.nlp.lexicon import KIND_OF, Work, find_work, is_presence
from orbit.nlp.match import title_score
from orbit.nlp.text import DASH, clip, fold, is_cyrillic, squash

from .facts import BREAK, calm, sentences
from .schedule import (
    READING,
    Moment,
    Weeks,
    _week_cell,
    find_location,
    is_mixed,
    leading_date,
    lessons,
    listed_weeks,
)
from .schemas import BreakDraft, ClassDraft, ComponentDraft, ItemDraft
from .sections import Part, Topic, View
from .wording import base_form


def _i(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE)


EVENTS = ("exam", "quiz", "presentation")  # happen at a moment; everything else is handed in until a moment


@dataclass(slots=True)
class When:
    """A moment in the text: an explicit date, a range, a teaching week or "to be announced"."""

    start: int
    end: int
    first: date | None = None
    last: date | None = None
    exact: bool = True  # an explicit calendar date
    weekday: int | None = None
    week: int | None = None


@dataclass(slots=True)
class Found:
    title: str
    kind: str
    family: str
    numbers: tuple[int, ...] = ()
    day: date | None = None
    at: time | None = None
    minutes: int | None = None
    location: str = ""
    max_score: float | None = None
    estimate: int | None = None
    source: str = ""
    confidence: float = 0.8
    exact: bool = True
    section: int = 0
    order: int = 0
    include: bool = True
    loose: bool = False  # only the week is known, not the day
    hint: str = ""  # the phrase or row it was named by, used to find the grading component
    heading: str = ""


@dataclass(slots=True)
class Rule:
    """ "Everything is due on Friday at 18:00" — applies to work without its own time."""

    at: time | None
    weekday: int | None
    families: frozenset[str]
    section: int | None


@dataclass(slots=True)
class Finder:
    parts: Sequence[Part]
    views: Sequence[View]
    weeks: Weeks
    ref: Reference
    classes: Sequence[ClassDraft]
    breaks: Sequence[BreakDraft]
    moments: dict[int, Moment]
    russian: bool = False
    found: list[Found] = field(default_factory=list)
    rules: list[Rule] = field(default_factory=list)

    def run(self) -> list[Found]:
        self._collect_rules()
        for view in self.views:
            _TableReader(self, view).read()
        _TextReader(self).read()
        self._apply_class_times()
        self._apply_rules()
        return _merge(self.found)

    def add(self, item: Found) -> None:
        item.order = len(self.found)
        self.found.append(item)

    # -- moments --

    def resolve(self, when: When, kind: str) -> tuple[date | None, float]:
        """The day something is due or takes place, and how sure we are about it."""
        event = kind in EVENTS
        trust = 0.7 if self.weeks.guessed else 1.0
        if when.first and when.exact and (when.last is None or when.last == when.first):
            return when.first, 1.0
        if when.week is not None:
            if when.weekday:
                return self.weeks.day(when.week, when.weekday), 0.85 * trust
            monday = self.weeks.monday(when.week)
            if monday is None:
                return None, 0.5
            last = self.weeks.day(when.week) or monday + timedelta(days=4)
            return (self._class_day(monday, last) if event else last), 0.55 * trust
        if when.first and when.last:
            if when.weekday:
                monday = when.first - timedelta(days=when.first.weekday())
                return monday + timedelta(days=when.weekday - 1), 0.95
            if not event:
                return when.last, 0.8
            long = (when.last - when.first).days > 6
            return (when.first if long else self._class_day(when.first, when.last)), 0.45 if long else 0.6
        return when.first, 0.8

    def _class_day(self, first: date, last: date) -> date:
        """First day of the week on which the course actually meets."""
        days = {d for c in self.classes for d in c.weekdays}
        span = [first + timedelta(days=i) for i in range((last - first).days + 1)]
        span = [d for d in span if not any(b.start <= d <= b.end for b in self.breaks)] or [first]
        return next((d for d in span if d.isoweekday() in days), span[0])

    def _apply_class_times(self) -> None:
        """Quizzes are written in class, and "before class" is a time once the timetable is known."""
        for item in self.found:
            if item.at or item.day is None or not (item.kind == "quiz" or _IN_CLASS.search(item.source)):
                continue
            starts = sorted(c.start for c in self.classes if item.day.isoweekday() in c.weekdays)
            if starts and not (item.kind == "quiz" and len(starts) > 1):
                item.at = starts[0]

    # -- general rules --

    def _collect_rules(self) -> None:
        for part in self.parts:
            if part.line.kind == "row" or part.topic in ("materials", "scale", "contacts", "classes"):
                continue
            for sentence in sentences(part.text):
                rule = _rule(sentence, part, self.ref)
                if rule:
                    self.rules.append(rule)

    def _apply_rules(self) -> None:
        for item in self.found:
            if item.kind in EVENTS or item.kind == "reading":
                continue
            rules = [r for r in self.rules if item.family in r.families or (r.section is not None and r.section == item.section)]
            rules += [r for r in self.rules if not r.families and r.section is None]
            for rule in rules:
                if item.at is None and rule.at:
                    item.at = rule.at
                if rule.weekday and item.loose and item.day:
                    item.day += timedelta(days=rule.weekday - item.day.isoweekday())
                    # The week is in the document and so is the day: as good as a date, unless the first week is a guess.
                    item.confidence, item.loose = 0.65 if self.weeks.guessed else 0.85, False
                    break


# --- recognising phrases ---------------------------------------------------------------------------

_IN_CLASS = _i(
    r"\bin[\s-]class\b|before\s+(?:the\s+)?(?:class|lecture|seminar)|(?:at\s+the\s+)?(?:start|beginning)\s+of\s+(?:the\s+)?(?:class|lecture)|(?:на|к|перед|до)\s+(?:начал\w+\s+)?(?:лекци\w+|семинар\w+|заняти\w+|пар\w+|практическ\w+\s+заняти\w+)"
)
_IGNORED = _i(
    r"add\s*/?\s*(?:and\s+)?drop|\bdrop\s+(?:the|a|this|deadline|date|period|without)|last\s+day\s+to|withdraw|\bregist(?:er|ration)\b(?!\s+for\s+(?:presentation|project))|tuition|refund|регистраци|отказ\w*\s+от"
    r"|снят\w+\s+с\s+дисциплин|academic\s+calendar|accommodat|course\s+evaluation|утвержд[её]н|протокол\s*№|approved\s+(?:on|by)|revised|last\s+updated|updated\s+on|обновлен\w*|дата\s+(?:обращения|утверждения|составления)|accessed|верси\w+\s+от"
    r"|version\s+\d|office\s+hours|консультаци\w+\s+(?:по|каждый|в)\s|\borientation\b|classes\s+(?:begin|start|end)|(?:занятия|лекции)\s+(?:начина|заканчива)|начало\s+занятий|первое\s+занятие|first\s+(?:day|class)|last\s+(?:day|class)|пересдач|апелляц|appeal|regrad|^\W*(?:covers?|covering|material\s+covered|темы|охватыва\w+)\b"
)
_RELEASED = _i(r"\b(?:returned|graded|handed\s+back|released?|assigned|handed\s+out|out|posted|opens?|available|published|distributed|issued)\b|выда[её]\w*|выдач\w+|выдан\w*|публику\w+|откр(?:ыва|о)\w+|получ(?:ить|ение)\s+задан")
_DUE = _i(
    r"\bdue\b|deadline|submit|submission|hand(?:ed)?[\s-]+in|turn(?:ed)?[\s-]+in|no\s+later\s+than|upload|\bsend\b|сда[тчёеюв]\w*|срок\w*|дедлайн\w*|не\s+поздн\w+|не\s+позже|прислать|отправить|загрузить|принести|подготовить|представить|выложить|выбрать|\bдо\s"
)
_REVIEW = _i(r"\breview\b|\bretake\b|\bresit\b|\brevision\b|\bprep(?:aration|are)?\b|\bpractice\b|\bmock\b|\bsample\b|\bresults?\b|\bfeedback\b|\bmake-?up\b|\bsolutions?\b|discussion\s+of|разбор|подготовк|повторени|анализ\s+(?:результатов|контрольн|рубежн)|консультаци|пробн\w+|обсужден\w+\s+результат|results\s+of|пересдач")
_TBA = _i(r"\btba\b|\btbd\b|to\s+be\s+(?:announced|determined|confirmed|scheduled)|will\s+be\s+(?:announced|scheduled)|by\s+the\s+registrar|registrar|будет\s+объявлен\w*|уточня\w+|по\s+расписани\w+|объяв\w+\s+позже|in\s+finals\s+week|во\s+время\s+сессии|в\s+период\s+сессии")
_NOTHING = re.compile(r"^[\s—–\-./*_]*$|^\s*(?:n/?a|нет|none|no\s+class.*)\s*$", re.IGNORECASE)
# Dates about coursework that are nobody's deadline: when grades appear, when a make-up is written, when a schedule comes out.
_ABOUT_WORK = _i(
    r"\b(?:grades?|marks?|results?|scores?|feedback)\s+(?:for|on|of|from)\b.*\b(?:posted|released|returned|published|available|ready)\b|\bоценк\w+\s+(?:за|по)\s.*(?:выстав|опублик|объяв|появ|будут)|\bрезультат\w*\s.*(?:опублик|объяв|появ|будут)"
    r"|\bmiss(?:es|ed|ing)?\s+(?:the|an?|your|this)?\s*(?:midterm|exam|final|quiz|test)|\b(?:пропустивш\w+|не\s+явивш\w+|пропустил\w*)|\b(?:exams?|finals)\s+(?:schedule|timetable|dates?)\b|\bрасписани\w+\s+(?:экзамен|сесси|зач[её]т)\w*\s+(?:будет|появ|опублик|вывес)"
)
_EXAMPLE = _i(r"\bfor\s+(?:example|instance)\b|\be\.g\.|например|к\s+примеру|\b(?:would\s+)?loses?\b|\bdrops?\s+from\b|\bтеря(?:ет|ют)\b|\bif\s+(?:you|a\s+student|an?)\s|\bесли\s")
_AFTER_DATE = _i(r"\b(?:after|since|later\s+than|после)\s+(?:(?:the|on)\s+)?$")
_FORMED = _i(r"(?:teams?|groups?|topics?)\s+(?:formed|announced|assigned|chosen)|формирован\w+\s+(?:групп|команд)|распределени\w+\s+(?:тем|по\s+групп)|выбор\s+тем")
_MOVED = _i(r"\b(?:moved|rescheduled|postponed|shifted|pushed\s+back|перенес\w+|перенос\w+|сдвинут\w*|ауыстырыл\w*)\b")
_EXAM_PERIOD = _i(r"exam(?:ination)?\s+(?:period|session|weeks?)|assessment\s+period|сесси\w+|экзаменационн\w+")
_VERB = _i(
    r"\b(?:will|is|are|was|runs?|moved|перенос\w+|перенес\w+|takes?|take|held|scheduled|must|should|has|have|can|consists?|covers?|lasts?|begins?|starts?|you|we|students?|состо\w+|пройд\w+|провод\w+|проход\w+|назначен\w*|сда[юёе]\w+|нужно|необходимо|следует|должн\w+|требуется|можно|будет|будут|заплан\w+|продл\w+|длится|пиш\w+|студент\w*)\b"
)
_GOVERNED = _i(
    r"(?:\b(?:after|before|for|about|of|from|covers?|covering|including|besides|like|with|during|per|over|the\s+same\s+as|после|для|перед|о|об|из|включая|охватыва\w+|кроме|во\s+время|за|при|между|between|и\s+для))\s+(?:(?:the|all|your|each|every|a|an|both|все|всех|\w+(?:ых|их|ого|ой|ей))\s+)*$"
)
_COORDINATED = _i(r"\s*(?:,|and|&|и|/|\+|,\s*(?:and|и))\s*(?:the\s+)?")
_GENERIC_TOPIC = _i(r"^(?:тем[аы]\s+\d|недел\w+\s+\d|вес[ьё]\s|все\s+тем|topics?\s+\d|weeks?\s+\d|covers|comprehensive|cumulative|all\b|chapters?\s+\d|глав\w+\s+\d|лекци\w+\s+\d|lectures?\s+\d|—|-)")
_POINTS = _i(r"(?<![\d.,–-])(\d{1,4}(?:[.,]\d)?)\s*(?:points?|pts\b|marks?\b|балл\w*)")
_ESTIMATE = _i(r"(?:~|≈|\babout|\bapprox(?:imately|\.)?|\bestimated(?:\s+time)?\s*:?|\bexpected(?:\s+(?:time|workload|effort))?\s*:?|\bplan\s+(?:for\s+)?|около|примерно|ориентировочно|трудо[её]мкость\s*:?|\bна\s+выполнение\s*:?)\s*$")
_DURATION_CUE = _i(r"продолжительност|длительност|длится|продлится|duration|lasts?|long|minutes?\s+(?:exam|test|quiz)|на\s+(?:работу|экзамен|написание)|time\s+limit|\bmin")
_WORDS = re.compile(r"[^\W\d_]{2,}")


_BETWEEN = _i(r"\b(?:between|между)\s*$")
_WEEK_OF = _i(r"(?:\bweek\s+(?:commencing|beginning|starting|of)|\bw/c|\bнедел\w+\s+с)\s*(?:the\s+)?(?:(?:mon|понед)\w*,?\s*)?$")


def _when(text: str, ref: Reference, *, lenient: bool) -> list[When]:
    """Moments in order of appearance. Weeks count only when no calendar date is given."""
    out: list[When] = []
    for hit in find_dates(text, ref):
        if hit.weak and (not lenient or is_numbered(text, hit.start)):
            continue
        if hit.until is None and _WEEK_OF.search(text[: hit.start]):
            out.append(When(hit.start, hit.end, hit.date, hit.date + timedelta(days=4), True, _weekday_near(text, hit)))
            continue
        out.append(When(hit.start, hit.end, hit.date, hit.until, True, _weekday_near(text, hit)))
    if len(out) > 1 and _BETWEEN.search(text[: out[0].start]):
        out[:2] = [When(out[0].start, out[1].end, out[0].first, out[1].last or out[1].first)]  # a window, not two dates
    if out:
        return out
    weekdays = find_weekdays(text)
    for hit in find_weeks(text):
        near = [d for d in weekdays if len(d.days) == 1 and (-28 <= d.start - hit.end <= 14 or 0 <= hit.start - d.end <= 28)]
        weekday = near[0].days[0] if near else None
        written = text[hit.start : hit.end]
        if len(hit.weeks) > 1 and re.search(rf"\d\s*{DASH}\s*\d", written) and "," not in written:
            out.append(When(hit.start, hit.end, week=hit.weeks[-1], exact=False, weekday=weekday))
        else:
            out += [When(hit.start, hit.end, week=w, exact=False, weekday=weekday) for w in hit.weeks]
    return out


def _loose(when: When) -> bool:
    return when.weekday is None and (when.week is not None or when.last not in (None, when.first))


def _weekday_near(text: str, hit: DateHit) -> int | None:
    if hit.until is None:
        return None
    around = text[max(0, hit.start - 22) : hit.start] + " | " + text[hit.end : hit.end + 22]
    days = find_weekdays(around)
    return days[0].days[0] if len(days) == 1 and len(days[0].days) == 1 else None


def _rule(sentence: str, part: Part, ref: Reference) -> Rule | None:
    times, days = find_times(sentence), find_weekdays(sentence)
    if (not times and not days) or find_weeks(sentence) or any(not h.weak for h in find_dates(sentence, ref)):
        return None
    if not _DUE.search(sentence) or re.search(r"office\s+hours|консультац|lecture\s+time|per\s+(?:day|week)|опозд\w+\s+(?:на|более)", sentence, re.IGNORECASE):
        return None
    if len(days) > 1 or (days and len(days[0].days) > 1):
        return None
    works = [w for w in find_work(sentence) if w.kind not in EVENTS]
    general = re.search(r"\b(?:all|every|everything|each|any|unless|written\s+work|otherwise|вс[её]|все|кажд\w+|если\s+не|письменные|любы\w+|обычно|указанн\w+|соответствующ\w+)\b|of\s+the\s+week|due\s+date", sentence, re.IGNORECASE)
    if not works and not general and part.topic not in ("deadlines", "schedule"):
        return None
    if works and works[0].number is not None:
        return None  # that is about one assignment, not a rule
    families = frozenset() if general and not (works and works[0].start < general.start() + 25 and works[0].family != "essay") else frozenset(w.family for w in works)
    heading = {w.family for w in find_work(part.heading)}
    scoped = bool(heading) and heading.isdisjoint({"assignment"}) and not general
    return Rule(
        times[-1].until or times[-1].time if times else None,
        days[0].days[0] if days else None,
        families or (frozenset(heading) if scoped else frozenset()),
        part.section if part.topic == "deadlines" and heading and not general else None,
    )


# --- pieces of a phrase ----------------------------------------------------------------------------

_DUE_WORDS = (
    r"(?:is|are|was|will\s+be|to\s+be|must(?:\s+be)?|should(?:\s+be)?|(?:has|have|needs?)\s+to(?:\s+be)?|надо|нужно|необходимо|следует|должн\w+(?:\s+быть)?)?\s*(?:due(?:\s+date)?|deadline|submi(?:t|tted|ssion)|hand(?:ed)?[\s-]in|turn(?:ed)?[\s-]in|uploaded|no\s+later\s+than|held|scheduled(?:\s+for)?|takes\s+place"
    r"|сдать|сдача|сда[её]тся|сдаются|сда[её]м|срок(?:\s+(?:сдачи|выполнения|представления))?|дедлайн|крайний\s+срок|не\s+позднее|не\s+позже|дата(?:\s+(?:сдачи|проведения))?|состоится|пройд[её]т|проводится|назначен\w?(?:\s+на)?|будет|проходит)"
)
_PREPOSITIONS = r"(?:between|между|by|on|at|before|until|till|in|during|for|of|до|к|ко|на|в|во|с|со|от|по|the)"
_LEFT_TRIM = _i(rf"(?:[\s,;:(\[—–-]|\b{_PREPOSITIONS}\b|\b{_DUE_WORDS}\b|\b(?:week|class|session|lecture|занятии|лекции)\b(?=\s*$))++$")
_RIGHT_TRIM = _i(rf"^(?:[\s,;:)\]—–.-]|\b{_DUE_WORDS}\b|\b(?:at|by|в|до|к)\b)++")
_TAIL_DUE = _i(r"[\s,;:(—–-]+(?:is|are|will\s+be)?\s*(?:due(?:\s+date)?|deadline|submission|сдача|сдать|срок(?:\s+сдачи)?|дедлайн)(?:\s+(?:by|at|on|before|до|к|в))?\s*$")
_TAIL_NOUN = _i(r"\s*[,(:—–-]\s*(?:отч[её]т|сдача|срок|сдать|защита|report|submission|due|deadline|дедлайн|in[\s-]class|на\s+(?:лекции|занятии|практике|семинаре)|письменно|written|lms|moodle|онлайн|online)\s*$|\s+(?:in\s+class|на\s+(?:лекции|занятии|практике|семинаре|паре)|в\s+период\s+сессии|во\s+время\s+сессии|during\s+the\s+exam\w*\s+period)\s*$")
_SMALL_NOTE = _i(
    r"\s*\([^()]*(?:%|\b(?:words?|слов|pages?|стр\w*|points?|pts|балл\w*|minutes?|мин\w*|hours?|час\w*|sources?|источник\w*|each|кажд\w+|mon|tue|wed|thu|fri|sat|sun|пн|вт|ср|чт|пт|сб|вс"
    r"|понедельник|вторник|среда|четверг|пятница|weeks?|недел\w+|in\s+class|due|submit\w*|upload\w*|moodle|canvas|lms|turnitin|сдать|загрузить)\b)[^()]*\)"
)
_PERCENT = re.compile(r"\s*[,(—–-]?\s*\d{1,3}(?:[.,]\d+)?\s*%\)?")


_LEADING_ARTICLE = _i(r"^(?:(?:the|your|our|an?|this)\s+(?:(?:one|two|three|\d)-page\s+)?)(?=[^\W\d_]{3})")


_LEADING_DUE = _i(r"^(?:сдача|сдать|submission\s+of|submit|в\s+т\.?\s*ч\.?|в\s+том\s+числе|including|incl\.)\s*:?\s+(?=[^\W\d_])")


def _tidy(text: str) -> str:
    text = _SMALL_NOTE.sub("", text)
    text = _POINTS.sub("", _PERCENT.sub("", text))
    text = re.sub(r"\(\s*[,;.]?\s*\)|\[\s*\]", "", text)
    for _ in range(3):
        text = _TAIL_NOUN.sub("", _LEFT_TRIM.sub("", _TAIL_DUE.sub("", text.rstrip(" .,;"))))
        text = re.sub(r"^(?:[\s,;:.)\]—–-]|\b(?:and|и|а\s+также|then|затем|потом)\b)+", "", text, flags=re.IGNORECASE)
    if text.count("(") > text.count(")"):
        text = text[: text.rfind("(")] if len(text) - text.rfind("(") < 40 else text + ")"
    if text.count(")") > text.count("("):
        text = text.replace(")", "", 1)
    text = re.sub(r"^[^\w«“\"'(\[#№]+", "", squash(text)).rstrip(" ,;:—–-")  # also the pictograms of messengers
    return _LEADING_ARTICLE.sub("", _LEADING_DUE.sub("", text))


def _cut(text: str, spans: Iterable[tuple[int, int]]) -> str:
    """Remove understood parts, replacing each with a comma so that neighbours do not merge."""
    out, position = "", 0
    for start, end in sorted(spans):
        if start < position:
            continue
        out += _LEFT_TRIM.sub("", text[position:start]) + ", "
        position = end
    out += text[position:]
    return re.sub(r"(?:\s*,\s*)+", ", ", out)


def _subject(text: str) -> list[Work]:
    """The work a phrase is about: "The final covers all homework" is about the final."""
    works = [w for w in find_work(text) if not is_presence(w.text)]
    free = [w for w in works if not _GOVERNED.search(text[: w.start])]
    works = free or works
    if not works:
        return []
    group = [works[0]]
    for work in works[1:]:
        if _COORDINATED.fullmatch(text, group[-1].end, work.start):
            group.append(work)
        else:
            break
    return group


_ORDINAL = _i(rf"(?P<word>(?:{'|'.join(ORDINALS)})\w{{0,3}})\s+")
_ONLY_ORDINAL = _i(rf"^\W*(?:а\s+|и\s+|the\s+|and\s+)?(?P<word>(?:{'|'.join(ORDINALS)})\w{{0,3}})(?:\s+(?:one|из\s+них))?\W*$")
_REQUEST = _i(r"^\W*(?:please\s+|пожалуйста,?\s+)?(?:send|submit|upload|e-?mail|hand\s+in|turn\s+in|bring|прислать|пришлите|сдайте|загрузите|отправьте)\s+(?:me\s+|us\s+|мне\s+)?(?:an?\s+|the\s+|your\s+)?")
_QUOTED = re.compile(r"^\s*[:—–-]?\s*(?:«(?P<a>[^»]{3,120})»|“(?P<b>[^”]{3,120})”|\"(?P<c>[^\"]{3,120})\"|\((?P<d>[^()]{4,120})\))")


def _title(text: str, work: Work | None, *, prose: bool) -> str:
    """Readable name: the words of the document without dates, rooms and service words."""
    if work is None:
        return _tidy(text)
    if work.number and (ordinal := _ORDINAL.match(work.text)) and not re.search(r"\d|[IVX]+$", work.text):
        # "Первая лабораторная работа" → "Лабораторная работа 1"
        name = f"{base_form(work.text[ordinal.end() :], plural=False)} {work.number}"
        return name if prose or not _WORDS.search(_tidy(text[: work.start] + text[work.end :])) else _tidy(name + text[work.end :])
    name = base_form(work.text) if prose or re.match(r"[а-яё]", work.text) else work.text
    if work.numbers and prose:
        name = base_form(re.sub(r"\s*(?:№|#|-)?\s*(?:\d+|[IVX]+)\s*$", "", work.text), plural=False) + _number_suffix(work)
    quoted = _QUOTED.match(text[work.end :])
    if prose:
        inner = next((g for g in quoted.groups() if g), "") if quoted else ""
        if inner and not _SMALL_NOTE.match(f"({inner})") and not _GENERIC_TOPIC.match(inner) and not find_times(inner) and not find_weekdays(inner):
            return f"{name}: {inner.strip()}"
        return name
    title = _tidy(text)
    return title if work.text.casefold() in title.casefold() or len(title) > 4 else name


def _number_suffix(work: Work) -> str:
    m = re.search(r"\s*(?:№|#)?\s*(?:\d+|[IVX]+)\s*$", work.text)
    return " " + squash(m.group()) if m else (f" {work.number}" if work.number else "")


def _family(works: Sequence[Work], text: str, topic: Topic) -> tuple[str, str]:
    if works:
        return works[0].family, works[0].kind
    if topic == "exams":
        return "exam", "exam"
    return "", "assignment"


_SHORT_NAME = _i(r"^(?:кр|дз|лр|идз|рк|срс|сро|ргр|hw)\b")


def _capital(text: str) -> str:
    text = _SHORT_NAME.sub(lambda m: m.group().upper(), text)
    return calm(text[:1].upper() + text[1:])


# --- tables ----------------------------------------------------------------------------------------


class _TableReader:
    def __init__(self, finder: Finder, view: View):
        self.f = finder
        self.view = view
        self.topic = view.topic
        self.rows = [r for r in view.rows if any(c.strip() for c in r)]
        self.part = next((p for p in finder.parts if p.line.kind == "row" and p.line.table == view.index), None)
        self.section = self.part.section if self.part else 0
        self.sure = 1.0
        self.mixed = {c for c in view.columns("topic") if is_mixed(self.rows, c)}

    def read(self) -> None:
        view = self.view
        if not self.rows or self.topic in ("policy", "scale", "materials", "holidays", "contacts", "classes"):
            return
        if view.marks:
            self._read_marks()
            return
        if view.days:
            self._read_calendar()
            return
        if view.dated_list:
            lines = _TextReader(self.f)
            done = [p.line.cells for p in self.f.parts if p.line.kind == "row" and p.line.table == view.index and lines.dated_line(p, listed=True)]
            self.rows = [r for r in self.rows if r not in done]
        due, day, week = view.column("due"), view.column("date"), view.column("week")
        # Two columns of dates without a deadline are two groups of students; which one is the reader's is not known.
        self.sure = 0.6 if due is None and len(view.columns("date")) > 1 else 1.0
        when = due if due is not None and self._dated(due) else day
        activities = [c for c in view.columns("due", "homework", "control", "work") if c != when and not (c == due and self._dated(c))]
        if when is None and week is None:
            when = self._described_dates()
        name = self._name_column(when, week)
        keyed = name is not None and (when is not None or week is not None or view.has("time"))
        if keyed and (self.topic in ("deadlines", "exams", "grading") or not view.has("topic") or (due is not None and due == when)):
            self._read_rows(name, when, week)
            if name not in view.columns("topic") and view.has("topic") and (week is not None or day is not None):
                self._read_schedule(day, week, [])  # the plan next to it may name the midterm among the topics
        elif when is not None or week is not None:
            self._read_schedule(when, week, activities)

    def _dated(self, column: int) -> bool:
        cells = [r[column] for r in self.rows if r[column].strip()]
        hits = [bool(find_dates(c, self.f.ref) or find_weeks(c) or _TBA.search(c) or re.fullmatch(r"\d{1,2}", c.strip())) and not find_work(c) for c in cells]
        return bool(cells) and sum(hits) >= 0.5 * len(cells)

    def _described_dates(self) -> int | None:
        """"Assignment 1 | Worth 20%. Due 6 pm Friday 12 March": the date is a part of a description."""
        works = [r for r in self.rows if any(find_work(c) for c in r[:2])]
        counts = {c: sum(bool(_DUE.search(r[c])) and bool(_when(r[c], self.f.ref, lenient=False)) for r in works) for c in range(1, self.view.table.width)}
        best = max(counts, key=lambda c: counts[c], default=None)
        return best if best is not None and counts[best] >= 2 else None

    def _name_column(self, when: int | None, week: int | None) -> int | None:
        view = self.view
        named = view.columns("work", "control", "homework")
        if named:
            counts = {c: sum(bool(find_work(r[c])) for r in self.rows) for c in named}
            best = max(named, key=lambda c: (counts[c], -c))
            if counts[best] >= 0.4 * len(self.rows) or self.topic in ("deadlines", "exams"):
                return best
        for c in range(view.table.width):
            if c in (when, week) or c in view.columns("topic", "reading", "location", "time", "weight", "points", "number", "notes", "due"):
                continue
            if sum(bool(find_work(r[c])) for r in self.rows) >= 0.6 * len(self.rows):
                return c
        topic = view.column("topic")
        if topic is not None and self.topic in ("deadlines", "exams") and (when is not None or week is not None):
            return topic
        # "Лабораторная работа" above "Маятник", "Вязкость": the header says what the rows are.
        return next((c for c in view.columns("work", "control", "homework") if self._named_by_header(c) and when is not None), None)

    def _named_by_header(self, column: int) -> list[Work]:
        header = self.view.table.rows[self.view.header] if self.view.header >= 0 else []
        return [w for w in _subject(header[column]) if w.number is None] if column < len(header) else []

    def _read_calendar(self) -> None:
        """"Week | Monday | Wednesday | Friday": the column gives the day, the first cell the week."""
        lines = _TextReader(self.f)
        parts = [p for p in self.f.parts if p.line.kind == "row" and p.line.table == self.view.index]
        for part in parts[self.view.header + 1 :]:
            row = part.line.cells
            hits = find_dates(row[0], self.f.ref) if row else []
            number = _week_cell(row[0]) if row else ()
            monday = hits[0].date - timedelta(days=hits[0].date.weekday()) if hits else self.f.weeks.monday(number[0]) if number else None
            for c, weekday in self.view.days.items():
                if monday is None or c >= len(row) or not row[c].strip():
                    continue
                pieces = [p for s in _clauses(row[c]) for p in _activities(s)]
                lines.pieces_of_day(clip(" | ".join(x for x in (row[0], row[c]) if x), 200), When(0, 0, monday + timedelta(days=weekday - 1), exact=not self.f.weeks.guessed), pieces, part)

    # -- a grid of works against weeks --

    def _read_marks(self) -> None:
        """A cross in the column of a week says when something is handed in or written."""
        view, f = self.view, self.f
        name = view.column("work", "control", "homework", "topic")
        points = view.column("points")
        for row in self.rows if name is not None else []:
            label = squash(row[name or 0])
            works = _subject(label)
            if not works or is_presence(label) or _WITH_TEACHER.search(label):
                continue
            marked = [(week, row[c].strip()) for c, week in view.marks.items() if re.search(r"[^\W0]|[*+✓✔●•■]", row[c])]
            if not marked and works[0].kind != "exam":
                continue
            score = re.search(r"\d+(?:[.,]\d+)?", row[points]) if points is not None else None
            for i, (week, mark) in enumerate(marked or [(None, "")], start=1):
                day, sure = f.resolve(When(0, 0, week=week, exact=False), works[0].kind) if week else (None, 0)
                own = re.fullmatch(r"\d{1,3}", mark) or score
                title = f"{base_form(works[0].text, plural=False)} {i}" if len(marked) > 1 else _tidy(label) or label
                f.add(
                    Found(
                        title=_capital(clip(title, 300)), kind=works[0].kind, family=works[0].family, numbers=(i,) if len(marked) > 1 else works[0].numbers,
                        day=day, max_score=float(own.group().replace(",", ".")) or None if own else None, source=clip(f"{label} | {week or ''}", 200),
                        confidence=0.9 * sure if day else 0.4, exact=False, section=self.section, hint=label, loose=day is not None, heading=view.heading,
                    )
                )  # fmt: skip

    # -- one piece of work per row --

    def _read_rows(self, name: int, when: int | None, week: int | None) -> None:
        view, f = self.view, self.f
        above = _subject(view.heading) or (_subject(self.part.heading) if self.part else [])
        column = self._named_by_header(name)
        heading = above if above and (not column or column[0].family in _VAGUE) else column
        for row in self.rows:
            label = squash(row[name])
            filled = {c for c in row if c.strip()}
            if not label or len(filled) < 2 or (BREAK.search(label) and not find_work(label)) or _IGNORED.search(label) or re.match(r"(?:total|итого|всего)\b", label, re.IGNORECASE):
                continue
            works = _subject(label)
            if (not works and not heading and self.topic not in ("deadlines", "exams")) or (works and _REVIEW.search(label) and works[0].kind in EVENTS):
                continue
            family, kind = _family(works or heading, label, self.topic)
            whens = self._row_moments(row, when, week)
            if not whens:
                pending = when is not None and (_TBA.search(row[when]) or not row[when].strip()) and self.topic in ("deadlines", "exams")
                promised = when is not None and kind == "exam" and _EXAM_PERIOD.search(row[when])
                if not ((pending or promised) and works):
                    continue
                whens = [When(0, 0, None, None, False)]
            details = self._details(row, name, when)
            title = self._row_title(row, name, works, heading)
            source = clip(" | ".join(dict.fromkeys(squash(c) for c in row if c.strip())), 200)
            series = len(whens) > 1
            for i, moment in enumerate(whens, start=1):
                day, sure = f.resolve(moment, kind)
                numbers = (i,) if series else (works[0].numbers if works else (heading[0].numbers if heading else ()))
                f.add(
                    Found(
                        title=f"{base_form(works[0].text if works else title, plural=False)} {i}" if series else title, kind=kind, family=family, numbers=numbers,
                        day=day, at=details.at, minutes=details.minutes if kind in EVENTS else None, location=details.location if kind in EVENTS else "",
                        max_score=details.max_score, estimate=details.estimate, source=source,
                        confidence=0.95 * sure * self.sure if day else 0.4, exact=moment.exact and day is not None, section=self.section, hint=label,
                        loose=_loose(moment),
                        heading=view.heading,
                    )
                )  # fmt: skip

    def _row_moments(self, row: list[str], when: int | None, week: int | None) -> list[When]:
        f = self.f
        if when is not None and row[when].strip():
            text = row[when]
            whens = _when(text, f.ref, lenient=True)
            due = [w for w in whens if _DUE.search(text[max(0, w.start - 12) : w.start])]
            if len(whens) > 1 and due and _RELEASED.search(text):
                whens = due
            if whens:
                return whens
            if m := re.fullmatch(r"\s*(\d{1,2})\s*", text):
                return [When(0, 0, week=int(m[1]), exact=False)]
        if week is not None and (each := listed_weeks(row[week])):
            return [When(0, 0, week=w, exact=False) for w in each]
        if week is not None and (found := _week_cell(row[week])):
            weekday = next((d.days[0] for c in row for d in find_weekdays(c) if len(d.days) == 1), None)
            return [When(0, 0, week=found[-1], exact=False, weekday=weekday)]
        if when is None and (time_column := self.view.column("time")) is not None:
            return _when(row[time_column], f.ref, lenient=True)
        return []

    def _details(self, row: list[str], name: int, when: int | None) -> Found:
        view = self.view
        order = [c for c in (view.column("time"), when, *range(len(row))) if c is not None and c not in view.columns("released")]
        texts = [row[c] for c in dict.fromkeys(order) if row[c].strip()]
        details = _describe(" | ".join(texts))
        if (place := view.column("location")) is not None and row[place].strip():
            details.location = squash(row[place])
        if (length := view.column("duration")) is not None and (hits := find_durations(row[length])):
            details.minutes = hits[0].minutes
        if (points := view.column("points")) is not None and (m := re.search(r"\d+(?:[.,]\d+)?", row[points])):
            details.max_score = float(m.group().replace(",", ".")) or None
        return details

    def _row_title(self, row: list[str], name: int, works: list[Work], heading: list[Work]) -> str:
        label = squash(row[name])
        topic_column = next((c for c in self.view.columns("topic", "work") if c != name), None)
        if topic_column is None:
            topic_column = next((c for c in range(name + 1, len(row)) if c not in self.view.roles and _WORDS.search(row[c])), None)
        topic = squash(row[topic_column]).rstrip(".") if topic_column is not None else ""
        title = _tidy(_strip_times(label)) or label
        number_column = self.view.column("number")
        if heading and works and not works[0].numbers and works[0].start and works[0].family in _VAGUE:
            works, title = [], label.rstrip(" .")  # "Process scheduler: report" in a table of numbered assignments
        if not works and heading and number_column is not None and re.fullmatch(r"\D{0,3}\d{1,2}\D?", row[number_column].strip()):
            number = re.sub(r"\D", "", row[number_column])
            return _capital(f"{base_form(heading[0].text, plural=False)} {number}: {title}")
        if not works and heading and re.fullmatch(r"(?:№|#)?\s*\d{1,2}", title):
            title = f"{base_form(heading[0].text, plural=False)} {title}"
        if works and (re.search(r":\s*\S|\d[.)]\s+\S{3}", title) or self.topic == "schedule"):
            topic = ""  # the topic of the week is not the title of the homework
        if topic and topic != label and len(topic) <= 90 and ":" not in topic and not _GENERIC_TOPIC.match(topic) and not _DUE.match(topic):
            title = f"{title}: {topic}" if len(title) <= 60 else title
        return _capital(clip(title, 300))

    # -- weekly schedules --

    def _read_schedule(self, when: int | None, week: int | None, activities: list[int]) -> None:
        view, f = self.view, self.f
        number: int | None = None
        readings = view.columns("reading")
        heavy = _reads_a_lot(f.parts, " ".join(view.table.rows[view.header][c] for c in readings) if view.header >= 0 else "")
        for row in self.rows:
            found = _week_cell(row[week]) if week is not None else ()
            if found:
                number = found[-1]
            dates = [w for w in (_when(row[when], f.ref, lenient=True) if when is not None else []) if w.exact]
            if not dates and week is not None:
                dates = [w for w in _when(row[week], f.ref, lenient=True) if w.exact]
            moment = self._row_moment(row, dates, number)
            if len({c for c in row if c.strip()}) < 2:
                continue
            if not dates and not found and self._final_exam(row, activities):
                continue
            if moment is None:
                continue
            for c in activities:
                if c in readings or c in view.columns("released"):
                    continue
                for piece in _activities(row[c]):
                    self._activity(piece, moment, row, required=view.roles.get(c) in ("due", "homework"), described=view.roles.get(c) == "control")
            for c in view.columns("topic", "notes"):
                if c in self.mixed:
                    self._lessons(row[c], moment, row)
                    continue
                for piece in _activities(row[c]):
                    self._event_in_topic(piece, moment, row)
            for c in readings:
                self._reading(row[c], moment, row, heavy)

    def _final_exam(self, row: list[str], activities: list[int]) -> bool:
        """The last row "Итоговый контроль (экзамен)" stands below the numbered weeks: its date is set by the registrar."""
        text = next((squash(row[c]) for c in (*self.view.columns("topic", "week"), *activities) if row[c].strip()), "")
        works = _subject(text)
        if not works or works[0].start > 3 or works[0].family not in ("final", "exam") or _REVIEW.search(text) or len(text) > 120:
            return False
        self._undated(text, works, row)
        return True

    def _undated(self, text: str, works: list[Work], row: list[str]) -> None:
        self.f.add(
            Found(
                title=_capital(clip(_title(text, works[0] if works else None, prose=False), 300)), kind=works[0].kind if works else "assignment",
                family=works[0].family if works else "", numbers=works[0].numbers if works else (), max_score=self._score(row),
                source=clip(" | ".join(dict.fromkeys(squash(c) for c in row if c.strip())), 200), confidence=0.4, exact=False, section=self.section, hint=text,
            )
        )  # fmt: skip

    def _score(self, row: list[str]) -> float | None:
        points = self.view.column("points")
        m = re.fullmatch(r"\D{0,8}(\d{1,4}(?:[.,]\d+)?)\D{0,8}", row[points].strip()) if points is not None else None
        return float(m[1].replace(",", ".")) or None if m else None

    def _lessons(self, cell: str, moment: When, row: list[str]) -> None:
        """A calendar with lectures, seminars, consultations and coursework in one column."""
        for kind, text in lessons(cell):
            if kind == "consultation":
                works = _subject(text)
                if works and (_HANDED_IN.search(text) or (works[0].start <= 3 and not _ADVICE.search(text))):
                    self._activity(_HANDED_IN.sub("", text), moment, row, required=False)
            elif kind:
                self._event_in_topic(text, moment, row)
            elif (works := _subject(text)) and works[0].start <= 3 and not _ADVICE.search(text):
                self._activity(text, moment, row, required=False)

    def _row_moment(self, row: list[str], dates: list[When], number: int | None) -> When | None:
        if dates:
            first, last = dates[0], dates[-1]
            until = last.last or last.first
            weekday = first.weekday
            return When(0, 0, first.first, until if until != first.first else None, True, weekday)
        return When(0, 0, week=number, exact=False) if number is not None else None

    def _activity(self, text: str, moment: When, row: list[str], *, required: bool, described: bool = False) -> None:
        if _NOTHING.match(text) or _IGNORED.search(text) or (BREAK.search(text) and not find_work(text)):
            return
        works = _subject(text)
        if _RELEASED.search(text) and not re.search(r"\bdue\b|сда[тчё]|срок|deadline", text, re.IGNORECASE):
            return
        if not works and not (required and _WORDS.search(text)):
            return
        if works and works[0].kind in EVENTS and _REVIEW.search(text):
            return
        # "Форма контроля: тест, опрос" says how the week is checked, not that there is a dated test.
        self._add_from_row(text, works, moment, row, 0.6 if described and not (works and works[0].numbers) else 0.9)

    def _event_in_topic(self, text: str, moment: When, row: list[str]) -> None:
        """An exam named in the topic column; homework there needs the word "due"."""
        works = _subject(text)
        if not works or _REVIEW.search(text) or _IGNORED.search(text) or BREAK.search(text):
            return
        event = works[0].kind in EVENTS and works[0].start <= 30
        short = len(text) <= 70 or works[0].start <= 3
        if (event and short) or (not event and re.search(r"\bdue\b|deadline|сдача|сдать|дедлайн", text, re.IGNORECASE)):
            self._add_from_row(text, works, moment, row, 0.8)

    def _add_from_row(self, text: str, works: list[Work], moment: When, row: list[str], base: float) -> None:
        f = self.f
        family, kind = _family(works, text, "")
        own = _when(text, f.ref, lenient=True)
        weekdays = [d for d in find_weekdays(text) if len(d.days) == 1]
        if own:
            moment = own[0]
        elif weekdays:
            moment = replace(moment, weekday=weekdays[0].days[0])
            if moment.first and moment.last is None:
                moment.last = moment.first  # a weekday inside the week of a single date
                if moment.first.isoweekday() != moment.weekday:
                    moment.last = moment.first + timedelta(days=1)
        day, sure = f.resolve(moment, kind)
        if day is None:
            self._undated(text, works, row)
            return
        sure *= self.sure
        details = _describe(text)
        single = all("\n" not in row[c].strip() for c in self.mixed)  # otherwise the points belong to the whole week
        details.max_score = details.max_score or (self._score(row) if len(works) <= 1 and single else None)
        spans = [(w.start, w.end) for w in own] + [(d.start, d.end) for d in weekdays] + [(t.start, t.end) for t in find_times(text)]
        targets = works if len(works) > 1 and all(w.numbers for w in works) else [works[0] if works else None]
        for work in targets:
            title = work.text if work is not None and len(targets) > 1 else _title(_cut(text, spans), work, prose=False)
            if not title:
                continue
            f.add(
                Found(
                    title=_capital(clip(title, 300)), kind=kind, family=work.family if work else family, numbers=work.numbers if work else (),
                    day=day, at=details.at, minutes=details.minutes if kind in EVENTS else None, location=details.location if kind in EVENTS else "",
                    max_score=details.max_score, estimate=details.estimate,
                    source=clip(" | ".join(dict.fromkeys(squash(c) for c in row if c.strip())), 200),
                    confidence=base * sure, exact=bool(own), section=self.section, hint=text, loose=_loose(moment),
                )
            )  # fmt: skip

    def _reading(self, text: str, moment: When, row: list[str], heavy: bool) -> None:
        text = squash(text.replace("\n", "; "))
        if _NOTHING.match(text) or BREAK.search(text) or find_work(text) or not re.search(r"\w{2}", text):
            return
        day, sure = self.f.resolve(moment, "exam")  # read before the class, not by the end of the week
        if day is None:
            return
        label = "Чтение" if self.f.russian else "Reading"
        self.f.add(
            Found(
                title=clip(f"{label}: {text}", 300), kind="reading", family="reading", day=day,
                source=clip(" | ".join(dict.fromkeys(squash(c) for c in row if c.strip())), 200),
                confidence=0.75 * sure, exact=False, section=self.section, include=heavy, hint="reading", loose=_loose(moment),
            )
        )  # fmt: skip


_WITH_TEACHER = re.compile(r"\b(?:СРСП|СРОП|СРМП|СОӨЖ|ОСӨЖ|SIWT|SIST|TSIS|IWST)\b")
_HANDED_IN = _i(r"^\W*(?:при[её]м|сдача|защита|проверка|тапсыру|қабылдау|submission(?:\s+of)?)\s+(?=\S)")
_ADVICE = _i(r"консультаци|consultation|кеңес|по\s+выполнению|разъяснени|объяснени")


def _activities(cell: str) -> list[str]:
    """Split "Quiz 1; HW3 due" into separate things to do."""
    out: list[str] = []
    for line in re.split(r"\n|;|•|\s\+\s", cell):
        works = find_work(line)
        cuts = [0]
        for a, b in pairwise(works):
            gap = line[a.end : b.start]
            m = re.search(r",\s*(?:and\s+|и\s+)?|\s+(?:and|и)\s+|\.\s+", gap)
            if m and (not _COORDINATED.fullmatch(gap) or a.family != b.family):
                cuts.append(a.end + m.end())
        out += [line[a:b].strip(" ,.") for a, b in zip(cuts, [*cuts[1:], len(line)], strict=True)]
    return [x for x in out if x]


def _reads_a_lot(parts: Sequence[Part], header: str) -> bool:
    if re.search(r"before\s+class|for\s+the\s+week|required|к\s+занятию|обязательн", header, re.IGNORECASE):
        return True
    text = " ".join(p.text for p in parts if p.topic not in ("materials", "policy"))
    return re.search(r"reading[\s-](?:heavy|intensive)|pages\s+(?:a|per|every)\s+week|(?:complete|do|finish)\s+(?:the\s+)?(?:assigned\s+)?readings?\s+before|страниц\w*\s+в\s+неделю|прочитать\s+(?:текст\w*\s+)?к\s+(?:заняти|семинар)", text, re.IGNORECASE) is not None


def _describe(text: str) -> Found:
    """Time, length, place and points mentioned next to a piece of work."""
    details = Found("", "", "")
    times = find_times(text)
    if times:
        ranged = next((t for t in times if t.until), None)
        hit: TimeHit = ranged or times[0]
        details.at = hit.time
        if hit.until:
            minutes = (hit.until.hour * 60 + hit.until.minute) - (hit.time.hour * 60 + hit.time.minute)
            details.minutes = minutes if 5 <= minutes <= 600 else None
    for length in find_durations(text):
        if _ESTIMATE.search(text[: length.start]):
            details.estimate = max(5, length.minutes)
        elif details.minutes is None and 5 <= length.minutes <= 600 and not re.match(r"\s*(?:в\s+неделю|per\s+week|a\s+week|назад|ago|late|опозд)", text[length.end :], re.IGNORECASE):
            details.minutes = length.minutes
    if spot := find_location(text, codes=False):
        details.location = spot[2]
    if (m := _POINTS.search(text)) and not re.search(r"(?:lose|minus|минус|штраф|не\s+менее|at\s+least|минимум)\s*$", text[: m.start()], re.IGNORECASE):
        details.max_score = float(m[1].replace(",", ".")) or None
    return details


# --- free text -------------------------------------------------------------------------------------

_SKIPPED: tuple[Topic, ...] = ("scale", "materials", "outcomes", "contacts", "classes", "holidays")
_LENIENT: tuple[Topic, ...] = ("deadlines", "exams", "schedule")


class _TextReader:
    def __init__(self, finder: Finder):
        self.f = finder
        self.previous: Work | None = None  # subject of the phrase before, for "…, вторая — до 20 октября"
        self.announced = ""  # "Coursework 1 (20%): sockets." with its deadline in the next sentence

    def read(self) -> None:
        parents: list[tuple[int, str]] = []
        section = -1
        done = self._title_blocks()
        for part in self.f.parts:
            line = part.line
            if part.index in done:
                continue
            if part.section != section:
                section, parents = part.section, []
            if line.kind == "row" or part.topic in _SKIPPED:
                continue
            if line.kind == "heading" and not self._dated_heading(line.text):
                continue
            level = line.level if line.kind == "bullet" else -1
            while parents and parents[-1][0] >= level:
                parents.pop()
            context = parents[-1][1] if parents and line.kind == "bullet" else ""
            before = len(self.f.found)
            self.previous, self.announced = None, ""
            own = self._own_week(part)
            if self.dated_line(part):
                continue
            for sentence in _clauses(line.text):
                count = len(self.f.found)
                if own and not _when(sentence, self.f.ref, lenient=False):
                    for piece in _activities(sentence):
                        self._scheduled(piece, own, part)
                    continue
                self._sentence(sentence, part, context)
                if len(self.f.found) == count:
                    self._add_details(sentence, self.f.found[before:])
            if len(self.f.found) == before and line.kind == "bullet":
                parents.append((level, _title(line.text, next(iter(_subject(line.text)), None), prose=False)))

    # -- "Problem Set 1" with "Due Jan 29 at 11:59pm | 20 pts" on the next line --

    def _title_blocks(self) -> set[int]:
        """Pages copied from learning platforms: the title on one line, its dates on the lines below."""
        parts, blocks = self.f.parts, []
        i = 0
        while i < len(parts):
            j = i + 1
            while j < len(parts) and self._dates_only(parts[j]):
                j += 1
            if j > i + 1 and self._heads_dates(parts[i]):
                blocks.append((parts[i], parts[i + 1 : j]))
            i = j
        used: set[int] = set()
        for title, dates in blocks:
            if (find_work(title.text) or len(blocks) >= 2) and self._block(title, dates):
                used |= {title.index, *(p.index for p in dates)}
        return used

    def _dates_only(self, part: Part) -> bool:
        text = part.text.replace(" | ", " ; ")
        if part.line.kind == "heading" or part.topic in ("policy", "materials") or len(text) > 160 or not find_dates(text, self.f.ref):
            return False
        if _PLATFORM.match(text):
            return True
        lead = leading_date(text, self.f.ref)
        return lead is not None and not _WORDS.search(re.sub(r"\bat\b", "", _POINTS.sub("", _strip_times(text[lead.end :]))))

    def _heads_dates(self, part: Part) -> bool:
        text = part.text
        return part.line.kind != "row" and part.topic not in ("policy", "materials", "scale") and len(text) <= 140 and _WORDS.search(text) is not None and not _when(text, self.f.ref, lenient=False)

    def _block(self, title: Part, dates: Sequence[Part]) -> bool:
        f = self.f
        pieces = [x for p in dates for x in re.split(r"\s*(?:\||;)\s*", p.text) if x.strip()]
        ends = [x for x in pieces if find_dates(x, f.ref) and not _OPENING.search(x)]
        best = next((x for x in ends if _DUE.search(x)), ends[-1] if ends else "")
        whens = _when(best, f.ref, lenient=True)
        if not whens or whens[0].first is None:
            return False
        works = _subject(title.text)
        kind = works[0].kind if works else "assignment"
        details = _describe(best)
        points = next((m for x in pieces if (m := _POINTS.search(x))), None)
        f.add(
            Found(
                title=_capital(clip(_tidy(title.text), 300)), kind=kind, family=works[0].family if works else "", numbers=works[0].numbers if works else (),
                day=whens[0].last or whens[0].first, at=details.at, minutes=details.minutes if kind in EVENTS else None, location=details.location if kind in EVENTS else "",
                max_score=float(points[1].replace(",", ".")) or None if points else None, source=clip(f"{title.text} | {' | '.join(p.text for p in dates)}", 200),
                confidence=0.92 if works else 0.8, exact=True, section=title.section, hint=title.text,
            )
        )  # fmt: skip
        return True

    def _dated_heading(self, text: str) -> bool:
        """"Midterm: March 10" as a heading; "Неделя 4. Проект (22–28 февраля)" only opens a week."""
        works = find_work(text) if _when(text, self.f.ref, lenient=False) else []
        weeks = find_weeks(text)
        return bool(works) and not (weeks and weeks[0].start <= 3 and works[0].kind not in EVENTS)

    def dated_line(self, part: Part, *, listed: bool = False) -> bool:
        """"Thu 1/28  Primary-backup. HW1 due 11:59pm, HW2 out": the date at the start holds for everything in the line."""
        text, f = part.text, self.f
        lead = leading_date(text, f.ref) if part.topic in _LENIENT or listed else None
        if lead is None or len(find_dates(text, f.ref)) != 1:
            return False
        pieces = [p for s in _clauses(text[lead.end :].strip(" |.:)—–-,")) for p in _activities(s)]
        if len(pieces) < 2:
            return False
        self.pieces_of_day(text, When(0, 0, lead.date, lead.until), pieces, part)
        return True

    def pieces_of_day(self, text: str, day: When, pieces: Sequence[str], part: Part) -> None:
        f = self.f
        for piece in pieces:
            works = _subject(piece)
            if (m := READING.match(piece)) and (title := piece[m.end() :].strip(" .")):
                label = "Чтение" if f.russian else "Reading"
                f.add(Found(title=clip(f"{label}: {title}", 300), kind="reading", family="reading", day=day.first, source=clip(text, 200), confidence=0.6, include=False, exact=False, section=part.section, hint="reading"))
                continue
            if not works or _IGNORED.search(piece) or BREAK.search(piece) or (_REVIEW.search(piece) and works[0].kind in EVENTS):
                continue
            cued = _DUE.search(piece) is not None
            if not cued and (_RELEASED.search(piece) or _FORMED.search(piece)):
                continue
            alone = not _WORDS.search(_tidy(_strip_times(piece.replace(works[0].text, "", 1))))
            if cued or works[0].kind in EVENTS or works[0].numbers or alone:
                self._phrase(text, piece, [replace(day, start=len(piece), end=len(piece))], "", part, "", chained=True)

    def _own_week(self, part: Part) -> Moment | None:
        """"Неделя 4 (1–7 марта). Хеш-таблицы. ДЗ 4": the line is a row of the schedule."""
        hits = find_weeks(part.text)
        if part.topic not in ("schedule", "") or not hits or hits[0].start > 3 or len(hits[0].weeks) != 1:
            return None
        dates = [h for h in find_dates(part.text, self.f.ref) if not h.weak]
        return Moment(hits[0].weeks[0], dates[0] if dates and dates[0].start - hits[0].end < 6 else None)

    def _scheduled(self, text: str, moment: Moment, part: Part) -> None:
        works = _subject(text)
        numbered = bool(works) and (bool(works[0].numbers) or works[0].kind in EVENTS)
        if not numbered or _REVIEW.search(text) or (_RELEASED.search(text) and not _DUE.search(text)):
            return
        for when in self._from_heading(text, moment, bare=True):
            self._phrase(text, text, [when], "", part, "", chained=True)

    def _add_details(self, text: str, items: list[Found]) -> None:
        """"The midterm is on March 10. It lasts 75 minutes, room 7.210.\""""
        if not items or _subject(text):
            return
        details = _describe(text)
        for item in items if details.estimate else []:
            item.estimate = item.estimate or details.estimate
        if not (_DURATION_CUE.search(text) or find_location(text, codes=False)):
            return
        for item in items:
            if item.kind in EVENTS:
                item.minutes = item.minutes or details.minutes
                item.location = item.location or details.location

    def _sentence(self, text: str, part: Part, context: str) -> None:
        f = self.f
        lenient = part.topic in _LENIENT
        if _IGNORED.search(text) or (BREAK.search(text) and not find_work(text)):
            return
        if _ABOUT_WORK.search(text) or (_EXAMPLE.search(text) and not any(w.numbers for w in find_work(text))):
            return
        whens = [w for w in _when(text, f.ref, lenient=lenient) if not _AFTER_DATE.search(text[: w.start])]
        if len(whens) == 1 and whens[0].last and _MOVED.search(text):
            whens = [replace(whens[0], first=whens[0].last, last=None)]
        elif len(whens) > 1 and _MOVED.search(text):
            whens = [_new_moment(text, whens)]
        moment = f.moments.get(part.index)
        if not whens and moment is not None:
            whens = self._from_heading(text, moment)
        if not whens:
            works = _subject(text)
            if works and (works[0].start <= 3 or _NUMBERED_HEAD.fullmatch(text[: works[0].start])):
                self.previous, self.announced = works[0], _title(text, works[0], prose=_VERB.search(text) is not None)
            self._pending(text, part)
            return
        accepted = False
        for label, group, tail in _phrases(text, whens):
            count = len(f.found)
            self._phrase(text, label, group, tail, part, context, chained=accepted)
            accepted = accepted or len(f.found) > count

    def _from_heading(self, text: str, moment: Moment, *, bare: bool = False) -> list[When]:
        """"HW1 due Friday" below the heading "Week 3 (Feb 1–5)"."""
        if not find_work(text) or not (bare or _DUE.search(text) or _subject(text)[0].kind in EVENTS):
            return []
        days = [d for d in find_weekdays(text) if len(d.days) == 1]
        weekday = days[0].days[0] if days else None
        end = len(text)
        if moment.hit:
            return [When(end, end, moment.hit.date, moment.hit.until or (moment.hit.date + timedelta(days=4)), True, weekday)]
        return [When(end, end, week=moment.week, exact=False, weekday=weekday)]

    def _pending(self, text: str, part: Part) -> None:
        """"Final exam: date to be announced"."""
        works = _subject(text)
        if not works or works[0].kind != "exam" or not _TBA.search(text) or part.topic == "policy" or _REVIEW.search(text):
            return
        details = _describe(text)
        self.f.add(
            Found(
                title=_capital(_title(text, works[0], prose=True)), kind="exam", family=works[0].family, numbers=works[0].numbers,
                minutes=details.minutes, location=details.location, source=clip(text, 200), confidence=0.4, exact=False,
                section=part.section, hint=works[0].text,
            )
        )  # fmt: skip

    def _phrase(self, text: str, label: str, group: list[When], tail: str, part: Part, context: str, *, chained: bool) -> None:
        f = self.f
        if (lead := _LEAD_LABEL.match(label)) and (named := find_work(label[lead.end() :])) and named[0].start <= 2 and named[0].numbers and not any(w.numbers for w in find_work(lead.group())):
            label = label[lead.end() :]  # "Сроки сдачи домашних заданий: ДЗ-1 — 20 сентября"
        works, written = _subject(label), label
        # "Paper 1 is due on February 16 and paper 2 on March 30": the second half shares the verb.
        cued = chained or _DUE.search(label) is not None or _DUE.search(tail[:40]) is not None
        heading = _subject(part.heading) if part.topic in ("deadlines", "exams") else []
        parent = _subject(context)
        if not works and self.previous is not None and self.announced and not _WORDS.search(_tidy(_strip_times(label))):
            works, label = [replace(self.previous, start=0)], self.announced
            cued = True
        self.announced = ""
        if not works and group[0].week is not None and not cued:
            return
        if works and _REVIEW.search(label) and works[0].kind in EVENTS and not cued:
            return
        released = _RELEASED.search(label) is not None and not re.search(r"\bdue\b|сда[тчё]|срок|deadline", label, re.IGNORECASE)
        if released and not (works and re.search(r"take-?home|на\s+дом", label, re.IGNORECASE)):
            return  # a take-home exam begins when it is handed out
        uncertain = released
        if not works and self.previous is not None and (_ONLY_ORDINAL.match(_tidy(label)) or _REQUEST.match(label)):
            pass  # continues the sentence before
        elif not works and chained and self.previous is not None and _LISTED_WORK.match(_tidy(label)):
            if _VERSION.match(_tidy(label)):
                parent, context = [self.previous], base_form(self.previous.text)  # "черновик до 26 марта, финальная версия до 30 апреля"
            uncertain = True  # "The draft is due March 14, the replication package on April 11"
        elif not works:
            meaningful = _WORDS.search(_tidy(label)) is not None
            if part.topic not in ("deadlines", "exams") or not meaningful:
                return
            if not (cued or part.line.kind == "bullet" or heading or parent):
                return
        elif part.topic not in _LENIENT and not (cued or _VERB.search(label) or works[0].start <= 3 or part.topic == "exams"):
            return
        if not works and (ordinal := _ONLY_ORDINAL.match(_tidy(label))) and self.previous is not None:
            number = next(n for stem, n in ORDINALS.items() if fold(ordinal["word"]).startswith(stem))
            works = [replace(self.previous, numbers=(number,), text=f"{re.sub(r'\s*\d+$', '', _ORDINAL.sub('', self.previous.text))} {number}", start=0, end=len(label))]
            label = works[0].text
        subject = works[0] if works else None
        if subject is not None:
            self.previous = subject
        elif _REQUEST.match(label) and self.previous is not None:
            parent = [self.previous]  # "The final paper is due May 11; please send me an outline by April 20"
            context = base_form(self.previous.text)
            label = _REQUEST.sub("", label)
        above = parent[0] if parent else heading[0] if heading else None
        source = above if above and (subject is None or _is_stage(subject) or (subject.family in _VAGUE and above.family not in _VAGUE)) else subject
        family, kind = (source.family, source.kind) if source else _family([], label, part.topic)
        details = self._describe(written, tail, kind)
        numbers = self._numbers(works, group, part, heading)
        if source is not subject and source is not None and source.numbers and len(group) == 1:
            numbers = [source.numbers]
        titles = self._titles(label, tail, subject, group, numbers, part, context, heading)
        targets = [(w.text, w.family, w.numbers) for w in works] if len(works) > 1 and len(group) == 1 and all(w.numbers for w in works) else None
        for i, when in enumerate(group):
            day, sure = f.resolve(when, kind)
            if day is None:
                continue
            base = 0.92 if part.topic in ("deadlines", "exams") and (cued or subject) else 0.85 if cued or part.line.kind == "bullet" else 0.75
            base = min(base - (0.0 if subject else 0.12), 0.55 if uncertain else 1.0)
            shared = dict(
                kind=kind, day=day, at=details.at, minutes=details.minutes if kind in EVENTS else None, location=details.location if kind in EVENTS else "",
                max_score=details.max_score, estimate=details.estimate, source=clip(text, 200), confidence=base * sure,
                exact=when.exact and (when.last is None or bool(when.weekday)), section=part.section, loose=_loose(when),
            )  # fmt: skip
            if targets:
                for name, own_family, own_numbers in targets:
                    f.add(Found(title=_capital(name), family=own_family, numbers=own_numbers, hint=name, **shared))
                continue
            title = titles[i]
            if title:
                f.add(Found(title=_capital(clip(title, 300)), family=family, numbers=numbers[i], hint=f"{context} {label}".strip(), **shared))

    def _describe(self, label: str, tail: str, kind: str) -> Found:
        after = _describe(tail)
        before = _describe(label)
        for name in ("at", "minutes", "location", "estimate", "max_score"):
            if not getattr(after, name):
                setattr(after, name, getattr(before, name))
        if kind in EVENTS and not after.location and (spot := find_location(tail)):
            after.location = spot[2]
        return after

    def _numbers(self, works: list[Work], group: list[When], part: Part, heading: list[Work]) -> list[tuple[int, ...]]:
        if works and len(works[0].numbers) == len(group) and len(group) > 1:
            return [(n,) for n in works[0].numbers]
        if len(group) > 1:
            return [(i,) for i in range(1, len(group) + 1)]
        if works:
            return [works[0].numbers]
        if heading and part.line.number:
            return [(part.line.number,)]
        return [()]

    def _titles(
        self, label: str, tail: str, work: Work | None, group: list[When], numbers: list[tuple[int, ...]], part: Part, context: str, heading: list[Work]
    ) -> list[str]:  # fmt: skip
        if len(group) > 1:
            name = base_form(re.sub(r"\s*(?:№|#)?\s*\d[\d\s,–—-]*(?:и|and)?\s*\d*\s*$", "", work.text), plural=False) if work else _tidy(label)
            return [f"{name} {n[0]}" for n in numbers]
        spans = [(t.start, t.end) for t in find_times(label)]
        if spot := find_location(label, codes=False):
            spans.append((spot[0], spot[1]))
        spans += [(d.start, d.end) for d in find_weekdays(label) if len(d.days) == 1]
        if work is not None and work.kind in EVENTS:
            spans += [(d.start, d.end) for d in find_durations(label)]
        cut = _cut(label, spans) if spans else label
        prose = work is not None and (_VERB.search(label[work.end :]) is not None or _WE_WRITE.match(label) is not None)
        lead = label[: work.start].strip() if prose and work is not None else ""
        if work is not None and lead and len(lead.split()) <= 3 and lead[0].isupper() and not _VERB.search(lead) and not re.search(r"[.,;:]", lead) and not _ARTICLE.fullmatch(lead):
            return [_capital(_LEADING_ARTICLE.sub("", squash(f"{lead} {work.text}")))]  # "Team case presentations take place on …"
        if prose and work is not None and work.start > 0 and not _WORDS.search(label[: work.start]):
            work = replace(work, start=0)
        title = _title(cut if not prose else label, work, prose=prose)
        vague = work is not None and work.family in _VAGUE and heading and heading[0].family not in _VAGUE
        if work is None or vague or context:
            prefix = context
            if not prefix and heading and heading[0].family not in _VAGUE:
                one = base_form(heading[0].text, plural=False)
                prefix = f"{one} {part.line.number}" if part.line.number and heading[0].number is None else one
            if prefix and title and fold(prefix) not in fold(title):
                if work is not None and work.numbers:
                    return [title]
                separator = ": " if ":" not in prefix else " — "
                continues = separator == " — " or ((work is None or vague) and is_cyrillic(title) and not part.line.number)
                if continues and not title[:2].isupper():
                    title = title[:1].lower() + title[1:]
                return [f"{prefix}{separator}{title}"]
        return [title]


_PLATFORM = _i(
    r"^\W*(?:(?:due|deadline|closes?|closed|opens?|opened|available|not\s+available|открыт\w+|закрыт\w+|доступн\w+|закрыва\w+|открыва\w+|срок\w*|дедлайн|крайний\s+срок|сдать\s+до|тапсыру\s+мерзімі|ашылады|жабылады)\b"
    r"|(?:the\s+)?(?:тест|задание|опрос|quiz|assignment|test)\s+(?:откры|закры|opens?|opened|closes?|closed)\w*)"
)
_OPENING = _i(r"not\s+available\s+until|available\s+from|\bopen(?:s|ed)?\b|\bоткры\w+|доступн\w+\s+с\b|ашыл\w+")
_VAGUE = ("report", "assignment")
_WE_WRITE = _i(r"\W*(?:пишем|сда[её]м|проводим|проводится|состоится|будет|we\s+(?:write|have|will\s+have)|there\s+(?:is|are|will\s+be)|у\s+нас)\s")
_NUMBERED_HEAD = _i(r"\W*[^\W\d_]+\s*(?:№|#)?\s*\d{1,2}\s*[:.)—–-]\s*")  # "Assessment 3: Final examination"
_VERSION = _i(r"(?:(?:the\s+)?(?:final|revised|full)\s+(?:version|draft)|финальн\w+\s+(?:верси|вариант)\w*|чистовик|исправленн\w+\s+(?:верси|вариант)\w*)")
_LISTED_WORK = _i(r"(?:\b[^\W\d_]{3,}\b\s*){1,4}$")
_LEAD_LABEL = re.compile(r"[^:]{3,70}:\s+")


def _is_stage(work: Work) -> bool:
    """"Full draft", "peer review": a step of the paper named above."""
    return re.match(r"(?:\w+\s+)?(?:drafts?|peer\s+reviews?|outline)\b", work.text, re.IGNORECASE) is not None


_ARTICLE = _i(r"(?:the|a|an|your|our|each|every|all|this|both|ваш\w*|наш\w*|все|кажд\w+|эт\w+)")


def _clauses(text: str) -> list[str]:
    out: list[str] = []
    for clause in (c for s in sentences(text) for c in re.split(r";\s+", s) if c.strip()):
        # "Домашка 1: лендинг. Дедлайн — воскресенье, 23:59": the second sentence completes the first one.
        if out and _DUE.match(clause.strip(" —–-")) and not find_work(clause) and find_work(out[-1]) and not find_weekdays(out[-1]) and not find_times(out[-1]) and (find_weekdays(clause) or find_times(clause)):
            out[-1] = f"{out[-1].rstrip(' .')}. {clause}"
        else:
            out.append(clause)
    return out


def _new_moment(text: str, whens: list[When]) -> When:
    """"Moved from January 27 to February 3", "перенесён на 10 марта (было 3 марта)"."""
    named = [w for w in whens if re.search(r"\b(?:to|until|till|на|by)\s+(?:\w+\s*,?\s+)?$", text[: w.start], re.IGNORECASE)]
    return (named or whens)[-1]


def _phrases(text: str, whens: list[When]) -> list[tuple[str, list[When], str]]:
    """Attach every moment to the words that describe it: (label, moments, text after them)."""
    groups: list[tuple[str, list[When], str]] = []
    leading = not _WORDS.search(_strip_weekdays(text[: whens[0].start])) or _LEFT_TRIM.sub("", _strip_weekdays(text[: whens[0].start])).strip(" ,;:.") == ""
    if leading:  # "Feb 5: HW1, Feb 19: HW2"
        for i, when in enumerate(whens):
            end = whens[i + 1].start if i + 1 < len(whens) else len(text)
            rest = _RIGHT_TRIM.sub("", text[when.end : end])
            if groups and not _WORDS.search(rest) and i + 1 < len(whens):
                continue
            groups.append((_before_next(rest) if i + 1 < len(whens) else rest, [when], rest))
        return groups
    position = 0
    for i, when in enumerate(whens):
        between = text[position : when.start]
        continues = i > 0 and not _WORDS.search(_LEFT_TRIM.sub("", _strip_times(between)).replace(" и ", " ").replace(" and ", " "))
        end = whens[i + 1].start if i + 1 < len(whens) else len(text)
        if continues or (i > 0 and when.start == whens[i - 1].start):
            groups[-1][1].append(when)
            groups[-1] = (groups[-1][0], groups[-1][1], text[when.end : end])
        else:
            groups.append((_after_previous(between) if i else between, [when], text[when.end : end]))
        position = when.end
    return [(label, group, _until_next_work(tail) if i + 1 < len(groups) else tail) for i, (label, group, tail) in enumerate(groups)]


def _strip_weekdays(text: str) -> str:
    for d in reversed(find_weekdays(text)):
        text = text[: d.start] + text[d.end :]
    return text


def _strip_times(text: str) -> str:
    for t in reversed(find_times(text)):
        text = text[: t.start] + text[t.end :]
    for d in reversed(find_weekdays(text)):
        text = text[: d.start] + text[d.end :]
    return text


def _after_previous(between: str) -> str:
    """The part after the details of the previous item: ", 10:00, room 5; Quiz 2 on" → "Quiz 2 on"."""
    works = find_work(between)
    if works:
        head = between[: works[0].start]
        cut = max(head.rfind(","), head.rfind(";"), head.rfind(". "))
        return between[cut + 1 :] if cut >= 0 else between
    cut = re.search(r"[,;]\s*(?:and\s+|и\s+|а\s+)?", between)
    return between[cut.end() :] if cut and _WORDS.search(between[cut.end() :]) else between


def _before_next(rest: str) -> str:
    return re.sub(r"[,;.]\s*(?:and|и)?\s*$", "", rest)


def _until_next_work(tail: str) -> str:
    works = find_work(tail)
    return tail[: works[0].start] if works else tail


# --- merging ---------------------------------------------------------------------------------------

_SAME = {"final": "exam", "srs": "homework", "report": "assignment"}


def _identity(item: Found) -> str:
    return _SAME.get(item.family, item.family)


def _same_work(a: Found, b: Found) -> bool:
    if a.kind == "reading" or b.kind == "reading":
        return a.kind == b.kind and a.title == b.title and a.day == b.day
    if _part_of(a.title) != _part_of(b.title) or bool(_OTHER_EXAM.search(a.title)) != bool(_OTHER_EXAM.search(b.title)):
        return False
    if a.numbers and b.numbers:
        return a.numbers == b.numbers and _identity(a) == _identity(b)
    close = a.day is None or b.day is None or abs((a.day - b.day).days) <= (0 if a.exact and b.exact else 7)
    if not close:
        return False
    if a.kind == "exam" and b.kind == "exam" and _identity(a) == _identity(b):
        return True
    if _identity(a) == _identity(b) and a.family and (a.day == b.day or not (a.exact and b.exact)):
        return title_score(a.title, b.title) >= 0.6 or fold(a.title) in fold(b.title) or fold(b.title) in fold(a.title)
    return a.day == b.day and title_score(a.title, b.title) >= 0.8


_OTHER_EXAM = _i(r"коллоквиум|colloqui|зач[её]т|сынақ")


def _part_of(title: str) -> str:
    """Stage of a longer piece of work: a draft of Essay 1 is not its final version."""
    m = re.search(r"\b(draft|outline|proposal|final\s+version|revision|черновик|план|финальн\w+\s+верси\w+|защит\w+|peer\s+review)", title, re.IGNORECASE)
    return fold(m[1])[:6] if m else ""


def _merge(items: list[Found]) -> list[Found]:
    """One entry per piece of work; the most precise source gives the date, the others fill the gaps."""
    out: list[Found] = []
    for item in sorted(items, key=lambda x: (-x.exact, -x.confidence, x.order)):
        twin = next((o for o in out if _same_work(o, item)), None)
        if twin is None:
            out.append(item)
            continue
        if twin.day is None:
            twin.day, twin.exact, twin.confidence = item.day, item.exact, item.confidence
        twin.at = twin.at or (item.at if item.day == twin.day else None)
        twin.minutes = twin.minutes or item.minutes
        twin.location = twin.location or item.location
        twin.max_score = twin.max_score or item.max_score
        twin.estimate = twin.estimate or item.estimate
        twin.numbers = twin.numbers or item.numbers
        twin.include = twin.include or item.include
        if len(item.title) > len(twin.title) and fold(twin.title) in fold(item.title) and len(item.title) <= 120:
            twin.title = item.title
        if item.day == twin.day and item.exact:
            twin.confidence = min(0.98, twin.confidence + 0.03)
    return sorted(out, key=lambda x: (x.day or date.max, x.at or time.max, x.order))


# --- grading components ----------------------------------------------------------------------------

_RELATED = {
    "homework": ("srs", "assignment"), "assignment": ("homework", "srs", "report", "essay"), "srs": ("homework", "assignment"),
    "essay": ("assignment", "homework"), "report": ("lab", "project", "assignment"), "midterm": ("exam", "quiz"), "final": ("exam",),
    "exam": ("final", "midterm"), "presentation": ("project",), "project": ("presentation",), "discussion": ("assignment",), "lab": ("report",),
    "quiz": ("midterm",),
}  # fmt: skip


_ADMISSION = _i(r"^\W*(?:о?рд\b|(?:оценка\s+)?рейтинг\w*\s+допуска|admission\s+rating)")


def component_for(item: Found, components: Sequence[ComponentDraft]) -> str | None:
    best: tuple[float, str] | None = None
    text = f"{item.hint} {item.title}"
    if item.kind == "reading":
        return next((c.key for c in components if any(w.family == "reading" for w in find_work(c.name))), None)
    for c in components:
        works = find_work(c.name)
        families = {w.family for w in works}
        numbers = {n for w in works for n in w.numbers}
        if numbers and item.numbers and numbers.isdisjoint(item.numbers):
            continue
        if item.family == "midterm" and ("final" in families or ("exam" in families and not re.search(r"exams|экзамены", c.name, re.IGNORECASE))):
            continue  # "Итоговый контроль (экзамен)" is not where the midterm counts
        if _ADMISSION.match(c.name) and item.family not in ("final", "exam"):
            best = max(best or (0.0, ""), (0.9, c.key))  # "РД · 0,6 + Э · 0,4": everything before the exam counts there
            continue
        if numbers and not item.numbers and item.family in families and len([o for o in components if {w.family for w in find_work(o.name)} & families]) > 1:
            continue
        overlap = max(title_score(c.name, item.hint) if item.hint else 0.0, title_score(c.name, item.title))
        if fold(c.name) in fold(text):
            overlap = max(overlap, 0.95)
        score = overlap * 2
        if item.family and item.family in families:
            score += 2 + (0.5 if numbers and numbers & set(item.numbers) else 0)
        elif item.family and families & set(_RELATED.get(item.family, ())):
            score += 1
        elif not overlap >= 0.75:
            continue
        if best is None or score > best[0]:
            best = (score, c.key)
    if best is None and item.heading:
        families = {w.family for w in find_work(item.heading)}
        return next((c.key for c in components if {w.family for w in find_work(c.name)} & families), None)
    return best[1] if best else None


def to_items(found: Sequence[Found], components: Sequence[ComponentDraft]) -> list[ItemDraft]:
    out = []
    for i, item in enumerate(found[:400], start=1):
        kind = item.kind if item.kind in KIND_OF.values() else "assignment"
        out.append(
            ItemDraft(
                key=f"i{i}", include=item.include, title=clip(item.title, 500), kind=kind, due_date=item.day, due_time=item.at,
                duration_min=item.minutes if item.minutes and 5 <= item.minutes <= 1440 else None, location=clip(item.location, 200),
                estimate_min=item.estimate, component_key=component_for(item, components), max_score=item.max_score,
                source=clip(item.source, 200), confidence=round(max(0.05, min(1.0, item.confidence)), 2), by_week=item.loose and item.day is not None,
            )
        )  # fmt: skip
    return out
