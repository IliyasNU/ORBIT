"""How the final grade is made up: components, weights and dropped results."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from orbit.nlp.lexicon import find_work, is_presence
from orbit.nlp.text import DASH, clip, squash

from .facts import sentences
from .schemas import ComponentDraft
from .sections import Part, View
from .wording import base_form


def _i(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE)


@dataclass(slots=True)
class Weight:
    name: str
    value: float
    percent: bool  # written with a percent sign or in a percent column
    note: str = ""
    drop: int = 0
    each: bool = False  # "each paper counts 25%" without saying how many there are


@dataclass(slots=True)
class Group:
    """Weights that are listed together: a table column, a list or one sentence."""

    entries: list[Weight]
    topic: str = ""
    points: bool = False
    total: float | None = None  # a "Total" row
    order: int = 0
    scaled: bool = False  # points that were converted to percent, such as three parts of 100 points each

    @property
    def sum(self) -> float:
        return sum(e.value for e in self.entries)


_PERCENT = _i(r"(?<![\d.,–—-])(?P<n>\d{1,3}(?:[.,]\d{1,2})?)\s*(?:%|проц\w*|per\s?cent\b)")
_TOTAL = _i(r"^\W*(?:барлығы|жиыны|жалпы\s+(?:балл|баға))\b|^\W*(?:grand\s+|sub)?total\b|^\W*(?:итог(?:о|овая\s+оценка|овый\s+балл)|всего|сумма)\b(?!\w*\s+(?:экзамен|контрол))|^\W*(?:(?:your|the|course|final|overall)\s+)*(?:grade|mark|overall)\W*$|^\W*(?:ваша\s+|итоговая\s+)?оценка\W*$")
_BONUS = _i(r"\bbonus|extra\s+credit|бонус\w*|дополнительн\w+\s+балл")
_LIMIT_BEFORE = _i(
    r"(?:at\s+least|no\s+(?:less|more|fewer)\s+than|minimum(?:\s+of)?|maximum(?:\s+of)?|more\s+than|less\s+than|below|above|over|under|up\s+to|than|exceeds?|reach(?:es)?|earn\w*|lose[sn]?|by|"
    r"не\s+(?:менее|меньше|более|больше|ниже|выше)(?:\s+чем)?|менее|более|больше|меньше|свыше|выше|ниже|от|минимум|максимум|набра\w+|на|до|порог\w*|≥|≤|>|<|—\s*не\s+менее)\s*(?:на\s+)?$"
)
_LIMIT_AFTER = _i(
    r"\s*(?:per\s+(?:calendar\s+)?(?:day|hour|week)|(?:a|each|every)\s+day|/\s*day|за\s+кажд\w+|в\s+день|в\s+сутки|or\s+(?:more|higher|above|better|below|less)|и\s+(?:выше|более|ниже|менее)|penalt\w*|late\b|off\b|deduct\w*|reduction|"
    r"(?:of|от)\s+(?:the\s+|all\s+)?(?:class\w*|lectures?|sessions?|занят\w+|лекци\w+|максимальн\w+)|занят\w+|пропуск\w*|of\s+(?:the|your|its)\s+(?:score|value|mark|points)|absence\w*|similarity|оригинальност\w*|текста)"
)
_POLICY = _i(
    r"\blate\b|penalt|\blos(?:e|es|t)\b|deduct|опозда|опоздани|просроч|просрочк|снижа\w+|штраф|вычита|пропусти|пропущ|absen[ct]|attendance\s+(?:below|under|less|falls)|to\s+pass\b|чтобы\s+(?:сдать|получить)|plagiar|плагиат|threshold|допуска\w+|минимальн\w+\s+балл"
)
_RANGE = re.compile(rf"\d\s*{DASH}\s*\d{{1,3}}\s*%")
_LETTER_GRADE = re.compile(r"(?:^|[\s(|,;])(?:[A-F][+-]?|[АВСД][+-]?)\s*(?:[=:(–—-]|\d)")
_MULTIPLIED = _i(r"(\d{1,2})\s*(?:[×xх*·]|@|по|at)\s*(\d{1,2}(?:[.,]\d+)?)\s*%?")
_EACH = _i(r"\beach\b|\bapiece\b|кажд\w+|за\s+(?:каждую|каждый|каждое|одну|один)")
_LEAD_IN = _i(
    r"^[^=%]{0,60}=\s*|^.*?(?:consists?\s+of|based\s+(?:up)?on|composed\s+of|comprised\s+of|made\s+up\s+of|as\s+follows|calculated\s+(?:as|from|using)|determined\s+by|складывается\s+из|состоит\s+из|формируется\s+из|включает(?:\s+в\s+себя)?|рассчитывается\s+(?:как|из|по\s+формуле)|определяется\s+(?:как|по)|:)\s*"
)
_LISTED = _i(r"^\W*(?P<name>[^\W\d_][^:;,]{1,60}?)\s*(?:[-–—:]\s*)?\s(?P<n>\d{1,3})(?:\s*(?:балл\w*|б\.|points?|pts\.?|%))?\W*$")
_JOINERS = " ,;:.()[]—–-+=•*\"'…|/"
_SCORED = _i(r"(?<![\d.,–—-])(?P<n>\d{1,4}(?:[.,]\d{1,2})?)\s*(?:балл\w*|points?\b|pts\b|marks?\b)")
_COEFFICIENT = _i(rf"^\W*(?P<n>0[.,]\d{{1,2}})\s*(?:{DASH}|[*×·xх:])\s*(?P<name>[^\W\d_].{{1,90}})$")
_POINT_LINE = _i(
    r"^(?P<name>[^\W\d_][^\d=:%]{2,60}?)\s*(?:[-–—:=]\s*)?(?:\d{1,2}\s*[x×*х]\s*\d{1,3}\s*=\s*)?(?P<n>\d{1,4})\s*(?:points?|pts|балл\w*)(?P<each>\s+each)?\W*$"
)
_LEADERS = re.compile(r"\s*(?:\.\s?){3,}\s*|\s*…+\s*|\s*_{3,}\s*")
_BARE = _i(
    rf"^(?P<name>[^\W\d_].{{1,90}}?)\s*(?:\x01|[:=]|\s{DASH}|\()\s*(?P<n>\d{{1,4}}(?:[.,]\d+)?)\s*(?P<unit>балл\w*|б\.|points?|pts\.?|marks?|%)?\s*\)?\s*(?P<tail>[(;,.].*)?$"
)


_WORTH = _i(r"(?:\bworth|\bweight(?:ing|ed)?|\bcounts?\s+for|\bвес|\bдоля)\W{0,3}(\d{1,3}(?:[.,]\d)?)\s*%")


def number(text: str) -> float | None:
    """Weight written in a cell: `20%`, `20`, `0,2`, `5 × 4% = 20%`."""
    text = squash(text).strip(" ~≈")
    if "=" in text:
        text = text.rsplit("=", 1)[1].strip()
    if m := _MULTIPLIED.fullmatch(text):
        return int(m[1]) * float(m[2].replace(",", "."))
    m = re.fullmatch(r"(?:до|up to|max\.?|макс\.?)?\s*(\d{1,4}(?:[.,]\d+)?)\s*(?:%|балл\w*|points?|pts\.?|marks?|б\.)?(?:\s*\(.*\))?", text, re.IGNORECASE)
    return float(m[1].replace(",", ".")) if m else None


# --- sources ---------------------------------------------------------------------------------------


def _table_groups(views: Sequence[View]) -> list[Group]:
    out: list[Group] = []
    for view in views:
        if view.topic in ("scale", "materials", "policy", "schedule", "classes") and not view.has("weight"):
            continue
        rows = view.rows
        columns = view.columns("weight", "points")
        if view.marks:
            columns = columns[-1:]  # next to the points of one week stands the total of the row
        if not columns:
            columns = [c for c in range(1, view.table.width) if sum(bool(_WORTH.search(r[c])) for r in rows) >= 0.6 * len(rows)]
        if view.topic == "grading":
            columns += [c for c in range(1, view.table.width) if c not in columns and c not in view.roles]
        for c in dict.fromkeys(columns):
            header = view.table.rows[view.header][c] if view.header >= 0 else ""
            group = _column_group(view, rows, c, percent="%" in header or view.roles.get(c) == "weight")
            if group:
                out.append(group)
    return out


def _column_group(view: View, rows: list[list[str]], c: int, *, percent: bool) -> Group | None:
    entries: list[Weight] = []
    total = None
    filled = 0
    for row in rows:
        text = row[c].strip()
        if not text and percent and (tail := re.search(r"\d{1,3}(?:[.,]\d+)?\s*%$", " ".join(row).strip())):
            text = tail.group()  # columns typed by hand do not always line up
        if not text:
            continue
        filled += 1
        value = number(text)
        if value is None and (worth := _WORTH.search(text)):
            value, percent = float(worth[1].replace(",", ".")), True  # "Worth 20%. Due 6 pm Friday"
        if value is None:
            continue
        name, note = _row_name(view, row, c)
        if not name:
            continue
        if _TOTAL.search(name) or any(_TOTAL.search(x) for x in row[:c]):
            total = value
            continue
        entries.append(Weight(name, value, percent or "%" in text, note))
    if len(entries) < 2 or len(entries) < 0.6 * filled - 1:
        return None
    return Group(entries, view.topic, points=not any(e.percent for e in entries), total=total, order=view.index)


def _row_name(view: View, row: list[str], c: int) -> tuple[str, str]:
    """The cell that names the component, and the remaining text of the row."""
    skip = set(view.columns("number", "week", "date", "due", "released", "time", "hours", "duration", "location"))
    texts = [(i, squash(t)) for i, t in enumerate(row) if t.strip() and i not in skip and i != c and re.search(r"[^\W\d_]{2}", t)]
    left = [(i, t) for i, t in texts if i < c] or texts
    if not left:
        return "", ""
    named = [(i, t) for i, t in left if find_work(t) or is_presence(t)]
    i, name = named[-1] if named and len(named[-1][1]) <= 90 else left[0]
    topic = view.column("topic")
    if topic == i and (work := view.column("work")) is not None and row[work].strip() and work < c:
        name, i = squash(row[work]), work
    return name, " ".join(t for j, t in texts if j != i)


def _list_groups(parts: Sequence[Part]) -> list[Group]:
    """Weights written one per line, collected per section."""
    out: dict[int, Group] = {}
    for part in parts:
        if part.line.kind == "row" or part.topic in ("scale", "policy", "materials", "outcomes"):
            continue
        text = _LEADERS.sub(" \x01 ", part.text)
        found = weights_in(text)
        if not found and part.topic in ("grading", "") and (m := _POINT_LINE.match(squash(text))):
            name = _tidy_name(m["name"])
            found = [Weight(name, _each(float(m["n"]), m["name"], m["each"] or ""), False)]
        if not found and part.topic == "grading":
            found = _scored(text)
        if not found and part.topic in ("grading", ""):
            found = _bare_list(text)
        if not found and part.topic == "grading" and (m := _COEFFICIENT.match(squash(text))):
            found = [Weight(m["name"].strip(" ;,."), float(m["n"].replace(",", ".")), True)]
        if not found and part.topic == "grading":
            m = _BARE.match(squash(text))
            if m and not _POLICY.search(text) and (value := float(m["n"].replace(",", "."))) <= 1000:
                found = [Weight(m["name"], value, m["unit"] == "%", m["tail"] or "")]
        if not found:
            continue
        group = out.setdefault(part.section, Group([], part.topic, order=100 + part.section))
        for entry in found:
            if _TOTAL.search(entry.name):
                group.total = entry.value
            else:
                group.entries.append(entry)
    for group in out.values():
        group.points = not any(e.percent for e in group.entries)
    return [g for g in out.values() if g.entries]


def _bare_list(text: str) -> list[Weight]:
    """"Оценка: посещаемость 10, СРС 20, РК 30, экзамен 40": numbers without a unit that add up to 100."""
    text = re.sub(r"\([^()]*\)", "", _LEAD_IN.sub("", squash(text)))
    found = [m for piece in re.split(r"[,;]", text) if (m := _LISTED.match(piece))]
    entries = [Weight(_tidy_name(m["name"]), float(m["n"]), False) for m in found]
    known = sum(bool(find_work(e.name) or is_presence(e.name)) for e in entries)
    return entries if len(entries) >= 3 and sum(e.value for e in entries) == 100 and 2 * known >= len(entries) else []


def _scored(text: str) -> list[Weight]:
    """"Лабораторные дают 40 баллов, экзамен — 60 баллов": a scheme in points inside a sentence."""
    out: list[Weight] = []
    for sentence in sentences(squash(text)):
        marks = list(_SCORED.finditer(sentence))
        if len(marks) < 2:
            continue
        position = 0
        for m in marks:
            name = _tidy_name(_LEAD_IN.sub("", sentence[position : m.start()]))
            position = m.end()
            if name and not _LIMIT_BEFORE.search(sentence[: m.start()]) and (find_work(name) or is_presence(name)):
                out.append(Weight(name, float(m["n"].replace(",", ".")), False))
    return out


def weights_in(text: str) -> list[Weight]:
    """Named percentages of a line; penalties, limits and grade scales are not weights."""
    text = squash(text)
    out: list[Weight] = []
    for sentence in sentences(text):
        out += _sentence_weights(sentence)
    return out


def _sentence_weights(text: str) -> list[Weight]:
    if _LETTER_GRADE.search(text) and _RANGE.search(text):
        return []
    marks = [m for m in _PERCENT.finditer(text) if not _LIMIT_BEFORE.search(text[: m.start()]) and not _LIMIT_AFTER.match(text, m.end())]
    if "+" in text and _CALCULATED.search(text):
        return []  # a formula is read term by term
    if not marks or (_POLICY.search(text) and len(marks) < 2) or (_BONUS.search(text) and len(marks) == 1):
        return []
    if len(marks) == 1:
        return _single_weight(text, marks[0])
    plain = re.sub(r"\([^()]*\)", lambda m: " " * len(m.group()) if _MULTIPLIED.search(m.group()) else m.group(), text)
    marks = [m for m in marks if plain[m.start() : m.end()].strip()]
    if len(marks) == 1:
        return _single_weight(text, marks[0])
    before = bool(re.search(r"[^\W\d_]{2}", _LEAD_IN.sub("", text[: marks[0].start()])))
    out = []
    for i, m in enumerate(marks):
        if before:
            start = marks[i - 1].end() if i else 0
            piece = text[start : m.start()]
        else:
            piece = text[m.end() : marks[i + 1].start() if i + 1 < len(marks) else len(text)]
        if i == 0 and before:
            piece = _LEAD_IN.sub("", piece)
        if len(both := _shared(piece, m)) > 1:
            out += both
            continue
        name = _tidy_name(piece)
        if name:
            each = re.search(r"\beach\b|\bper\b|кажд\w+", piece, re.IGNORECASE) is not None
            out.append(Weight(name, _each(float(m["n"].replace(",", ".")), piece, text[m.end() :]), True, each=each))
    return out


def _shared(before: str, m: re.Match[str]) -> list[Weight]:
    """"РК1 и РК2 – по 30%": the same weight for each of the works named together."""
    if not re.search(r"\bпо\s*$", before):
        return []
    return [Weight(w.text, float(m["n"].replace(",", ".")), True) for w in find_work(before) if w.number]


def _each(value: float, before: str, after: str) -> float:
    """"Two midterms, 15% each" weigh 30%."""
    works = find_work(before)
    if works and _EACH.match(after.lstrip(" ,()")):
        value *= works[-1].count or max(1, len(works[-1].numbers))
    return value


def _single_weight(text: str, m: re.Match[str]) -> list[Weight]:
    value = float(m["n"].replace(",", "."))
    before, after = text[: m.start()], text[m.end() :]
    if len(both := _shared(before, m)) > 1:
        return both
    name = _tidy_name(_LEAD_IN.sub("", before) if len(before) > 60 else before)
    note = after
    if not re.search(r"[^\W\d_]{2}", name):
        name, note = _tidy_name(re.split(r"[.;(]|\s[-–—]\s(?=\S+\s\S+\s\S+)", after.lstrip(_JOINERS), maxsplit=1)[0]), after
    if not name or len(name) > 110 or not (find_work(name) or is_presence(name) or len(name.split()) <= 7):
        return []
    return [Weight(name, _each(value, before, after), True, note)]


def _tidy_name(text: str) -> str:
    text = re.sub(r"\x01", " ", text)
    text = re.sub(
        r"^\W*(?:each\b|(?:of|from)\s+(?:the|your)\s+(?:(?:final|total|overall|course)\s+)*(?:grade|mark)\b|(?:от\s+)?(?:итогов\w+\s+)?оценк\w+)(?=\W)[\s,;)]*",
        "", text, flags=re.IGNORECASE,
    )  # fmt: skip
    text = re.sub(r"^\W*(?:two|three|four|five|six|две|два|три|четыре|пять|\d)\s+(?=[^\W\d_]{3})", "", text, flags=re.IGNORECASE)
    text = re.sub(r"^\s*(?:(?:and|и|а|а\s+также|each|plus|as\s+well\s+as|the|a|an)\s+)+", "", text.strip(_JOINERS + " "), flags=re.IGNORECASE)
    text = re.sub(r"\s+(?:and|и|а\s+также|is|are|=|for|worth|counts?(?:\s+for)?|makes?\s+up|accounts?\s+for|составля\w+|вес\w*|weight|будет|да[её]т|дают|прин[ео]с\w+|оценива\w+\s+в)\s*$", "", text, flags=re.IGNORECASE)
    return squash(text).strip(_JOINERS + " ")


_FORMULA = _i(r"(?:=|:|рассчитывается\s+(?:как|по\s+формуле)|formula)\s*(?P<body>[^=:]*(?:0?[.,]\d|\d\s*%)[^=:]*\+[^=:]*)")
_DEFINED = _i(r"(?P<name>[^\W\d_][^=+()]{0,40}?(?:\((?P<short>[^()=+]{1,8})\))?)\s*=\s*(?P<body>\(?[^=+():;]{2,40}(?:\+[^=+();]{2,40}?)+\)?\s*(?:/|÷|:)\s*\d)")
_BODY_END = _i(r"[,;.]?\s+(?:где|where|мұнда\w*|here|with)\b|;|\.\s+(?=[^\W\d_])|\.$")
# The sign goes with its number: in "ИКх0,4" the letter х is a multiplication sign, not part of the name.
_TIMES = r"[*×·∙⋅•xх]"
_FACTOR = _i(rf"(?:{_TIMES}\s*|(?<![\w.,/]))(?P<n>0?[.,]\d{{1,3}}|\d{{1,2}}(?:[.,]\d)?\s*%)(?:\s*(?:[*×·∙⋅•]|[xх](?=\s*(?-i:[A-ZА-Я(]))))?")
_AVERAGE = _i(r"(?:/|÷)\s*\(?\s*(\d)\s*\)?(?![\d.,])")
_CALCULATED = _i(rf"\)\s*(?:/|÷)\s*\(?\d|{_TIMES}\s*\d{{1,3}}\s*%|%\s*[*×·∙⋅•]|{_TIMES}\s*0?[.,]\d")


def _split_sum(text: str) -> list[str]:
    """Terms of a sum; a plus inside brackets belongs to its term."""
    out, depth = [""], 0
    for c in text:
        depth += (c in "([") - (c in ")]")
        if c == "+" and depth <= 0:
            out.append("")
        else:
            out[-1] += c
    return out


def _formula_terms(body: str, known: dict[str, list[str]]) -> list[Weight]:
    entries: list[Weight] = []
    for term in _split_sum(body):
        factor = _FACTOR.search(term)
        if not factor:
            return []
        raw = factor["n"].replace(" ", "").replace(",", ".")
        value = float(raw.rstrip("%")) * (1 if raw.endswith("%") else 100)
        rest = f"{term[: factor.start()]} {term[factor.end() :]}"
        average = _AVERAGE.search(rest)
        rest = _AVERAGE.sub("", rest)
        names = [n.strip(" ()[]") for n in rest.split("+")]
        if len(names) == 1 and (parts := known.get(_short(names[0]))):
            names, average = parts, True  # "РД = (РК1 + РК2) / 2" stands in a formula of its own
        entries += [Weight(_tidy_name(n), round(value / (len(names) if average else 1), 2), True) for n in names if _tidy_name(n)]
    return entries


def _short(name: str) -> str:
    return re.sub(r"\W+", "", name).casefold()


def _formula_groups(parts: Sequence[Part]) -> list[Group]:
    """`Итог = (РК1 + РК2) / 2 × 0,6 + Экзамен × 0,4`."""
    out = []
    texts = [(p, squash(p.text)) for p in parts if p.topic not in ("scale", "materials")]
    known: dict[str, list[str]] = {}
    for _, text in texts:
        for m in _DEFINED.finditer(text):
            inner = [n.strip(" ()") for n in _AVERAGE.sub("", m["body"]).split("+")]
            for name in (m["short"], re.sub(r"\(.*\)", "", m["name"]), m["name"].split()[-1]):
                known.setdefault(_short(name or ""), inner)
    known.pop("", None)
    for part, text in texts:
        for m in _FORMULA.finditer(text):
            entries = _formula_terms(_BODY_END.split(m["body"])[0], known)
            if len(entries) >= 2 and 2 * sum(_is_component(e.name) for e in entries) >= len(entries):
                out.append(Group(entries, "grading", order=50 + part.index))
    return out


def _is_component(name: str) -> bool:
    return bool(find_work(name) or find_work(_component_name(name))) or is_presence(name) or _component_name(name) in _LETTERS.values() or _ATTESTATION.fullmatch(name) is not None


# --- choosing and finishing ------------------------------------------------------------------------


def _without_parents(entries: list[Weight]) -> list[Weight]:
    """`Текущий контроль 60%` followed by its parts 20 + 20 + 20 is counted once, as its parts."""
    out: list[Weight] = []
    i = 0
    while i < len(entries):
        total, j = 0.0, i + 1
        while j < len(entries) and total < entries[i].value - 0.01:
            total += entries[j].value
            j += 1
        if j - i > 2 and abs(total - entries[i].value) < 0.01:
            i += 1
            continue
        out.append(entries[i])
        i += 1
    return out


def _normalise(group: Group) -> Group:
    entries = [e for e in group.entries if e.value > 0 and not _BONUS.search(e.name)] or group.entries
    total = sum(e.value for e in entries)
    if 0.95 <= total <= 1.05:
        entries = [Weight(e.name, round(e.value * 100, 2), True, e.note) for e in entries]
    elif total > 100.5:
        reduced = _without_parents(entries)
        if abs(sum(e.value for e in reduced) - 100) < 0.6:
            entries = reduced
        elif group.points and total >= 100:
            entries = [Weight(e.name, round(e.value / total * 100, 1), False, e.note) for e in entries]
            return Group(entries, group.topic, True, group.total, group.order, scaled=True)
    return Group(entries, group.topic, group.points, group.total, group.order)


def _known(group: Group) -> float:
    return sum(bool(find_work(e.name) or is_presence(e.name)) for e in group.entries) / len(group.entries)


def _rank(group: Group) -> tuple[float, ...]:
    exact = abs(group.sum - 100) < 0.6
    exam = any(w.kind == "exam" for e in group.entries for w in find_work(e.name))
    known = _known(group)
    return (exact and known >= 0.3, not group.scaled, group.topic == "grading", exam, known, not group.points, len(group.entries), -group.order)


@dataclass(slots=True)
class Grading:
    components: list[ComponentDraft] = field(default_factory=list)
    total: float = 0

    @property
    def balanced(self) -> bool:
        return abs(self.total - 100) < 0.6


def find_grading(parts: Sequence[Part], views: Sequence[View]) -> Grading:
    groups = [_normalise(g) for g in (*_table_groups(views), *_list_groups(parts)) if g.topic != "" or not g.points or g.sum >= 100]
    # Points of single tasks add up to a scheme only where the document speaks about grades.
    groups = [g for g in groups if not g.scaled or g.topic == "grading" or g.total is not None]
    groups = [g for g in groups if len(g.entries) >= 2 or (g.topic == "grading" and abs(g.sum - 100) < 0.6)]
    if not any(abs(g.sum - 100) < 0.6 and not g.scaled for g in groups):
        groups += [g for g in map(_normalise, _formula_groups(parts)) if abs(g.sum - 100) < 0.6]
    # Outside of a grading section only a complete scheme is convincing.
    groups = [g for g in groups if g.topic in ("grading", "exams", "deadlines", "info", "") or abs(g.sum - 100) < 0.6]
    groups = [g for g in groups if g.topic == "grading" or (abs(g.sum - 100) < 0.6 and _known(g) >= 0.3)]
    if not groups:
        return Grading()
    best = max(groups, key=_rank)
    entries = _join_series(_counted(best.entries, parts))
    components = [
        ComponentDraft(key=f"c{i}", name=clip(_component_name(e.name), 160), weight=round(e.value, 2), drop_lowest=_dropped(f"{e.name} {e.note}"))
        for i, e in enumerate(entries, start=1)
        if _component_name(e.name)
    ]
    _apply_drop_rules(components, parts)
    return Grading(components[:60], round(sum(c.weight for c in components), 2))


def _counted(entries: list[Weight], parts: Sequence[Part]) -> list[Weight]:
    """"There are two papers. … Each paper counts for 25 percent": the number stands in another sentence."""
    missing = 100 - sum(e.value for e in entries)
    for e in entries:
        works = find_work(e.name)
        if not e.each or missing <= 0:
            continue
        counts = [w.count or max(w.numbers, default=0) for p in parts if p.topic not in ("materials", "scale") for w in find_work(p.text) if works and w.family == works[0].family]
        noun = re.escape(e.name.split()[-1].rstrip("s"))
        counts += [_COUNT_WORDS.get(m[1].casefold(), 0) for p in parts for m in re.finditer(rf"\b(two|three|four)\s+(?:\w+\s+)?{noun}s?\b", p.text, re.IGNORECASE)]
        if any(abs(e.value * (n - 1) - missing) < 0.6 for n in counts if n > 1):
            name = base_form(e.name, plural=True)
            return [Weight(name, o.value + missing, o.percent, o.note) if o is e else o for o in entries]
    return entries


def _join_series(entries: list[Weight]) -> list[Weight]:
    """HW1 5%, HW2 5%, HW3 5% … are one component; two midterms stay apart."""
    families: dict[str, list[Weight]] = {}
    for e in entries:
        works = find_work(e.name)
        if len(works) == 1 and works[0].number:
            families.setdefault(works[0].family, []).append(e)
    joined: dict[int, Weight] = {}
    dropped: set[int] = set()
    for group in families.values():
        if len(group) >= 3 and len({e.value for e in group}) == 1:
            work = find_work(group[0].name)[0]
            name = base_form(re.sub(r"\s*(?:№|#|-)?\s*\d+$", "", work.text), plural=True)
            joined[id(group[0])] = Weight(name, round(sum(e.value for e in group), 2), True, " ".join(e.note for e in group))
            dropped |= {id(e) for e in group[1:]}
    return [joined.get(id(e), e) for e in entries if id(e) not in dropped]


_LETTERS = {
    "э": "Экзамен", "экз": "Экзамен", "e": "Exam", "fe": "Final exam", "fc": "Final control", "рд": "Рейтинг допуска", "ик": "Итоговый контроль",
    "тк": "Текущий контроль", "ои": "Итоговый контроль", "мт": "Midterm", "ауд": "Аудиторная работа",
    "лаб": "Лабораторные работы", "сем": "Работа на семинарах", "накоп": "Накопленная оценка", "колл": "Коллоквиум", "қб": "Қорытынды бақылау",
}  # fmt: skip
_NUMBERED_LETTERS = re.compile(r"(РК|АБ|КТ|RK|MT|МТ|IC|RC|АР)\s*-?(\d)(?=\s*(?:\(|$))")
_ATTESTATION = _i(r"(?:(?P<a>1st|2nd|first|second)\s*|(?P<b>[12])\s*-?\s*)att\w*|att\w*\s*(?P<c>[12])")


def _component_name(name: str) -> str:
    # "Оэкз", "Одз": the letter О (оценка) carries the name of the part as its index.
    if index := re.fullmatch(r"[ОO]_?\s?((?:дз|кр|экз|ауд|лаб|сем|накоп|колл|тест|эссе|проект)\w*)", name.strip()):
        name = next((k for k in _LETTERS if len(k) > 1 and index[1].startswith(k)), index[1])
    if full := _LETTERS.get(name.strip().casefold()):
        return full
    if m := _NUMBERED_LETTERS.match(name.strip()):
        return f"{m[1]} {m[2]}"
    if m := _ATTESTATION.fullmatch(name.strip()):
        return f"{'1st' if (m['a'] or m['b'] or m['c']).casefold() in ('1', '1st', 'first') else '2nd'} attestation"
    if name.count("(") > name.count(")"):
        name += ")"
    name = re.sub(r"\s*\([^()]*(?:\d|lowest|drop|each|week|total|кажд|худш|лучш|недел|всего)[^()]*\)", "", name)
    name = re.sub(r"\s*\([^()]*$", "", name).strip(_JOINERS + " \x01")
    name = re.sub(r"^\d{1,2}[.)]\s*", "", name)
    if name.count("(") > name.count(")"):
        name += ")"
    short = re.fullmatch(r"дз|кр|лр|hws?", name, re.IGNORECASE) is not None
    return base_form(name, plural=True if short else None) if re.search(r"[^\W\d_]{2}", name) else ""


_COUNT_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "одн": 1, "од": 1, "две": 2, "два": 2, "двух": 2, "тр": 3, "четыр": 4,
}  # fmt: skip
_COUNT = r"(?P<count>\d|one|two|three|four|одн\w+|од\w+|дв\w+|тр\w+|четыр\w+)"
_DROPS = (
    _i(rf"(?:drop\w*|exclud\w+|discard\w*|omit\w*)\s+(?:the\s+|your\s+)?(?:{_COUNT}\s+)?(?:lowest|worst|smallest)(?:\s+(?P<after>\d|two|three))?"),
    _i(rf"(?:{_COUNT}\s+)?(?:lowest|worst)\s+(?:(?P<after>\d|two|three)\s+)?[^.;]{{0,50}}?(?:drop\w*|exclud\w+|discard\w*|not\s+(?:be\s+)?count\w*|omit\w*|ignored)"),
    _i(rf"(?:{_COUNT}\s+)?(?:самы\w+\s+низк\w+|худш\w+|наименьш\w+|низш\w+|наихудш\w+|самы\w+\s+слаб\w+)\s+(?:(?P<after>\d|дв\w+|тр\w+)\s+)?[^.;]{{0,60}}?(?:не\s+(?:учитыва|ид|засчит|вход)\w*|отбрас\w+|исключа\w+|убира\w+|не\s+будет\s+учт\w+)"),
    _i(rf"(?:отбрас\w+|исключа\w+|не\s+учитыва\w+|без\s+уч[её]та|убира\w+)\s+(?:{_COUNT}\s+)?(?:самы\w+\s+низк\w+|худш\w+|наименьш\w+|низш\w+)"),
)  # fmt: skip
_BEST_OF = _i(r"(?:best|top|лучши\w+)\s+(?P<best>\d{1,2})\s*(?:out\s+)?(?:of|из|/)\s*(?:the\s+)?(?P<all>\d{1,2})|(?P<best2>\d{1,2})\s+лучши\w+\s+из\s+(?P<all2>\d{1,2})|(?P<best3>\d{1,2})\s+best\s+(?:out\s+)?of\s+(?P<all3>\d{1,2})")


def _count(word: str | None) -> int:
    if not word:
        return 1
    return int(word) if word.isdigit() else next((n for k, n in _COUNT_WORDS.items() if word.casefold().startswith(k)), 1)


def _dropped(text: str) -> int:
    if m := _BEST_OF.search(text):
        groups = [g for g in m.groups() if g]
        difference = int(groups[1]) - int(groups[0])
        if 0 < difference < 15:
            return difference
    for pattern in _DROPS:
        if m := pattern.search(text):
            return min(20, _count(m["count"] or m["after"]))
    return 0


_LOWEST = _i(rf"(?:{_COUNT}\s+)?(?:lowest|worst|худш\w+|наименьш\w+)\s+(?P<what>[^,.;]{{3,40}}?)(?=\s+(?:scores?|grades?|and|и|will|is|are|не|отбрас\w+)\b|[,.;]|$)")


def _several_drops(sentence: str) -> list[tuple[int, str]]:
    """"The two lowest homework scores and the lowest quiz score are dropped"."""
    found = [(_count(m["count"]), m["what"]) for m in _LOWEST.finditer(sentence) if find_work(m["what"])]
    return found if len(found) > 1 else []


def _overlap(name: str, text: str) -> float:
    """Share of the words of a component name that the text mentions."""
    words = [w.casefold()[:6] for w in re.findall(r"[^\W\d_]{3,}", name)]
    folded = text.casefold()
    return sum(w in folded for w in words) / max(1, len(words))


def _apply_drop_rules(components: list[ComponentDraft], parts: Sequence[Part]) -> None:
    """A rule may stand in the text: "Худший результат по домашним заданиям не учитывается"."""
    for part in parts:
        if part.topic in ("materials", "scale"):
            continue
        previous = ""
        for sentence in sentences(part.text.replace(" | ", ". ")):
            count = _dropped(sentence)
            if count and (several := _several_drops(sentence)):
                for own_count, phrase in several:
                    options = [c for c in components if {w.family for w in find_work(c.name)} & {w.family for w in find_work(phrase)}]
                    if options:
                        options[0].drop_lowest = own_count
            elif count:
                source = next((t for t in (sentence, previous, part.heading) if find_work(t)), "")
                families = {w.family for w in find_work(source)}
                options = [c for c in components if {w.family for w in find_work(c.name)} & families and not c.drop_lowest]
                if options:
                    max(options, key=lambda c: _overlap(c.name, source)).drop_lowest = count
            previous = sentence
