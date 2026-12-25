"""Documents that the rules did not fully understand can be read again by the user's language model."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from test_assistant_fakes import ai, claude, claude_error, forget, server, text

from orbit.modules.imports import ai as ai_reading
from orbit.modules.imports.schemas import OutlineDraft

__all__ = ["ai", "forget", "server"]

UNCLEAR = """MKT 301 Consumer Behaviour
Dr. Aliya Serik, spring semester, 18 January to 14 May 2027

There is a lot of writing in this class. Your field diary closes on the twelfth of March, and the
team presentation happens in the slot after Nauryz, on 26 March. Half of the grade is the diary,
the other half is the presentation.
"""
READING = {
    "title": "Consumer Behaviour", "code": "MKT 301", "instructor": "Dr. Aliya Serik", "term_start": "2027-01-18", "term_end": "2027-05-14",
    "components": [{"name": "Field diary", "weight": 50}, {"name": "Team presentation", "weight": 50}],
    "items": [
        {"title": "Field diary", "kind": "assignment", "due_date": "2027-03-12", "component": "Field diary",
         "source": "Your field diary closes on the twelfth of March"},
        {"title": "Team presentation", "kind": "presentation", "due_date": "2027-03-26", "component": "Team presentation",
         "source": "team presentation happens in the slot after Nauryz, on 26 March"},
        {"title": "Final exam", "kind": "exam", "due_date": "2027-05-20", "component": "", "source": "The final exam is on 20 May"},
    ],
}  # fmt: skip
CLEAR = """CSCI 150 Programming
Spring 2027: 18 January 2027 - 14 May 2027

Grading: Homework 40%, Midterm 25%, Final exam 35%

Homework 1 due 5 February 2027
Homework 2 due 5 March 2027
Midterm exam: 12 March 2027, 10:00
Final exam: 12 May 2027, 09:00
"""


def parse(api, *documents: str) -> list[dict]:
    files = [("files", (f"syllabus-{i}.txt", d.encode(), "text/plain")) for i, d in enumerate(documents)]
    r = api.post("/api/imports/parse", files=files, data={"kind": "syllabus"})
    assert r.status_code == 200, r.text
    return r.json()


def test_only_unclear_documents_are_read_by_the_model(api, ai):
    ai.reply(claude(text(json.dumps(READING))))
    unclear, clear = parse(api, UNCLEAR, CLEAR)
    assert len(ai.requests) == 1 and "field diary closes" in ai.last_user_text()
    assert (unclear["method"], clear["method"]) == ("ai", "rules")
    draft = unclear["draft"]
    assert draft["course"]["title"] == "Consumer Behaviour" and [c["weight"] for c in draft["components"]] == [50, 50]
    items = {i["title"]: i for i in draft["items"]}
    names = {c["key"]: c["name"] for c in draft["components"]}
    assert items["Field diary"]["due_date"] == "2027-03-12" and names[items["Field diary"]["component_key"]] == "Field diary"
    assert items["Field diary"]["confidence"] > 0.8 and items["Team presentation"]["confidence"] > 0.8
    assert items["Final exam"]["confidence"] < 0.7, "a line that is not in the document has to be looked at"
    assert not any(w["code"] in ("no_dates", "ambiguous_dates") for w in draft["warnings"])
    api.post_(f"/api/imports/{unclear['id']}/apply")


@pytest.mark.parametrize("reply", [claude_error(529, "overloaded_error"), claude(text("I cannot do that")), claude(text('{"items": "none"}'))])
def test_the_rules_stay_when_the_model_fails(api, ai, reply):
    ai.reply(reply, reply, reply)
    (row,) = parse(api, UNCLEAR)
    assert row["status"] == "draft" and row["method"] == "rules" and row["draft"]["kind"] == "syllabus"


def test_documents_stay_at_home_when_the_user_says_so(api, ai):
    api.patch_("/api/me/preferences", {"assistant": {"use_for_imports": False}})
    (row,) = parse(api, UNCLEAR)
    assert row["method"] == "rules" and not ai.requests
    ai.reply(claude(text(json.dumps(READING))))
    better = api.post_(f"/api/imports/{row['id']}/improve")
    assert better["method"] == "ai" and len(better["draft"]["items"]) >= 3
    ai.reply(claude_error(401, "authentication_error"))
    r = api.post(f"/api/imports/{row['id']}/improve")
    assert r.status_code == 502 and r.json()["error"]["code"] == "ai_auth"


def test_asking_without_a_model_says_why(api):
    (row,) = parse(api, UNCLEAR)
    r = api.post(f"/api/imports/{row['id']}/improve")
    assert r.status_code == 422 and r.json()["error"]["code"] == "ai_key_missing"


def test_order_of_steps_survives_the_model():
    def outline(*steps):
        return OutlineDraft.model_validate({"kind": "roadmap", "title": "Go", "stages": [{"key": "s0", "title": "Основы", "steps": list(steps)}]})

    old = outline({"key": "a", "title": "Синтаксис"}, {"key": "b", "title": "Горутины", "depends_on": ["a"]})
    new = SimpleNamespace(
        title="", summary="", target_date=None,
        stages=[SimpleNamespace(title="Основы", due_date=None, steps=[
            SimpleNamespace(title=x, notes="", done=False, due_date=None, estimate_min=None, links=[]) for x in ("Установка", "Синтаксис", "Горутины")
        ])],
    )  # fmt: skip
    steps = ai_reading._merge_outline(old, new, ai_reading._Quotes("Go")).stages[0].steps
    assert [(s.title, s.depends_on) for s in steps] == [("Установка", []), ("Синтаксис", []), ("Горутины", ["s0t1"])]


def test_a_practice_in_every_stage_keeps_its_own_place():
    """Three steps of the same name, each after the theory of its stage. Taken for one another they would block each other for ever."""
    def stage(i: int) -> dict:
        after = [f"p{i - 1}"] if i else []
        steps = [{"key": f"t{i}", "title": f"Теория {i}", "depends_on": after}, {"key": f"p{i}", "title": "Практика", "depends_on": [f"t{i}"]}]
        return {"key": f"s{i}", "title": f"Этап {i}", "steps": steps}

    def step(title: str) -> SimpleNamespace:
        return SimpleNamespace(title=title, notes="", done=False, due_date=None, estimate_min=None, links=[])

    old = OutlineDraft.model_validate({"kind": "roadmap", "title": "Go", "stages": [stage(i) for i in range(3)]})

    def read(*names: str) -> list[tuple[str, list[str]]]:
        stages = [SimpleNamespace(title=name, due_date=None, steps=[step(f"Теория {i}"), step("Практика")]) for i, name in enumerate(names)]
        draft = ai_reading._merge_outline(old, SimpleNamespace(title="", summary="", target_date=None, stages=stages), ai_reading._Quotes("Go"))
        return [(s.key, s.depends_on) for stage in draft.stages for s in stage.steps]

    chain = [("s0t0", []), ("s0t1", ["s0t0"]), ("s1t0", ["s0t1"]), ("s1t1", ["s1t0"]), ("s2t0", ["s1t1"]), ("s2t1", ["s2t0"])]
    assert read("Этап 0", "Этап 1", "Этап 2") == chain
    # Under other names nobody can tell the practices apart, so nothing waits for the wrong one.
    assert all(not after or after[0].endswith("t0") for _, after in read("Начало", "Середина", "Конец"))
