"""Search over everything in the workspace, made for a command palette: a few letters are enough.

Titles and short fields are matched by word stems and substrings, page texts by full-text search. Every kind of
item has one query that brings plausible candidates; the final order is decided here, where the rules are easy
to read and to test. Typos are looked up among the words of all titles when nothing else fits.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Literal, get_args

from sqlalchemy import Row, Select, and_, case, cast, func, literal_column, or_, select
from sqlalchemy.dialects.postgresql import TSQUERY
from sqlalchemy.orm import Session, aliased

from orbit.core import clock
from orbit.modules.accounts.models import User
from orbit.modules.accounts.service import prefs as user_prefs
from orbit.modules.areas.models import Area
from orbit.modules.calendar.models import Event
from orbit.modules.calendar.service import expand
from orbit.modules.pages.models import Page
from orbit.modules.rhythm.models import Goal, Habit
from orbit.modules.study.models import Course, Material
from orbit.modules.wishlist.models import WishItem
from orbit.modules.work.models import Project, Task

SearchType = Literal["page", "task", "course", "project", "event", "goal", "habit", "material", "wish"]
CANDIDATES = 60
SNIPPET = 180


@dataclass(slots=True)
class Hit:
    type: SearchType
    id: uuid.UUID
    kind: str
    title: str
    subtitle: str
    link: str
    icon: str = ""
    color: str | None = None
    date: date | None = None
    done: bool = False
    updated_at: datetime | None = None
    own: str = ""  # other fields of the item that are searched and quoted
    score: float = 0.0
    snippet: str = ""


# ---------------------------------------------------------------------------------------------------------
# Query


@dataclass(frozen=True, slots=True)
class Term:
    word: str
    stems: tuple[str, ...]  # beginnings shared by the forms of the word, shortest last

    @property
    def starts(self) -> tuple[str, ...]:
        """Texts whose presence makes an item a candidate; stems that begin with another one add nothing."""
        found = {self.word, *self.stems}
        return tuple(s for s in found if not any(s != other and s.startswith(other) for other in found))


@dataclass(frozen=True, slots=True)
class Query:
    text: str
    terms: tuple[Term, ...]


def fold(text: str) -> str:
    return text.lower().replace("ё", "е")


def words_of(text: str) -> list[str]:
    """Words with letters and digits apart, so that "CSCI151" and "CSCI 151" are the same."""
    return re.findall(r"[^\W\d_]+|\d+", fold(text))


def parse(db: Session, q: str) -> Query | None:
    text = " ".join(fold(q).split())[:200]
    words = list(dict.fromkeys(words_of(text)))[:8]
    if not words:
        return None
    columns = []
    for word in words:
        dictionary = literal_column("'english_stem'" if word.isascii() else "'russian_stem'")
        once = func.ts_lexize(dictionary, word)
        # Stemming twice brings «экзаменов» → «экзамен» to the same «экзам» as «экзамен» itself.
        columns += [
            func.array_to_string(once, ""),
            func.array_to_string(func.ts_lexize(dictionary, func.array_to_string(once, "")), ""),
        ]
    stems = db.execute(select(*columns)).one()
    terms, minor = [], []
    for i, word in enumerate(words):
        first, second = stems[2 * i] or "", stems[2 * i + 1] or ""
        forms = [s for s in (first, second) if len(s) >= 3]
        if word.isascii() and first.endswith("i"):  # studies → studi, but study
            forms.append(first[:-1])
        if len(word) >= 5 and word[-2:] in ("ок", "ек"):  # стажировок → стажировка
            forms.append(word[:-2] + "к")
        term = Term(word, tuple(dict.fromkeys(forms)))
        (terms if first or word.isdigit() else minor).append(term)
    # Words like «по» or "the" only matter when there is nothing else.
    return Query(text, tuple(terms or minor))


# ---------------------------------------------------------------------------------------------------------
# Candidates


def _folded(column: Any) -> Any:
    return func.translate(func.lower(column), "ё", "е")


def _contains(column: Any, term: Term) -> Any:
    if len(term.word) < 3 and not term.word.isdigit():  # one or two letters have to begin a word
        return or_(
            column.startswith(term.word, autoescape=True), column.contains(" " + term.word, autoescape=True)
        )
    return or_(*(column.contains(s, autoescape=True) for s in term.starts))


@dataclass(frozen=True)
class Source:
    """Where items of one type come from. `own` and `around` are searched besides the title."""

    type: SearchType
    model: Any
    select: Callable[[], Select[Any]]
    make: Callable[[Row[Any]], dict[str, Any]]
    own: tuple[Any, ...] = ()
    around: tuple[Any, ...] = ()

    def base(self, user_id: uuid.UUID) -> Select[Any]:
        stmt = self.select().add_columns(
            self.model.id,
            self.model.title,
            self.model.updated_at,
            (func.concat_ws(" ", *self.own) if self.own else literal_column("''")).label("own"),
        )
        stmt = stmt.where(self.model.user_id == user_id)
        return stmt.where(self.model.deleted_at.is_(None)) if hasattr(self.model, "deleted_at") else stmt

    def candidates(self, user_id: uuid.UUID, query: Query) -> Select[Any]:
        inner = self.base(user_id).add_columns(
            _folded(self.model.title).label("f_title"),
            _folded(func.concat_ws(" ", *self.own)).label("f_own")
            if self.own
            else literal_column("''").label("f_own"),
            _folded(func.concat_ws(" ", *self.around)).label("f_around")
            if self.around
            else literal_column("''").label("f_around"),
        )
        # OFFSET keeps the subquery separate, so that every text is folded once and not for each condition.
        row = inner.offset(0).subquery().c
        in_title = [_contains(row.f_title, term) for term in query.terms]
        itself = [or_(hit, _contains(row.f_own, term)) if self.own else hit
                  for hit, term in zip(in_title, query.terms, strict=True)]  # fmt: skip
        everywhere = [or_(hit, _contains(row.f_around, term)) if self.around else hit
                      for hit, term in zip(itself, query.terms, strict=True)]  # fmt: skip
        whole = row.f_title.contains(query.text, autoescape=True)
        rank = case(
            (row.f_title == query.text, 4),
            (row.f_title.startswith(query.text, autoescape=True), 3),
            (whole, 2),
            (and_(*in_title), 1),
            else_=0,
        )
        # The name of a course alone does not bring up everything that belongs to it.
        stmt = select(*row).where(or_(whole, and_(*everywhere, or_(*itself))))
        return stmt.order_by(rank.desc(), row.updated_at.desc()).limit(CANDIDATES)

    def hit(self, row: Row[Any]) -> Hit:
        return Hit(
            type=self.type,
            id=row.id,
            title=row.title,
            updated_at=row.updated_at,
            own=row.own or "",
            **self.make(row),
        )


def _names(*parts: str | None) -> str:
    return " · ".join(part for part in parts if part)


def _course_name(row: Row[Any]) -> str | None:
    return row.course_code or row.course_title


def _owner_columns() -> tuple[Any, ...]:
    return (
        Course.title.label("course_title"), Course.code.label("course_code"), Course.color.label("course_color"),
        Project.title.label("project_title"), Project.color.label("project_color"),
    )  # fmt: skip


def _project_link(id_: uuid.UUID, kind: str) -> str:
    return f"/{'roadmaps' if kind == 'roadmap' else 'projects'}/{id_}"


_Parent = aliased(Page)
_ParentTask = aliased(Task)


def _material_link(row: Row[Any]) -> str:
    if row.course_id:
        return f"/courses/{row.course_id}"
    if row.project_id:
        return _project_link(row.project_id, row.project_kind)
    return f"/tasks/{row.task_id}" if row.task_id else f"/p/{row.page_id}"


SOURCES: tuple[Source, ...] = (
    Source(
        "page",
        Page,
        lambda: select(
            Page.kind, Page.icon, _Parent.title.label("parent_title"), *_owner_columns()
        )
        .join(_Parent, _Parent.id == Page.parent_id, isouter=True)
        .join(Course, Course.id == Page.course_id, isouter=True)
        .join(Project, Project.id == Page.project_id, isouter=True),
        lambda r: {
            "kind": r.kind, "icon": r.icon, "link": f"/p/{r.id}", "color": r.course_color or r.project_color,
            "subtitle": r.parent_title or _course_name(r) or r.project_title or "",
        },
        around=(_Parent.title, Course.short_name, Course.code, Course.title, Project.title),
    ),
    Source(
        "task",
        Task,
        lambda: select(Task.kind, Task.status, Task.due_date, *_owner_columns())
        .join(Course, Course.id == Task.course_id, isouter=True)
        .join(Project, Project.id == Task.project_id, isouter=True),
        lambda r: {
            "kind": r.kind, "link": f"/tasks/{r.id}", "color": r.course_color or r.project_color, "date": r.due_date,
            "done": r.status in ("done", "dropped"), "subtitle": _names(_course_name(r), r.project_title),
        },
        own=(func.array_to_string(Task.tags, " "), Task.location, Task.notes),
        around=(Course.short_name, Course.code, Course.title, Project.title),
    ),
    Source(
        "course",
        Course,
        lambda: select(Course.code, Course.color, Course.archived, Course.instructor),
        lambda r: {
            "kind": "course", "link": f"/courses/{r.id}", "color": r.color, "done": r.archived,
            "subtitle": _names(r.code, r.instructor),
        },
        own=(Course.short_name, Course.code, Course.instructor, Course.description),
    ),
    Source(
        "project",
        Project,
        lambda: select(Project.kind, Project.color, Project.icon, Project.status, Project.due_date,
                       Course.title.label("course_title"), Course.code.label("course_code"))
        .join(Course, Course.id == Project.course_id, isouter=True),
        lambda r: {
            "kind": r.kind, "link": _project_link(r.id, r.kind), "color": r.color, "icon": r.icon, "date": r.due_date,
            "done": r.status in ("done", "archived"), "subtitle": _course_name(r) or "",
        },
        own=(Project.summary,),
        around=(Course.short_name, Course.code, Course.title),
    ),
    Source(
        "event",
        Event,
        lambda: select(Event.kind, Event.color, Event.location, Event.start_at, Event.timezone, Event.until,
                       Event.rrule, *_owner_columns())
        .join(Course, Course.id == Event.course_id, isouter=True)
        .join(Project, Project.id == Event.project_id, isouter=True),
        lambda r: {
            "kind": r.kind, "link": "", "color": r.color or r.course_color or r.project_color,
            "subtitle": _names(_course_name(r), r.location),
            "date": (r.until if r.rrule and r.until else r.start_at).astimezone(clock.zone(r.timezone)).date(),
        },
        own=(Event.location, Event.notes),
        around=(Course.short_name, Course.code, Course.title, Project.title),
    ),
    Source(
        "goal",
        Goal,
        lambda: select(Goal.status, Goal.target_date, Area.name.label("area"), Area.color, Area.icon)
        .join(Area, Area.id == Goal.area_id, isouter=True),
        lambda r: {
            "kind": "goal", "link": f"/goals?goal={r.id}", "color": r.color, "icon": r.icon or "", "date": r.target_date,
            "done": r.status in ("done", "dropped"), "subtitle": r.area or "",
        },
        own=(Goal.why,),
        around=(Area.name,),
    ),
    Source(
        "habit",
        Habit,
        lambda: select(Habit.color, Habit.icon, Habit.paused, Goal.title.label("goal"))
        .join(Goal, Goal.id == Habit.goal_id, isouter=True),
        lambda r: {
            "kind": "habit", "link": f"/goals?habit={r.id}", "color": r.color, "icon": r.icon, "done": r.paused,
            "subtitle": r.goal or "",
        },
        around=(Goal.title,),
    ),
    Source(
        "material",
        Material,
        lambda: select(Material.kind, Material.done, Material.course_id, Material.project_id, Material.task_id,
                       Material.page_id, Project.kind.label("project_kind"), _ParentTask.title.label("task_title"),
                       *_owner_columns())
        .join(Course, Course.id == Material.course_id, isouter=True)
        .join(Project, Project.id == Material.project_id, isouter=True)
        .join(_ParentTask, _ParentTask.id == Material.task_id, isouter=True)
        .where(Course.deleted_at.is_(None), Project.deleted_at.is_(None), _ParentTask.deleted_at.is_(None),
               func.num_nonnulls(Course.id, Project.id, _ParentTask.id, Material.page_id) > 0),
        lambda r: {
            "kind": r.kind, "link": _material_link(r), "color": r.course_color or r.project_color, "done": r.done,
            "subtitle": _names(_course_name(r), r.project_title, r.task_title),
        },
        own=(Material.url,),
        around=(Course.short_name, Course.code, Course.title, Project.title, _ParentTask.title),
    ),
    Source(
        "wish",
        WishItem,
        lambda: select(WishItem.status, WishItem.needed_by),
        lambda r: {
            "kind": "wish", "link": f"/wishlist?item={r.id}", "date": r.needed_by, "subtitle": "",
            "done": r.status in ("bought", "dropped"),
        },
        own=(WishItem.note, WishItem.url),
    ),
)  # fmt: skip


def _page_texts(user_id: uuid.UUID, query: Query) -> Select[Any]:
    """Pages whose text has all the words, in any form or as beginnings of longer ones."""

    def alternatives(term: Term) -> str:
        whole = [term.word, *term.stems[1:]]
        if len(term.word) < 3:
            return " | ".join(f"'{w}'" for w in whole)
        return " | ".join(
            [f"'{s}':*" for s in {term.word, *term.stems[:1]}] + [f"'{w}'" for w in term.stems[1:]]
        )

    match = " & ".join(f"({alternatives(term)})" for term in query.terms)
    page = next(source for source in SOURCES if source.type == "page")
    stmt = page.base(user_id).where(Page.__table__.c.words.op("@@")(cast(match, TSQUERY)))
    return stmt.order_by(Page.updated_at.desc()).limit(CANDIDATES)


# ---------------------------------------------------------------------------------------------------------
# Order


def _closeness(term: Term, words: Sequence[str]) -> float:
    """How well the best of the words fits: itself, begun by it, another form of it, or merely containing it."""
    best = 0.0
    for word in words:
        if word == term.word:
            return 1.0
        if word.startswith(term.word):
            value = 0.95 if len(word) - len(term.word) <= 3 else 0.85
        elif any(word.startswith(s) and len(word) - len(s) <= 4 for s in term.stems):
            value = 0.9
        elif any(word.startswith(s) for s in term.stems):
            value = 0.5
        elif term.word in word:
            value = 0.45
        else:
            value = 0.25 if any(s in word for s in term.stems) else 0.0
        best = max(best, value)
    return best


_IMPORTANCE: dict[str, float] = {"course": 6, "project": 5, "page": 3, "goal": 2, "task": 1}


def _score(hit: Hit, query: Query, now: datetime) -> float:
    title = " ".join(fold(hit.title).split())
    words = words_of(title)
    fits = [_closeness(term, words) for term in query.terms]
    average = sum(fits) / len(fits)
    if query.text == title or (hit.type == "course" and _same_code(hit.subtitle, query)):
        score = 170.0
    elif title.startswith(query.text):
        score = 145 + 15 * len(query.text) / len(title)
    elif all(fits):
        score = 90 + 40 * average + 10 * min(1.0, len(query.text) / len(title))
    elif query.text in title:
        score = 90.0
    else:
        own = words_of(hit.own[:2000])
        others = [max(fit, 0.7 * _closeness(term, own)) for fit, term in zip(fits, query.terms, strict=True)]
        score = 35 + 40 * sum(others) / len(others)
    if hit.updated_at:
        score += 8 * 0.5 ** (max(0.0, (now - hit.updated_at).total_seconds()) / 86400 / 30)
    return score + _IMPORTANCE.get(hit.type, 0) - (30 if hit.done else 0)


def _same_code(subtitle: str, query: Query) -> bool:
    return words_of(subtitle.split(" · ")[0]) == words_of(query.text)


def _drop_repeats(hits: list[Hit]) -> list[Hit]:
    """Of a repeating task or class only the most relevant copy is worth a line."""
    seen: set[tuple[Any, ...]] = set()
    out = []
    for hit in hits:
        key = (hit.type, fold(hit.title), hit.subtitle)
        if (hit.type == "event" or hit.done) and key in seen:
            continue
        seen.add(key)
        out.append(hit)
    return out


# ---------------------------------------------------------------------------------------------------------
# Typos and the wrong keyboard layout


def _distance(typed: str, word: str, limit: int) -> int:
    """Edits, including swapped neighbours, that turn `typed` into the beginning of `word`."""
    word = word[: len(typed) + limit]
    before: list[int] = []
    previous = list(range(len(word) + 1))
    for i, a in enumerate(typed, start=1):
        row = [i]
        for j, b in enumerate(word, start=1):
            value = min(previous[j] + 1, row[j - 1] + 1, previous[j - 1] + (a != b))
            if i > 1 and j > 1 and a == word[j - 2] and typed[i - 2] == b:
                value = min(value, before[j - 2] + 1)
            row.append(value)
        if min(row) > limit:
            return limit + 1
        before, previous = previous, row
    return min(previous)


def _allowed(word: str) -> int:
    return 0 if len(word) < 4 or word.isdigit() else 1 if len(word) < 8 else 2


def _similar_words(term: Term, vocabulary: Iterable[str]) -> dict[str, int]:
    limit = _allowed(term.word)
    pairs = {term.word[i : i + 2] for i in range(len(term.word) - 1)}
    found = {}
    for word in vocabulary:
        if term.word in word or any(word.startswith(s) for s in term.stems):
            found[word] = 0
        elif (
            limit
            and len(word) >= len(term.word) - limit
            and any(pair in word for pair in pairs)
            and (distance := _distance(term.word, word, limit)) <= limit
        ):
            found[word] = distance
    return found


def _with_typos(db: Session, user_id: uuid.UUID, query: Query, sources: Sequence[Source]) -> list[Hit]:
    """Items whose titles have every word up to a typo."""
    titles: list[tuple[Source, uuid.UUID, set[str]]] = []
    for source in sources:
        light = source.base(user_id).with_only_columns(source.model.id, source.model.title)
        titles += [
            (source, id_, set(words_of(title))) for id_, title in db.execute(light.limit(20_000)).tuples()
        ]
    vocabulary = set().union(*(words for _, _, words in titles))
    close = [_similar_words(term, vocabulary) for term in query.terms]
    if not all(close):
        return []
    best: dict[Source, dict[uuid.UUID, float]] = {}
    for source, id_, words in titles:
        edits = [min((found[w] for w in words if w in found), default=None) for found in close]
        if None not in edits:
            best.setdefault(source, {})[id_] = 60 - 10 * sum(e for e in edits if e)
    out = []
    for source, scores in best.items():
        ids = sorted(scores, key=lambda id_: -scores[id_])[:CANDIDATES]
        for row in db.execute(source.base(user_id).where(source.model.id.in_(ids))):
            hit = source.hit(row)
            hit.score = scores[hit.id] + _IMPORTANCE.get(hit.type, 0) - (30 if hit.done else 0)
            out.append(hit)
    return out


_LATIN = "qwertyuiop[]asdfghjkl;'zxcvbnm,.`"
_CYRILLIC = "йцукенгшщзхъфывапролджэячсмитьбюё"
_LAYOUT = str.maketrans(_LATIN + _CYRILLIC, _CYRILLIC + _LATIN)


# ---------------------------------------------------------------------------------------------------------
# Entry point


def search(
    db: Session, user: User, q: str, types: Sequence[str] | None, limit: int
) -> tuple[list[Hit], Query | None]:
    """The best matches, titles first, with the query that found them."""
    query = parse(db, q)
    if query is None:
        return [], None
    wanted = [s for s in SOURCES if (s.type in types if types else _enabled(user, s.type))]
    hits = _find(db, user, query, wanted)
    if not hits:
        # «ghjtrn» is «проект» typed with the wrong layout on.
        other = parse(db, q.lower().translate(_LAYOUT))
        if other and (hits := _find(db, user, other, wanted, typos=False)):
            query = other
    hits = _drop_repeats(sorted(hits, key=lambda h: (-h.score, h.title, str(h.id))))[:limit]
    _add_page_texts(db, hits, query)
    return hits, query


def _enabled(user: User, type_: str) -> bool:
    """Sections switched off in the settings do not show up unless they are asked for."""
    modules = user_prefs(user).modules
    return {
        "course": modules.study, "project": modules.projects or modules.roadmaps, "goal": modules.rhythm,
        "habit": modules.rhythm, "wish": modules.wishlist,
    }.get(type_, True)  # fmt: skip


def _find(
    db: Session, user: User, query: Query, sources: Sequence[Source], *, typos: bool = True
) -> list[Hit]:
    now = clock.now()
    found: dict[tuple[str, uuid.UUID], Hit] = {}
    for source in sources:
        for row in db.execute(source.candidates(user.id, query)):
            hit = source.hit(row)
            hit.score = _score(hit, query, now)
            found[hit.type, hit.id] = hit
        if source.type == "page":
            for row in db.execute(_page_texts(user.id, query)):
                hit = source.hit(row)
                hit.score = 30 + _score(hit, query, now) / 4
                found.setdefault((hit.type, hit.id), hit)
    if typos and len(found) < 3 and any(_allowed(term.word) for term in query.terms):
        for hit in _with_typos(db, user.id, query, sources):
            found.setdefault((hit.type, hit.id), hit)
    hits = list(found.values())
    _date_events(db, user, [hit for hit in hits if hit.type == "event"])
    return hits


def _date_events(db: Session, user: User, events: list[Hit]) -> None:
    """Point events at their next occurrence, or at the last one when they are over."""
    if not events:
        return
    zone = clock.zone(user_prefs(user).timezone)
    now = clock.now()
    upcoming: dict[uuid.UUID, date] = {}
    for instance in sorted(expand(db, user, now, now + timedelta(days=60)), key=lambda e: e.start_at):
        upcoming.setdefault(instance.id, instance.start_at.astimezone(zone).date())
    for hit in events:
        if day := upcoming.get(hit.id):
            hit.date = day
            hit.score += 5 - 0.05 * (day - now.astimezone(zone).date()).days
        elif hit.date and hit.date < now.astimezone(zone).date():
            hit.score -= 20
        hit.link = f"/plan?date={hit.date}&event={hit.id}"


def _add_page_texts(db: Session, hits: Sequence[Hit], query: Query) -> None:
    ids = [hit.id for hit in hits if hit.type == "page"]
    texts = dict(db.execute(select(Page.id, Page.text).where(Page.id.in_(ids))).tuples().all()) if ids else {}
    for hit in hits:
        if missing := [term for term in query.terms if not _closeness(term, words_of(hit.title))]:
            hit.snippet = excerpt(texts.get(hit.id, "") or hit.own, missing)


def matches(text: str, terms: Iterable[Term]) -> list[tuple[int, int]]:
    """Where words of the query stand in a text, as positions of UTF-16 units like in JavaScript strings."""
    folded = fold(text)
    if len(folded) != len(text):  # rare letters change their length in lower case
        return []
    spans: list[tuple[int, int]] = []
    for term in terms:
        for start in sorted({term.word, *term.stems}, key=len, reverse=True):
            for m in re.finditer(
                re.escape(start) + r"[^\W\d_]*" if len(start) >= 3 else re.escape(start), folded
            ):
                at_word = m.start() == 0 or not folded[m.start() - 1].isalnum()
                if at_word or start == term.word:
                    spans.append((m.start(), m.end() if at_word else m.start() + len(start)))
    merged: list[tuple[int, int]] = []
    for start, end in sorted(set(spans)):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    units = [len(text[:position].encode("utf-16-le")) // 2 for span in merged for position in span]
    return list(zip(units[::2], units[1::2], strict=True))


def excerpt(text: str, terms: Sequence[Term]) -> str:
    """The part of a text around the first match, on one line."""
    text = " ".join(text[:200_000].split())
    folded = fold(text)
    places = [
        m.start()
        for term in terms
        for start in {term.word, *term.stems}
        if (m := re.search(rf"(?<!\w){re.escape(start)}", folded))
    ]
    if not places:
        return ""
    start = max(0, min(places) - SNIPPET // 3)
    if start:
        start = text.find(" ", start) + 1 or start
    piece = text[start : start + SNIPPET]
    if start + SNIPPET < len(text):
        piece = piece.rsplit(" ", 1)[0] + "…"
    return ("…" if start else "") + piece


assert {source.type for source in SOURCES} == set(get_args(SearchType))
