"""Course title, code, teacher, credits and the term of a syllabus."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import pairwise
from pathlib import PurePath

from orbit.nlp.dates import (
    DateHit,
    Reference,
    find_dates,
    find_times,
    find_weekdays,
    find_weeks,
    looks_month_first,
)
from orbit.nlp.lexicon import find_work
from orbit.nlp.text import DASH, clip, fold, is_cyrillic, latin_lookalikes, roman, squash

from .schemas import BreakDraft, CourseDraft, TermDraft
from .sections import Part, classify_heading


def _i(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE)


# --- "label: value" pairs --------------------------------------------------------------------------


@dataclass(slots=True)
class Fact:
    label: str
    value: str
    part: Part


_INNER_LABEL = _i(
    r"\s+(?=(?:e-?mail|office(?:\s+hours)?|phone|room|class\s?room|time|credits?|semester|term|instructor|lecturer|prerequisites?|почта|эл\.\s*почта"
    r"|кабинет|телефон|аудитория|кредиты?|семестр|преподаватель|лектор|консультации|время|код)\s*:)"
)
_PAIR = re.compile(rf"^(?P<label>[^\W\d_][^:|]{{1,60}}?)\s*(?::|\s{DASH})\s+(?P<value>\S.*)$", re.DOTALL)


_FORM_LABEL = _i(
    r"дисциплин|кредит|\bcredits?\b|лекци[ия]\b|\blectures?\b|\blessons?\b|\bclasses\b|практ|practi|семинар|seminar|\bлаб|\blabs?\b|зертхан|дәріс|самостоят|\bсро?с?п?\b|\bсө?өж\b"
    r"|лектор|преподав|instructor|оқытушы|ассистент|assistant|e-?mail|почта|телефон|phone|office|консультац|кабинет|\broom\b|аудитор|мест[оа]\b|врем|\btime\b|формат|format|цикл|платформ|контакт|contact"
    r"|семестр|semester|\bterm\b|\bкод|\bcode\b|\bid\b|\bпән|\bкурс\b|\bcourse\b|язык|language|\bтип|\bформа\b|дата|\bdate\b"
)


def _is_label(text: str) -> bool:
    """A cell that names a field: no contacts, times or numbers outside of brackets."""
    text = squash(text)
    bare = re.sub(r"\([^()]*\)", "", text)
    return 1 < len(text) <= 130 and _FORM_LABEL.search(text) is not None and not re.search(r"@|\d|:\s*\S", bare)


def cell_labels(parts: Sequence[Part]) -> dict[int, dict[int, str]]:
    """Index of a table row → column → label of that cell.

    Forms put the label to the left of a value ("Лектор | Сериков Н. А. | Телефон | …") or in the row above it
    ("Наименование дисциплины | Кредиты", below "Базы данных | 5"). Rows of labels have an empty entry.
    """
    out: dict[int, dict[int, str]] = {}
    above: dict[int, str] = {}
    table = -1
    for part in parts:
        if part.line.kind != "row":
            continue
        if part.line.table != table:
            table, above = part.line.table, {}
        cells = part.line.cells
        filled = [c for c, text in enumerate(cells) if text.strip() and (c == 0 or text != cells[c - 1])]
        labels = {c for c in filled if _is_label(cells[c])}
        if len(filled) >= 3 and len(labels) >= 2 and len(labels) >= 0.6 * len(filled):
            above = {c: squash(text) for c, text in enumerate(cells) if text.strip()}
            out[part.index] = {}
        elif above and len(filled) >= 2 and filled[0] not in labels:
            out[part.index] = {c: above[c] for c in filled if c in above}
        else:
            above = {}
            named: dict[int, str] = {}
            label = ""
            for i, c in enumerate(filled):
                if c in labels and i + 1 < len(filled) and (i == 0 or filled[i - 1] in named):
                    label = squash(cells[c])
                elif label:
                    named[c] = label
            if len(set(named.values())) >= 2:
                out[part.index] = named
    return out


def read_facts(parts: Sequence[Part]) -> list[Fact]:
    out: list[Fact] = []
    forms = cell_labels(parts)
    for part in parts:
        line = part.line
        if line.kind == "row" and part.index in forms:
            named: dict[str, list[str]] = {}
            for c, label in forms[part.index].items():
                pairs = [p for chunk in line.cells[c].split("\n") for p in _pairs(chunk)]
                out += [Fact(k, v, part) for k, v in pairs]
                if not pairs:
                    named.setdefault(label, []).append(squash(line.cells[c]))
            out += [Fact(own, "; ".join(v), part) for k, v in named.items() for own in re.split(r"\s+/\s+", k)]
        elif line.kind == "row":
            cells = list(dict.fromkeys(c for c in line.cells if c.strip()))
            pairs = [p for c in cells for chunk in c.split("\n") for p in _pairs(chunk)]
            if len(cells) >= 2 and not pairs and len(cells[0]) <= 70 and re.search(r"[^\W\d_]{2}", cells[0]):
                out += [Fact(own.strip(" .*:"), squash("; ".join(cells[1:])), part) for own in re.split(r"\s+/\s+", squash(cells[0]))]
            out += [Fact(k, v, part) for k, v in pairs]
        else:
            for chunk in re.split(r"\s+[·|•]\s+", line.text):
                out += [Fact(k, v, part) for k, v in _pairs(chunk)]
    return out


def _pairs(text: str) -> Iterator[tuple[str, str]]:
    for chunk in _INNER_LABEL.split(squash(text)):
        m = _PAIR.match(chunk.strip(" ;,"))
        if m:
            for label in re.split(r"\s+/\s+", m["label"]):  # "Курс / Course: …"
                yield label.strip(" .*"), m["value"].strip()


_LABELS = {
    "title": _i(r"(?:название|наименование)\s+(?:учебной\s+)?(?:дисциплины|курса|предмета|модуля)|^(?:пән\w*(?:\s+ат\w+)?|курс\w*\s+ат[аы]\w*|discipline(?:\s+(?:name|title))?|название|наименование|дисциплина|предмет|учебная\s+дисциплина|course(?:\s+(?:title|name))?|subject|module(?:\s+title)?|title|course\s+(?:number|code)?\s*(?:and|&|/)\s*(?:title|name)|код\s+и\s+(?:название|наименование).*|(?:название|наименование)\s+и\s+код.*)$"),
    "code": _i(r"^(?:пән\w*\s+код\w*|(?:код|шифр)(?:\s+(?:дисциплины|курса|предмета|модуля))?|course\s+(?:code|number|no\.?|id)|(?:module|subject)\s+code|code|catalog(?:ue)?\s+number)$"),
    "instructor": _i(r"^(?:(?:course\s+|lead\s+|main\s+|module\s+)?(?:instructors?(?:.?s?\s+(?:full\s+)?name)?|lecturers?|teachers?|professors?|faculty|coordinator|leader|conven[oe]r)|personal\s+information\s+about\s+the\s+instructor|taught\s+by|куратор\w*|ментор\w*|учител\w+|мұғалім\w*|оқытушы\w*|дәріскер\w*|(?:ведущий\s+|фио\s+|ф\.и\.о\.\s+)?(?:преподавател\w+|лектор\w*)(?:\s*-?\s*(?:курса|дисциплины|\(.*\)|ф\.?и\.?о\.?))?|профессор|автор\w*(?:\s+курса)?|кто\s+ведёт)$"),
    "office_hours": _i(r"(?:^|\W)(?:office\s+hours?|student\s+hours|drop-in\s+hours|consultations?(?:\s+hours?)?|час\w*\s+(?:консультаци\w+|при[её]ма)|(?:график\s+|время\s+)?консультаци\w+|офис\w*\s+час\w*|при[её]мн\w+\s+час\w*|при[её]м(?:\s+студентов)?|часы\s+срсп)(?:$|\W)|^(?:hours|oh)$"),
    "location": _i(r"^(?:(?:course\s+|lecture\s+)?(?:class\s?room|location|venue|room)|аудитори\w+|место\s+(?:проведения(?:\s+занятий)?|занятий)|где)$"),
    "credits": _i(r"(?:credits?|ects|кредит\w*|зач[её]тн\w+\s+единиц\w*|тр[уё]до[её]мкость)"),
    "term": _i(r"^(?:semester|term|quarter|session|семестр|период(?:\s+обучения)?|учебный\s+(?:год|период)|год\s+обучения|академический\s+период|semester\s+dates|course\s+dates|dates|сроки\s+(?:обучения|проведения)|даты)$"),
}  # fmt: skip


_MAIL = frozenset(("from", "от", "от кого", "to", "кому"))


def _fact(facts: Sequence[Fact], name: str) -> Fact | None:
    if name in ("title", "instructor") and any(fold(f.label) in _MAIL for f in facts[:6]):
        wanted = ("subject", "тема") if name == "title" else ("from", "от", "от кого")
        if letter := next((f for f in facts[:6] if fold(f.label) in wanted), None):
            return letter
    return next((f for f in facts if _LABELS[name].search(fold(f.label)) and f.value), None)


# --- title and code --------------------------------------------------------------------------------

def _set(words: str) -> frozenset[str]:
    return frozenset(words.split())


_NOT_CODE = _set(
    "ISBN ISSN ISO GMT UTC ECTS HW LAB ROOM RM WEEK WK PS PP VOL CH COVID ГОСТ ТОО PDF UTF MAX MIN PAGE EDITION ED TEL FAX PHONE CS-IT "
    "SPRING FALL AUTUMN SUMMER WINTER QUIZ EXAM UNIT PART ГОДА ГОД КУРС ЭТАЖ КАБ АУД ТЕЛ СТР ДЗ РК КР ЛР СРС СРСП ИДЗ ЧАС МИН BY TO OF IN ON AT "
    "SECTION CHAPTER TOPIC MODULE WAVE GPA IB AP"
)  # fmt: skip
CODE = re.compile(
    r"(?<![\w.@/-])(?P<letters>[A-ZА-ЯЁ]{2,8}|[A-Z][a-z]{1,4})(?:\s?\([IVX]+\))?(?P<sep>\s?[-–]?\s?)(?P<digits>\d{2,5}[A-Z]?)(?:[-/.](?:\d{1,2}[A-Z]?|[A-Z]))?(?![\w%]|[.,:]\d)"
)
_MIT_CODE = re.compile(r"(?<![\w.])(?P<digits>\d{1,2}\.\d{2,3}[A-Zx]?)(?=\s*[:—–-]?\s+[A-Z][a-z])")

_INSTITUTION = _i(
    r"университет|институт|академия\b|колледж|министерств|факультет|кафедр|\bшкола\b|департамент|\bнао\b|\bао\b|\bфгбоу\b|\bвуз\b|university|\bcollege\b|\binstitute\b|\bschool\s+of\b|department|faculty\s+of|ministry"
)
_GENERIC_TITLE = _i(
    r"^(?:недел[яи]|апта|дата|тема|week|dates?|topic|assessment|details|points|weight|балл\w*|вид\s+контроля|(?:под)?групп[аы]|student|студент)$|^(?:всем\s+)?(?:привет|добр\w+\s+(?:день|утро|вечер)|здравствуйте|коллеги|уважаемые|hi|hello|dear|good\s+(?:morning|afternoon))\b|^(?:\w+\s+)?(?:deadlines?|reminder|дедлайны?|напоминание|сроки)\b"
    r"|^(?:(?:course|class)\s+)?(?:syllabus|outline|information|guide|handbook|overview)$|^(?:рабочая\s+)?(?:учебная\s+)?(?:программа|силлабус|syllabus|план)(?:\s+(?:дисциплины|курса|обучения|модуля))*(?:\s*\(.*\))?$"
    r"|^силлабус|^(?:spring|fall|autumn|winter|summer|весна|осень)\W*(?:20\d\d)?$|образовательн\w+\s+программ|специальност|направлени\w+\s+подготовки|утвержд|протокол|семестр|semester|учебн\w+\s+год|academic\s+year|^\d|@|\bects\b|^(?:for\s+)?(?:students|студент)|bachelor|бакалавр|^кредит"
)
_TITLE_LEAD = _i(
    r"^(?:assignments?|modules|grades|задания)\s*[-–—:|]\s*|^(?:(?:course|class|module)\s+)?(?:syllabus|outline|handbook|guide|description)\s*(?:for|of|:|[-–—])?\s*|^(?:рабочая\s+)?(?:учебная\s+)?(?:программа|силлабус)\b\s*(?:учебной\s+)?(?:дисциплины|курса|модуля|предмета)?\s*:?\s*|^(?:дисциплина|курс|предмет|course(?:\s+title)?|subject)\s*:\s*|^по\s+(?:дисциплине|курсу|предмету)\s+"
)
_TITLE_TAIL = _i(
    rf"\s*(?::|\s{DASH})\s*(?:(?:important\s+|key\s+|upcoming\s+)?(?:dates|deadlines)|reminders?|schedule|updates?|(?:ближайшие\s+|важные\s+)?(?:даты|дедлайны|сроки)|напоминани\w+|график|расписание)\b.*$"
    rf"|\s*(?:[,;·|(]|\s{DASH}\s|\s)\s*\(?(?:(?:course\s+)?syllabus|course\s+outline|силлабус|программа\s+курса|(?:spring|fall|autumn|summer|winter)\s*(?:semester|term)?\s*'?\d{{2,4}}.*|(?:весенний|осенний|весна|осень).*|\d+(?:[.,]\d+)?\s*(?:ects|credits?|кредит\w*|cr\b).*|20\d\d(?:\s*[-–/]\s*\d{{2,4}})?|section\s+\w+|\d\s*курс.*|\d+(?:\s*[-/+]\s*\d+){{2,3}})\)?\s*$"  # hours per week "(3-0-2)" are no part of the name
)
_QUOTED_TITLE = _i(
    r"(?:силлабус\w*|программ\w+|дисциплин\w+|курс\w*|предмет\w*|буткемп\w*|интенсив\w*|syllabus|course|bootcamp)(?:(?!специальност|направлен|образовательн|кафедр|факультет|университет)[^«“\"»”]){0,60}"
    r"[«“\"](?P<title>[^»”\"]{3,140})[»”\"]"
)
_SMALL = _set("a an and as at but by for from in into nor of on or the to with")
_PROPER = _i(r"^(?:казахстан|росси|европ|ази|python|java|sql|ислам|русск(?=ая правда)|америк|кита|япон|немецк(?=ого языка в герм))")


def find_course(parts: Sequence[Part], facts: Sequence[Fact], name: str) -> CourseDraft:
    head = [p for p in parts[:45] if p.topic not in ("policy", "materials", "scale")]
    code = _code(head, facts)
    title = _title(head, facts, code, name)
    if not code and title and (m := _find_code(title)):
        code = _code_text(m)
    return CourseDraft(title=clip(title, 200), code=clip(code, 40))


def _find_code(text: str) -> re.Match[str] | None:
    for m in CODE.finditer(text):
        letters = m["letters"].upper()
        if re.search(r"[А-Я]", letters) and len(m["digits"]) < 3:
            continue  # ХТ-21 is a student group
        if letters in _NOT_CODE or roman(letters) or (m["letters"][0] + m["letters"][1:].lower() == m["letters"] and " " in m["sep"] and len(m["digits"]) < 3):
            continue
        if re.fullmatch(r"(?:19|20)\d\d", m["digits"]) and not m["letters"].isupper():
            continue
        return m
    return _MIT_CODE.search(text)


def _code_text(m: re.Match[str]) -> str:
    groups = m.groupdict()
    if "letters" not in groups:
        return m["digits"]
    letters = m["letters"]
    if letters.isupper() and re.fullmatch(r"[A-ZАВСЕНКМОРТХУ]+", letters) and re.search(r"[A-Z]", letters):
        letters = latin_lookalikes(letters)  # "СSCI" typed with a Cyrillic С
    gap = " " if m["sep"].strip() == "" and (m["sep"] or len(letters) > 2) else m["sep"].strip()
    return f"{letters}{gap}{m['digits']}"


_WITH_CODE = _i(r"\bid\b|\bкод|шифр|\bcode\b|number")
_LEADING_ID = re.compile(r"(\d{4,8})\s*[-–:.]?\s+(?=[^\W\d_])")


def _code(head: Sequence[Part], facts: Sequence[Fact]) -> str:
    fact = _fact(facts[:80], "code")
    if fact:
        m = _find_code(fact.value)
        if m:
            return _code_text(m)
        value = fact.value.split(";")[0].strip()
        if re.search(r"\d", value) and len(value) <= 20:
            return value
    if (fact := _fact(facts[:80], "title")) and _WITH_CODE.search(fact.label) and (m := _LEADING_ID.match(fact.value)):
        return m[1]
    if (fact := _fact(facts[:80], "title")) and (m := _find_code(fact.value)):
        return _code_text(m)
    prerequisites = _i(r"prerequisit|corequisit|пререквизит|постреквизит|кореквизит|equivalent|instead\s+of|^\W*(?:групп\w*|groups?|sections?|поток)\b")
    for part in head:
        if prerequisites.search(part.text):
            continue
        if m := _find_code(part.text):
            return _code_text(m)
    return ""


@dataclass(slots=True)
class _Head:
    text: str
    level: int  # 0 when it is not a heading
    topic: str
    index: int


def _head_lines(head: Sequence[Part]) -> list[_Head]:
    """The first lines of the document; a header set in two columns is read column by column."""
    out: list[_Head] = []
    done: set[int] = set()
    for part in head:
        line = part.line
        if line.kind != "row":
            out.append(_Head(line.text, line.level if line.kind == "heading" else 0, part.topic, part.index))
        elif line.table not in done:
            done.add(line.table)
            rows = [p.line.cells for p in head if p.line.kind == "row" and p.line.table == line.table]
            cells = [r[c] for c in range(max(map(len, rows))) for r in rows if c < len(r)]
            out += [_Head(squash(t), 0, part.topic, part.index) for c in cells for t in c.split("\n") if t.strip()]
    return out


def _title(head: Sequence[Part], facts: Sequence[Fact], code: str, name: str) -> str:
    fact = _fact([f for f in facts if f.part.index < 60], "title")
    if fact:
        value = fact.value
        if fold(fact.label) in ("subject", "тема") and (head_part := value.split(":")[0]) != value and (_mentions(head_part, code) or find_work(value)):
            value = head_part  # subject of a letter: "Econometrics II (ECON 402): milestones and final"
        if (title := clean_title(value, code)) and not _GENERIC_TITLE.search(title):
            return title
    joined = " ".join(p.text for p in head[:20] if p.topic != "description")
    if (m := _QUOTED_TITLE.search(joined)) and (title := clean_title(m["title"], code)):
        return title
    lines = _head_lines(head[:30])
    for i, line in enumerate(lines):
        if not code or not _mentions(line.text, code):
            continue
        if _good_title(title := clean_title(line.text, code)):
            return title
        if len(line.text) < 30 and i + 1 < len(lines) and _good_title(title := clean_title(lines[i + 1].text, code)):
            return title  # the code stands alone above the name
    for line in sorted(lines, key=lambda x: (x.level == 0, x.level, x.index)):
        first = line.level == 1 or line.index == 0
        if line.level and classify_heading(line.text) and not first:
            continue
        if not line.level and line.index and find_work(line.text):
            continue  # "Лаба 1 — до пятницы" in a letter without a title
        if not line.level and (line.topic or line.text.endswith((".", "!", "?")) or len(line.text.split()) > 9):
            continue
        if _good_title(title := clean_title(line.text, code)):
            return title
    for line in lines[:2]:
        # "Физика, 11 «Б» класс, 3 четверть (11 января – 19 марта)": the name is the first thing in the line.
        first = re.split(r"[,(]|\.\s", line.text)[0]
        if first != line.text and ":" not in first and len(first.split()) <= 7 and not find_work(first) and _good_title(title := clean_title(first, code)):
            return title
    stem = re.sub(r"[_\-.]+", " ", PurePath(name).stem)
    title = clean_title(re.sub(r"(?i)\b(?:syllabus|силлабус|программа|final|v\d+|copy|копия|\d{4,})\b", " ", stem), code)
    return title[:1].upper() + title[1:]


def _mentions(text: str, code: str) -> bool:
    m = _find_code(text)
    return m is not None and _code_text(m) == code


def _good_title(title: str) -> bool:
    return (
        3 <= len(title) <= 160
        and len(re.findall(r"[^\W\d_]{2,}", title)) >= 1
        and not _GENERIC_TITLE.search(title)
        and not _INSTITUTION.search(title)
        and not re.search(r"[:;]\s*\S|\.\s+[A-ZА-Я]\w+\s+\w+\s+\w+", title)
        and not find_times(title)
        and not find_dates(title, Reference(today=date(2020, 1, 1)))
    )


def clean_title(text: str, code: str = "") -> str:
    text = squash(re.sub(r"[*_#]+", " ", text))
    if code and (m := _find_code(text)) and _code_text(m) == code:
        text = f"{text[: m.start()]} {text[m.end() :]}"
    elif code and code.isdigit():
        text = text.removeprefix(code)
    for _ in range(3):
        before = text
        text = _TITLE_LEAD.sub("", text.strip(" .,:;·|/()[]–—-\t"))
        text = _TITLE_TAIL.sub("", text).strip(" .,:;·|/[]–—-\t")
        if re.fullmatch(r"[«“\"'].*[»”\"']", text) or (text[:1] in "«“\"" and not re.search(r"[»”\"].*[»”\"]", text)):
            text = text.strip("«»“”\"' ")
        if text.count("(") > text.count(")"):
            text += ")"
        elif text.count(")") > text.count("("):
            text = text.replace(")", "", 1)
        if text == before:
            break
    return calm(squash(re.sub(r"\(\s*\)", "", text)))


def calm(title: str) -> str:
    """МАТЕМАТИЧЕСКИЙ АНАЛИЗ II → Математический анализ II."""
    letters = [c for c in title if c.isalpha()]
    if len(letters) < 6 or not all(c.isupper() for c in letters):
        return title
    words = []
    russian = is_cyrillic(title)
    for i, word in enumerate(title.split(" ")):
        bare = word.strip("«»\"()[].,:;")
        if roman(bare) or (not russian and len(bare) <= 3 and i and bare.casefold() not in _SMALL):
            words.append(word)
        elif russian:
            words.append(word.capitalize() if i == 0 or _PROPER.match(bare) else word.lower())
        else:
            words.append(word.lower() if i and bare.casefold() in _SMALL else word.capitalize())
    return " ".join(words)


# --- people ----------------------------------------------------------------------------------------

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_DEGREE = _i(
    r"(?:\b[кд]\.\s?[а-я]{1,4}\.?(?:-\s?[а-я]{1,3}\.?)?\s?н\.?|\bph\.?\s?d\.?|\bm\.?\s?sc\.?|\bmsc\b|\bassoc(?:iate|\.)?\s+prof(?:essor|\.)?|\bassistant\s+prof(?:essor|\.)?|\bsenior\s+lecturer|\bстарш\w+\s+преподавател\w+"
    r"|\bст\.\s?преп\w*\.?|\bассоц\w*\.?\s+проф\w*\.?|\bпроф(?:ессор\w*|\.)|\bдоц(?:ент\w*|\.)|\bассистент\w*|\bпреподавател\w+|\bдоктор\w*\s+\w+|\bкандидат\w*\s+\w+(?:\s+наук)?|\bлектор\w*|\bмагистр\w*(?:\s+\w+)?)"
)
_NAME_RU = re.compile(r"[А-ЯЁӘҒҚҢӨҰҮҺІ][а-яёәғқңөұүһі]+(?:-[А-ЯЁ][а-яё]+)?\s+(?:[А-ЯЁӘҒҚҢӨҰҮҺІ]\.\s?(?:[А-ЯЁӘҒҚҢӨҰҮҺІ]\.)?|[А-ЯЁӘҒҚҢӨҰҮҺІ][а-яёәғқңөұүһі]+(?:\s+[А-ЯЁӘҒҚҢӨҰҮҺІ][а-яёәғқңөұүһі]+)?)")
_NAME_INITIALS = re.compile(r"[А-ЯЁ]\.\s?(?:[А-ЯЁ]\.\s?)?[А-ЯЁ][а-яё]+")
_NAME_EN = re.compile(r"(?:(?:Dr|Prof|Professor|Mr|Mrs|Ms|Mx)\.?\s+){0,3}[A-Z][\w'’-]+(?:\s+(?:[A-Z]\.|[A-Z][\w'’-]+|de|van|von|der|bin|al-[A-Z]\w+)){1,3}")
_TITLED = re.compile(r"(?:(?:Dr|Prof|Professor)\.?\s+){1,3}(?!(?:Dr|Prof)\b)(?:[A-Z]\.\s?){0,4}[A-Z][\w'’-]+(?:\s+(?:[A-Z]\.|[A-Z][\w'’-]+)){0,2}")


_ASSISTANT = _i(r"[;,]?\s*(?:лаборант|ассистент|тьютор|teaching\s+assistant|\bTAs?\b|assistants?)\s*[:—–-].*$")


def clean_person(text: str) -> str:
    text = _ASSISTANT.sub("", text)
    text = squash(re.sub(r"\([^)]*\)", " ", EMAIL.sub(" ; ", text)))
    if is_cyrillic(text):
        bare = squash(_DEGREE.sub(" ", text)).strip(" ,;")
        names = _NAME_RU.findall(bare) or _NAME_INITIALS.findall(bare)
    else:
        names = [m.group() for m in _TITLED.finditer(text)] or [m.group() for m in _NAME_EN.finditer(text)]
    if names:
        return ", ".join(squash(n).rstrip(", ") for n in names[:3])
    return clip(re.split(r"[;,|]", text)[0], 120)


# "Лектор Дмитрий Волков, …", "Instructor Marat Suleimenov. …": a role and a name without a colon.
_INTRODUCED = re.compile(
    r"(?:[Лл]ектор|[Пп]реподаватель|[Вв]ед[её]т(?:\s+курс)?|[Ii]nstructor|[Ll]ecturer|[Tt]eacher|[Tt]aught\s+by|[Tt]utor)\s+((?:[А-ЯЁ][а-яё]+(?:\s+[А-ЯЁ](?:[а-яё]+|\.)){1,2}|[A-Z][a-z]+(?:\s+[A-Z](?:[a-z'’-]+|\.)){1,2}))"
)


def add_people(course: CourseDraft, parts: Sequence[Part], facts: Sequence[Fact]) -> None:
    fact = _fact(facts, "instructor")
    index = 0
    if fact:
        course.instructor = clip(clean_person(fact.value), 200)
        index = fact.part.index
    else:
        for part in parts[:40]:
            if part.topic in ("materials", "policy") or (_INSTITUTION.search(EMAIL.sub("", part.text)) and len(part.text) < 80):
                continue
            text = part.text
            m = _TITLED.search(text) if not is_cyrillic(text) else None
            if m is None and (named := _INTRODUCED.search(text)):
                course.instructor, index = clip(squash(named[1]), 200), part.index
                break
            if m is None and is_cyrillic(text) and (title := _DEGREE.search(text)):
                m = _NAME_RU.search(text, title.end()) or _NAME_INITIALS.search(text, title.end()) or _NAME_RU.search(text)
            if m:
                course.instructor, index = clip(squash(m.group()).rstrip(", "), 200), part.index
                break
    emails = [(abs(p.index - index) + (100 if re.search(r"assistant|ассистент|\bTA\b|тьютор", p.text) and p.index != index else 0), n, m.group())
              for p in parts for n, m in enumerate(EMAIL.finditer(p.text))]  # fmt: skip
    if emails:
        course.email = clip(min(emails)[2].rstrip("."), 320)
    course.office_hours = clip(_office_hours(parts, facts), 300)
    if fact := next((f for f in facts if _LABELS["location"].search(fold(f.label)) and f.part.topic in ("", "info", "classes")), None):
        cuts = [h.start for h in (*find_weekdays(fact.value), *find_times(fact.value))]
        course.location = clip(fact.value[: min(cuts)] if cuts else fact.value, 200).strip(" ,;(")


def _office_hours(parts: Sequence[Part], facts: Sequence[Fact]) -> str:
    candidates = [f for f in facts if _LABELS["office_hours"].search(fold(f.label)) and len(f.label) < 45]
    for f in candidates:
        if find_times(f.value, dotted=True) or re.search(r"appointment|договор|запис|zoom|online|онлайн", f.value, re.IGNORECASE):
            return f.value.rstrip(". ")
    cue = _LABELS["office_hours"]
    for part in parts:
        if part.line.kind == "row":
            continue
        for sentence in (piece for s in sentences(part.text) for piece in s.split(" | ")):
            m = cue.search(fold(sentence))
            if m and (find_times(sentence, dotted=True) or find_weekdays(sentence[m.end() :]) or re.match(r"\s*(?:[MTWRF]h?/?)+\s+\d", sentence[m.end() :])):
                return squash(sentence[m.end() :]).strip(" :.—–-,")
    # A heading "Office hours" with the times on the next line.
    for i, part in enumerate(parts[:-1]):
        if part.line.kind != "row" and cue.search(fold(part.text)) and len(part.text) < 40 and find_times(parts[i + 1].text, dotted=True):
            return parts[i + 1].text.rstrip(". ")
    return ""


_CREDITS = (
    _i(r"(\d{1,2}(?:[.,]\d)?)\s*(?:ects|кредит\w*\s+ects)"),
    _i(r"ects(?:\s+credits?)?\s*[:=—–-]?\s*(\d{1,2}(?:[.,]\d)?)"),
    _i(r"(?:credits?|credit\s+hours?|units|кредит\w*|кол\w*[\s-]*(?:во)?\s+кредит\w*|зач[её]тн\w+\s+единиц\w*)\s*(?:\([^)]*\))?\s*[:=|—–-]\s*(\d{1,2}(?:[.,]\d)?)"),
    _i(r"(?<![\w.,-])(\d{1,2}(?:[.,]\d)?)[\s-]*(?:credits?|credit\s+hours?|кредит\w*|зач[её]тн\w+\s+единиц\w*|з\.\s?е\.)"),
)  # fmt: skip


_ONLY_NUMBER = _i(r"(\d{1,2}(?:[.,]\d)?)(?:\s*(?:ects|credits?|кредит\w*|з\.\s?е\.))?(?:\s*\(.*\))?")


def find_credits(parts: Sequence[Part], facts: Sequence[Fact] = ()) -> float | None:
    if (ects := _credits_in(parts, _CREDITS[:2])) is not None:
        return ects
    named = [(f.label, m) for f in facts[:80] if _LABELS["credits"].search(fold(f.label)) and (m := _ONLY_NUMBER.fullmatch(f.value))]
    for _, m in sorted(named, key=lambda x: re.search(r"ects|общ|total|барлы|жалпы", x[0], re.IGNORECASE) is None):
        if 0 < (value := float(m[1].replace(",", "."))) <= 30:
            return value
    return _credits_in(parts, _CREDITS[2:])


def _credits_in(parts: Sequence[Part], patterns: Sequence[re.Pattern[str]]) -> float | None:
    for pattern in patterns:
        for part in parts[:60]:
            if part.topic in ("policy", "materials", "grading") and part.index > 25:
                continue
            m = pattern.search(part.text)
            if m and 0 < (value := float(m[1].replace(",", "."))) <= 30:
                return value
    return None


def find_description(parts: Sequence[Part]) -> str:
    texts = [
        ("• " if p.line.kind == "bullet" else "") + p.text
        for p in parts
        if p.topic == "description" and p.line.kind in ("text", "bullet")
    ]
    if not texts:
        fact = next((f for f in read_facts(parts) if _i(r"^(?:course\s+)?description$|^описание|^аннотация").search(f.label)), None)
        texts = [fact.value] if fact else []
    return clip("\n\n".join(texts), 4000)


# --- sentences -------------------------------------------------------------------------------------

_SENTENCE = re.compile(r"(?<=[.!?…])\s+(?=[«\"“(]?[A-ZА-ЯЁӘҒҚҢӨҰҮҺІ\d])")
# "Лаб 1. Процессы": the full stop belongs to the number.
_NUMBERED_START = re.compile(r"^\W*(?:[^\W\d_]+\.?\s*(?:№|#)?\s*|[^\W\d_]+\s+[^\W\d_]+\s*(?:№|#)?\s*)?\d{1,3}\.$")
_ABBREVIATION = _i(
    r"(?:\b(?:dr|prof|mr|mrs|ms|st|vs|etc|e\.g|i\.e|approx|no|vol|ed|eds|pp?|ch|sec|fig|jan|feb|mar|apr|jun|jul|aug|sept?|oct|nov|dec|mon|tues?|wed|thurs?|fri|sat|sun|rm|a\.m|p\.m|max|min"
    r"|г|гг|ул|д|кв|каб|ауд|корп|стр|с|т|ч|гл|п|пп|им|см|рис|табл|др|пр|н|э|акад|проф|доц|мин|нед|янв|февр?|апр|авг|сент?|окт|нояб?|дек|макс|руб|тыс|млн|млрд|лаб|спб|изд|[а-яa-z]))\.$"
)


def sentences(text: str) -> list[str]:
    """Split prose into sentences without breaking at abbreviations and initials."""
    out: list[str] = []
    for piece in _SENTENCE.split(text):
        if out and (_ABBREVIATION.search(out[-1][-60:]) or _NUMBERED_START.match(out[-1])):
            out[-1] = f"{out[-1]} {piece}"
        else:
            out.append(piece)
    return out


# --- term ------------------------------------------------------------------------------------------

_SEASONS = {
    "spring": ("spring", "весен", "весн", "көктем"), "fall": ("fall", "autumn", "осен", "күз"),
    "summer": ("summer", "летн", "лето", "жаз"), "winter": ("winter", "зимн", "зима", "қыс"),
}  # fmt: skip
_SEASON_EN = _i(r"\b(?P<season>spring|fall|autumn|summer|winter)\s*(?:semester|term|quarter|session|trimester)?\s*,?\s*(?:of\s+)?(?P<y>20\d\d)(?:\s*[-–—/]\s*(?P<y2>20\d\d|\d\d)(?!\d))?")
_YEAR_SEASON = _i(r"\b(?P<y>20\d\d)(?:\s*[-–—/]\s*(?P<y2>20\d\d|\d\d)(?!\d))?\s*(?:academic\s+year)?\s*,?\s*(?P<season>spring|fall|autumn|summer|winter)\b")
_SEASON_RU = _i(r"\b(?P<season>весенн\w+|осенн\w+|летн\w+|зимн\w+|весна|осень|лето|зима|көктемгі|күзгі|жазғы|қысқы)\s*(?:семестр\w*|триместр\w*|четверт\w*|сесси\w*|период\w*)?\s*,?\s*(?:на\s+)?(?:уч\w*\.?\s*год\w*\s*)?(?P<y>20\d\d)(?:\s*[-–—/]\s*(?P<y2>20\d\d|\d\d)(?!\d))?")
_YEAR_SEASON_RU = _i(r"\b(?P<y>20\d\d)\s*[-–—/]\s*(?P<y2>20\d\d|\d\d)(?!\d)[^.;\n]{0,40}?\b(?P<season>весенн\w+|осенн\w+|летн\w+|көктемгі|күзгі|жазғы)")
_YEAR_SEASON_KK = _i(r"\b(?P<y>20\d\d)(?P<y2>)\s+жыл\w*\s+(?P<season>көктемгі|күзгі|жазғы|қысқы)")
_NUMBERED_TERM = _i(r"\b(?P<n>[1-9]|1[0-2]|[IV]{1,4})(?:-?(?:й|ый|ой|th|st|nd|rd))?\s*(?:семестр|semester)\w*")
_ACADEMIC_YEAR = re.compile(r"(?<!\d)(20\d\d)\s*[-–—/]\s*(20\d\d|\d\d)(?!\d)")
_SPAN = {"spring": ((1, 10), (5, 31)), "fall": ((8, 20), (12, 31)), "summer": ((5, 25), (8, 31)), "winter": ((1, 2), (3, 31))}

_TERM_CUE = _i(
    r"semester|trimester|четверть|\bterm\b|\bmodule\b|модуль|триместр|teaching\s+period|course\s+(?:dates|runs|duration)|classes\s+(?:run|meet)|период\w*\s+обучения|семестр|учебн\w+\s+период|срок\w*\s+обучения|курс\s+(?:длится|идёт|идет|проходит)|занятия\s+(?:проходят|проводятся|идут|начинаются)|продолжительность\s+курса|весна|осень|\bspring\b|\bfall\b|\bautumn\b|(?:^|\W)(?:period|dates)\s*[:|]|период\s*[:|]"
)
_PERIOD = _i(r"\W*(?:(?:course\s+)?dates|period|duration|when|даты|период|сроки|продолжительность)\s*:")
_SHORT_TERM = _i(r"\W*(?:[^\W\d_]+\s+)?(?:модуль|триместр|module|trimester|quarter)\b")
_BEGIN = _i(
    r"(?:teaching|classes|lectures|the\s+(?:course|module))\s+runs?\s+from|(?:classes|semester|term|course|instruction|teaching|lectures|week\s*1)\s+(?:will\s+)?(?:begins?|starts?|commences?)|first\s+(?:day\s+(?:of\s+(?:classes|class|instruction|the\s+semester))?|class|lecture|meeting)|start\s+(?:date|of\s+(?:classes|teaching|instruction|the\s+(?:semester|term|course)))|^\W*starts?\W|старт\b|(?:сабақ\w*|семестр|оқу)\s+(?:[^.;]{0,30}\s)?бастал\w+|(?:занятия|лекции|курс|семестр|обучение|неделя\s*1)\s+(?:начина\w+|старту\w+)|начало\s+(?:занятий|семестра|курса|обучения)|перв(?:ое|ая)\s+(?:занятие|лекция|неделя)"
)
_FINISH = _i(
    r"(?:classes|semester|term|course|instruction|teaching|lectures)\s+(?:will\s+)?ends?|last\s+(?:day\s+(?:of\s+(?:classes|class|instruction|teaching|the\s+semester))|class|lecture)|end\s+(?:of\s+(?:classes|(?:the\s+)?semester|teaching|term)|date)|(?:заканчива\w+|заверша\w+|завершен\w+)|(?:конец|окончание)\s+(?:занятий|семестра|курса|обучения)|последн(?:ее|яя)(?:\s+(?:занятие|лекция))?|\bends?\b"
)
_DROP = _i(r"add/?\s*drop|\bdrop\b|withdraw|registration|регистраци|отказ")


_WINTER = _i(r"(?:winter|зимн\w+)\s*(?:semester|term|семестр)?\s*(20\d\d)\s*[-–—/]\s*(20\d\d|\d\d)(?!\d)")


def season_of(text: str) -> tuple[str, int] | None:
    """(`spring`, 2027) from a term name in either language."""
    for pattern in (_SEASON_EN, _YEAR_SEASON, _YEAR_SEASON_RU, _SEASON_RU, _YEAR_SEASON_KK):
        for m in pattern.finditer(text):
            word = fold(m["season"])
            season = next(k for k, stems in _SEASONS.items() if word.startswith(stems))
            first = int(m["y"])
            if m["y2"]:
                # An academic year starts in autumn: its spring belongs to the second year. A "winter semester
                # 2026/27" is the autumn one under another name.
                return ("fall", first) if season in ("fall", "winter") else (season, first + 1)
            return season, first
    year = _ACADEMIC_YEAR.search(text)
    number = _NUMBERED_TERM.search(text)
    if year and number:
        n = int(number["n"]) if number["n"].isdigit() else (roman(number["n"]) or 1)
        return ("fall", int(year[1])) if n % 2 else ("spring", int(year[1]) + 1)
    return None


def season_range(season: str, year: int) -> tuple[date, date]:
    first, last = _SPAN[season]
    return date(year, *first), date(year, *last)


def usual_term(season: str, year: int, weeks: int = 15) -> tuple[date, date] | None:
    """Where the numbered weeks of a semester most likely lie; only a starting point for the review.

    Spring teaching begins with the third Monday of January, autumn teaching in the week of 1 September.
    """
    if season == "spring":
        first = date(year, 1, 15)
    elif season == "fall":
        first = date(year, 8, 29)
    else:
        return None
    first += timedelta(days=-first.weekday() % 7)
    return first, first + timedelta(weeks=max(weeks, 15) - 1, days=4)


def season_name(season: str, year: int, russian: bool) -> str:
    if russian:
        return {"spring": "Весенний семестр", "fall": "Осенний семестр", "summer": "Летний семестр", "winter": "Зимний семестр"}[season] + f" {year}"
    return f"{season.capitalize()} {year}"


@dataclass(slots=True)
class TermFacts:
    draft: TermDraft
    ref: Reference
    known: bool  # the document itself says when the term starts


def find_term(parts: Sequence[Part], text: str, today: date) -> TermFacts:
    head = "\n".join(p.text for p in parts[:60])
    season = season_of(head) or season_of(text[:20_000])
    rough = Reference(*season_range(*season), today=today) if season else _year_reference(text, today)
    rough = Reference(rough.start, rough.end, today, looks_month_first(text, rough))
    start = end = None
    for part in parts:
        if part.topic in ("policy", "materials") or (start and end):
            continue
        for sentence in sentences(part.text.replace(" | ", " : ")):
            if _DROP.search(sentence):
                continue
            a, b = _term_dates(sentence, rough)
            start, end = start or a, end or b
    if start and end and not 20 <= (end - start).days <= 330:
        end = None
    draft = TermDraft(start=start, end=end)
    if season and (winter := _WINTER.search(head)):
        draft.name = f"{'Зимний семестр' if is_cyrillic(head) else 'Winter'} {winter[1]}/{winter[2][-2:]}"
    elif season:
        draft.name = season_name(*season, is_cyrillic(head))
    elif start:
        inferred = "spring" if start.month < 5 else ("summer" if start.month < 8 else "fall")
        draft.name = season_name(inferred, start.year, is_cyrillic(head))
    ref = Reference(start or rough.start, end or rough.end, today, rough.month_first)
    if start and not end:
        ref = Reference(start, rough.end if rough.end and rough.end > start else start + timedelta(days=125), today, rough.month_first)
    return TermFacts(draft, ref, start is not None)


def _year_reference(text: str, today: date) -> Reference:
    """Without a named semester the year comes from complete dates, an academic year or weekday names."""
    probe = Reference(today=today)
    years: Counter[int] = Counter()
    votes: Counter[int] = Counter()
    for line in text[:60_000].split("\n"):
        for hit in find_dates(line, probe):
            if hit.year_given and abs(hit.date.year - today.year) <= 3 and not re.search(r"доступ|обращени|accessed|протокол|утвержд", line, re.IGNORECASE):
                years[hit.date.year] += 1
            elif not hit.year_given and not hit.weak:
                votes[hit.date.year] += 1
    if years:
        year = years.most_common(1)[0][0]
        months = [h.date for line in text[:60_000].split("\n") for h in find_dates(line, probe) if h.year_given and h.date.year == year]
        middle = sorted(months)[len(months) // 2]
        return Reference(middle - timedelta(days=75), middle + timedelta(days=75), today)
    if m := _ACADEMIC_YEAR.search(text[:20_000]):
        first = int(m[1])
        return Reference(date(first, 8, 20), date(first + 1, 6, 30), today)
    return probe


_WEEK_COUNTS = {"eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15}
_FOR_WEEKS = _i(rf"\b(?:for|в\s+течение)\s+(\d{{1,2}}|{'|'.join(_WEEK_COUNTS)})\s+(?:weeks|недель)")


def _term_dates(sentence: str, ref: Reference) -> tuple[date | None, date | None]:
    hits = [h for h in find_dates(sentence, ref) if not h.weak]
    if not hits:
        return None, None
    for hit in hits:
        length = (hit.last - hit.date).days
        if 55 <= length <= 330 and (_TERM_CUE.search(sentence) or len(sentence) < 60):
            return hit.date, hit.until
        if 20 <= length < 55 and (_PERIOD.match(sentence) or _SHORT_TERM.match(sentence)):
            return hit.date, hit.until  # a short course that states its dates
    begin, finish = _BEGIN.search(sentence), _FINISH.search(sentence)
    start = end = None
    if begin:
        after = [h for h in hits if h.start >= begin.start()]
        start = after[0].date if after else hits[0].date
    if finish:
        after = [h for h in hits if h.start >= finish.start() and h.date != start]
        end = after[0].last if after else (hits[-1].last if len(hits) > 1 or not begin else None)
    if start and not end and (m := _FOR_WEEKS.search(sentence)):
        weeks = int(m[1]) if m[1].isdigit() else _WEEK_COUNTS[m[1].casefold()]
        end = start - timedelta(days=start.weekday()) + timedelta(weeks=weeks - 1, days=4) if 3 <= weeks <= 20 else None
    if start and end and end <= start:
        end = None
    return start, end


# --- breaks ----------------------------------------------------------------------------------------

BREAK = _i(
    r"каникул\w*|праздничн\w+|праздник\w*|(?<!\d\s)(?<!\d-)наурыз|нерабоч\w+|выходн\w+\s+д\w+|занят\w+\s+(?:нет|не\s+(?:буд\w+|провод\w+))|нет\s+заняти\w+|мереке\w*|мейрам\w*"
    r"|(?:spring|winter|fall|autumn|mid-?term|reading|easter|thanksgiving|semester)\s+(?:break|recess|holidays?)|\bbreak\b|\brecess\b|\bvacations?\b|демалыс\w*|\bholidays?\b|\bno\s+(?:class(?:es)?|lectures?|session|meeting)\b|reading\s+week|study\s+week|nauryz|day\s+off"
)
_BREAK_NAMES = (
    (_i(r"весенн\w+\s+каникул"), "Весенние каникулы"), (_i(r"наурыз"), "Наурыз"), (_i(r"зимн\w+\s+каникул"), "Зимние каникулы"),
    (_i(r"осенн\w+\s+каникул"), "Осенние каникулы"), (_i(r"каникул"), "Каникулы"), (_i(r"spring\s+(?:break|recess)"), "Spring break"),
    (_i(r"(?:fall|autumn)\s+(?:break|recess)"), "Fall break"), (_i(r"winter\s+(?:break|recess)"), "Winter break"),
    (_i(r"christmas"), "Christmas break"), (_i(r"easter"), "Easter break"), (_i(r"новогодн\w+\s+каникул"), "Новогодние каникулы"), (_i(r"thanksgiving"), "Thanksgiving"), (_i(r"(?:reading|study)\s+week"), "Reading week"), (_i(r"nauryz"), "Nauryz"),
    (_i(r"labou?r\s+day"), "Labor Day"), (_i(r"women.?s\s+day"), "Women's Day"), (_i(r"independence\s+day"), "Independence Day"),
)  # fmt: skip


_HOLIDAY = _i(r"holiday|праздн")


def _break_name(text: str, hit: DateHit) -> str:
    single = hit.until is None
    for pattern, name in _BREAK_NAMES:
        if pattern.search(text) and not (single and ("каникул" in name.casefold() or "break" in name) and _HOLIDAY.search(text)):
            return name
    if is_cyrillic(text):
        return "Праздничный день" if single else "Занятий нет"
    return "Public holiday" if single else "No classes"


_WHOLE_WEEK = _i(r"каникул|break|recess|vacation|демалыс|reading\s+week")
_LISTED = _i(r"\s*(?:,|и|and|&)?\s*(?:с\s+|в\s+праздничный\s+день\s+|on\s+|from\s+)?")


def find_breaks(parts: Sequence[Part], ref: Reference) -> list[BreakDraft]:
    found: dict[tuple[date, date], BreakDraft] = {}
    for part in parts:
        if part.topic in ("materials", "grading"):
            continue
        for sentence in sentences(part.text):
            for piece in re.split(r"[;|]|\.\s", sentence):
                cue = BREAK.search(piece)
                if not cue or (find_weeks(piece) and not _WHOLE_WEEK.search(piece)):
                    continue
                source = piece if find_dates(piece, ref) else (sentence if part.line.kind == "row" else piece)
                for hit in _near(find_dates(source, ref), source, cue.group()):
                    last = hit.last
                    if (last - hit.date).days > 20 or not _inside(hit, ref):
                        continue
                    found.setdefault((hit.date, last), BreakDraft(name=_break_name(source, hit), start=hit.date, end=last))
    breaks = sorted(found.values(), key=lambda b: (b.start, -(b.end - b.start).days))
    return [b for i, b in enumerate(breaks) if not any(o.start <= b.start and b.end <= o.end for j, o in enumerate(breaks) if j < i)]


def _near(hits: Sequence[DateHit], text: str, cue: str) -> list[DateHit]:
    """Dates that belong to the break and not to work mentioned in the same sentence."""
    strong = [h for h in hits if not h.weak or h.start == 0]
    position = text.find(cue)
    if position < 0 or len(strong) < 2 or not find_work(text):
        return strong
    listed = all(_LISTED.fullmatch(text, a.end, b.start) for a, b in pairwise(strong))
    return strong if listed else sorted(strong, key=lambda h: min(abs(h.start - position), abs(h.end - position - len(cue))))[:1]


def _inside(hit: DateHit, ref: Reference) -> bool:
    lo, hi = ref.start or (ref.today or hit.date) - timedelta(days=200), ref.end or (ref.today or hit.date) + timedelta(days=300)
    return lo - timedelta(days=14) <= hit.date <= hi + timedelta(days=21)
