from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from orbit.core import clock
from orbit.core.db import Base, SoftDelete
from orbit.modules.accounts.models import User
from orbit.modules.assistant import service
from orbit.modules.assistant.models import Action, Conversation
from orbit.modules.assistant.tools import REGISTRY, Ctx, ToolError, resolve
from orbit.modules.pages.blocks import markdown_to_blocks
from orbit.modules.pages.models import Page
from orbit.modules.planner.models import PlanBlock, Proposal, TimeEntry
from orbit.modules.work.models import Task

NOW = "2027-01-18T08:00:00+05:00"


@pytest.fixture
def desk(api, db, frozen):
    """A small workspace, and direct access to the tools on top of it."""
    api.post_("/api/terms", {"name": "Весна", "start_date": "2027-01-18", "end_date": "2027-05-14"})
    calculus = api.post_("/api/courses", {"title": "Математический анализ", "code": "MATH 162", "target_percent": 85})
    physics = api.post_("/api/courses", {"title": "Физика", "code": "PHYS 161"})
    api.put_(f"/api/courses/{calculus['id']}/components", [
        {"name": "Домашние работы", "weight": 40}, {"name": "Экзамен", "weight": 50}, {"name": "Участие", "weight": 10},
    ])  # fmt: skip
    part = api.get_(f"/api/courses/{calculus['id']}")["course"]["components"][0]["id"]
    api.post_("/api/events", {"title": "Лекция по матану", "kind": "class", "course_id": calculus["id"], "start_at": "2027-01-18T10:00:00+05:00",
                              "end_at": "2027-01-18T11:15:00+05:00", "rrule": "FREQ=WEEKLY;BYDAY=MO,WE"})  # fmt: skip
    api.post_("/api/events", {"title": "Врач", "start_at": "2027-01-20T15:00:00+05:00", "end_at": "2027-01-20T16:00:00+05:00"})
    hw = api.post_("/api/tasks", {"title": "ДЗ 3", "kind": "assignment", "course_id": calculus["id"], "component_id": part, "due_date": "2027-01-22", "estimate_min": 120})
    api.post_("/api/tasks", {"title": "ДЗ 4", "kind": "assignment", "course_id": calculus["id"], "due_date": "2027-01-29"})
    api.post_("/api/tasks", {"title": "Прочитать главу", "parent_id": hw["id"]})
    api.post_("/api/tasks", {"title": "Лабораторная 1", "kind": "lab", "course_id": physics["id"], "due_date": "2027-01-25"})
    api.post_("/api/tasks", {"title": "Полить цветы", "rrule": "FREQ=WEEKLY;BYDAY=MO", "due_date": "2027-01-18"})
    api.post_("/api/projects", {"title": "Go backend", "kind": "roadmap"})
    api.post_("/api/habits", {"title": "Зарядка", "per_week": 5, "duration_min": 20})
    api.post_("/api/goals", {"title": "Стажировка"})
    for day, hour in (("2027-01-18", 14), ("2027-01-19", 15)):
        api.post_("/api/blocks", {"task_id": hw["id"], "start_at": f"{day}T{hour}:00:00+05:00", "end_at": f"{day}T{hour + 1}:00:00+05:00"})
    return Desk(db)


class Desk:
    def __init__(self, db):
        self.db = db
        self.user = db.scalar(select(User).where(User.email == "aidana@example.com"))
        conversation = Conversation(user_id=self.user.id)
        db.add(conversation)
        page = Page(user_id=self.user.id, title="Конспект", content=markdown_to_blocks("# Пределы\n\nОпределение предела."))
        db.add(page)
        db.commit()
        self.conversation = conversation.id

    def ctx(self) -> Ctx:
        return Ctx(self.db, self.user)

    def look(self, name: str, **args):
        tool = REGISTRY[name]
        return tool.read(self.ctx(), tool.args.model_validate(args))

    def propose(self, name: str, *, auto=False, **args) -> Action:
        tool = REGISTRY[name]
        action = service.propose(
            self.ctx(), tool, tool.args.model_validate(args), conversation_id=self.conversation, message_id=None, call_id=uuid.uuid4().hex, auto=auto
        )
        self.db.commit()
        return action

    def do(self, name: str, **args) -> Action:
        action = service.approve(self.db, self.user, self.propose(name, **args).id)
        assert action.status == "applied", action.error
        self.db.commit()
        return action

    def task(self, title: str) -> Task:
        self.db.expire_all()
        return self.db.scalar(select(Task).where(Task.title == title, Task.deleted_at.is_(None)).order_by(Task.created_at.desc()))

    def state(self) -> dict:
        """Everything visible in the workspace, for comparing before and after."""
        self.db.expire_all()
        skip = {"created_at", "updated_at", "version", "stamp"}
        out = {}
        gone = {row.id for m in Base.registry.mappers if issubclass(m.class_, SoftDelete) for row in self.db.scalars(select(m.class_)) if row.deleted_at}
        for mapper in Base.registry.mappers:
            model = mapper.class_
            if model.__tablename__ in ("assistant_actions", "conversations", "messages", "page_versions", "proposals", "users", "login_sessions"):
                continue
            for row in self.db.scalars(select(model)):
                # Parts of a deleted project are kept with it, so that it can be restored complete.
                if gone & {getattr(row, k, None) for k in ("id", "project_id", "task_id")}:
                    continue
                key = (model.__tablename__, *map(str, mapper.primary_key_from_instance(row)))
                out[key] = {c.key: getattr(row, c.key) for c in mapper.column_attrs if c.key not in skip}
        return out


CHANGES = [
    ("create_tasks", {"tasks": [
        {"title": "Черновик", "due_date": "2027-01-27", "due_time": "18:00", "estimate_min": 90, "course": "матан", "subtasks": ["План", "Введение"], "priority": "high"},
        {"title": "Чистовик", "after": ["Черновик", "ДЗ 3"], "repeat": "FREQ=WEEKLY", "repeat_until": "2027-03-01", "tags": ["#эссе"]},
        {"title": "Проверить решение", "parent": "ДЗ 4"},
    ]}),
    ("update_tasks", {"changes": [{"task": "ДЗ 3", "due_date": "2027-01-25", "due_time": "20:00", "priority": "high", "title": "ДЗ 3 (матан)", "add_notes": "Глава 2", "after": ["ДЗ 4"]}]}),
    ("update_tasks", {"changes": [{"task": "ДЗ 4", "clear": ["due_date", "course"], "project": "Go backend", "tags": ["x"], "estimate_min": 50}]}),
    ("update_tasks", {"changes": [{"task": "ДЗ 3", "status": "done", "spent_min": 40}, {"task": "Полить цветы", "status": "done"}]}),
    ("update_tasks", {"changes": [{"task": "Лабораторная 1", "status": "dropped"}]}),
    ("delete_tasks", {"tasks": ["ДЗ 3", "лабораторная"]}),
    ("create_project", {"kind": "roadmap", "title": "Изучить SQL", "goal": "Стажировка", "weekly_min": 120, "resources": [{"title": "Учебник", "url": "example.com/sql"}],
        "milestones": [{"title": "Основы", "due_date": "2027-02-15", "steps": [
            {"title": "SELECT", "estimate_min": 60, "resources": [{"title": "Видео", "kind": "video"}], "subtasks": ["Упражнения"]},
            {"title": "JOIN", "estimate_min": 90, "after": ["SELECT"]}]}],
        "steps": [{"title": "Итоговый проект", "after": ["JOIN"]}]}),
    ("set_scores", {"course": "матан", "scores": [{"item": "ДЗ 3", "score": 18, "max_score": 20}, {"item": "участие", "score": 95}], "target_percent": 90}),
    ("create_events", {"events": [
        {"title": "Встреча с куратором", "kind": "meeting", "date": "2027-01-21", "start_time": "15:00", "repeat": "FREQ=WEEKLY", "repeat_until": "2027-02-28", "project": "Go backend"},
        {"title": "Каникулы", "date": "2027-03-22"}]}),
    ("update_event", {"event": "лекция", "on": "2027-01-20", "date": "2027-01-21", "start_time": "12:00", "location": "C2"}),
    ("update_event", {"event": "лекция", "on": "2027-01-25", "scope": "following", "title": "Семинар"}),
    ("update_event", {"event": "лекция", "scope": "all", "start_time": "09:00", "notes": "x"}),
    ("update_event", {"event": "врач", "duration_min": 30, "kind": "personal"}),
    ("delete_event", {"event": "лекция", "on": "2027-01-25"}),
    ("delete_event", {"event": "лекция", "on": "2027-01-27", "scope": "following"}),
    ("delete_event", {"event": "врач"}),
    ("edit_plan", {"changes": [
        {"action": "add", "item": "ДЗ 4", "date": "2027-01-21", "start_time": "10:00", "duration_min": 45},
        {"action": "add", "item": "зарядка", "date": "2027-01-21", "start_time": "08:00"},
        {"action": "move", "item": "ДЗ 3", "on": "2027-01-18", "date": "2027-01-20", "start_time": "17:00"},
        {"action": "remove", "item": "ДЗ 3", "on": "2027-01-19"}]}),
    ("build_plan", {"days": 7, "skip": ["Полить цветы"]}),
    ("add_reminder", {"text": "Позвонить врачу", "time": "18:30"}),
    ("add_reminder", {"task": "ДЗ 3", "before_min": 1440}),
    ("write_page", {"title": "Производные", "markdown": "# Производные\n\n- раз\n- два", "course": "матан", "parent": "Конспект"}),
    ("write_page", {"append_to": "конспект", "markdown": "Второй замечательный предел"}),
    ("log_habit", {"habit": "зарядка"}),
    ("create_habit", {"title": "Чтение", "weekdays": [1, 3], "fixed_time": "21:00", "goal": "стажировка", "in_plan": True}),
    ("create_goal", {"title": "Выучить Go", "why": "Интересно", "target_date": "2027-06-01", "links": ["go backend"]}),
    ("update_tasks", {"changes": [{"task": "Полить цветы", "window": "evening"}]}),
]  # fmt: skip


@pytest.mark.parametrize(("name", "args"), CHANGES, ids=[f"{n}-{i}" for i, (n, _) in enumerate(CHANGES)])
def test_every_change_waits_applies_and_can_be_undone(desk, name, args):
    before = desk.state()
    action = desk.propose(name, **args)
    assert (action.status == "pending" and ": " in action.preview["title"]) or name == "build_plan"
    assert desk.state() == before, "a preview changes nothing"
    service.approve(desk.db, desk.user, action.id)
    desk.db.commit()
    assert action.status == "applied", action.error
    assert desk.state() != before and action.undo
    service.take_back(desk.db, desk.user, action.id)
    desk.db.commit()
    assert action.status == "undone" and desk.state() == before


def test_all_write_tools_are_covered():
    assert {t.name for t in REGISTRY.values() if t.kind == "write"} == {name for name, _ in CHANGES}


def test_previews_in_both_languages(desk, api):
    def preview(name, **args) -> tuple[str, list[str]]:
        p = desk.propose(name, **args).preview
        return p["title"], [line.replace("\xa0", " ") for line in p["lines"]]

    assert preview(CHANGES[1][0], **CHANGES[1][1]) == ("Изменить задачу: ДЗ 3", [
        "Название: «ДЗ 3» → «ДЗ 3 (матан)»", "Срок: пт, 22 января → пн, 25 января, 20:00", "Приоритет: высокий", "Дополнить заметки", "После: «ДЗ 4»",
    ])  # fmt: skip
    essay = {"title": "Эссе", "due_date": "2027-01-19", "estimate_min": 90, "course": "физика"}
    assert preview("create_tasks", tasks=[essay]) == ("Новая задача: Эссе", ["Физика · срок завтра · 1 ч 30 мин"])
    assert preview("create_tasks", tasks=[{"title": "Написать тесты к API"}]) == ("Новая задача: Написать тесты к API", [])
    assert preview("create_tasks", tasks=[essay, *({"title": t} for t in "абв")]) == (
        "Новые задачи: Эссе, а и ещё 2", ["Эссе · Физика · срок завтра · 1 ч 30 мин", "а", "б", "в"],
    )  # fmt: skip
    assert preview("update_event", event="лекция", on="2027-01-20", start_time="15:30") == ("Изменить событие: Лекция по матану", [
        "ср, 20 января, 10:00–11:15 → ср, 20 января, 15:30–16:45", "Пересекается: Врач, 15:00–16:00", "Только в этот день",
    ])  # fmt: skip
    assert preview("edit_plan", changes=[{"action": "remove", "item": "ДЗ 3"}]) == ("Убрать из плана: ДЗ 3", ["Сегодня, 14:00–15:00"])
    assert desk.propose("delete_tasks", tasks=["ДЗ 3"]).preview["danger"] is True
    api.patch_("/api/me/preferences", {"locale": "en"})
    desk.db.expire_all()
    done = preview("update_tasks", changes=[{"task": "ДЗ 3", "status": "done"}])
    assert done == ("Mark as done: ДЗ 3", ["Математический анализ", "Frees 2 h in the plan"])


def test_details_of_what_was_created(desk):
    desk.do("create_tasks", **CHANGES[0][1])
    draft, final = desk.task("Черновик"), desk.task("Чистовик")
    assert draft.due_time.isoformat() == "18:00:00" and draft.priority == 3 and draft.course_id and desk.task("План").parent_id == draft.id
    assert final.rrule.startswith("FREQ=WEEKLY;UNTIL=20270301") and final.tags == ["эссе"]
    done = desk.do("update_tasks", changes=[{"task": "Полить цветы", "status": "done"}])
    assert done.result["next_due"] == "2027-01-25"
    roadmap = desk.do("create_project", **CHANGES[6][1])
    assert roadmap.result["items"][0]["type"] == "roadmap" and roadmap.result["steps"] == 3
    out = desk.look("get_details", type="project", ref="изучить sql")
    assert out["milestones"][0]["steps"][1]["after"] == ["SELECT"] and "https://example.com/sql" in {m.get("url") for m in out["materials"]}


def test_undo_keeps_what_the_user_did_afterwards(desk, api):
    action = desk.do("update_tasks", changes=[{"task": "ДЗ 3", "due_date": "2027-01-25", "priority": "high"}])
    task = desk.task("ДЗ 3")
    api.patch_(f"/api/tasks/{task.id}", {"due_date": "2027-01-28"})
    desk.db.expire_all()
    service.take_back(desk.db, desk.user, action.id)
    desk.db.commit()
    task = desk.task("ДЗ 3")
    assert str(task.due_date) == "2027-01-28" and task.priority == 0
    page = desk.do("write_page", append_to="конспект", markdown="Лишнее")
    note = desk.db.scalar(select(Page))
    body = api.get_(f"/api/pages/{note.id}")
    api.patch_(f"/api/pages/{note.id}", {"content": [*body["content"], *markdown_to_blocks("Моё")], "base_version": body["version"]})
    desk.db.expire_all()
    service.take_back(desk.db, desk.user, page.id)
    desk.db.commit()
    assert desk.db.scalar(select(Page)).text.splitlines()[-1] == "Моё"


def test_undo_of_completion_does_not_revive_the_past(desk):
    action = desk.do("update_tasks", changes=[{"task": "ДЗ 3", "status": "done"}])
    assert desk.db.scalars(select(PlanBlock)).all() == []
    token = clock.set_now(datetime.fromisoformat(NOW) + timedelta(days=1))
    try:
        service.take_back(desk.db, desk.user, action.id)
        desk.db.commit()
    finally:
        clock.reset_now(token)
    assert [f"{b.start_at:%d}" for b in desk.db.scalars(select(PlanBlock))] == ["19"]


def test_undo_of_an_old_completion_leaves_what_came_after(desk, api):
    plants = desk.do("create_tasks", tasks=[{"title": "Сменить бельё", "due_date": "2027-01-18", "repeat": "FREQ=WEEKLY;BYDAY=MO"}])
    done = desk.do("update_tasks", changes=[{"task": "Сменить бельё", "status": "done"}])
    following = desk.db.scalar(select(Task).where(Task.title == "Сменить бельё", Task.status == "todo"))
    api.patch_(f"/api/tasks/{following.id}", {"notes": "Фиалкам меньше"})
    api.post_(f"/api/tasks/{following.id}/complete")
    desk.db.expire_all()
    service.take_back(desk.db, desk.user, done.id)
    desk.db.commit()
    rows = desk.db.scalars(select(Task).where(Task.title == "Сменить бельё", Task.deleted_at.is_(None)).order_by(Task.due_date)).all()
    assert [(str(t.due_date), t.status, t.notes) for t in rows] == [
        ("2027-01-18", "todo", ""), ("2027-01-25", "done", "Фиалкам меньше"), ("2027-02-01", "todo", "Фиалкам меньше"),
    ]  # fmt: skip
    # A repeating task that the assistant has made goes to the trash like any other, with everything that was added to it.
    api.patch_(f"/api/tasks/{rows[0].id}", {"notes": "Моё"})
    desk.db.expire_all()
    service.take_back(desk.db, desk.user, plants.id)
    desk.db.commit()
    first = desk.db.get(Task, rows[0].id)
    assert first is not None and first.deleted_at is not None and first.notes == "Моё"


def test_undo_of_a_change_to_a_series_with_days_of_its_own(desk, api):
    url = "/api/events"
    e = api.post_(url, {"title": "Хор", "start_at": "2027-01-19T18:00:00+05:00", "end_at": "2027-01-19T19:00:00+05:00", "rrule": "FREQ=WEEKLY;BYDAY=TU"})
    api.delete_(f"{url}/{e['id']}", params={"scope": "this", "occurrence": "2027-01-26T13:00:00Z"})
    api.patch_(f"{url}/{e['id']}", {"notes": "Концерт"}, params={"scope": "this", "occurrence": "2027-02-02T13:00:00Z"})

    def days() -> list[tuple[str, str, str]]:
        rows = api.get_(url, params={"start": "2027-01-18T00:00:00+05:00", "end": "2027-03-01T00:00:00+05:00"})
        return [(r["start_at"][:16], r["notes"], r["location"]) for r in rows if r["title"] == "Хор"]

    before = days()
    desk.db.expire_all()
    for name, args in (
        ("update_event", {"event": "Хор", "location": "205", "scope": "all"}),
        ("update_event", {"event": "Хор", "date": "2027-01-26", "scope": "all", "on": "2027-01-19"}),
        ("update_event", {"event": "Хор", "date": "2027-01-20", "start_time": "15:00", "scope": "all", "on": "2027-01-19"}),
        ("delete_event", {"event": "Хор", "scope": "following", "on": "2027-02-02"}),
    ):
        action = desk.do(name, **args)
        assert days() != before, args
        service.take_back(desk.db, desk.user, action.id)
        desk.db.commit()
        assert days() == before, args
        desk.db.expire_all()
    # What the user has changed on a day in the meantime stays.
    action = desk.do("update_event", event="Хор", on="2027-02-02", notes="Генеральная репетиция")
    api.patch_(f"{url}/{e['id']}", {"notes": "Отменили концерт"}, params={"scope": "this", "occurrence": "2027-02-02T13:00:00Z"})
    desk.db.expire_all()
    service.take_back(desk.db, desk.user, action.id)
    desk.db.commit()
    assert dict((d, n) for d, n, _ in days())["2027-02-02T13:00"] == "Отменили концерт"


def test_undo_hours_later_does_not_start_the_timer_again(desk, api):
    task = api.post_("/api/tasks", {"title": "Собрать портфолио", "due_date": "2027-01-20"})
    api.post_("/api/focus/start", {"task_id": task["id"]})
    api.at("2027-01-18T08:30:00+05:00")
    desk.db.expire_all()
    token = clock.set_now(datetime.fromisoformat("2027-01-18T08:30:00+05:00"))
    try:
        action = desk.do("update_tasks", changes=[{"task": "Собрать портфолио", "status": "done"}])
        service.take_back(desk.db, desk.user, action.id)
        desk.db.commit()
    finally:
        clock.reset_now(token)
    again = api.get_(f"/api/tasks/{task['id']}")
    assert (again["status"], again["spent_min"], api.get_("/api/focus")["entry"]) == ("doing", 30, None)


def test_one_time_of_a_repeating_task_can_be_skipped(desk):
    desk.do("create_tasks", tasks=[{"title": "Сменить бельё", "due_date": "2027-01-18", "repeat": "FREQ=WEEKLY;BYDAY=MO"}])
    skipped = desk.do("update_tasks", changes=[{"task": "Сменить бельё", "status": "skipped"}])
    assert skipped.result["next_due"] == "2027-01-25" and "Пропустить этот раз" in skipped.preview["lines"]
    service.take_back(desk.db, desk.user, skipped.id)
    desk.db.commit()
    assert [str(t.due_date) for t in desk.db.scalars(select(Task).where(Task.title == "Сменить бельё"))] == ["2027-01-18"]


def test_spent_time_stays_consistent_after_undo(desk):
    action = desk.do("update_tasks", changes=[{"task": "ДЗ 3", "spent_min": 40}])
    task = desk.task("ДЗ 3")
    desk.do("update_tasks", changes=[{"task": "ДЗ 3", "spent_min": 25}])
    service.take_back(desk.db, desk.user, action.id)
    desk.db.commit()
    assert desk.db.scalars(select(TimeEntry.minutes)).all() == [25] and desk.task("ДЗ 3").spent_min == 25 and task.id


def test_a_plan_can_be_accepted_on_its_own_screen_too(desk, api):
    action = desk.propose("build_plan", days=5)
    proposal = desk.db.scalar(select(Proposal))
    assert proposal.trigger == "assistant" and proposal.status == "draft"
    api.post_(f"/api/plan/proposals/{proposal.id}/apply")
    desk.db.expire_all()
    assert service.approve(desk.db, desk.user, action.id).status == "applied"
    desk.db.commit()
    api.post_("/api/tasks", {"title": "Ещё одно дело", "due_date": "2027-01-21"})
    stale = desk.propose("build_plan", days=5)
    api.post_("/api/plan/propose", {})
    desk.db.expire_all()
    failed = service.approve(desk.db, desk.user, stale.id)
    assert (failed.status, failed.error) == ("failed", "proposal_closed")


def test_failed_action_leaves_nothing_behind_and_can_be_retried(desk, api):
    args = {"tasks": [{"title": "Новая"}, {"title": "Вторая", "after": ["ДЗ 4"]}]}
    action = desk.propose("create_tasks", **args)
    blocker = desk.task("ДЗ 4")
    api.delete_(f"/api/tasks/{blocker.id}")
    desk.db.expire_all()
    before = desk.state()
    service.approve(desk.db, desk.user, action.id)
    desk.db.commit()
    assert (action.status, action.error) == ("failed", "not_found") and desk.state() == before
    api.post_("/api/tasks/restore", {"ids": [str(blocker.id)]})
    desk.db.expire_all()
    assert service.approve(desk.db, desk.user, action.id).status == "applied"


# --- finding things --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("query", "title"),
    [
        ("дз 3", "ДЗ 3"), ("ДЗ4", "ДЗ 4"), ("дз 5", None), ("лабораторную", "Лабораторная 1"), ("лаба", "Лабораторная 1"), ("лаб по физике", "Лабораторная 1"),
        ("полить цветы", "Полить цветы"), ("цветы", "Полить цветы"), ("полит цвети", "Полить цветы"), ("совсем другое", None),
    ],
)  # fmt: skip
def test_loose_titles(desk, query, title):
    if title is None:
        with pytest.raises(ToolError, match="not_found"):
            resolve.task(desk.ctx(), query)
    else:
        assert resolve.task(desk.ctx(), query).title == title


def test_ambiguity_is_a_question_not_a_guess(desk):
    with pytest.raises(ToolError) as caught:
        resolve.task(desk.ctx(), "дз матан")
    assert caught.value.code == "ambiguous" and [c["title"] for c in caught.value.data["candidates"]] == ["ДЗ 3", "ДЗ 4"]
    first = caught.value.data["candidates"][0]
    assert first["in"] == "Математический анализ" and resolve.task(desk.ctx(), first["id"]).title == "ДЗ 3"
    desk.do("update_tasks", changes=[{"task": "ДЗ 3", "status": "done"}])
    assert resolve.task(desk.ctx(), "дз матан").title == "ДЗ 4", "finished work is not what is meant"


def test_things_of_other_people_do_not_exist(desk, stranger):
    foreign = stranger.post_("/api/tasks", {"title": "Чужая задача"})
    for ref in (foreign["id"], foreign["id"][:8], "Чужая задача"):
        with pytest.raises(ToolError, match="not_found"):
            resolve.task(desk.ctx(), ref)
    assert desk.look("search", query="Чужая")["results"] == []


# --- reading ---------------------------------------------------------------------------------------


def test_overview_and_free_time(desk):
    out = desk.look("get_overview")
    [day] = out["days"]
    assert day["weekday"] == "Monday" and [e["start"] for e in day["events"]] == ["10:00"] and day["plan"][0]["title"] == "ДЗ 3"
    assert day["due"][0]["title"] == "Полить цветы" and day["free_focus_min"] > 0 and out["habits_today"][0]["title"] == "Зарядка"
    week = desk.look("get_overview", date="2027-01-18", days=7)["days"]
    assert len(week) == 7 and week[2]["events"][1]["title"] == "Врач" and "events" not in week[1]
    free = desk.look("find_free_time", date="2027-01-20", minutes=60)["days"][0]["slots"]
    assert free[0] == {"start": "11:30", "end": "13:00", "minutes": 90} and all(s["minutes"] >= 60 for s in free)


def test_what_is_on_the_calendar_is_not_named_twice(desk, api):
    exam = api.post_("/api/tasks", {"title": "Мидтерм", "kind": "exam", "due_date": "2027-01-21", "due_time": "10:00", "duration_min": 60})
    api.post_("/api/tasks", {"title": "Позвонить маме", "start_date": "2027-01-21", "due_date": "2027-01-21", "window": "evening"})
    [day] = desk.look("get_overview", date="2027-01-21")["days"]
    assert [e["id"] for e in day["events"]] == [exam["id"][:8]]
    [errand] = day["due"]
    assert (errand["title"], errand["on_that_very_day"], errand["part_of_day"]) == ("Позвонить маме", True, "evening")


def test_an_all_day_event_can_get_hours(desk, api):
    api.post_("/api/events", {"title": "День открытых дверей", "start_at": "2027-01-23T00:00:00+05:00", "end_at": "2027-01-24T00:00:00+05:00", "all_day": True, "busy": False})
    with pytest.raises(ToolError, match="invalid"):
        desk.propose("update_event", event="открытых дверей", end_time="14:00")
    desk.db.rollback()
    moved = desk.propose("update_event", event="открытых дверей", date="2027-01-22")
    assert moved.preview["lines"] == ["сб, 23 января → пт, 22 января"]
    action = desk.do("update_event", event="открытых дверей", start_time="12:00")
    assert action.preview["lines"] == ["сб, 23 января → сб, 23 января, 12:00–13:00"]
    [e] = [e for e in desk.look("get_overview", date="2027-01-23")["days"][0]["events"]]
    assert (e["start"], e["end"]) == ("12:00", "13:00")


def test_one_day_of_a_series(desk):
    with pytest.raises(ToolError, match="invalid"):
        desk.propose("update_event", event="лекция", on="2027-01-20", kind="meeting")
    desk.db.rollback()
    desk.do("update_event", event="лекция", on="2027-01-20", notes="Взять калькулятор")
    assert desk.look("get_details", type="event", ref="лекция", date="2027-01-20")["notes"] == "Взять калькулятор"
    assert not desk.look("get_details", type="event", ref="лекция", date="2027-01-18").get("notes")


def test_lists_details_and_grades(desk):
    assert [t["title"] for t in desk.look("list_tasks", course="матан", limit=1)["tasks"]] == ["ДЗ 3"]
    assert "more" in desk.look("list_tasks", limit=1)
    task = desk.look("get_details", type="task", ref="ДЗ 3")
    assert task["planned_min"] == 120 and len(task["plan"]) == 2 and task["subtasks_list"][0]["title"] == "Прочитать главу"
    assert desk.look("get_details", type="event", ref="лекция", date="2027-01-20")["date"] == "2027-01-20"
    assert desk.look("get_details", type="habit", ref="зарядка")["per_week"] == 5
    assert desk.look("get_details", type="goal", ref="стажировка")["title"] == "Стажировка"
    desk.do("set_scores", course="матан", scores=[{"item": "ДЗ 3", "score": 80}])
    [c] = desk.look("get_grades", course="MATH 162", target_percent=90)["courses"]
    assert c["current_average"] == 80 and c["average_needed_on_the_rest"] == 96.7 and c["target"] == 90
    [c] = desk.look("get_grades", course="матан")["courses"]
    assert c["target"] == 85 and desk.look("get_plan_status", forecast_weeks=3)["weeks"]


def test_pages_are_read_as_documents(desk):
    out = desk.look("read_page", page="конспект")
    assert out["documents"] is True and "Определение предела." in out["text"] and "next_offset" not in out
    desk.do("write_page", title="Длинная", markdown="слово " * 3000)
    first = desk.look("read_page", page="длинная")
    assert first["next_offset"] == 8000 and desk.look("read_page", page="длинная", offset=16000)["text"]


@pytest.mark.parametrize(
    ("name", "args"),
    [
        ("create_tasks", {"tasks": []}), ("create_tasks", {"tasks": [{"title": "x", "deadline": "2027-01-20"}]}),
        ("create_tasks", {"tasks": [{"title": "x", "repeat": "FREQ=SECONDLY"}]}), ("edit_plan", {"changes": [{"action": "add", "item": "ДЗ 3"}]}),
        ("add_reminder", {"text": "x"}), ("get_overview", {"days": 400}),
    ],
)  # fmt: skip
def test_wrong_arguments_are_refused(name, args):
    with pytest.raises(ValidationError):
        REGISTRY[name].args.model_validate(args)


def test_impossible_changes_are_explained(desk, api):
    for name, args, code in [
        ("update_tasks", {"changes": [{"task": "ДЗ 3", "due_date": "2027-01-22"}]}, "nothing_to_change"),
        ("write_page", {"markdown": "без названия"}, "invalid"),
        ("create_project", {"title": "x", "steps": [{"title": "a", "after": ["нет такого"]}]}, "not_found"),
        ("edit_plan", {"changes": [{"action": "remove", "item": "ДЗ 4"}]}, "not_found"),
    ]:
        with pytest.raises(ToolError, match=code):
            desk.propose(name, **args)
        desk.db.rollback()
    exam = api.post_("/api/tasks", {"title": "Мидтерм", "kind": "exam", "due_date": "2027-01-21", "due_time": "10:00", "duration_min": 60})
    with pytest.raises(ToolError, match="is_a_task") as caught:
        desk.propose("delete_event", event="мидтерм")
    assert caught.value.data["task"] == exam["id"]


def test_schemas_are_compact_and_complete():
    total = 0
    for tool in REGISTRY.values():
        spec = tool.spec()
        assert spec.schema["additionalProperties"] is False and len(spec.description) > 60 and all(tool.label)
        total += len(str(spec.schema)) + len(spec.description)
    assert total < 26_000 and "proposal" not in REGISTRY["build_plan"].spec().schema["properties"]


# --- everyday names of courses ---------------------------------------------------------------------

TITLES = [
    "Математический анализ", "Теория вероятностей", "Линейная алгебра", "Дискретная математика", "Программирование", "Структуры данных и алгоритмы",
    "Дифференциальные уравнения", "Физическая культура", "Операционные системы", "Базы данных", "Английский язык", "Объектно-ориентированное программирование",
    "Математическая статистика", "Физика",
]  # fmt: skip


@pytest.mark.parametrize(
    ("name", "title"),
    [
        ("матану", "Математический анализ"), ("мат анализ", "Математический анализ"), ("терверу", "Теория вероятностей"), ("линалу", "Линейная алгебра"),
        ("дискретку", "Дискретная математика"), ("проге", "Программирование"), ("алгосам", "Структуры данных и алгоритмы"), ("диффурам", "Дифференциальные уравнения"),
        ("физре", "Физическая культура"), ("ОС", "Операционные системы"), ("бд", "Базы данных"), ("базам", "Базы данных"), ("англ", "Английский язык"),
        ("английскому", "Английский язык"), ("физике", "Физика"), ("погода", None),
    ],
)  # fmt: skip
def test_everyday_names_of_courses(name, title):
    rows = [SimpleNamespace(title=t, code="", short_name="") for t in TITLES]
    assert [r.title for r in resolve.courses_named(name, rows)] == ([title] if title else [])
