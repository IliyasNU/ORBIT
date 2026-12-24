from __future__ import annotations

import json

import pytest

from orbit.modules.assistant import router as assistant_router


@pytest.fixture(autouse=True)
def _limits():
    assistant_router._messages._hits.clear()


@pytest.fixture
def desk(api):
    """Monday, 18 January 2027, 08:00 in Almaty."""
    api.post_("/api/terms", {"name": "Весна", "start_date": "2027-01-18", "end_date": "2027-05-14"})
    calculus = api.post_("/api/courses", {"title": "Математический анализ", "code": "MATH 162", "target_percent": 85})
    physics = api.post_("/api/courses", {"title": "Физика", "code": "PHYS 161"})
    api.post_("/api/courses", {"title": "Теория вероятностей", "code": "STAT 201"})
    api.put_(f"/api/courses/{calculus['id']}/components", [{"name": "Домашние работы", "weight": 40}, {"name": "Экзамен", "weight": 60}])
    part = api.get_(f"/api/courses/{calculus['id']}")["course"]["components"][0]["id"]
    api.post_("/api/events", {"title": "Лекция по матану", "kind": "class", "course_id": calculus["id"], "location": "C1", "start_at": "2027-01-18T10:00:00+05:00",
                              "end_at": "2027-01-18T11:15:00+05:00", "rrule": "FREQ=WEEKLY;BYDAY=MO,WE"})  # fmt: skip
    api.post_("/api/events", {"title": "Врач", "start_at": "2027-01-20T15:00:00+05:00", "end_at": "2027-01-20T16:00:00+05:00"})
    old = api.post_("/api/tasks", {"title": "ДЗ 1", "kind": "assignment", "course_id": calculus["id"], "component_id": part, "score": 80, "max_score": 100})
    api.patch_(f"/api/tasks/{old['id']}", {"status": "done"})
    hw = api.post_("/api/tasks", {"title": "ДЗ 3", "kind": "assignment", "course_id": calculus["id"], "due_date": "2027-01-22", "estimate_min": 120})
    api.post_("/api/tasks", {"title": "Лабораторная 1", "kind": "lab", "course_id": physics["id"], "due_date": "2027-01-25"})
    api.post_("/api/tasks", {"title": "Купить тетрадь"})
    api.post_("/api/habits", {"title": "Зарядка", "per_week": 5})
    api.post_("/api/blocks", {"task_id": hw["id"], "start_at": "2027-01-19T14:00:00+05:00", "end_at": "2027-01-19T15:00:00+05:00"})
    return Talk(api, course=calculus["id"], task=hw["id"])


class Talk:
    def __init__(self, api, **ids):
        self.api, self.ids = api, ids
        self.conversation = api.post_("/api/assistant/conversations")["id"]

    def __call__(self, words: str, **context) -> tuple[str, list[dict]]:
        r = self.api.post(f"/api/assistant/conversations/{self.conversation}/messages", json={"text": words, "context": context})
        assert r.status_code == 200, r.text
        events = [json.loads(line[6:]) for line in r.text.splitlines() if line.startswith("data: ")]
        assert not [e for e in events if e["type"] == "error"] and events[-1]["type"] == "done"
        said = "".join(e["delta"] for e in events if e["type"] == "text").replace("\xa0", " ")
        return said, [e["action"] for e in events if e["type"] == "action"]

    def proposes(self, words: str, **context) -> tuple[str, str, list[str]]:
        """Tool, title and lines of the one card that a request produces."""
        said, [action] = self(words, **context)
        assert action["status"] == "pending" and said
        return action["tool"], action["preview"]["title"], [line.replace("\xa0", " ") for line in action["preview"]["lines"]]

    def english(self):
        self.api.patch_("/api/me/preferences", {"locale": "en"})
        return self


# --- questions -------------------------------------------------------------------------------------


@pytest.mark.parametrize("words", ["Что у меня сегодня?", "что сегодня", "Сегодня", "покажи план на сегодня", "расписание на сегодня", "какие планы на сегодня?"])
def test_today(desk, words):
    said, cards = desk(words)
    assert said.startswith("**Сегодня, понедельник, 18 января**\n- 10:00–11:15 Лекция по матану · C1") and "Свободно для работы" in said and not cards


def test_other_days(desk):
    said, _ = desk("что завтра?")
    assert said.startswith("**Завтра, вторник, 19 января**\n- 14:00–15:00 ДЗ 3 · по плану")
    said, _ = desk("что у меня в пятницу")
    assert said.startswith("**Пятница, 22 января**") and "- Срок: ДЗ 3" in said
    said, _ = desk("какие планы на эту неделю")
    assert said.count("**") == 8 and "15:00–16:00 Врач" in said and "24 января" not in said
    said, _ = desk("что у меня 10 марта")
    assert said.startswith("**Среда, 10 марта**\n- 10:00–11:15 Лекция")


def test_days_in_english(desk):
    desk.english()
    assert desk("What do I have today?")[0].startswith("**Today, Monday, 18 January**\n- 10:00–11:15 Лекция по матану")
    assert "14:00–15:00 ДЗ 3 · planned" in desk("what's on tomorrow")[0]
    assert "Врач" in desk("show my week")[0] and "Due: ДЗ 3" in desk("my schedule for friday")[0]


def test_deadlines(desk):
    said, _ = desk("ближайшие дедлайны")
    assert said == "Ближайшие сроки:\n- **Пт, 22 января**: ДЗ 3 · Математический анализ\n- **Пн, 25 января**: Лабораторная 1 · Физика"
    assert "Лабораторная" not in desk("что сдавать на этой неделе?")[0]
    assert desk("сроки по физике")[0].endswith("Лабораторная 1 · Физика") and "ДЗ 3" not in desk("сроки по физике")[0]
    assert "Сроков в этот период нет" in desk("сроки по терверу")[0]
    desk.english()
    said, _ = desk("upcoming deadlines")
    assert said.startswith("Next deadlines:\n- **Fri, 22 January**: ДЗ 3") and "ДЗ 3" in desk("what is due this week?")[0]


def test_free_time(desk):
    said, _ = desk("когда я свободен в среду?")
    assert said.startswith("Окна от 30 мин") and "11:30–14:50" in said and "**Ср, 20 января**" in said
    long, _ = desk("когда я свободен в среду на 4 часа")
    assert "от 4 ч" in long and "11:30" not in long
    assert "от 1 ч," in desk("когда свободен завтра на час")[0] and "**Чт, 4 марта**" in desk("когда я свободен 4 марта на 2 часа")[0]
    said, _ = desk("найди окно завтра на 90 минут")
    assert "**Завтра**" in said and "от 1 ч 30 мин" in said
    desk.english()
    assert desk("when am I free tomorrow for 2 hours?")[0].startswith("Free for 2 h or more") and "**Wed, 20 January**" in desk("free slots on wednesday")[0]


def test_grades(desk):
    said, _ = desk("что нужно на 90 по матану?")
    assert said == "- **Математический анализ**: сейчас 80 %, для 90 % нужно в среднем 96,7 % за оставшееся"
    assert "85 %" in desk("какие у меня оценки по матану")[0], "without a grade in the question the course's own target counts"
    assert "до 95 % (A) уже не дотянуться, максимум 92 %" in desk("что нужно для A по матану")[0]
    assert "в курсе не заданы части оценки" in desk("сколько нужно набрать на отлично по физике")[0]
    assert "Математический анализ" in desk("что нужно на 90", course_id=desk.ids["course"])[0]
    assert "По какому курсу?" in desk("что нужно на 90")[0]
    desk.english()
    assert desk("What do I need for 90% in MATH 162?")[0].endswith("now 80%, 90% needs 96.7% on average for the rest")
    assert "Physics" not in desk("show my grades")[0] and desk("show my grades")[0].count("- **") == 3


def test_time_spent(desk):
    assert desk("сколько времени я занимался на этой неделе")[0] == "На этой неделе время пока не записано."
    desk.api.post_("/api/time", {"task_id": desk.ids["task"], "started_at": "2027-01-18T06:00:00+05:00", "minutes": 95})
    said, _ = desk("сколько часов я занимался на этой неделе?")
    assert said.startswith("На этой неделе: **1 ч 35 мин**.\n- Математический анализ: 1 ч 35 мин")
    desk.english()
    assert "**1 h 35 min**" in desk("how much time did I spend this week")[0] and "no time has been logged" in desk("how many hours last week")[0]


def test_find(desk):
    assert "- Лабораторная 1 · задача" in desk("найди лабораторную")[0]
    assert "ничего не нашлось" in desk("найди квантовую хромодинамику")[0]
    desk.english()
    assert "Купить тетрадь · task" in desk("find тетрадь")[0]


# --- changes ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("words", "tool", "title", "lines"),
    [
        ("добавь сдать отчёт в пт 18:00 2ч", "create_tasks", "Новая задача: Сдать отчёт", ["Срок пт, 22 января, 18:00 · 2 ч"]),
        ("добавь дз по терверу", "create_tasks", "Новая задача: ДЗ по терверу", ["Теория вероятностей"]),
        ("Добавь решить задачи по матану до четверга", "create_tasks", "Новая задача: Решить задачи по матану", ["Математический анализ · срок чт, 21 января"]),
        ("добавь событие встреча с куратором завтра с 15:00 до 16:00", "create_events", "Новое событие: Встреча с куратором", ["Завтра, 15:00–16:00"]),
        ("add buy milk tomorrow", "create_tasks", "Новая задача: Buy milk", ["Завтра"]),
        ("отметь ДЗ 3 готовым", "update_tasks", "Отметить готовым: ДЗ 3", ["Математический анализ", "В плане освободится 1 ч"]),
        ("я сделал дз 3", "update_tasks", "Отметить готовым: ДЗ 3", ["Математический анализ", "В плане освободится 1 ч"]),
        ("готово: купить тетрадь", "update_tasks", "Отметить готовым: Купить тетрадь", []),
        ("лабораторная 1 готова", "update_tasks", "Отметить готовым: Лабораторная 1", ["Физика"]),
        ("mark ДЗ 3 as done", "update_tasks", "Отметить готовым: ДЗ 3", ["Математический анализ", "В плане освободится 1 ч"]),
        ("отметь зарядку", "log_habit", "Отметить привычку: Зарядка", ["Сегодня · сделано"]),
        ("перенеси лабораторную на пятницу", "update_tasks", "Изменить задачу: Лабораторная 1", ["Срок: пн, 25 января → пт, 22 января"]),
        ("перенеси лабу на 2 дня", "update_tasks", "Изменить задачу: Лабораторная 1", ["Срок: пн, 25 января → ср, 27 января"]),
        ("перенеси дз 3 на четверг в 16:00", "edit_plan", "Перенести в плане: ДЗ 3", ["Завтра, 14:00–15:00 → чт, 21 января, 16:00–17:00"]),
        ("перенеси срок дз 3 на неделю", "update_tasks", "Изменить задачу: ДЗ 3", ["Срок: пт, 22 января → пт, 29 января"]),
        ("перенеси врача на четверг", "update_event", "Изменить событие: Врач", ["ср, 20 января, 15:00–16:00 → чт, 21 января, 15:00–16:00"]),
        ("move врач to friday 11:00", "update_event", "Изменить событие: Врач", ["ср, 20 января, 15:00–16:00 → пт, 22 января, 11:00–12:00"]),
        ("напомни позвонить маме завтра в 19:00", "add_reminder", "Напомнить: Позвонить маме", ["Завтра, 19:00"]),
        ("напомни завтра вечером позвонить врачу", "add_reminder", "Напомнить: Позвонить врачу", ["Завтра, 19:00"]),
        ("напомни про дз 3 за день", "add_reminder", "Напомнить: ДЗ 3", None),
        ("remind me to call mom tomorrow at 19:00", "add_reminder", "Напомнить: Call mom", ["Завтра, 19:00"]),
        ("удали купить тетрадь", "delete_tasks", "Удалить задачу: Купить тетрадь", []),
        ("отмени врача", "delete_event", "Отменить событие: Врач", ["ср, 20 января, 15:00–16:00"]),
    ],
)  # fmt: skip
def test_changes_become_cards(desk, words, tool, title, lines):
    out = desk.proposes(words)
    assert out[:2] == (tool, title) and (lines is None or out[2] == lines), out


@pytest.mark.parametrize("words", ["собери план на неделю", "Распланируй неделю", "составь мне план", "build my plan for this week", "plan my week", "почини план"])
def test_plan(desk, words):
    tool, title, lines = desk.proposes(words)
    assert tool == "build_plan" and title and lines


def test_applying_and_undoing_from_the_card(desk):
    _, [card] = desk("отметь дз 3 готовым")
    assert "нечего отменять" in desk("отмени")[0]
    assert desk.api.post_(f"/api/assistant/actions/{card['id']}/approve")["status"] == "applied"
    assert "Отметить готовым: ДЗ 3" in desk("отмени последнее")[0]
    assert desk.api.post_(f"/api/assistant/actions/{card['id']}/undo")["status"] == "undone"
    assert desk.api.get_(f"/api/tasks/{desk.ids['task']}")["status"] == "todo"


def test_the_screen_gives_this_a_meaning(desk):
    assert desk.proposes("отметь это готовым", task_id=desk.ids["task"])[1] == "Отметить готовым: ДЗ 3"
    assert desk.proposes("готово", task_id=desk.ids["task"])[1] == "Отметить готовым: ДЗ 3"
    assert desk.proposes("перенеси это на субботу", task_id=desk.ids["task"])[0] == "update_tasks"
    assert "Уточните" in desk("отметь это готовым")[0]


def test_guesses_always_ask(desk):
    desk.api.patch_("/api/me/preferences", {"assistant": {"approvals": "auto_safe"}})
    _, [clear] = desk("добавь купить молоко завтра")
    _, [guess] = desk("сдать реферат в пятницу 18:00")
    assert clear["status"] == "applied" and guess["status"] == "pending" and guess["preview"]["title"] == "Новая задача: Сдать реферат"


def test_unclear_names_lead_to_a_question(desk):
    desk.api.post_("/api/tasks", {"title": "ДЗ 4", "due_date": "2027-01-29"})
    said, cards = desk("отметь дз готовым")
    assert said.startswith("Под «дз» подходит несколько вариантов") and "- ДЗ 3 · Математический анализ · 2027-01-22" in said and not cards
    said, cards = desk("удали курсовую по истории")
    assert "найти не получилось" in said and not cards
    assert desk("напомни позвонить врачу")[0].startswith("Когда напомнить?") and desk("перенеси врача")[0].startswith("Куда перенести?")
    assert "уже прошло" in desk("напомни позвонить сегодня в 7:00")[0]


# --- the rest --------------------------------------------------------------------------------------


@pytest.mark.parametrize("words", ["посоветуй фильм", "почему небо голубое?", "ыыы", "tell me a joke"])
def test_unknown_requests_get_examples(desk, words):
    said, cards = desk(words)
    assert "Не получилось понять запрос" in said and 3 <= said.count("\n- ") <= 4 and not cards
    assert "MATH 162" in said


def test_examples_fit_the_screen_and_work(desk):
    said, _ = desk("что ты умеешь?", task_id=desk.ids["task"])
    assert "- Перенеси ДЗ 3 на завтра" in said and "- Отметь ДЗ 3 готовым" in said
    for context in ({}, {"task_id": desk.ids["task"]}, {"course_id": desk.ids["course"]}):
        for locale in ("ru", "en"):
            desk.api.patch_("/api/me/preferences", {"locale": locale})
            help_, _ = desk("help", **context)
            phrases = [line[2:] for line in help_.splitlines() if line.startswith("- ")]
            assert 3 <= len(phrases) <= 4
            for phrase in phrases:
                said, _ = desk(phrase, **context)
                assert "Не получилось" not in said and "not understood" not in said, phrase


def test_titles_are_not_formatting(desk):
    desk.api.post_("/api/tasks", {"title": "**Важно** [x](javascript:1)", "due_date": "2027-01-18"})
    assert r"\*\*Важно\*\* \[x\](javascript:1)" in desk("что сегодня")[0]
