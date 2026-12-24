"""A syllabus document → an editable course draft."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, timedelta

from orbit.nlp.dates import find_dates
from orbit.nlp.text import is_cyrillic

from .deadlines import Finder, Found, to_items
from .document import Extracted, readable
from .facts import (
    add_people,
    find_breaks,
    find_course,
    find_credits,
    find_description,
    find_term,
    read_facts,
    season_of,
    season_range,
    usual_term,
)
from .grading import find_grading
from .literature import find_materials
from .schedule import find_classes, find_outline, find_weeks_map, week_headings
from .schemas import DraftWarning, SyllabusDraft
from .sections import annotate, read_tables


def parse_syllabus(
    doc: Extracted, *, name: str = "", today: date, terms: Sequence[tuple[str, date, date]] = ()
) -> SyllabusDraft:
    """`terms` are the user's own terms (name, start, end): they date week numbers the document leaves open."""
    doc = readable(doc)
    parts = annotate(doc)
    facts = read_facts(parts)
    term = find_term(parts, doc.text, today)
    ref, warnings = term.ref, []
    if term.draft.start is None and (known := _known_term(term.draft.name, terms, today)):
        term.draft.name, term.draft.start, term.draft.end = known
        ref = type(ref)(known[1], known[2], today, ref.month_first)
    views = read_tables(doc, parts, ref)

    course = find_course(parts, facts, name)
    add_people(course, parts, facts)
    course.credits = find_credits(parts, facts)
    course.description = find_description(parts)

    term.draft.breaks = find_breaks(parts, ref)
    weeks = find_weeks_map(parts, views, ref, term.draft.start, term.draft.end, term.draft.breaks)
    if weeks.spans and term.draft.start is None:
        first = weeks.monday(1)
        if first:
            term.draft.start = first
            term.draft.end = term.draft.end or max(last for _, last in weeks.spans.values())
    season = season_of(term.draft.name)
    if weeks.highest and weeks.monday(1) is None and season and (usual := usual_term(*season, weeks.highest)):
        weeks.start, weeks.guessed = usual[0], True
        term.draft.start, term.draft.end = usual[0], term.draft.end or usual[1]
    outline = find_outline(parts, views, weeks, ref)
    classes = find_classes(parts, views, ref)
    grading = find_grading(parts, views)
    found = Finder(
        parts, views, weeks, ref, classes, term.draft.breaks, week_headings(parts, ref), russian=is_cyrillic(doc.text[:6000])
    ).run()  # fmt: skip
    guessed = weeks.guessed
    if term.draft.start is None and len(days := sorted(o.date for o in outline if o.date)) >= 3:
        last = days[-1] + timedelta(days=max(0, 4 - days[-1].weekday()))
        for day in sorted(f.day for f in found if f.day and not f.loose and f.kind != "reading"):
            if last < day <= last + timedelta(weeks=5):
                last = day  # work goes on after the last topic; an exam much later does not belong to the teaching
        term.draft.start, term.draft.end, guessed = days[0], term.draft.end or last, True
    if not course.location and classes and len({c.location for c in classes}) == 1:
        course.location = classes[0].location

    if not course.title:
        warnings.append(DraftWarning(code="no_course_title"))
    if grading.components and not grading.balanced:
        warnings.append(DraftWarning(code="weights_not_100", params={"sum": grading.total}))
    warnings += _date_warnings(found, term.draft.start is not None)
    if guessed:
        warnings.append(DraftWarning(code="term_guessed", params={"start": term.draft.start.isoformat() if term.draft.start else ""}))
    if unclear := [h for line in doc.lines for h in find_dates(line.text, ref) if h.ambiguous and not h.weak]:
        warnings.append(
            DraftWarning(code="ambiguous_dates", params={"count": len(unclear), "example": unclear[0].date.isoformat()})
        )
    if doc.meta.get("truncated"):
        warnings.append(DraftWarning(code="truncated", params={"pages": doc.meta["truncated"]}))
    return SyllabusDraft(
        course=course,
        term=term.draft,
        components=grading.components,
        items=to_items(found, grading.components),
        classes=classes,
        outline=outline,
        materials=find_materials(parts),
        warnings=warnings,
    )


def _known_term(name: str, terms: Sequence[tuple[str, date, date]], today: date) -> tuple[str, date, date] | None:
    """The user's term with the same season and year; without a name, the one that is running or comes next."""
    season = season_of(name)
    if season:
        for term in terms:
            middle = term[1] + (term[2] - term[1]) / 2
            if season_of(term[0]) == season or season_covers(season, middle):
                return term
        return None
    running = [t for t in terms if t[1] <= today <= t[2]] or sorted((t for t in terms if t[1] > today), key=lambda t: t[1])
    return running[0] if running else None


def season_covers(season: tuple[str, int], day: date) -> bool:
    first, last = season_range(*season)
    return first <= day <= last


def _date_warnings(found: Sequence[Found], dated_term: bool) -> list[DraftWarning]:
    out = []
    if not any(f.day for f in found):
        out.append(DraftWarning(code="no_dates"))
    if not dated_term:
        out.append(DraftWarning(code="no_term_dates"))
    unsure = [f for f in found if f.day and not f.exact and f.include and f.confidence < 0.7 and f.kind != "reading"]
    if unsure:
        out.append(DraftWarning(code="week_dates", params={"count": len(unsure)}))
    return out
