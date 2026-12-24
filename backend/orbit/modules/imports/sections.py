"""What a part of a syllabus is about: topics of headings and roles of table columns."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from itertools import pairwise
from typing import Literal

from orbit.nlp.dates import Reference, find_dates, find_times, find_weekdays, find_weeks
from orbit.nlp.lexicon import find_work, is_presence
from orbit.nlp.text import squash

from .document import Extracted, Line, Table

Topic = Literal[
    "", "info", "contacts", "description", "outcomes", "grading", "scale", "deadlines", "exams", "schedule", "classes",
    "policy", "materials", "holidays",
]  # fmt: skip


def _i(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE)


# Order matters: "Политика оценивания" is about grading, "Late policy" is about rules.
_TOPICS: tuple[tuple[Topic, re.Pattern[str]], ...] = (
    ("scale", _i(r"шкал\w+|grad(?:e|ing)\s+scale|letter\s+grade|grade\s+(?:cut-?offs?|conversion|boundaries|equivalents?)|буквенн\w+")),
    ("holidays", _i(r"holidays?|academic\s+calendar|каникул\w*|праздни\w+|академическ\w+\s+календар\w*|no\s+class(?:es)?\b")),
    ("grading", _i(
        r"\bgrad(?:e|es|ing)\b|\bassessment|\bevaluation|\bmarking\b|\bmarks?\b|weight(?:s|ing)|course\s+requirements|оценк|оценок|оценив|оцениван|балльн|рейтинг"
        r"|(?:распределени|структур)\w*\s+балл|контрол\w+\s+знаний|формир\w+\s+(?:итог|балл)|состав\w*\s+(?:итог|оценк)|вес\w*\s+(?:компонент|вид)"
    )),
    ("policy", _i(
        r"polic(?:y|ies)|политик\w+|правил[аоы]?\b|integrity|честност|late\b|опоздани|посещаемост|attendance|пересдач|отработк|accommodat|disabilit|conduct|expectations"
        r"|plagiar|плагиат|этик|требования|(?:gen)?ai\s+(?:use|tools|usage)|использование\s+ии|academic\s+(?:honesty|misconduct)|support|безопасност|safety"
    )),
    ("classes", _i(
        r"class\s+(?:meetings?|times?|hours|schedule|sessions)|meeting\s+(?:times?|pattern|days)|lecture\s+(?:times?|hours)|when\s+and\s+where|time\s+and\s+(?:place|location|venue)"
        r"|(?:days?|schedule)\s*(?:,|and|&)\s*(?:times?|location|room)|врем\w+\s+и\s+мест\w+|когда\s+и\s+где|мест\w+\s+и\s+врем\w+|расписани\w+\s+(?:занят\w+|лекц\w+|пар)|^расписани\w+$|врем\w+\s+(?:занят\w+|проведен\w+)|^занятия$|^classes$"
    )),
    ("materials", _i(
        r"textbooks?|\bbooks?\b|^texts?$|literature|\breadings?\b(?!\s+(?:response|quiz|assign))|\breferences\b|bibliograph(?:y|ies)$|(?:course|learning|required|study|recommended|additional|useful)\s+(?:materials?|resources|texts?)"
        r"|\bresources\b|литератур|учебник|источник|что\s+(?:по)?читать|ресурс|(?:учебные|полезные|дополнительные|обязательные)\s+материалы|^материалы|пособи|ссылки"
    )),
    ("exams", _i(r"\bexam(?:s|inations?)?\b|mid-?terms?|^finals?$|\bquizzes\b|\btests\b|экзамен|рубежн|сесси|аттестаци|контрольные(?:\s+работы)?\b|коллоквиум")),
    ("deadlines", _i(
        r"deadlines?|due\s+dates?|^dates?$|^даты$|(?:important|key)\s+dates|assignments?|home\s?works?|problem\s+sets|\blabs?\b|laborator|projects?\b|essays?|papers?\b|дедлайн|срок\w*|домашн|задани|лабораторн\w+\s+работ"
        r"|графи\w+\s+(?:сдач|контрол|самост|выполн|провед)|контрольн\w+\s+(?:мероприят|точк)|(?:важные|ключевые)\s+даты|проект|\bсрсп?\b|\bсроп?\b|самостоятельн\w+\s+работ|эссе|реферат|курсов"
    )),
    ("schedule", _i(
        r"schedule|calendar|weekly|week\s+by\s+week|(?:course|lecture)\s+(?:outline|plan|content|program)|\boutline\b|\btopics?\b|\bcontents?\b|\bтематическ|календарн|\bтемы\b|\bплан\b|содержани|программа\s+(?:курса|дисциплины)|по\s+неделям|график"
        r"|modules?|модул"
    )),
    ("outcomes", _i(r"outcomes?|objectives?|\bgoals?\b|\baims?\b|результат\w*\s+обуч|\bцел[ьи]\b|\bзадачи\b|компетенц|you\s+will\s+learn|skills|чему")),
    ("contacts", _i(r"contact|instructors?|teaching\s+(?:staff|team|assistants?)|\bfaculty\b|\bstaff\b|professor|office\s+hours|преподавател|контакт|кто\s+вед|лектор|консультаци|тьютор")),
    ("description", _i(r"description|\babout\b|overview|summary|\bintroduction\b(?!\s+to)|аннотаци|описани|\bо\s+(?:курсе|дисциплине|предмете)|^введение(?!\s+в\s)|пояснительн")),
    ("info", _i(r"general\s+information|course\s+(?:information|details|info|data)|basic\s+information|общ\w+\s+(?:информац|сведен|данн)|сведения|данные\s+о|реквизит")),
)  # fmt: skip

_SUBHEADING = _i(
    r"(?:required|recommended|optional|suggested|main|core|primary|secondary|supplementary|additional|further)(?:\s+(?:texts?|books?|readings?|literature|materials?))?"
    r"|(?:основн|дополнительн|обязательн|рекомендуем|рекомендован)\w+(?:\s+(?:литератур\w+|учебник\w*|источник\w*|материал\w*))?"
)
_NUMBERING = re.compile(r"^\s*(?:\d{1,2}(?:\.\d{1,2})*[.)]?|[IVX]{1,4}[.)])\s+")


def classify_heading(text: str) -> Topic:
    title = squash(_NUMBERING.sub("", text)).strip(" .:—–-")
    return next((topic for topic, pattern in _TOPICS if pattern.search(title)), "")


@dataclass(slots=True)
class Part:
    """A line of the document together with the section it belongs to."""

    line: Line
    index: int
    topic: Topic = ""
    heading: str = ""  # nearest heading above
    section: int = 0  # number of the section, counting top-level changes

    @property
    def text(self) -> str:
        return self.line.text


_TITLE_WORDS = re.compile(r"^[^\W\d_][^\d%@]*$")


def _is_section_label(line: Line, following: Line | None) -> bool:
    """A short line such as "Литература" or "Required:" that heads the lines below it."""
    text = line.text
    if line.kind not in ("text", "bullet") or len(text) > 60 or len(text.split()) > 7 or not _TITLE_WORDS.match(text):
        return False
    title = text.strip(" :.")
    if text.endswith((".", ";", ",")) or not title:
        return False
    if text.endswith(":"):
        return bool(classify_heading(title)) or _SUBHEADING.fullmatch(title) is not None
    if following is None or line.kind == "bullet":
        return False
    if following.kind in ("row", "bullet") and len(title.split()) <= 4 and title[0].isupper():
        return classify_heading(title) != ""
    # Without a colon only a complete section name counts, not any line that mentions homework.
    topic = classify_heading(title)
    return topic != "" and len(title.split()) <= 4 and (topic == "materials" or not find_work(title)) and title[0].isupper()


def annotate(doc: Extracted) -> list[Part]:
    parts: list[Part] = []
    stack: list[tuple[int, Topic, str]] = []
    section = 0
    for i, line in enumerate(doc.lines):
        following = doc.lines[i + 1] if i + 1 < len(doc.lines) else None
        heading = line.kind == "heading"
        label = not heading and _is_section_label(line, following)
        if heading or label:
            level = line.level if heading else 8
            while stack and stack[-1][0] >= level:
                stack.pop()
            topic = classify_heading(line.text)
            if stack and (not topic or _SUBHEADING.fullmatch(line.text.strip(" :.")) or _inherits(stack[-1][1], topic)):
                topic = stack[-1][1] if level > stack[-1][0] else topic
            stack.append((level, topic, line.text.strip(" :")))
            section += 1
        topic, title = (stack[-1][1], stack[-1][2]) if stack else ("", "")
        parts.append(Part(line, i, _inline_topic(line) or topic, title, section))
    return parts


_INLINE = re.compile(r"^(?P<label>[^\W\d_][^:]{2,40}):\s+\S")


def _inline_topic(line: Line) -> Topic:
    """"Книги: Таненбаум Э. …" is a reading list of one line, wherever it stands."""
    m = _INLINE.match(line.text) if line.kind in ("text", "bullet") else None
    topic = classify_heading(m["label"]) if m and not find_work(m["label"]) else ""
    return topic if topic in ("materials", "grading", "policy", "scale") else ""


def _inherits(parent: Topic, own: Topic) -> bool:
    """Inside the rules or the reading list sub-headings do not start a new subject."""
    if parent == "policy":
        return own in ("deadlines", "exams", "description", "outcomes", "")
    return parent == "materials" and own in ("schedule", "deadlines", "outcomes", "description")


# --- tables ----------------------------------------------------------------------------------------

Role = Literal[
    "number", "week", "date", "released", "due", "time", "weekday", "topic", "work", "reading", "homework", "control",
    "weight", "points", "location", "teacher", "duration", "hours", "notes", "type",
]  # fmt: skip

_ROLES: tuple[tuple[Role, re.Pattern[str]], ...] = (
    ("number", _i(r"^(?:№|#|no\.?|n|nr\.?|п/п|№\s*п/п|item\s*#)$")),
    ("released", _i(r"released?|\bassigned\b|\bissued\b|\bout\b|posted|available|handed\s+out|given|выда[чн]|опублик|\bopens?\b|начало\s+(?:приёма|приема|выполнения)|start\s+date")),
    ("due", _i(r"\bdue\b|deadline|submission|submit|turn(?:ed)?\s+in|срок|дедлайн|сдач|сдать|крайн\w+\s+дат|до\s+какого|hand[\s-]?in|closes?\b")),
    ("week", _i(r"^(?:week|wk|недел|нед\b|уч\.?\s*нед|№\s*нед|апта)")),
    ("weekday", _i(r"^(?:days?|weekdays?|day\(s\)|день(?:\s+недели)?|дни(?:\s+недели)?|day\s+of\s+(?:the\s+)?week)$")),
    ("date", _i(r"\bdates?\b|\bдат[аыу]\b|\bwhen\b|когда|период|календарн\w+\s+срок|^число$")),
    ("duration", _i(r"duration|length|длительн|продолжительн")),
    ("time", _i(r"\btimes?\b|\bврем|^часы$|начало")),
    ("weight", _i(r"weight|%|percent|\bвес\b|весов|\bдоля\b|процент|share|\bwt\b|удельн")),
    ("points", _i(r"points?|\bpts\b|\bmarks?\b|\bmax\b|\bscore|балл|максим")),
    ("location", _i(r"room|location|\bplace\b|venue|\bwhere\b|classroom|аудитор|\bауд\b|\bмест[оа]\b|кабинет|\bкаб\b|building|корпус")),
    ("teacher", _i(r"instructor|teacher|lecturer|professor|\btutor|преподав|лектор|\bфио\b|ведущий")),
    ("hours", _i(r"^(?:кол(?:ичеств|-)?\w*\s*)?(?:hours?|hrs?|часов|час|кол\W*во\s+час\w*|ак\w*\.?\s*час\w*|лек\.?|пр\.?|практ\.?|лаб\.?|срсп?|сроп?|credits?)$")),
    ("reading", _i(r"readings?|textbook|chapters?|\bpages?\b|литератур|чтени|\bглав|источник|pre-?class|preparation|to\s+read")),
    ("notes", _i(r"comments?|notes?\b|remarks?|details|примечан|комментар|description|описани|критери")),
    ("type", _i(r"^(?:type|session|format|вид\s+заняти\w*|тип(?:\s+заняти\w*)?|kind|форма\s+заняти\w*|занятие|class|class\s+type)$")),
    ("homework", _i(r"home\s?work|\bhw\b|домашн|\bдз\b|\bсрсп?\b|\bсроп?\b|самостоятельн|\bassignments?\s*(?:/|and|&|\+)|in\s+class")),
    ("control", _i(r"форм\w+\s+(?:\w+\s+)?контрол|^контрол\w*$|assessment\s+(?:method|form)|\bquiz|\bexam|\btests?\b|контрольн|оценочн|мероприят|milestone|deliverables?\b")),
    ("work", _i(r"assignment|assessment|\btasks?\b|activit|component|\bitem\b|\bwork\b|категори|вид\w*\s+(?:\w+\s+)?(?:работ|контрол|деятельн|заняти|задани)|форм[аы]|задани|работ|элемент|компонент|критерий|\bname\b|назван|наименован|evaluation|essay|project|проект|event|событи|этап|requirement")),
    ("topic", _i(r"topics?|themes?|\bтем[аы]\b|содержан|contents?|lectures?|лекци|subject|\bunit|\bmodule|модул|раздел|title|agenda|practi[cs]|практич|семинар|seminar|lab|material|материал")),
)  # fmt: skip


@dataclass(slots=True)
class View:
    """A table with understood columns."""

    table: Table
    index: int
    header: int  # index of the header row, -1 when there is none
    roles: dict[int, Role] = field(default_factory=dict)
    topic: Topic = ""
    heading: str = ""

    @property
    def rows(self) -> list[list[str]]:
        return self.table.rows[self.header + 1 :]

    def column(self, *roles: Role) -> int | None:
        return next((c for role in roles for c, r in sorted(self.roles.items()) if r == role), None)

    def columns(self, *roles: Role) -> list[int]:
        return [c for c, r in sorted(self.roles.items()) if r in roles]

    def has(self, *roles: Role) -> bool:
        return self.column(*roles) is not None


def column_role(text: str) -> Role | None:
    title = squash(text).strip(" .:*")
    if not title or len(title) > 70:
        return None
    return next((role for role, pattern in _ROLES if pattern.search(title)), None)


def _header_row(table: Table) -> tuple[int, dict[int, Role]]:
    best: tuple[int, dict[int, Role]] = (-1, {})
    for i, row in enumerate(table.rows[:4]):
        filled = [c for c in row if c.strip()]
        if len(set(filled)) < 2 or any(len(c) > 80 for c in filled):
            continue
        roles = {c: role for c, text in enumerate(row) if (role := column_role(text))}
        # A data row may contain words such as "Midterm exam"; header cells carry no values.
        values = sum(bool(find_dates(c) or find_times(c) or re.search(r"\d\s*%|\d{2,}|@|:\s*\S", c)) for c in filled)
        if values or len(roles) < min(2, len(filled)) or len(roles) < 0.5 * len(filled):
            continue
        if len(roles) > len(best[1]):
            best = (i, roles)
    return best


def read_tables(doc: Extracted, parts: list[Part], ref: Reference) -> list[View]:
    first: dict[int, Part] = {}
    for part in parts:
        if part.line.kind == "row":
            first.setdefault(part.line.table, part)
    views = []
    for i, table in enumerate(doc.tables):
        header, roles = _header_row(table)
        part = first.get(i)
        view = View(table, i, header, roles, part.topic if part else "", table.title or (part.heading if part else ""))
        _complete_roles(view, ref)
        if view.topic == "classes" and view.has("topic", "due", "reading", "homework") and view.has("week", "date"):
            view.topic = "schedule"  # "Class schedule" may be the weekly plan rather than meeting times
        views.append(view)
    return views


def _complete_roles(view: View, ref: Reference) -> None:
    """Name columns by their content where the header is missing or says nothing."""
    rows = [r for r in view.rows if any(r)]
    if not rows:
        return
    for c in range(view.table.width):
        cells = [r[c] for r in rows if r[c].strip()]
        if not cells:
            continue
        role = view.roles.get(c)
        dated = _share(cells, lambda t: bool(find_dates(t, ref)))
        if role is None:
            role = _role_by_content(cells, dated, c, view)
        elif role == "time" and dated > 0.6:
            role = "date"  # "Date & time"
        elif role == "weekday" and dated > 0.6:
            role = "date"
        elif role == "date" and _share(cells, _only_weekday) > 0.6:
            role = "weekday"
        elif role in ("week", "number") and dated > 0.6 and _share(cells, lambda t: bool(re.fullmatch(r"\d{1,2}", t.strip()))) < 0.3:
            role = "date"
        elif role == "hours" and _share(cells, lambda t: bool(re.fullmatch(r"[\d\s.,/+-]*", t))) < 0.6:
            role = "homework"  # a "СРС" column with assignments rather than hours
        if role:
            view.roles[c] = role


def _share(cells: list[str], test) -> float:
    return sum(map(bool, map(test, cells))) / len(cells)


def _only_weekday(text: str) -> bool:
    hits = find_weekdays(text)
    return bool(hits) and len(text.strip(" .")) - sum(h.end - h.start for h in hits) <= 3


def _role_by_content(cells: list[str], dated: float, column: int, view: View) -> Role | None:
    if _share(cells, lambda t: bool(re.fullmatch(r"(?:week|wk|неделя|нед)?\.?\s*\d{1,2}\s*(?:нед\w*|week)?\.?", t.strip(), re.IGNORECASE))) > 0.7:
        numbers = [int(m[0]) for t in cells if (m := re.search(r"\d+", t))]
        steady = numbers[0] <= 2 and all(b - a in (0, 1, 2) for a, b in pairwise(numbers))
        if column == 0 and steady:
            explicit = _share(cells, lambda t: bool(find_weeks(t))) > 0.5
            return "week" if explicit or view.topic == "schedule" else "number"
    if _share(cells, _only_weekday) > 0.7:
        return "weekday"
    if dated > 0.6:
        return "date"
    if _share(cells, lambda t: bool(re.fullmatch(r"[~≈до\s]*\d{1,3}(?:[.,]\d+)?\s*%", t.strip()))) > 0.6:
        return "weight"
    if _share(cells, lambda t: bool(find_times(t, dotted=True)) and len(t) < 40) > 0.7:
        return "time"
    if _share(cells, lambda t: bool(find_work(t)) or is_presence(t)) > 0.5 and not view.has("work"):
        return "work"
    return None
