"""Import screen journeys through HTTP: parse, edit, apply, combine, undo."""

from __future__ import annotations

import io
import json
import time
import uuid
import zipfile
from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest
from conftest import SAMPLES, signup
from docx import Document
from docx.oxml import parse_xml
from import_snippets import ALL, EXPECTED, FORMULAS, KAZAKH_TIMETABLE, RU_FORMULA, summary, word_file

from orbit.modules.imports.classify import classify
from orbit.modules.imports.extract import extract, read_source
from orbit.modules.imports.outline import parse_outline
from orbit.modules.imports.syllabus import parse_syllabus
from orbit.modules.imports.timetable import parse_timetable

TZ = ZoneInfo("Asia/Almaty")
SYLLABI = (
    "syllabus-data-structures.pdf",
    "syllabus-calculus.docx",
    "syllabus-physics.pdf",
    "syllabus-academic-writing.md",
    "syllabus-probability.txt",
)


def upload(api, *names, **data):
    files = [("files", (n, (SAMPLES / n).read_bytes())) for n in names]
    return api.ok("POST", "/api/imports/parse", files=files, data=data)


def paste(api, text, **data):
    return api.ok("POST", "/api/imports/parse", data={"text": text, **data})[0]


def apply(api, row):
    return api.post_(f"/api/imports/{row['id']}/apply")


def events(api, start="2027-01-18", end="2027-01-25"):
    return api.get_("/api/events", params={"start": f"{start}T00:00:00+05:00", "end": f"{end}T00:00:00+05:00"})


def workspace(api) -> dict[str, int]:
    return {
        "courses": len(api.get_("/api/courses")),
        "tasks": len(api.get_("/api/tasks")),
        "terms": len(api.get_("/api/terms")),
        "projects": len(api.get_("/api/projects")),
        "materials": len(api.get_("/api/materials")),
        "events": len(events(api, "2027-01-18", "2027-06-01")),
    }


# --- parsing ---------------------------------------------------------------------------------------


def test_a_semester_of_documents_is_recognised(api):
    rows = upload(api, *SYLLABI, "timetable.xlsx", "timetable.ics", "roadmap-backend.md", "project-qadam.md")
    assert [r["kind"] for r in rows] == ["syllabus"] * 5 + ["timetable"] * 2 + ["roadmap", "project"]
    assert all(r["status"] == "draft" and r["error"] is None and r["method"] == "rules" for r in rows)
    assert rows[0]["counts"] == {"items": 15, "components": 6, "classes": 2, "outline": 14, "materials": 3}
    assert rows[5]["counts"] == {"entries": 13, "courses": 6}
    assert rows[7]["counts"]["steps"] == 29 and rows[8]["counts"]["stages"] == 5
    listed = api.get_("/api/imports")
    assert len(listed) == 9 and all(r["draft"] is None and r["counts"] for r in listed)
    assert api.get_(f"/api/imports/{rows[0]['id']}")["draft"] == rows[0]["draft"]


def test_one_bad_file_does_not_stop_the_others(api):
    bomb = io.BytesIO()
    with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("word/document.xml", b"0" * 30_000_000)
    files = [
        ("files", ("broken.pdf", b"%PDF-1.7 nothing useful")),
        ("files", ("photo.heic", b"\x00\x01\x02binary")),
        ("files", ("bomb.docx", bomb.getvalue())),
        ("files", ("empty.txt", b"   ")),
        ("files", ("syllabus.txt", RU_FORMULA.encode("cp1251"))),
    ]
    rows = api.ok("POST", "/api/imports/parse", files=files)
    assert [r["error"] for r in rows] == ["unreadable_file", "unsupported_file", "unreadable_file", "unreadable_file", None]
    assert [r["status"] for r in rows] == ["failed"] * 4 + ["draft"]
    assert rows[4]["draft"]["course"]["title"] == "Операционные системы"
    assert api.post(f"/api/imports/{rows[0]['id']}/apply").status_code == 409


def test_scanned_pdf_is_named_as_such(api):
    from reportlab.pdfgen import canvas

    buffer = io.BytesIO()
    page = canvas.Canvas(buffer)
    page.rect(100, 100, 300, 300, fill=1)
    page.showPage()
    page.save()
    row = api.ok("POST", "/api/imports/parse", files=[("files", ("scan.pdf", buffer.getvalue()))])[0]
    assert row["error"] == "scanned_pdf"


def test_large_and_missing_input(api, monkeypatch):
    from orbit.core.config import settings

    assert api.post("/api/imports/parse", data={"text": "  "}).status_code == 422
    monkeypatch.setattr(settings(), "max_upload_mb", 1)
    files = [("files", ("big.txt", b"a" * (1024 * 1024 + 5))), ("files", ("ok.md", b"# Notes\n\nSome text."))]
    rows = api.ok("POST", "/api/imports/parse", files=files)
    assert [r["error"] for r in rows] == ["file_too_large", None]


def test_same_document_can_be_read_as_another_kind(api):
    row = upload(api, "project-qadam.md")[0]
    roadmap = api.patch_(f"/api/imports/{row['id']}", {"kind": "roadmap"})
    assert roadmap["kind"] == "roadmap" and roadmap["draft"]["kind"] == "roadmap"
    assert roadmap["counts"] == row["counts"]
    notes = api.patch_(f"/api/imports/{row['id']}", {"kind": "notes"})
    assert notes["draft"]["title"].startswith("Qadam") and "Прототип" in notes["draft"]["markdown"]
    # Tables survive the round trip through the stored text.
    dsa = upload(api, "syllabus-data-structures.pdf")[0]
    again = api.patch_(f"/api/imports/{dsa['id']}", {"kind": "syllabus"})
    assert again["draft"]["items"] == dsa["draft"]["items"]
    assert again["draft"]["components"] == dsa["draft"]["components"]


# --- applying --------------------------------------------------------------------------------------


def test_applied_syllabus_fills_the_course(api):
    api.post_("/api/areas", {"name": "Здоровье", "icon": "heart"})
    area = api.post_("/api/areas", {"name": "Университет", "icon": "book"})
    row = apply(api, upload(api, "syllabus-data-structures.pdf")[0])
    assert row["status"] == "applied" and row["result"]["created"]["tasks"] == 15
    detail = api.get_(f"/api/courses/{row['result']['course_ids'][0]}")
    course = detail["course"]
    assert (course["title"], course["code"], course["credits"]) == ("Data Structures and Algorithms", "CSCI 235", 8.0)
    assert course["area_id"] == area["id"] and course["outline"][0]["week"] == 1 and len(course["outline"]) == 14
    assert {c["name"]: (c["weight"], c["drop_lowest"]) for c in course["components"]}["Homework"] == (25.0, 1)
    exam = next(t for t in detail["tasks"] if t["title"] == "Final exam")
    assert (exam["kind"], exam["due_date"], exam["due_time"], exam["duration_min"]) == ("exam", "2027-05-05", "10:00:00", 120)
    homework = next(t for t in detail["tasks"] if t["title"].startswith("HW1"))
    assert homework["component_id"] and homework["estimate_min"] is None and homework["max_score"] == 50
    assert [(c["weekdays"], c["start"], c["end"], c["location"]) for c in detail["classes"]] == [
        ([1, 3], "09:00", "10:15", "7.210"),
        ([5], "10:30", "11:45", "7.422"),
    ]
    term = api.get_("/api/terms")[0]
    assert (term["start_date"], term["end_date"]) == ("2027-01-18", "2027-04-30")
    assert {b["start"] for b in term["breaks"]} == {"2027-03-08", "2027-03-22"}


def test_classes_repeat_in_local_time_until_the_end_of_teaching(api):
    apply(api, upload(api, "syllabus-data-structures.pdf")[0])
    classes = [e for e in events(api, "2027-01-18", "2027-06-01") if e["kind"] == "class"]
    starts = [datetime.fromisoformat(e["start_at"]).astimezone(TZ) for e in classes]
    assert (starts[0].isoformat(), starts[-1].isoformat()) == ("2027-01-18T09:00:00+05:00", "2027-04-30T10:30:00+05:00")
    days = {s.date().isoformat() for s in starts}
    assert not days & {"2027-03-08", "2027-03-22", "2027-03-24", "2027-03-26"}, "breaks and holidays are free"
    assert len(starts) == 15 * 3 - 4
    assert classes[0]["rrule"].startswith("FREQ=WEEKLY;BYDAY=MO,WE;UNTIL=20270430T185959Z")


@pytest.mark.parametrize("order", ["syllabi_first", "timetable_first", "together"])
@pytest.mark.parametrize("timetable", ["timetable.xlsx", "timetable.ics"])
def test_timetable_and_syllabi_describe_the_same_courses(api, order, timetable):
    if order == "together":
        rows = upload(api, timetable, *SYLLABI)
        done = api.post_("/api/imports/apply-all", {"ids": [r["id"] for r in rows]})
        assert [r["id"] for r in done] == [r["id"] for r in rows] and {r["status"] for r in done} == {"applied"}
    else:
        names = [*SYLLABI, timetable] if order == "syllabi_first" else [timetable, *SYLLABI]
        for name in names:
            apply(api, upload(api, name)[0])
    courses = {c["title"]: c for c in api.get_("/api/courses")}
    assert set(courses) == {
        "Data Structures and Algorithms", "Математический анализ II", "Физика II", "Физическая культура",
        "Теория вероятностей и математическая статистика", "Academic Writing — Histories of Kazakhstan",
    }  # fmt: skip
    assert courses["Математический анализ II"]["code"] == "MATH 162"
    assert courses["Математический анализ II"]["instructor"] == "Ахметова Гульнара Кайратовна" or order == "timetable_first"
    assert len({c["term_id"] for c in courses.values()}) == 1 and len(api.get_("/api/terms")) == 1
    week = [(e["title"], datetime.fromisoformat(e["start_at"]).astimezone(TZ)) for e in events(api)]
    slots = [(s.isoweekday(), s.strftime("%H:%M")) for _, s in week]
    assert len(slots) == len(set(slots)) == 17, sorted(slots)
    assert not any(t.startswith("Мат. анализ") for t, _ in week)


def test_reapplying_a_newer_syllabus_moves_deadlines(api):
    first = paste(api, RU_FORMULA)
    apply(api, first)
    before = workspace(api)
    second = paste(api, RU_FORMULA.replace("08.02", "10.02"))
    assert second["draft"]["match_course_id"] == api.get_("/api/courses")[0]["id"]
    done = apply(api, second)
    assert workspace(api) == before and done["result"]["created"] == {}
    lab = next(t for t in api.get_("/api/tasks") if t["title"].startswith("Лаб 1"))
    assert lab["due_date"] == "2027-02-10"
    api.post_(f"/api/imports/{second['id']}/undo")
    lab = next(t for t in api.get_("/api/tasks") if t["title"].startswith("Лаб 1"))
    assert lab["due_date"] == "2027-02-08", "undo restores what a later import changed"


def test_roadmap_becomes_a_map_of_steps(api):
    row = apply(api, upload(api, "roadmap-backend.md")[0])
    detail = api.get_(f"/api/projects/{row['result']['project_id']}")
    project, tasks = detail["project"], detail["tasks"]
    assert (project["kind"], project["view"], project["weekly_min"], project["due_date"]) == ("roadmap", "map", 480, "2027-07-31")
    assert [c["name"] for c in project["columns"]] == ["К работе", "В работе", "Готово"]
    assert len(detail["milestones"]) == 6 and len(tasks) == 29 and {t["kind"] for t in tasks} == {"step"}
    assert [t["title"] for t in tasks if t["status"] == "done"] == [
        "Повторить типы данных, функции, исключения", "Классы и протоколы, dataclasses", "Git: ветки, merge, rebase, pull request",
    ]  # fmt: skip
    api_step = next(t for t in tasks if t["title"].startswith("Учебный проект"))
    assert len(api_step["depends_on"]) == 2 and api_step["blocked"] and api_step["estimate_min"] == 960
    http = next(t for t in tasks if t["title"].startswith("HTTP: методы"))
    links = api.get_("/api/materials", params={"task_id": http["id"]})
    assert [(m["title"], m["url"]) for m in links] == [("MDN: HTTP", "https://developer.mozilla.org/ru/docs/Web/HTTP")]


def test_project_uses_the_language_of_the_user():
    api = signup("kate@example.com", locale="en")
    row = apply(api, upload(api, "project-qadam.md")[0])
    detail = api.get_(f"/api/projects/{row['result']['project_id']}")
    assert detail["project"]["view"] == "board" and detail["project"]["due_date"] == "2027-05-28"
    assert [c["name"] for c in detail["project"]["columns"]] == ["To do", "In progress", "Done"]
    assert {t["kind"] for t in detail["tasks"]} == {"task"} and len(detail["milestones"]) == 5
    # «Qadam — приложение для …»: the name is short, what it is goes to the summary
    assert detail["project"]["title"] == "Qadam" and detail["project"]["summary"]


def test_a_named_week_is_not_a_doubt(api):
    [row] = upload(api, "syllabus-academic-writing.md")
    items = {i["title"]: i for i in row["draft"]["items"]}
    analysis = items["Source analysis"]
    # "due Week 4" with "Friday at 18:00 of the week shown" elsewhere: as good as a date
    assert (analysis["due_date"], analysis["due_time"]) == ("2027-02-12", "18:00:00")
    assert analysis["confidence"] >= 0.65 and not analysis["by_week"]
    assert all(i["by_week"] for i in items.values() if i["kind"] == "reading" and i["due_date"])


def equation(inner: str, *, own_line: bool = False) -> str:
    math = f'<m:oMath xmlns:m="{MATH}">{inner}</m:oMath>'
    return f'<m:oMathPara xmlns:m="{MATH}">{math}</m:oMathPara>' if own_line else math


MATH = "http://schemas.openxmlformats.org/officeDocument/2006/math"
WORD = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def r(text: str) -> str:
    return f"<m:r><m:t>{text}</m:t></m:r>"


def test_equations_of_word_notes_become_latex(api):
    square = f"<m:sSup><m:e>{r('r')}</m:e><m:sup>{r('2')}</m:sup></m:sSup>"
    coulomb = f"{r('F=k∙')}<m:f><m:num>{r('q')}</m:num><m:den>{square}</m:den></m:f>"
    basel = (
        f'<m:nary><m:naryPr><m:chr m:val="∑"/></m:naryPr><m:sub>{r("n=1")}</m:sub><m:sup>{r("∞")}</m:sup><m:e><m:rad><m:radPr><m:degHide m:val="1"/></m:radPr>'
        f"<m:deg/><m:e>{r('n')}</m:e></m:rad></m:e></m:nary>{r('=')}<m:d><m:e><m:func><m:fName>{r('sin')}</m:fName><m:e>{r('x')}</m:e></m:func></m:e></m:d>"
    )
    document = Document()
    document.add_heading("Электростатика", 1)
    for before, math, after in (("Закон Кулона: ", equation(coulomb), ", где q — заряд."), ("- напряжённость ", equation(square), ""), ("", equation(basel, own_line=True), "")):
        p = document.add_paragraph()
        for part in (before, math, after):
            if part.startswith("<"):
                p._p.append(parse_xml(part))
            elif part:
                p._p.append(parse_xml(f'<w:r xmlns:w="{WORD}"><w:t xml:space="preserve">{part}</w:t></w:r>'))
    stream = io.BytesIO()
    document.save(stream)
    [row] = api.ok("POST", "/api/imports/parse", files=[("files", ("Лекция.docx", stream.getvalue()))], data={"kind": "notes"})
    text = row["draft"]["markdown"]
    assert r"Закон Кулона: $F=k\cdot \frac{q}{r^{2}}$, где q — заряд." in text
    assert "- напряжённость $r^{2}$" in text
    assert r"$$\sum_{n=1}^{∞} \sqrt{n} =\left( \sin x \right)$$" in text
    page = api.get_(f"/api/pages/{apply(api, row)['result']['page_id']}")
    assert r"$F=k\\cdot \\frac{q}{r^{2}}$" in json.dumps(page["content"], ensure_ascii=False), "the page keeps the formula as it is"
    # Parsers of grading schemes keep reading plain text.
    assert "$" not in extract("x.docx", stream.getvalue()).text and "(q)/r2" in extract("x.docx", stream.getvalue()).text


def word(*paragraphs: tuple[str, ...]) -> bytes:
    document = Document()
    for parts in paragraphs:
        p = document.add_paragraph()
        for part in parts:
            p._p.append(parse_xml(part if part.startswith("<") else f'<w:r xmlns:w="{WORD}"><w:t xml:space="preserve">{part}</w:t></w:r>'))
    stream = io.BytesIO()
    document.save(stream)
    return stream.getvalue()


def test_another_kind_and_back_keeps_the_formulas(api):
    data = word(("Лекция 3. Электростатика",), ("Поле точечного заряда убывает как ", equation(f"<m:sSup><m:e>{r('r')}</m:e><m:sup>{r('2')}</m:sup></m:sSup>"), "."))
    [row] = api.ok("POST", "/api/imports/parse", files=[("files", ("Лекция.docx", data))], data={"kind": "roadmap"})
    for kind in ("notes", "roadmap", "notes"):
        row = api.patch_(f"/api/imports/{row['id']}", {"kind": kind})
    assert "убывает как $r^{2}$." in row["draft"]["markdown"]


def test_a_system_of_equations_and_formulas_next_to_digits(api):
    plain = "<m:r><m:rPr><m:nor/></m:rPr><m:t>&amp;если x</m:t></m:r>"
    system = f"<m:d><m:dPr><m:begChr m:val=\"{{\"/><m:endChr m:val=\"\"/></m:dPr><m:e><m:eqArr><m:e>{r('x+y&amp;=3')}</m:e><m:e>{r('x')}{plain}{r('&gt;0')}</m:e></m:eqArr></m:e></m:d>"
    data = word(("Лекция 4. Системы уравнений",), ("Система: ", equation(system)), ("Площадь 2", equation(r("π")), "3 раза"))
    [row] = api.ok("POST", "/api/imports/parse", files=[("files", ("Лекция.docx", data))], data={"kind": "notes"})
    text = row["draft"]["markdown"]
    assert r"$\left\{ \begin{aligned} x+y & =3 \\ x & \text{если x}>0 \end{aligned} \right.$" in text, text
    assert "Площадь 2 $π$ 3 раза" in text, "with a digit beside it a dollar sign would be money"


def test_notes_become_a_page(api):
    row = paste(api, "# Лекция 3\n\n## Пределы\n\n- первый замечательный предел\n- второй\n", kind="notes")
    done = apply(api, row)
    page = api.get_(f"/api/pages/{done['result']['page_id']}")
    assert page["title"] == "Лекция 3" and "первый замечательный предел" in str(page["content"])


def test_edited_draft_is_what_gets_applied(api):
    row = paste(api, RU_FORMULA)
    draft = row["draft"]
    draft["course"]["title"] = "ОС"
    draft["items"][0]["title"] = "Лаба про процессы"
    for item in draft["items"][1:]:
        item["include"] = False
    saved = api.patch_(f"/api/imports/{row['id']}", {"draft": draft})
    assert saved["draft"]["course"]["title"] == "ОС" and saved["counts"]["items"] == 1
    apply(api, row)
    assert [t["title"] for t in api.get_("/api/tasks")] == ["Лаба про процессы"]
    assert api.patch(f"/api/imports/{row['id']}", json={"draft": draft}).status_code == 409
    broken = {**draft, "components": [{"key": "c1", "name": "", "weight": -4}]}
    other = paste(api, RU_FORMULA)
    assert api.patch(f"/api/imports/{other['id']}", json={"draft": broken}).status_code == 422


def test_script_links_never_reach_the_workspace(api):
    row = paste(api, "# План\n\n## Этап 1\n- [ ] Шаг\n  - [ссылка](javascript:alert(1))\n  - [сайт](https://a.example)\n- [ ] Два\n", kind="roadmap")
    urls = [r["url"] for s in row["draft"]["stages"] for t in s["steps"] for r in t["resources"]]
    assert urls == ["https://a.example"]


# --- undo ------------------------------------------------------------------------------------------


def test_undo_removes_everything_the_import_created(api):
    empty = workspace(api)
    rows = upload(api, *SYLLABI, "timetable.xlsx", "roadmap-backend.md")
    api.post_("/api/imports/apply-all", {"ids": [r["id"] for r in rows]})
    assert workspace(api)["tasks"] > 80
    for row in rows:
        undone = api.post_(f"/api/imports/{row['id']}/undo")
        assert undone["status"] == "undone"
    assert workspace(api) == empty
    assert api.post(f"/api/imports/{rows[0]['id']}/undo").status_code == 409
    assert apply(api, rows[0])["status"] == "applied", "an undone draft can be applied again"


def test_undo_keeps_what_the_user_added(api):
    row = apply(api, upload(api, "syllabus-calculus.docx")[0])
    course = row["result"]["course_ids"][0]
    mine = api.post_("/api/tasks", {"title": "Спросить про пересдачу", "course_id": course})
    undone = api.post_(f"/api/imports/{row['id']}/undo")
    assert undone["result"]["kept"] == {"courses": 1, "terms": 1}
    assert [t["id"] for t in api.get_("/api/tasks")] == [mine["id"]]
    detail = api.get_(f"/api/courses/{course}")
    assert detail["classes"] == [] and detail["materials"] == [] and detail["course"]["components"] == []


def test_undo_keeps_finished_work(api):
    """The button is still there in May, when half of the tasks carry grades."""
    row = apply(api, upload(api, "syllabus-calculus.docx")[0])
    course = row["result"]["course_ids"][0]
    graded, spent, *rest = api.get_("/api/tasks", params={"course_id": course})
    api.post_(f"/api/tasks/{graded['id']}/complete")
    api.patch_(f"/api/tasks/{graded['id']}", {"score": 90, "max_score": 100})
    api.post_("/api/time", {"task_id": spent["id"], "minutes": 30})
    undone = api.post_(f"/api/imports/{row['id']}/undo")
    assert rest and undone["result"]["kept"]["tasks"] == 2 and undone["result"]["kept"]["courses"] == 1
    left = {t["id"]: t for t in api.get_("/api/tasks", params={"status": "all"})}
    assert set(left) == {graded["id"], spent["id"]} and left[spent["id"]]["spent_min"] == 30
    assert api.get_(f"/api/courses/{course}")["course"]["grade"]["current"] == 90


def test_undoing_one_of_two_documents_keeps_the_shared_course(api):
    syllabus = apply(api, upload(api, "syllabus-calculus.docx")[0])
    timetable = apply(api, upload(api, "timetable.xlsx")[0])
    api.post_(f"/api/imports/{syllabus['id']}/undo")
    titles = {c["title"] for c in api.get_("/api/courses")}
    assert "Data Structures and Algorithms" in titles
    api.post_(f"/api/imports/{timetable['id']}/undo")
    assert events(api) == [] and api.get_("/api/courses") == [] and api.get_("/api/terms") == []


def test_apply_all_is_one_change(api):
    rows = upload(api, "syllabus-physics.pdf", "roadmap-backend.md")
    ids = [rows[0]["id"], rows[1]["id"], str(uuid.uuid4())]
    assert api.post("/api/imports/apply-all", json={"ids": ids}).status_code == 404
    assert api.get_("/api/courses") == [] and api.get_("/api/projects") == []
    assert {r["status"] for r in api.get_("/api/imports")} == {"draft"}


def test_discard(api):
    row = upload(api, "roadmap-backend.md")[0]
    assert len(api.get_("/api/files")["items"]) == 1
    api.delete_(f"/api/imports/{row['id']}")
    assert api.get_("/api/imports") == [] and api.get_("/api/files")["items"] == []
    assert api.post(f"/api/imports/{row['id']}/apply").status_code == 409


# --- people ----------------------------------------------------------------------------------------


def test_imports_are_private(api, stranger):
    row = upload(api, "syllabus-physics.pdf")[0]
    applied = apply(api, row)
    course = applied["result"]["course_ids"][0]
    for method, url, body in (
        ("GET", f"/api/imports/{row['id']}", None),
        ("PATCH", f"/api/imports/{row['id']}", {"kind": "notes"}),
        ("POST", f"/api/imports/{row['id']}/apply", None),
        ("POST", f"/api/imports/{row['id']}/undo", None),
        ("DELETE", f"/api/imports/{row['id']}", None),
        ("POST", "/api/imports/apply-all", {"ids": [row["id"]]}),
    ):
        assert stranger.request(method, url, json=body).status_code == 404, (method, url)
    assert stranger.get_("/api/imports") == []
    # Someone else's course id in a draft is ignored rather than followed.
    foreign = upload(stranger, "syllabus-physics.pdf")[0]
    assert foreign["draft"]["match_course_id"] is None
    foreign["draft"]["match_course_id"] = course
    stranger.patch_(f"/api/imports/{foreign['id']}", {"draft": foreign["draft"]})
    done = apply(stranger, foreign)
    assert done["result"]["course_ids"] != [course] and len(api.get_(f"/api/courses/{course}")["tasks"]) == 14


# --- sample workspace ------------------------------------------------------------------------------


@pytest.mark.parametrize("now", ["2027-01-18T08:00:00+05:00", "2026-07-15T21:30:00+05:00", "2028-10-29T10:00:00+05:00"])
def test_sample_workspace_is_lived_in_and_removable(now):
    api = signup("sample@example.com", now=now)
    today = datetime.fromisoformat(now).date()
    mine = api.post_("/api/courses", {"title": "Физика II", "code": "PHYS 162"})
    empty = workspace(api)
    out = api.post_("/api/imports/sample")
    assert api.get_("/api/imports/sample") == {"active": True}
    assert len(out["course_ids"]) == 6 and mine["id"] not in out["course_ids"] and len(out["project_ids"]) == 2
    assert api.post("/api/imports/sample").status_code == 409

    term = api.get_("/api/terms")[0]
    start = datetime.fromisoformat(term["start_date"]).date()
    assert start.isoweekday() == 1 and 21 <= (today - start).days < 28
    dsa = next(c for c in api.get_("/api/courses") if c["code"] == "CSCI 235")
    detail = api.get_(f"/api/courses/{dsa['id']}")
    homework = next(t for t in detail["tasks"] if t["title"].startswith("HW1"))
    assert datetime.fromisoformat(homework["due_date"]).isoweekday() == 3, "weekdays survive the shift"
    assert dsa["grade"]["current"] and detail["course"]["outline"][0]["done"]
    past = [t for t in api.get_("/api/tasks") if t["due_date"] and t["due_date"] < today.isoformat() and t["status"] == "todo"]
    assert len(past) <= 1
    assert len(api.get_("/api/habits")) == 3 and len(api.get_("/api/goals")) == 1
    assert api.get_("/api/pages/tree") or api.get_("/api/pages")

    api.delete_("/api/imports/sample")
    api.delete_("/api/imports/sample")
    assert workspace(api) == empty and [c["id"] for c in api.get_("/api/courses")] == [mine["id"]]
    assert api.get_("/api/habits") == [] and api.get_("/api/goals") == [] and api.get_("/api/areas") == []
    assert api.get_("/api/imports") == [] and api.get_("/api/files")["items"] == []
    assert api.get_("/api/imports/sample") == {"active": False}


def test_sample_keeps_what_the_user_added_to_it(api):
    out = api.post_("/api/imports/sample")
    mine = api.post_("/api/tasks", {"title": "Моя задача", "course_id": out["course_ids"][0]})
    api.delete_("/api/imports/sample")
    assert [t["id"] for t in api.get_("/api/tasks")] == [mine["id"]]
    assert len(api.get_("/api/courses")) == 1


# --- documents the samples do not resemble -----------------------------------------------------------


@pytest.mark.parametrize("name", EXPECTED)
def test_documents_in_many_forms(name):
    """The expectations are what a careful person would write down, not what the parser happened to return."""
    doc = read_source(ALL[name])
    got = summary(doc)
    assert {key: got[key] for key in EXPECTED[name]} == EXPECTED[name]
    assert classify(doc)[0] == "syllabus"


@pytest.mark.parametrize("name", EXPECTED)
def test_the_same_documents_typed_in_word(name):
    got = summary(extract(f"{name}.docx", word_file(ALL[name])))
    assert {key: got[key] for key in EXPECTED[name]} == EXPECTED[name]


@pytest.mark.parametrize(("formula", "weights"), FORMULAS.items())
def test_formulas_of_the_final_grade(formula, weights):
    got = summary(read_source(f"Политика оценивания\n\n{formula}\n"))
    assert ", ".join(got["weights"]) == weights


def test_a_formula_typed_as_a_word_equation():
    """Equations live in their own markup; without it the formula of most Kazakh syllabi would be empty."""
    math = 'xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math"'
    document = Document()
    document.add_paragraph("Политика оценивания")
    paragraph = document.add_paragraph("Итоговая оценка = ")
    paragraph._p.append(
        parse_xml(
            f"<m:oMath {math}><m:f><m:num><m:r><m:t>РК1+РК2</m:t></m:r></m:num><m:den><m:r><m:t>2</m:t></m:r></m:den></m:f>"
            "<m:r><m:t>·0,6+Экзамен·0,4</m:t></m:r></m:oMath>"
        )
    )
    stream = io.BytesIO()
    document.save(stream)
    assert summary(extract("equation.docx", stream.getvalue()))["weights"] == ["РК 1 30", "РК 2 30", "Экзамен 40"]


def test_kazakh_timetable_keeps_types_and_odd_weeks():
    doc = read_source(KAZAKH_TIMETABLE)
    assert classify(doc)[0] == "timetable"
    draft = parse_timetable(doc, today=date(2027, 1, 18), tz=TZ)
    assert [(e.weekdays, f"{e.start:%H:%M}", e.title, e.class_type, e.every_weeks, e.first_week, e.teacher) for e in draft.entries] == [
        ([1], "09:00", "Операциялық жүйелер", "lecture", 1, None, "Жұмабаева Ә.Қ."),
        ([1], "10:00", "Операциялық жүйелер", "lab", 2, "odd", "Жұмабаева Ә.Қ."),
        ([3], "12:00", "Физика", "seminar", 2, "even", "Серіков Б.А."),
        ([5], "09:00", "Ағылшын тілі", "seminar", 1, None, "Smith J."),
    ]


# --- text that no person would write -----------------------------------------------------------------

HOSTILE = {
    "a ruled line with a page number": "-" * 60 + " 3",
    "words of due dates": "due " * 40 + "x",
    "numbered cells": "AB 12 " * 60 + "x!",
    "spaces": "a \u00a0" * 60 + "§",
    "bold that never ends": "**a " * 3000,
    "pictures that never end": "![" * 6000,
    "empty space": "a" + " " * 12_000 + "b",
    "an embedded picture": "data:image/png;base64," + "iVBORw0KGgo" * 3000,
    "one long line": "final " * 3000,
    "many dates": "01.02 " * 2000,
    "many initials": "A. " * 4000,
    "many numbers": "1, " * 4000,
}


@pytest.mark.parametrize("text", HOSTILE.values(), ids=HOSTILE)
def test_no_text_can_keep_the_server_busy(text):
    """Every one of these took minutes or longer when a pattern looked at the same characters again and again."""
    started = time.perf_counter()
    doc = read_source(text)
    classify(doc)
    parse_syllabus(doc, today=date(2027, 1, 18))
    parse_outline(doc, "roadmap", today=date(2027, 1, 18))
    assert time.perf_counter() - started < 8


def test_long_paragraphs_are_read_to_the_end():
    filler = "Курс посвящён основам предмета и требует регулярной работы. "
    got = summary(read_source(f"# Физика\n\n{filler * 40}ДЗ 1 сдать до 12.02.2027. {filler * 40}Экзамен 20.05.2027 в 10:00."))
    assert [x.split(" → ")[0].replace("?", "") for x in got["items"]] == ["2027-02-12 assignment: ДЗ 1", "2027-05-20 10:00 exam: Экзамен"]
