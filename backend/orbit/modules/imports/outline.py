"""Learning roadmaps and personal projects: stages, steps, resources and dependencies."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Literal

from orbit.nlp.dates import Reference, find_dates, find_durations
from orbit.nlp.match import title_score
from orbit.nlp.text import DASH, clip, fold, squash

from .document import URL, Extracted, Line, readable
from .literature import material_kind
from .schemas import DraftWarning, OutlineDraft, ResourceDraft, StageDraft, StepDraft, web_url


def _i(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE)


_WEEKLY = _i(
    r"(\d{1,2}(?:[.,]\d)?)(?:\s*[-–—]\s*(\d{1,2}))?\s*(?:часа?(?:ов)?|ч\b\.?|hours?|hrs?|h)\s*(?:в|/|per|a|each|every)\s*(?:неделю|нед\b\.?|week|wk)"
    r"|(?:в\s+неделю|per\s+week|weekly|еженедельно)\s*[:—–-]?\s*(\d{1,2}(?:[.,]\d)?)\s*(?:ч|h)"
)
_DAILY = _i(r"(\d{1,3}(?:[.,]\d)?)\s*(минут\w*|мин\b\.?|min\w*|часа?(?:ов)?|ч\b\.?|hours?|h)\s*(?:в|/|per|a|each|every)\s*(?:день|day)")
_TARGET = _i(
    r"релиз|запуск\b|release|launch|ship\b|дедлайн|deadline|целевая\s+дата|target\s+date|срок\w*|готовность|finish|завершить|закончить|к\s+концу|финиш|due|до\s+\d|окончание|цель\s*:.*\bк\b|end\s+date"
)
_STARTS = _i(r"^\W*(?:старт|начало|start(?:s|ed|ing)?|begin)\b")
_DUE_PHRASE = _i(r"\s*[(\[,;:—–-]?\s*(?:(?:срок|дедлайн|deadline|due(?:\s+(?:by|on|date))?|by|until|до|к|не\s+позднее)\s*:?\s*)?(?=\d|[a-zа-я]+\s+\d)?$")
_AFTER = _i(r"^\W*(?:после|зависит\s+от|требует|нужно\s+сначала|depends\s+on|after|requires?|needs|blocked\s+by|prerequisites?)\s*:\s*(?P<what>.+)$")
_AFTER_INLINE = _i(r"\s*[(\[]\s*(?:после|зависит\s+от|требует|depends\s+on|after|requires?|blocked\s+by)\s*:?\s+(?P<what>[^()\[\]]+)[)\]]\s*$")
_NUMBERS_ONLY = re.compile(r"^[\s#№\d,.;и&-]+$")
_STAGE_LABEL = _i(r"^(?:(?:этап|стадия|фаза|шаг|модуль|блок|stage|phase|milestone|module|sprint|спринт|часть|part|level|уровень|step)\s*(?:№|#)?\s*(?:\d{1,2}|[IVX]{1,4})?|\d{1,2})\s*[.:)—–-]\s*")
_STAGE_LINE = _i(r"^(?:этап|стадия|фаза|модуль|блок|stage|phase|milestone|module|sprint|спринт|level|уровень|week|неделя|месяц|month)\s*(?:№|#)?\s*(?:\d{1,2}|[IVX]{1,4})\b")
_RESOURCES = _i(r"^\W*(?:ресурсы?|материалы?|ссылки|почитать|посмотреть|литература|источники|resources?|links?|materials?|read|watch|reading|references?|docs?)\s*:?\s*")
_STATUS = _i(r"\s*[(\[—–-]?\s*(?:✅|готово|сделано|выполнено|завершено|done|completed|finished)\s*[)\]]?\s*$")
_FACT_SECTION = _i(r"^(?:о\s+проекте|описание|цель|идея|about|overview|goal|summary|summary|стек|stack|технологии|команда|team|ссылки|links|ресурсы|resources|заметки|notes|риски|risks|метрики|metrics)\b")
_ESTIMATE_SPAN = _i(rf"\s*(?:[,;]|\s{DASH}|[(\[])?\s*(?:~|≈|около\s+|about\s+)?$")


@dataclass(slots=True)
class _Step:
    title: str
    done: bool = False
    estimate: int | None = None
    due: date | None = None
    notes: list[str] = field(default_factory=list)
    after: list[str] = field(default_factory=list)
    resources: list[ResourceDraft] = field(default_factory=list)
    key: str = ""
    number: int | None = None


@dataclass(slots=True)
class _Stage:
    title: str
    due: date | None = None
    summary: list[str] = field(default_factory=list)
    steps: list[_Step] = field(default_factory=list)


def weekly_minutes(text: str) -> int | None:
    if m := _WEEKLY.search(text):
        low = float((m[1] or m[3]).replace(",", "."))
        return round((low + float(m[2])) / 2 * 60) if m[2] else round(low * 60)
    if m := _DAILY.search(text):
        value = float(m[1].replace(",", ".")) * (1 if m[2].casefold().startswith(("мин", "min")) else 60)
        return round(value * 7) if value <= 720 else None
    return None


def _take_due(text: str, ref: Reference) -> tuple[str, date | None]:
    """Remove "(до 14 февраля)" or "— due May 3" from the end of a title."""
    hits = [h for h in find_dates(text, ref) if not h.weak]
    if not hits:
        return text, None
    hit = hits[-1]
    tail = text[hit.end :].strip(" .,;)]")
    head = text[: hit.start]
    if tail and len(tail) > 2:
        return text, hit.last
    cut = re.sub(r"\s*[(\[,;:—–-]*\s*(?:(?:срок|дедлайн|deadline|due(?:\s+(?:by|on|date))?|by|until|до|к|с|from|не\s+позднее)\s*:?\s*)?$", "", head, flags=re.IGNORECASE)
    return (cut.rstrip(" ,;:([—–-") or text), hit.last


def _take_estimate(text: str) -> tuple[str, int | None]:
    """Remove "(4 ч)", ", 6 ч" or "— 2 weeks" from a step."""
    hits = [h for h in find_durations(text) if h.minutes >= 5]
    for hit in reversed(hits):
        tail = text[hit.end :].strip(" .,;)]")
        lead = _ESTIMATE_SPAN.search(text[: hit.start])
        if not tail and lead and (lead.group().strip() or hit.start == 0):
            return text[: lead.start()].rstrip(" ,;([—–-"), hit.minutes
        enclosed = re.search(r"[(\[]\s*(?:~|≈)?\s*$", text[: hit.start])
        closing = re.match(r"\s*[)\]]", text[hit.end :])
        if enclosed and closing:
            return squash(text[: enclosed.start()] + " " + text[hit.end + closing.end() :]), hit.minutes
    return text, None


class _Reader:
    def __init__(self, ref: Reference):
        self.ref = ref
        self.title = ""
        self.summary: list[str] = []
        self.weekly: int | None = None
        self.target: date | None = None
        self.stages: list[_Stage] = []
        self.step: _Step | None = None
        self.stage_level = 0
        self.aside = False  # inside a section that describes rather than plans

    def stage(self, text: str) -> None:
        title, due = _take_due(text, self.ref)
        title, _ = _take_estimate(title)
        done = _STATUS.search(title)
        title = _STATUS.sub("", title) if done else title
        bare = _STAGE_LABEL.sub("", title).strip()
        self.stages.append(_Stage(clip(bare or title, 200), due))
        self.step = None

    def add_step(self, line: Line, text: str) -> None:
        if not self.stages:
            self.stages.append(_Stage(""))
        text, after = _inline_dependency(text)
        done = line.done
        if done is None and _STATUS.search(text) and len(_STATUS.sub("", text)) > 3:
            done, text = True, _STATUS.sub("", text)
        step = _Step("", done=bool(done), number=line.number)
        if after:
            step.after.append(after)
        links = [(t, u) for t, u in line.links if web_url(u)]
        plain = URL.sub("", text) if any(t == u for t, u in links) else text
        plain, step.due = _take_due(plain, self.ref)
        plain, step.estimate = _take_estimate(plain)
        if step.due is None:
            plain, step.due = _take_due(plain, self.ref)
        for title, url in links:
            name = title if title != url else (squash(plain).strip(" .,:;—–-()") or url)
            step.resources.append(ResourceDraft(title=clip(name, 300), url=web_url(url), kind=material_kind(title, url)))
        plain = re.sub(r"\(\s*\)|\[\s*\]", "", plain)
        step.title = clip(squash(plain).strip(" ,;:—–-") or (links[0][0] if links else text), 500)
        self.stages[-1].steps.append(step)
        self.step = step

    def detail(self, line: Line, text: str) -> None:
        """A nested line: a resource, a dependency, an estimate or a note."""
        step = self.step
        assert step is not None
        if m := _AFTER.match(text):
            step.after.append(m["what"].strip())
            return
        links = [(t, u) for t, u in line.links if web_url(u)]
        if links:
            body = _RESOURCES.sub("", text)
            for title, url in links:
                name = title if title != url else (squash(URL.sub("", body)).strip(" .,:;—–-()") or url)
                step.resources.append(ResourceDraft(title=clip(name, 300), url=web_url(url), kind=material_kind(title, url)))
            return
        if line.done is not None and line.kind == "bullet":
            step.notes.append(f"- [{'x' if line.done else ' '}] {text}")
            return
        label = re.match(r"^(?:оценка|время|estimate|time|срок|due|дедлайн|deadline)\s*:\s*", text, re.IGNORECASE)
        if label:
            hits = [h for h in find_dates(text, self.ref) if not h.weak]
            lengths = find_durations(text)
            if hits:
                step.due = hits[0].last
            if lengths:
                step.estimate = lengths[0].minutes
            if hits or lengths:
                return
        if (m := _RESOURCES.match(text)) and text[m.end() :].strip() and ":" in text[: m.end()]:
            for piece in re.split(r";\s+", text[m.end() :]):
                step.resources.append(ResourceDraft(title=clip(piece, 300), kind=material_kind(piece, "")))
            return
        step.notes.append(("- " if line.kind == "bullet" else "") + text)

    def fact(self, text: str) -> bool:
        """Pace, start and target dates given in the introduction."""
        used = False
        if self.weekly is None and (minutes := weekly_minutes(text)):
            self.weekly, used = minutes, True
        hits = [h for h in find_dates(text, self.ref) if not h.weak]
        if hits and _TARGET.search(text) and not _STARTS.match(text):
            self.target, used = self.target or hits[-1].last, True
        return used or bool(_STARTS.match(text) and hits)


def _inline_dependency(text: str) -> tuple[str, str]:
    m = _AFTER_INLINE.search(text)
    return (text[: m.start()], m["what"].strip()) if m else (text, "")


def parse_outline(doc: Extracted, kind: Literal["roadmap", "project"], *, name: str = "", today: date) -> OutlineDraft:
    reader = _Reader(Reference(today=today))
    doc = readable(doc)
    lines = doc.lines
    headings = [line.level for line in lines if line.kind == "heading"]
    top = min(headings, default=0)
    titled = (headings.count(top) == 1 and len(headings) > 1) or (len(headings) == 1 and lines[0].kind == "heading")
    listed = any(line.kind == "bullet" for line in lines)
    sectioned = len(headings) - (1 if titled else 0) > 0
    nested = not sectioned and any(line.kind == "bullet" and line.level > 0 for line in lines) and _groups(lines)
    for i, line in enumerate(lines):
        text = squash(line.text)
        if line.kind == "heading":
            if titled and line.level == top and not reader.title:
                reader.title = text
                continue
            reader.aside = _FACT_SECTION.match(text) is not None and not _has_tasks(lines, i)
            if not reader.aside and (not reader.stage_level or line.level <= reader.stage_level or _STAGE_LINE.match(text)):
                reader.stage_level = reader.stage_level or line.level
                reader.stage(text)
            elif not reader.aside and reader.stages:
                reader.add_step(line, text)
            continue
        if line.kind == "row":
            _table_row(reader, doc, line)
            continue
        if reader.aside:
            if not reader.fact(text) and len(" ".join(reader.summary)) < 1500:
                reader.summary.append(text)
            continue
        if not reader.stages and sectioned:
            if not reader.fact(text):
                reader.summary.append(text)
            continue
        if line.kind == "bullet":
            if nested and line.level == 0:
                reader.stage(text)
            elif line.level > (1 if nested else 0) and reader.step is not None:
                reader.detail(line, text)
            elif not reader.stages and reader.fact(text):
                continue
            else:
                reader.add_step(line, text)
            continue
        if not listed and reader.stages and reader.title:
            reader.add_step(line, text)
        elif _STAGE_LINE.match(text) and not sectioned:
            reader.stage(text)
        elif reader.step is not None and i and lines[i - 1].kind != "heading" and not reader.fact(text):
            reader.step.notes.append(text)
        elif reader.stages and not reader.fact(text):
            reader.stages[-1].summary.append(text)
        elif not reader.title and not reader.summary and len(text) <= 100:
            reader.title = text
        elif not reader.fact(text):
            reader.summary.append(text)
    return _draft(reader, kind, name)


def _groups(lines: Sequence[Line]) -> bool:
    """Whether most outer items have items below them, that is, act as stages."""
    outer = [i for i, line in enumerate(lines) if line.kind == "bullet" and line.level == 0]
    parents = [i for i in outer if i + 1 < len(lines) and lines[i + 1].kind == "bullet" and lines[i + 1].level > 0]
    children = [line for line in lines if line.kind == "bullet" and line.level > 0]
    boxed = any(lines[i].done is not None for i in outer)
    return len(parents) >= 2 and len(parents) >= 0.6 * len(outer) and not boxed and not all(line.links for line in children)


def _has_tasks(lines: Sequence[Line], index: int) -> bool:
    for line in lines[index + 1 :]:
        if line.kind == "heading":
            return False
        if line.done is not None:
            return True
    return False


_COLUMN = {
    "stage": _i(r"этап|фаза|стадия|модуль|stage|phase|milestone|module|недел|week|месяц|month"),
    "title": _i(r"задач|шаг|тема|task|step|topic|что|название|title|навык|skill|item"),
    "due": _i(r"срок|дедлайн|due|deadline|дата|date|до\b"),
    "estimate": _i(r"час|оценк|время|hours?|estimate|time|effort"),
    "status": _i(r"статус|status|готов|done"),
    "resource": _i(r"ресурс|материал|ссылк|resource|link|source|источник"),
}


def _table_row(reader: _Reader, doc: Extracted, line: Line) -> None:
    table = doc.tables[line.table]
    header = {n: c for c, text in enumerate(table.rows[0]) for n, p in _COLUMN.items() if p.search(text) and len(text) < 40}
    if line.cells == table.rows[0] or ("title" not in header and "stage" not in header):
        return
    cell = {n: squash(line.cells[c]) for n, c in header.items() if c < len(line.cells)}
    if (stage := cell.get("stage")) and (not reader.stages or fold(reader.stages[-1].title) != fold(_STAGE_LABEL.sub("", stage).strip() or stage)):
        reader.stage(stage)
    if not cell.get("title"):
        return
    reader.add_step(Line(cell["title"], "bullet"), cell["title"])
    step = reader.step
    assert step is not None
    if hits := find_dates(cell.get("due", ""), reader.ref):
        step.due = hits[-1].last
    if value := cell.get("estimate"):
        lengths = find_durations(value)
        step.estimate = lengths[0].minutes if lengths else (round(float(m[0].replace(",", ".")) * 60) if (m := re.fullmatch(r"\d{1,3}(?:[.,]\d)?", value)) else None)
    step.done = step.done or re.search(r"готов|done|complete|✅|✔|^да$|^yes$|^x$", cell.get("status", ""), re.IGNORECASE) is not None
    if resource := cell.get("resource"):
        url = next((m.group() for m in URL.finditer(resource)), "")
        step.resources.append(ResourceDraft(title=clip(URL.sub("", resource).strip(" :—–-") or url, 300), url=web_url(url), kind=material_kind(resource, url)))


# "Qadam — a walking app for Astana", but not "Roadmap: backend developer".
_NAME_AND_WHAT = _i(
    r"(?P<name>(?!(?:roadmap|роадмап|план|проект|project|plan|дорожная\s+карта|цель|goal)\b)[^\s—–:|][^—–:|]{1,38}?)\s*(?:\s[—–|-]\s|:\s)\s*(?P<what>\S.{14,})"
)


def _draft(reader: _Reader, kind: Literal["roadmap", "project"], name: str) -> OutlineDraft:
    stages = [s for s in reader.stages if s.steps or s.title]
    if not any(s.steps for s in stages) and len(stages) >= 2:
        # Headings without lists: a plain list of topics is still a plan with one stage.
        stages = [_Stage("", steps=[_Step(s.title, due=s.due, notes=s.summary) for s in stages])]
    number = 0
    for stage in stages:
        for step in stage.steps:
            number += 1
            step.key = f"t{number}"
    everything = [step for stage in stages for step in stage.steps]
    warnings: list[DraftWarning] = []
    drafts = []
    unknown = 0
    for i, stage in enumerate(stages, start=1):
        steps = []
        for step in stage.steps:
            depends: list[str] = []
            for reference in step.after:
                found = _find_steps(reference, step, everything)
                depends += [k for k in found if k not in depends]
                unknown += not found
            steps.append(
                StepDraft(
                    key=step.key, title=step.title, notes=clip("\n".join(step.notes), 20_000), done=step.done,
                    estimate_min=min(step.estimate, 100_000) if step.estimate else None, due_date=step.due, depends_on=depends, resources=step.resources[:50],
                )
            )  # fmt: skip
        title = stage.title or ("Шаги" if re.search(r"[а-я]", " ".join(s.title for s in stage.steps), re.IGNORECASE) else "Steps")
        drafts.append(StageDraft(key=f"s{i}", title=clip(title, 200), summary=clip("\n".join(stage.summary), 5000), due_date=stage.due, steps=steps[:500]))
    if not everything:
        warnings.append(DraftWarning(code="no_steps"))
    if unknown:
        warnings.append(DraftWarning(code="unknown_dependencies", params={"count": unknown}))
    _break_cycles(drafts)
    due = [s.due for s in stages if s.due]
    title = reader.title or re.sub(r"[_\-.]+", " ", re.sub(r"\.\w{2,5}$", "", name)).strip()
    summary = "\n".join(reader.summary)
    if m := _NAME_AND_WHAT.fullmatch(title):
        # The name is repeated all over the workspace, so what the project is about moves to the description.
        title, summary = m["name"], f"{m['what'][:1].upper()}{m['what'][1:]}\n{summary}".strip()
    return OutlineDraft(
        kind=kind, title=clip(title[:1].upper() + title[1:], 200), summary=clip(summary, 5000),
        target_date=reader.target or (max(due) if due else None), weekly_min=reader.weekly, stages=drafts[:100], warnings=warnings,
    )  # fmt: skip


def _find_steps(reference: str, step: _Step, everything: Sequence[_Step]) -> list[str]:
    """Steps named by number ("1, 3") or by a (shortened) title."""
    if _NUMBERS_ONLY.match(reference):
        numbers = {int(n) for n in re.findall(r"\d+", reference)}
        return [s.key for s in everything if s.number in numbers and s is not step]
    wanted = fold(reference).strip(" .")
    options = [s for s in everything if s is not step]
    exact = [s.key for s in options if fold(s.title) == wanted or fold(s.title).startswith(wanted)]
    if exact:
        return exact[:1]
    scored = sorted(((title_score(reference, s.title), s.key) for s in options), reverse=True)
    if scored and scored[0][0] >= 0.75:
        return [scored[0][1]]
    pieces = [p for p in re.split(r"\s*[,;]\s+|\s+(?:и|and)\s+", reference) if len(p) > 3]
    return [k for p in pieces for k in _find_steps(p, step, everything)] if len(pieces) > 1 else []


def _break_cycles(stages: Sequence[StageDraft]) -> None:
    """A dependency that leads back to its own step would block both for ever."""
    steps = {s.key: s for stage in stages for s in stage.steps}

    def reaches(start: str, target: str) -> bool:
        seen, queue = set(), [start]
        while queue:
            key = queue.pop()
            if key == target:
                return True
            if key not in seen and key in steps:
                seen.add(key)
                queue += steps[key].depends_on
        return False

    for step in steps.values():
        kept: list[str] = []
        for key in step.depends_on:
            step.depends_on = kept
            if not reaches(key, step.key):
                kept.append(key)
        step.depends_on = kept
