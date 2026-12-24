from __future__ import annotations

import uuid
from datetime import date, datetime

import pytest

from orbit.modules.calendar.models import Event
from orbit.modules.pages.blocks import markdown_to_blocks
from orbit.modules.pages.models import Page
from orbit.modules.rhythm.models import Goal, Habit
from orbit.modules.search import service
from orbit.modules.study.models import Course, Material
from orbit.modules.wishlist.models import WishItem
from orbit.modules.work.models import Project, Task


@pytest.fixture
def world(api, db):
    """A small but realistic workspace; gives ids by title."""
    user_id = uuid.UUID(api.get_("/api/me")["id"])
    own = {"user_id": user_id}
    csci = Course(**own, title="Programming for Scientists", code="CSCI 151", color="teal", instructor="Анна Ким")
    calc = Course(**own, title="Математический анализ", code="MATH 161")
    project = Project(**own, title="Дипломный проект", icon="rocket")
    roadmap = Project(**own, title="Машинное обучение с нуля", kind="roadmap")
    db.add_all([csci, calc, project, roadmap])
    db.flush()
    algo = Page(**own, title="Алгоритмы и структуры данных", icon="📘", course_id=csci.id,
                content=markdown_to_blocks("Обход графа в ширину. Сложность зависит от представления."))  # fmt: skip
    db.add(algo)
    db.flush()
    items = [
        csci, calc, project, roadmap, algo,
        Page(**own, title="Конспект", parent_id=algo.id,
             content=markdown_to_blocks("Введение. " * 40 + "Тут 😀 разбираются **экзаменационные билеты** по графам.")),
        Page(**own, title="Study plan", content=markdown_to_blocks("Weekly schedule with recurring policies.")),
        Task(**own, title="Экзамен по алгоритмам", kind="exam", course_id=csci.id, due_date=date(2027, 5, 20)),
        Task(**own, title="Подготовиться к экзамену", course_id=calc.id, status="done"),
        Task(**own, title="Зачёт по истории", notes="Повторить даты реформ"),
        Task(**own, title="Homework 3", course_id=csci.id, tags=["лаба"]),
        Task(**own, title="Сравнить стажировки"),
        Event(**own, title="Лекция по матанализу", kind="class", course_id=calc.id, location="7.210", timezone="Asia/Almaty",
              start_at=datetime.fromisoformat("2027-01-13T10:00:00+05:00"), end_at=datetime.fromisoformat("2027-01-13T11:00:00+05:00"),
              rrule="FREQ=WEEKLY;BYDAY=WE", until=datetime.fromisoformat("2027-05-01T00:00:00+05:00")),
        Goal(**own, title="Поступить в магистратуру", why="Хочу заниматься исследованиями"),
        Habit(**own, title="Чтение перед сном", icon="book"),
        Material(**own, title="Introduction to Algorithms", kind="book", course_id=csci.id),
        Material(**own, title="Kaggle Learn", project_id=roadmap.id, url="https://kaggle.com/learn"),
        WishItem(**own, title="Наушники", note="для библиотеки"),
    ]  # fmt: skip
    db.add_all(items)
    db.commit()
    return {item.title: str(item.id) for item in items}


def find(api, q, **params):
    return api.get_("/api/search", params={"q": q, **params})


def titles(api, q, **params):
    return [hit["title"] for hit in find(api, q, **params)]


@pytest.mark.parametrize(
    ("q", "first"),
    [
        # inflected forms
        ("экзамены алгоритмы", "Экзамен по алгоритмам"), ("экзаменов", "Экзамен по алгоритмам"),
        ("стажировок", "Сравнить стажировки"), ("дипломного проекта", "Дипломный проект"),
        ("структура данных", "Алгоритмы и структуры данных"), ("studies", "Study plan"), ("algorithm", "Introduction to Algorithms"),
        # beginnings and parts of words
        ("алг", "Алгоритмы и структуры данных"), ("матем", "Математический анализ"), ("home", "Homework 3"), ("анализ", "Математический анализ"),
        ("дипломн", "Дипломный проект"), ("науш", None),
        # ё and е
        ("зачет", "Зачёт по истории"), ("зачёт", "Зачёт по истории"),
        # codes, with and without the space
        ("CSCI 151", "Programming for Scientists"), ("csci151", "Programming for Scientists"), ("csci", "Programming for Scientists"),
        # words from different fields
        ("csci экзамен", "Экзамен по алгоритмам"), ("анна ким", "Programming for Scientists"), ("реформы", "Зачёт по истории"),
        # typos and the wrong layout
        ("алгоримты", "Алгоритмы и структуры данных"), ("эказмен", "Экзамен по алгоритмам"), ("programing", "Programming for Scientists"),
        ("магистартура", "Поступить в магистратуру"), ("ghjtrn", "Дипломный проект"), ("рщьуцщкл", "Homework 3"),
        # small words do not spoil the query
        ("лекция по матанализу", "Лекция по матанализу"),
        ("несуществующее", None), ("   ", None), ("!!!", None),
    ],
)  # fmt: skip
def test_finds_what_was_meant(api, world, q, first):
    found = titles(api, q)
    assert (found[0] if found else None) == first, found


def test_order_of_results(api, world):
    found = titles(api, "экзамен")
    assert found == ["Экзамен по алгоритмам", "Подготовиться к экзамену", "Конспект"], "titles, then finished, then texts"
    assert "Homework 3" not in titles(api, "csci programming"), "a course name alone does not bring all its tasks"


def test_page_text_and_match_positions(api, world):
    hit = find(api, "экзаменационный билет")[0]
    assert hit["title"] == "Конспект" and hit["title_matches"] == [] and hit["subtitle"] == "Алгоритмы и структуры данных"
    text = hit["snippet"]["text"]
    assert text.startswith("…") and len(text) <= 182
    units = text.encode("utf-16-le")
    marked = [units[2 * a : 2 * b].decode("utf-16-le") for a, b in hit["snippet"]["matches"]]
    assert marked == ["экзаменационные", "билеты"], "positions count like JavaScript, also after an emoji"
    title = find(api, "алгоритмы")[0]
    assert title["title"][slice(*title["title_matches"][0])] == "Алгоритмы" and title["snippet"] is None


def test_links_and_details(api, world):
    def hit(q, type_):
        return find(api, q, types=type_)[0]

    page = hit("алгоритмы", "page")
    assert (page["link"], page["icon"], page["color"], page["kind"]) == (f"/p/{page['id']}", "📘", "teal", "page")
    exam = hit("экзамен", "task")
    assert (exam["link"], exam["kind"], exam["date"], exam["subtitle"]) == (f"/tasks/{exam['id']}", "exam", "2027-05-20", "CSCI 151")
    course = hit("csci", "course")
    assert course["link"] == f"/courses/{course['id']}" and course["subtitle"] == "CSCI 151 · Анна Ким"
    assert hit("диплом", "project")["link"] == f"/projects/{world['Дипломный проект']}"
    assert hit("машинное", "project")["link"] == f"/roadmaps/{world['Машинное обучение с нуля']}"
    event = hit("лекция", "event")
    assert event["link"] == f"/plan?date=2027-01-20&event={event['id']}" and event["date"] == "2027-01-20", "the next class"
    assert hit("магистратура", "goal")["link"] == f"/goals?goal={world['Поступить в магистратуру']}"
    assert hit("чтение", "habit")["link"] == f"/goals?habit={world['Чтение перед сном']}"
    assert hit("introduction", "material")["link"] == f"/courses/{world['Programming for Scientists']}"
    assert hit("kaggle", "material")["link"] == f"/roadmaps/{world['Машинное обучение с нуля']}"
    assert hit("наушники", "wish")["link"] == f"/wishlist?item={world['Наушники']}"


def test_types_modules_and_limit(api, world):
    assert {h["type"] for h in find(api, "алгоритм")} >= {"page", "task"}
    assert {h["type"] for h in api.get_("/api/search?q=алгоритм&types=task&types=page")} == {"task", "page"}
    assert len(find(api, "алгоритм", limit=1)) == 1
    assert titles(api, "наушники") == [], "the wishlist is off by default"
    api.patch_("/api/me/preferences", {"modules": {"wishlist": True}})
    assert titles(api, "наушники") == ["Наушники"]
    assert api.get("/api/search?q=x&types=nonsense").status_code == 422


def test_deleted_and_foreign_items_are_not_found(api, stranger, world):
    assert find(stranger, "алгоритмы") == [] and find(stranger, "алгоримты") == []
    api.delete_(f"/api/pages/{world['Алгоритмы и структуры данных']}")
    assert "Алгоритмы и структуры данных" not in titles(api, "алгоритмы") + titles(api, "структуры")
    assert titles(api, "билеты") == [], "pages inside a deleted page are gone too"


def test_materials_of_deleted_courses_are_hidden(api, world, db):
    db.get(Course, uuid.UUID(world["Programming for Scientists"])).deleted_at = datetime.fromisoformat("2027-01-18T08:00:00+05:00")
    db.commit()
    assert titles(api, "introduction algorithms") == []


@pytest.mark.parametrize("q", ["'", "a' | 'b", "%", "_", "\\", "100%", "c++", "(", "x" * 300, "а б в г д е ж з и к л м", "😀", "\x00", ":* & !"])
def test_odd_queries_are_harmless(api, world, q):
    assert api.get("/api/search", params={"q": q}).status_code == 200


def test_distance():
    assert service._distance("алгоримт", "алгоритмами", 2) == 1, "swapped letters, unfinished word"
    assert service._distance("корень", "собака", 2) > 2
