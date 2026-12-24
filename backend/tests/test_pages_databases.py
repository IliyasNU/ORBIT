from __future__ import annotations

import csv
import io

import pytest

from orbit.modules.pages import databases
from orbit.modules.pages.blocks import markdown_to_blocks

SCHEMA = {
    "properties": [
        {"id": "company", "name": "Компания", "type": "text"},
        {"id": "stage", "name": "Этап", "type": "select", "options": [
            {"id": "new", "name": "Новый", "color": "blue"}, {"id": "done", "name": "Готово", "color": "green"}]},
        {"id": "tags", "name": "Метки", "type": "multi_select", "options": [
            {"id": "py", "name": "Python"}, {"id": "sql", "name": "SQL, базы"}]},
        {"id": "pay", "name": "Оплата", "type": "number"},
        {"id": "due", "name": "Срок", "type": "date"},
        {"id": "ref", "name": "Рекомендация", "type": "checkbox"},
        {"id": "link", "name": "Ссылка", "type": "url"},
    ]
}  # fmt: skip
VALUES = {"company": "Kaspi", "stage": "new", "tags": ["sql", "py"], "pay": 1250.5, "due": "2027-02-01", "ref": True,
          "link": "https://kaspi.kz/jobs"}  # fmt: skip


@pytest.fixture
def table(api):
    return api.post_("/api/pages", {"kind": "database", "title": "Отклики", "schema": SCHEMA})


def rows(api, table):
    return api.get_(f"/api/pages/{table['id']}/rows")["items"]


def add(api, table, title, **values):
    return api.post_(f"/api/pages/{table['id']}/rows", {"title": title, "properties": values})


def restructure(api, table, change, **extra):
    page = api.get_(f"/api/pages/{table['id']}")
    schema = page["schema"]
    change(schema["properties"])
    return api.patch_(f"/api/pages/{table['id']}", {"schema": schema, "base_version": page["version"], **extra})


def test_new_database(api):
    db = api.post_("/api/pages", {"kind": "database", "title": "Пустая"})
    assert db["schema"] == {"properties": []}
    assert [(v["name"], v["type"]) for v in db["views"]] == [("Таблица", "table")]
    page = api.post_("/api/pages", {"title": "Просто страница"})
    assert page["schema"] is None and page["views"] == []
    r = api.get(f"/api/pages/{page['id']}/rows")
    assert r.status_code == 422 and r.json()["error"]["code"] == "not_a_database"
    for parent in (db["id"],):
        r = api.post("/api/pages", json={"title": "x", "parent_id": parent})
        assert r.json()["error"]["code"] == "invalid_parent", "rows are created through the database"


def test_rows(api, table):
    row = add(api, table, "Backend intern", **VALUES)
    assert row["properties"] == VALUES and row["has_content"] is False
    second = add(api, table, "Data intern")
    assert [r["title"] for r in rows(api, table)] == ["Backend intern", "Data intern"]
    assert api.get_("/api/pages/tree")[0]["has_children"] is False and len(api.get_("/api/pages/tree")) == 1

    url = f"/api/pages/{table['id']}/rows/{row['id']}"
    patched = api.patch_(url, {"title": "Intern", "properties": {"pay": 10, "tags": [], "company": None}})
    assert patched["title"] == "Intern"
    assert patched["properties"] == {k: v for k, v in VALUES.items() if k not in ("company", "tags")} | {"pay": 10}

    # A row is a page: it opens with its document and knows its database.
    page = api.get_(f"/api/pages/{row['id']}")
    assert page["kind"] == "row" and page["database"]["schema"]["properties"][0]["id"] == "company"
    api.patch_(f"/api/pages/{row['id']}", {"content": markdown_to_blocks("Заметка"), "base_version": 1, "properties": {"pay": 11}})
    listed = {r["id"]: r for r in rows(api, table)}
    assert listed[row["id"]]["has_content"] is True and listed[row["id"]]["properties"]["pay"] == 11
    assert listed[second["id"]]["has_content"] is False


@pytest.mark.parametrize(
    ("prop", "value", "stored"),
    [
        ("pay", "12", None), ("pay", True, None), ("pay", -3, -3), ("ref", "да", None), ("ref", False, False),
        ("stage", "нет такого", None), ("stage", "done", "done"), ("tags", ["py", "py"], ["py"]), ("tags", "py", None),
        ("due", "01.02.2027", None), ("due", "2027-02-30", None), ("due", "2027-02-01T09:30", "2027-02-01T09:30"),
        ("link", "javascript:alert(1)", None), ("link", "kaspi.kz", "https://kaspi.kz"), ("link", "не адрес", None),
        ("company", "  Kaspi ", "Kaspi"), ("company", 5, None), ("неизвестное", 1, None),
    ],
)  # fmt: skip
def test_values_are_validated(api, table, prop, value, stored):
    r = api.post(f"/api/pages/{table['id']}/rows", json={"title": "x", "properties": {prop: value}})
    if stored is None:
        assert r.status_code == 422 and r.json()["error"]["params"]["property"] == prop
        assert rows(api, table) == []
    else:
        assert r.json()["properties"] == {prop: stored}


def test_order_and_bulk_delete(api, table):
    ids = [add(api, table, str(i))["id"] for i in range(5)]
    url = f"/api/pages/{table['id']}/rows"
    api.post_(f"{url}/reorder", {"ids": [ids[4], ids[0], ids[2]]})
    assert [r["title"] for r in rows(api, table)] == ["4", "1", "0", "3", "2"], "unlisted rows keep their places"
    first = api.post_(url, {"title": "first", "before": ids[4]})
    api.post_(f"/api/pages/{ids[1]}/move", {"after": ids[2]})
    assert [r["title"] for r in rows(api, table)] == ["first", "4", "0", "3", "2", "1"]
    page = api.get_(f"{url}?limit=2&offset=1")
    assert page["total"] == 6 and [r["title"] for r in page["items"]] == ["4", "0"]

    foreign = api.post_("/api/pages", {"title": "не строка"})
    assert api.post(f"{url}/delete", json={"ids": [ids[0], foreign["id"]]}).status_code == 404
    assert set(api.post_(f"{url}/delete", {"ids": [ids[0], first["id"]]})["ids"]) == {ids[0], first["id"]}
    assert [r["title"] for r in rows(api, table)] == ["4", "3", "2", "1"]
    trash = api.get_("/api/pages/trash")
    assert {t["title"] for t in trash} == {"0", "first"} and trash[0]["parent"]["title"] == "Отклики"
    api.post_(f"/api/pages/{ids[0]}/restore")
    assert len(rows(api, table)) == 5


def test_deleting_a_property_can_be_undone(api, table):
    row = add(api, table, "Intern", **VALUES)
    api.patch_(f"/api/pages/{table['id']}", {"base_version": 1, "views": [
        {"id": "b", "name": "Доска", "type": "board", "group": "stage", "sort": [{"prop": "pay", "dir": "desc"}],
         "filters": [{"prop": "stage", "op": "is", "value": "new"}], "hidden": ["stage", "pay"], "widths": {"stage": 200}}]})  # fmt: skip
    out = restructure(api, table, lambda props: props.pop(1))
    assert "stage" not in rows(api, table)[0]["properties"]
    view = out["views"][0]
    assert view["group"] == "ref", "a board needs a column to group by"
    assert view["filters"] == [] and view["hidden"] == ["pay"] and view["widths"] == {}

    history = api.get_(f"/api/pages/{table['id']}/versions")
    assert history[0]["id"] == out["undo_version"] and history[0]["kind"] == "structure"
    back = api.post_(f"/api/pages/{table['id']}/versions/{out['undo_version']}/restore")
    assert [p["id"] for p in back["schema"]["properties"]][1] == "stage"
    assert back["views"][0]["group"] == "stage" and back["views"][0]["filters"]
    assert rows(api, table)[0]["properties"] == VALUES and rows(api, table)[0]["id"] == row["id"]


def test_changing_types_converts_values(api, table):
    add(api, table, "a", **VALUES)
    add(api, table, "b", company="120", stage="done", tags=["py"])
    add(api, table, "c", company="н/д")

    def change(props):
        by_id = {p["id"]: p for p in props}
        by_id["company"]["type"] = "number"
        by_id["stage"]["type"] = "multi_select"
        by_id["tags"]["type"] = "text"
        by_id["pay"]["type"] = "text"
        by_id["due"]["type"] = "text"
        by_id["ref"]["type"] = "number"

    out = restructure(api, table, change)
    a, b, c = (r["properties"] for r in rows(api, table))
    assert a == {"stage": ["new"], "tags": '"SQL, базы", Python', "pay": "1250.5", "due": "2027-02-01", "ref": 1,
                 "link": VALUES["link"]}  # fmt: skip
    assert b == {"company": 120, "stage": ["done"], "tags": "Python"} and c == {}

    def back(props):
        for prop, original in zip(props, SCHEMA["properties"], strict=True):
            prop["type"] = original["type"]

    again = restructure(api, table, back)
    names = {o["name"] for o in again["schema"]["properties"][2]["options"]}
    assert names == {"SQL, базы", "Python"}, "options are rebuilt from the text"
    values = rows(api, table)[0]["properties"]
    assert (values["pay"], values["due"], values["ref"], values["stage"]) == (1250.5, "2027-02-01", True, "new")
    assert api.post_(f"/api/pages/{table['id']}/versions/{out['undo_version']}/restore")
    assert rows(api, table)[0]["properties"] == VALUES


def test_removed_options_and_structure_conflicts(api, table):
    add(api, table, "a", stage="new", tags=["py", "sql"])
    out = restructure(api, table, lambda props: (props[1]["options"].pop(0), props[2]["options"].pop(1)))
    assert rows(api, table)[0]["properties"] == {"tags": ["py"]} and out["undo_version"]
    renamed = restructure(api, table, lambda props: props[0].update(name="Фирма"))
    assert renamed["undo_version"] is None and renamed["schema"]["properties"][0]["name"] == "Фирма"
    url = f"/api/pages/{table['id']}"
    stale = api.patch(url, json={"schema": SCHEMA, "base_version": 1})
    assert stale.status_code == 409 and stale.json()["error"]["params"]["version"] == renamed["version"]
    assert api.patch(url, json={"schema": SCHEMA}).json()["error"]["code"] == "base_version_required"


@pytest.mark.parametrize(
    "schema",
    [
        {"properties": [{"id": "a", "name": "A", "type": "formula"}]},
        {"properties": [{"id": "a", "name": "A"}, {"id": "a", "name": "B"}]},
        {"properties": [{"id": "a", "name": " "}]},
        {"properties": [{"id": "a b", "name": "A"}]},
        {"properties": [{"id": "title", "name": "A"}]},
        {"properties": [{"id": "a", "name": "A", "type": "select", "options": [{"id": "x", "name": "1"}, {"id": "x", "name": "2"}]}]},
    ],
)
def test_bad_schemas_are_rejected(api, table, schema):
    assert api.patch(f"/api/pages/{table['id']}", json={"schema": schema, "base_version": 1}).status_code == 422


def test_views(api, table):
    url = f"/api/pages/{table['id']}"
    views = [{"name": "Календарь", "type": "calendar"}, {"name": "Список", "type": "list", "sort": [{"prop": "title"}, {"prop": "gone"}]}]
    saved = api.patch_(url, {"views": views})["views"]
    assert saved[0]["group"] == "due" and saved[0]["id"], "a calendar takes the first date"
    assert saved[1]["sort"] == [{"prop": "title", "dir": "asc"}]
    assert [v["type"] for v in api.patch_(url, {"views": []})["views"]] == ["table"], "one view always remains"
    assert api.patch(url, json={"views": [{"name": "x", "type": "gantt"}]}).status_code == 422
    assert api.patch(url, json={"views": views, "base_version": 1}).status_code == 409
    page = api.post_("/api/pages", {"title": "x"})
    assert api.patch(f"/api/pages/{page['id']}", json={"views": views}).json()["error"]["code"] == "not_a_database"


def test_pages_become_rows_and_back(api, table):
    page = api.post_("/api/pages", {"title": "Мысль", "content": markdown_to_blocks("текст")})
    api.post_(f"/api/pages/{page['id']}/move", {"parent_id": table["id"]})
    row = rows(api, table)[0]
    assert row["title"] == "Мысль" and row["has_content"]
    api.patch_(f"/api/pages/{page['id']}", {"properties": {"company": "Kaspi", "stage": "done"}})

    other = api.post_("/api/pages", {"kind": "database", "title": "Другая", "schema": {"properties": [
        {"id": "x", "name": "компания", "type": "text"}, {"id": "y", "name": "Этап", "type": "text"}]}})  # fmt: skip
    api.post_(f"/api/pages/{page['id']}/move", {"parent_id": other["id"]})
    assert rows(api, other)[0]["properties"] == {"x": "Kaspi", "y": "Готово"}, "values follow by property name"
    api.post_(f"/api/pages/{page['id']}/move", {})
    out = api.get_(f"/api/pages/{page['id']}")
    assert out["kind"] == "page" and out["properties"] == {} and rows(api, other) == []
    r = api.post(f"/api/pages/{other['id']}/move", json={"parent_id": table["id"]})
    assert r.json()["error"]["code"] == "invalid_parent"


def test_database_copies(api, table):
    add(api, table, "Intern", **VALUES)
    copy = api.post_(f"/api/pages/{table['id']}/duplicate")
    assert copy["title"] == "Отклики (копия)" and copy["schema"] == table["schema"]
    assert [(r["title"], r["properties"]) for r in rows(api, copy)] == [("Intern", VALUES)]
    row = rows(api, table)[0]
    twin = api.post_(f"/api/pages/{row['id']}/duplicate")
    assert twin["kind"] == "row" and [r["title"] for r in rows(api, table)] == ["Intern", "Intern (копия)"]


def read_csv(text: str, delimiter=";"):
    assert text.startswith("\ufeff")
    return list(csv.reader(io.StringIO(text[1:]), delimiter=delimiter))


def upload(api, table, data: bytes | str, name="data.csv"):
    raw = data.encode() if isinstance(data, str) else data
    return api.post(f"/api/pages/{table['id']}/rows/import", files={"file": (name, raw, "text/csv")})


def test_csv_round_trip(api, table):
    add(api, table, "Backend; intern", **VALUES)
    add(api, table, '=HYPERLINK("http://evil")', pay=-5, company="-минус", ref=False)
    exported = api.get(f"/api/pages/{table['id']}/rows.csv")
    assert exported.headers["content-type"] == "text/csv; charset=utf-8"
    lines = read_csv(exported.text)
    assert lines[0] == ["Название", "Компания", "Этап", "Метки", "Оплата", "Срок", "Рекомендация", "Ссылка"]
    assert lines[1] == ["Backend; intern", "Kaspi", "Новый", '"SQL, базы", Python', "1250,5", "2027-02-01", "да", VALUES["link"]]
    assert lines[2][0].startswith("'=") and lines[2][1] == "'-минус" and lines[2][4] == "-5", "formulas are defused"

    same = api.post_("/api/pages", {"kind": "database", "title": "Копия", "schema": SCHEMA})
    out = upload(api, same, exported.content).json()
    assert out["created"] == 2 and out["added_properties"] == [] and out["unread"] == 0
    strip = lambda items: [(r["title"], r["properties"]) for r in items]  # noqa: E731
    assert strip(rows(api, same)) == strip(rows(api, table))
    english = api.get(f"/api/pages/{table['id']}/rows.csv?delimiter=,").text
    assert read_csv(english, ",")[0][0] == "Название"


def test_csv_import_infers_types(api):
    table = api.post_("/api/pages", {"kind": "database", "title": "Импорт"})
    text = (
        "Код,Название,Баллы,Сдано,Дата,Сайт,Тип,Навыки,Телефон\n"
        'CS1,Первая,"4,5",да,01.02.2027,https://a.kz,лаб,"py, sql",+77010000001\n'
        "CS2,Вторая,10,нет,02.02.2027,https://b.kz,лаб,py,+77010000002\n"
        'CS3,Третья,,да,,https://c.kz,тест,"sql, git",\n'
        "CS4,Четвёртая,7,нет,04.02.2027,,тест,git,+77010000004\n\n"
    )
    out = upload(api, table, text.encode("cp1251")).json()
    types = {p["name"]: p["type"] for p in out["schema"]["properties"]}
    assert types == {"Код": "text", "Баллы": "number", "Сдано": "checkbox", "Дата": "date", "Сайт": "url",
                     "Тип": "select", "Навыки": "multi_select", "Телефон": "text"}  # fmt: skip
    listed = rows(api, table)
    assert [r["title"] for r in listed] == ["Первая", "Вторая", "Третья", "Четвёртая"]
    by_name = {p["name"]: p for p in out["schema"]["properties"]}
    first = {name: listed[0]["properties"].get(p["id"]) for name, p in by_name.items()}
    assert (first["Баллы"], first["Сдано"], first["Дата"], first["Код"]) == (4.5, True, "2027-02-01", "CS1")
    names = {o["id"]: o["name"] for o in by_name["Навыки"]["options"]}
    assert [names[i] for i in first["Навыки"]] == ["py", "sql"]

    again = upload(api, table, "название;БАЛЛЫ;Тип\nПятая;не число;экзамен\n").json()
    assert (again["created"], again["unread"], again["added_properties"]) == (1, 1, [])
    assert [o["name"] for p in again["schema"]["properties"] if p["name"] == "Тип" for o in p["options"]] == ["лаб", "тест", "экзамен"]
    assert again["version"] > out["version"]


def test_csv_import_errors(api, table, monkeypatch):
    assert upload(api, table, "").json()["error"]["code"] == "empty_csv"
    assert upload(api, table, b"PK\x03\x04\0\0").json()["error"]["code"] == "not_a_csv"
    monkeypatch.setattr(databases, "MAX_IMPORT_ROWS", 2)
    assert upload(api, table, "a\n1\n2\n3\n").json()["error"] == {"code": "too_many_rows", "params": {"limit": 2}}
    assert upload(api, table, ",".join(f"c{i}" for i in range(80))).json()["error"]["code"] == "too_many_columns"
    assert rows(api, table) == [] and api.get_(f"/api/pages/{table['id']}")["version"] == 1


@pytest.mark.parametrize(
    ("text", "decimal", "number"),
    [("1 234,50", ",", 1234.5), ("1,234.5", ",", 1234.5), ("1,234", ",", 1.234), ("1,234", ".", 1234),
     ("85 %", ",", 85), ("1.234,5", ",", 1234.5), ("−7", ",", -7), ("12a", ",", None), ("", ",", None)],
)  # fmt: skip
def test_numbers(text, decimal, number):
    assert databases.parse_number(text, decimal) == number


@pytest.mark.parametrize(
    ("text", "value"),
    [("2027-01-18", "2027-01-18"), ("18.01.2027", "2027-01-18"), ("18/1/27", "2027-01-18"), ("01/18/2027", "2027-01-18"),
     ("5 мая 2027 г.", "2027-05-05"), ("May 12, 2027", "2027-05-12"), ("12 сент. 2027", "2027-09-12"),
     ("18.01.2027 14:30", "2027-01-18T14:30"), ("31.02.2027", None), ("3.5", None), ("скоро", None)],
)  # fmt: skip
def test_dates(text, value):
    assert databases.parse_date(text) == value


def test_rows_of_strangers_are_out_of_reach(api, stranger, table):
    row = add(api, table, "Секрет", **VALUES)
    mine = stranger.post_("/api/pages", {"kind": "database", "title": "Моя"})
    url = f"/api/pages/{table['id']}/rows"
    for method, path, body in (
        ("PATCH", f"{url}/{row['id']}", {"title": "x"}), ("POST", f"{url}/reorder", {"ids": [row["id"]]}),
        ("POST", f"{url}/delete", {"ids": [row["id"]]}), ("PATCH", f"/api/pages/{mine['id']}/rows/{row['id']}", {"title": "x"}),
        ("POST", f"/api/pages/{mine['id']}/rows/reorder", {"ids": [row["id"]]}),
        ("POST", f"/api/pages/{mine['id']}/rows/delete", {"ids": [row["id"]]}),
        ("POST", f"/api/pages/{mine['id']}/rows", {"title": "x", "after": row["id"]}),
    ):  # fmt: skip
        assert stranger.request(method, path, json=body).status_code == 404, (method, path)
    assert upload(stranger, table, "a\n1\n").status_code == 404
    assert rows(api, table)[0]["title"] == "Секрет" and rows(stranger, mine) == []
